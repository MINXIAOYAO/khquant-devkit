"""Tests for static khQuant strategy validation."""

import tempfile
import unittest
from pathlib import Path

from khquant_devkit.schemas import ValidationResult
from khquant_devkit.validators import validate_strategy


class StrategyValidatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_directory.name)

    def tearDown(self) -> None:
        self.temp_directory.cleanup()

    def write_strategy(
        self,
        source: str,
        filename: str = "strategy.py",
    ) -> Path:
        path = self.root / filename
        path.write_text(source, encoding="utf-8")
        return path

    def error_types(self, result: ValidationResult) -> list:
        return [error.error_type for error in result.errors]

    def test_missing_file_returns_structured_error(self) -> None:
        path = self.root / "missing.py"

        result = validate_strategy(path)

        self.assertFalse(result.valid)
        self.assertEqual(self.error_types(result), ["FileNotFound"])
        self.assertEqual(result.details["path"], str(path.resolve()))

    def test_directory_is_rejected(self) -> None:
        result = validate_strategy(self.root)

        self.assertFalse(result.valid)
        self.assertEqual(self.error_types(result), ["NotAFile"])

    def test_invalid_python_syntax_is_reported(self) -> None:
        path = self.write_strategy(
            "def init(stocks=None, data=None):\n"
            "    pass\n\n"
            "def khHandlebar(data)\n"
            "    return []\n"
        )

        result = validate_strategy(path)

        self.assertFalse(result.valid)
        self.assertEqual(self.error_types(result), ["SyntaxError"])
        self.assertEqual(result.details["syntax_error"]["line"], 4)
        self.assertIsNotNone(result.details["syntax_error"]["offset"])

    def test_missing_init_is_reported(self) -> None:
        path = self.write_strategy(
            "def khHandlebar(data):\n"
            "    return []\n"
        )

        result = validate_strategy(path)

        self.assertFalse(result.valid)
        self.assertEqual(self.error_types(result), ["MissingFunction"])
        self.assertIn("'init'", result.errors[0].message)

    def test_missing_handlebar_is_reported(self) -> None:
        path = self.write_strategy(
            "def init(stocks=None, data=None):\n"
            "    pass\n"
        )

        result = validate_strategy(path)

        self.assertFalse(result.valid)
        self.assertEqual(self.error_types(result), ["MissingFunction"])
        self.assertIn("'khHandlebar'", result.errors[0].message)

    def test_both_missing_functions_are_collected(self) -> None:
        path = self.write_strategy("VALUE = 1\n")

        result = validate_strategy(path)

        self.assertFalse(result.valid)
        self.assertEqual(
            self.error_types(result),
            ["MissingFunction", "MissingFunction"],
        )

    def test_valid_strategy_returns_function_details(self) -> None:
        path = self.write_strategy(
            "def init(stocks=None, data=None):\n"
            "    pass\n\n"
            "def khHandlebar(data):\n"
            "    return []\n"
        )

        result = validate_strategy(path)

        self.assertTrue(result.valid)
        self.assertEqual(result.errors, [])
        self.assertEqual(
            result.details["required_functions"],
            {"init": True, "khHandlebar": True},
        )
        self.assertEqual(
            [item["name"] for item in result.details["functions"]],
            ["init", "khHandlebar"],
        )

    def test_nested_functions_do_not_satisfy_contract(self) -> None:
        path = self.write_strategy(
            "def wrapper():\n"
            "    def init(stocks=None, data=None):\n"
            "        pass\n"
            "    def khHandlebar(data):\n"
            "        return []\n"
        )

        result = validate_strategy(path)

        self.assertFalse(result.valid)
        self.assertEqual(
            self.error_types(result),
            ["MissingFunction", "MissingFunction"],
        )

    def test_strategy_top_level_code_is_not_executed(self) -> None:
        path = self.write_strategy(
            "raise RuntimeError('must not execute')\n\n"
            "def init(stocks=None, data=None):\n"
            "    pass\n\n"
            "def khHandlebar(data):\n"
            "    return []\n"
        )

        result = validate_strategy(path)

        self.assertTrue(result.valid)

    def test_duplicate_required_function_adds_warning(self) -> None:
        path = self.write_strategy(
            "def init(stocks=None, data=None):\n"
            "    pass\n\n"
            "def init(stocks=None, data=None):\n"
            "    pass\n\n"
            "def khHandlebar(data):\n"
            "    return []\n"
        )

        result = validate_strategy(path)

        self.assertTrue(result.valid)
        self.assertEqual(len(result.warnings), 1)
        self.assertIn("defined 2 times", result.warnings[0])

    def test_async_required_functions_add_warning(self) -> None:
        path = self.write_strategy(
            "async def init(stocks=None, data=None):\n"
            "    pass\n\n"
            "async def khHandlebar(data):\n"
            "    return []\n"
        )

        result = validate_strategy(path)

        self.assertTrue(result.valid)
        self.assertEqual(len(result.warnings), 1)
        self.assertIn("asynchronous", result.warnings[0])


if __name__ == "__main__":
    unittest.main()
