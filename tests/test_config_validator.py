"""Tests for static khQuant .kh config validation."""

import json
import tempfile
import unittest
from pathlib import Path

from khquant_devkit.schemas import ValidationResult
from khquant_devkit.validators import validate_config
from khquant_devkit.validators.config_validator import REQUIRED_FIELDS


class ConfigValidatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_directory.name)
        self.strategy_path = self.root / "strategy.py"
        self.strategy_path.write_text(
            "def init(stocks=None, data=None):\n"
            "    pass\n\n"
            "def khHandlebar(data):\n"
            "    return []\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temp_directory.cleanup()

    def valid_config(self) -> dict:
        return {
            "run_mode": "backtest",
            "strategy_file": str(self.strategy_path),
            "data": {
                "kline_period": "1d",
                "fields": ["time", "open", "close", "volume"],
                "stock_list": [
                    "000001.SZ",
                    "600000.SH",
                    "430001.BJ",
                ],
                "dividend_type": "front",
            },
            "backtest": {
                "start_time": "20250101",
                "end_time": "20251231",
                "init_capital": 1_000_000,
                "benchmark": "sh.000300",
            },
        }

    def write_config(
        self,
        config: object,
        filename: str = "strategy.kh",
    ) -> Path:
        path = self.root / filename
        path.write_text(
            json.dumps(config, ensure_ascii=False),
            encoding="utf-8",
        )
        return path

    def error_types(self, result: ValidationResult) -> list:
        return [error.error_type for error in result.errors]

    def test_missing_file_returns_structured_error(self) -> None:
        result = validate_config(self.root / "missing.kh")

        self.assertFalse(result.valid)
        self.assertEqual(self.error_types(result), ["FileNotFound"])

    def test_directory_is_rejected(self) -> None:
        result = validate_config(self.root)

        self.assertFalse(result.valid)
        self.assertEqual(self.error_types(result), ["NotAFile"])

    def test_invalid_json_reports_location(self) -> None:
        path = self.root / "invalid.kh"
        path.write_text('{"run_mode": "backtest",}', encoding="utf-8")

        result = validate_config(path)

        self.assertFalse(result.valid)
        self.assertEqual(self.error_types(result), ["InvalidJSON"])
        self.assertEqual(result.details["json_error"]["line"], 1)
        self.assertGreater(result.details["json_error"]["column"], 1)

    def test_json_root_must_be_an_object(self) -> None:
        result = validate_config(self.write_config([]))

        self.assertFalse(result.valid)
        self.assertEqual(self.error_types(result), ["InvalidConfigRoot"])

    def test_missing_required_fields_are_collected(self) -> None:
        result = validate_config(self.write_config({}))

        self.assertFalse(result.valid)
        self.assertEqual(
            set(result.details["missing_fields"]),
            {field for field, _ in REQUIRED_FIELDS},
        )
        self.assertTrue(
            all(error.error_type == "MissingField" for error in result.errors)
        )

    def test_invalid_required_field_type_is_reported(self) -> None:
        config = self.valid_config()
        config["backtest"]["init_capital"] = True

        result = validate_config(self.write_config(config))

        self.assertFalse(result.valid)
        self.assertIn("InvalidFieldType", self.error_types(result))
        self.assertIn(
            "backtest.init_capital",
            result.details["invalid_fields"],
        )

    def test_invalid_date_format_is_reported(self) -> None:
        config = self.valid_config()
        config["backtest"]["start_time"] = "2025-01-01"

        result = validate_config(self.write_config(config))

        self.assertFalse(result.valid)
        self.assertIn("InvalidDate", self.error_types(result))
        self.assertIn(
            "backtest.start_time",
            result.details["invalid_fields"],
        )

    def test_impossible_calendar_date_is_reported(self) -> None:
        config = self.valid_config()
        config["backtest"]["end_time"] = "20250230"

        result = validate_config(self.write_config(config))

        self.assertFalse(result.valid)
        self.assertIn("InvalidDate", self.error_types(result))

    def test_start_date_must_not_be_after_end_date(self) -> None:
        config = self.valid_config()
        config["backtest"]["start_time"] = "20251231"
        config["backtest"]["end_time"] = "20250101"

        result = validate_config(self.write_config(config))

        self.assertFalse(result.valid)
        self.assertIn("InvalidDateRange", self.error_types(result))

    def test_invalid_stock_codes_are_collected(self) -> None:
        config = self.valid_config()
        config["data"]["stock_list"] = [
            "000001.SZ",
            "sh.600000",
            "ABC.SZ",
        ]

        result = validate_config(self.write_config(config))

        self.assertFalse(result.valid)
        self.assertEqual(
            self.error_types(result).count("InvalidStockCode"),
            2,
        )
        self.assertEqual(
            len(result.details["invalid_stock_codes"]),
            2,
        )

    def test_empty_stock_list_is_rejected(self) -> None:
        config = self.valid_config()
        config["data"]["stock_list"] = []

        result = validate_config(self.write_config(config))

        self.assertFalse(result.valid)
        self.assertIn("EmptyStockList", self.error_types(result))

    def test_missing_strategy_file_is_reported(self) -> None:
        config = self.valid_config()
        config["strategy_file"] = "missing_strategy.py"

        result = validate_config(self.write_config(config))

        self.assertFalse(result.valid)
        self.assertIn("StrategyFileNotFound", self.error_types(result))
        self.assertEqual(
            result.details["strategy_file"]["resolved"],
            str((self.root / "missing_strategy.py").resolve()),
        )

    def test_relative_strategy_path_uses_config_directory(self) -> None:
        config = self.valid_config()
        config["strategy_file"] = "strategy.py"

        result = validate_config(self.write_config(config))

        self.assertTrue(result.valid)
        self.assertEqual(
            result.details["strategy_file"]["resolved"],
            str(self.strategy_path.resolve()),
        )

    def test_valid_config_returns_structured_details(self) -> None:
        result = validate_config(self.write_config(self.valid_config()))

        self.assertTrue(result.valid)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.details["stock_count"], 3)
        self.assertEqual(
            result.details["date_range"],
            {"start": "20250101", "end": "20251231"},
        )
        self.assertTrue(result.details["strategy_file"]["exists"])

    def test_utf8_bom_config_is_supported(self) -> None:
        path = self.root / "bom.kh"
        path.write_text(
            json.dumps(self.valid_config(), ensure_ascii=False),
            encoding="utf-8-sig",
        )

        result = validate_config(path)

        self.assertTrue(result.valid)


if __name__ == "__main__":
    unittest.main()
