"""Tests for the cross-platform khQuant result directory parser."""

import csv
import tempfile
import unittest
from pathlib import Path

from khquant_devkit.results import parse_backtest_result


class ResultParserTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_directory.name)

    def tearDown(self) -> None:
        self.temp_directory.cleanup()

    def write_csv(
        self,
        filename: str,
        fieldnames: list,
        rows: list,
        *,
        encoding: str = "utf-8-sig",
    ) -> Path:
        path = self.root / filename
        with path.open("w", encoding=encoding, newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def write_complete_result(self) -> None:
        self.write_csv(
            "summary.csv",
            [
                "init_capital",
                "final_capital",
                "total_return",
                "annual_return",
                "max_drawdown",
                "trade_days",
            ],
            [
                {
                    "init_capital": "1000000",
                    "final_capital": "1125000.5",
                    "total_return": "12.5",
                    "annual_return": "15.75",
                    "max_drawdown": "4.2",
                    "trade_days": "200",
                }
            ],
        )
        self.write_csv(
            "trades.csv",
            ["datetime", "code", "action", "price", "volume"],
            [
                {
                    "datetime": "2025-01-02 09:30:00",
                    "code": "000001.SZ",
                    "action": "buy",
                    "price": "10.2",
                    "volume": "100",
                },
                {
                    "datetime": "2025-06-30 14:55:00",
                    "code": "000001.SZ",
                    "action": "sell",
                    "price": "11.5",
                    "volume": "100",
                },
            ],
        )
        self.write_csv(
            "daily_stats.csv",
            ["date", "total_asset", "cash", "market_value"],
            [
                {
                    "date": "2025-06-30",
                    "total_asset": "1125000.5",
                    "cash": "1125000.5",
                    "market_value": "0",
                },
                {
                    "date": "2025-01-02",
                    "total_asset": "1000000",
                    "cash": "998980",
                    "market_value": "1020",
                },
            ],
        )
        self.write_csv(
            "config.csv",
            [
                "start_time",
                "end_time",
                "init_capital",
                "benchmark",
                "strategy_file",
            ],
            [
                {
                    "start_time": "20250101",
                    "end_time": "20250630",
                    "init_capital": "1000000",
                    "benchmark": "sh.000300",
                    "strategy_file": "strategy.py",
                }
            ],
        )

    def test_missing_directory_returns_failed_summary(self) -> None:
        result = parse_backtest_result(self.root / "missing")

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.trade_count, 0)
        self.assertIn("does not exist", result.warnings[0])

    def test_file_path_is_rejected(self) -> None:
        path = self.root / "not_a_directory"
        path.write_text("content", encoding="utf-8")

        result = parse_backtest_result(path)

        self.assertEqual(result.status, "failed")
        self.assertIn("not a directory", result.warnings[0])

    def test_empty_directory_returns_failed_summary(self) -> None:
        result = parse_backtest_result(self.root)

        self.assertEqual(result.status, "failed")
        self.assertEqual(len(result.warnings), 4)
        self.assertTrue(
            all("Missing result file" in warning for warning in result.warnings)
        )

    def test_complete_result_is_parsed(self) -> None:
        self.write_complete_result()

        result = parse_backtest_result(self.root)

        self.assertEqual(result.status, "success")
        self.assertEqual(result.result_dir, str(self.root.resolve()))
        self.assertEqual(result.trade_count, 2)
        self.assertEqual(
            result.date_range,
            {"start": "2025-01-02", "end": "2025-06-30"},
        )
        self.assertEqual(result.metrics["init_capital"], 1_000_000)
        self.assertEqual(result.metrics["final_capital"], 1_125_000.5)
        self.assertEqual(result.metrics["total_return"], 12.5)
        self.assertEqual(result.metrics["daily_stats_count"], 2)
        self.assertEqual(
            result.metrics["config"]["benchmark"],
            "sh.000300",
        )
        self.assertEqual(result.warnings, [])

    def test_missing_summary_returns_partial_summary(self) -> None:
        self.write_complete_result()
        (self.root / "summary.csv").unlink()

        result = parse_backtest_result(self.root)

        self.assertEqual(result.status, "partial")
        self.assertEqual(result.trade_count, 2)
        self.assertTrue(
            any("summary.csv" in warning for warning in result.warnings)
        )

    def test_header_only_trades_file_has_zero_trades(self) -> None:
        self.write_complete_result()
        self.write_csv(
            "trades.csv",
            ["datetime", "code", "action", "price", "volume"],
            [],
        )

        result = parse_backtest_result(self.root)

        self.assertEqual(result.status, "success")
        self.assertEqual(result.trade_count, 0)
        self.assertIn(
            "trades.csv contains no trade records.",
            result.warnings,
        )

    def test_date_range_falls_back_to_config(self) -> None:
        self.write_complete_result()
        self.write_csv(
            "daily_stats.csv",
            ["date", "total_asset"],
            [],
        )

        result = parse_backtest_result(self.root)

        self.assertEqual(result.status, "partial")
        self.assertEqual(
            result.date_range,
            {"start": "2025-01-01", "end": "2025-06-30"},
        )
        self.assertTrue(
            any("derived from config.csv" in warning for warning in result.warnings)
        )

    def test_missing_date_columns_produce_partial_summary(self) -> None:
        self.write_complete_result()
        self.write_csv(
            "daily_stats.csv",
            ["total_asset"],
            [{"total_asset": "1000000"}],
        )

        result = parse_backtest_result(self.root)

        self.assertEqual(result.status, "partial")
        self.assertTrue(
            any("missing the 'date' column" in warning for warning in result.warnings)
        )

    def test_invalid_utf8_file_produces_partial_summary(self) -> None:
        self.write_complete_result()
        (self.root / "summary.csv").write_bytes(b"\xff\xfe\x00")

        result = parse_backtest_result(self.root)

        self.assertEqual(result.status, "partial")
        self.assertTrue(
            any("Unable to read summary.csv" in warning for warning in result.warnings)
        )

    def test_multiple_summary_rows_use_first_row(self) -> None:
        self.write_complete_result()
        self.write_csv(
            "summary.csv",
            ["total_return"],
            [{"total_return": "1.5"}, {"total_return": "99.0"}],
        )

        result = parse_backtest_result(self.root)

        self.assertEqual(result.status, "success")
        self.assertEqual(result.metrics["total_return"], 1.5)
        self.assertTrue(
            any("only the first row" in warning for warning in result.warnings)
        )

    def test_summary_is_json_serializable(self) -> None:
        self.write_complete_result()

        result = parse_backtest_result(self.root)
        payload = result.to_json()

        self.assertIn('"trade_count": 2', payload)
        self.assertIn('"start": "2025-01-02"', payload)


if __name__ == "__main__":
    unittest.main()
