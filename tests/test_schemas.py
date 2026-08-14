"""Tests for shared khquant-devkit response models."""

import json
import unittest

from khquant_devkit.schemas import (
    BacktestSummary,
    ErrorInfo,
    ValidationResult,
)


class ErrorInfoTests(unittest.TestCase):
    def test_from_exception_captures_type_message_and_traceback(self) -> None:
        try:
            raise ValueError("invalid strategy")
        except ValueError as exception:
            error = ErrorInfo.from_exception(exception)

        self.assertEqual(error.error_type, "ValueError")
        self.assertEqual(error.message, "invalid strategy")
        self.assertIn("ValueError: invalid strategy", error.traceback or "")

    def test_from_exception_can_omit_traceback(self) -> None:
        error = ErrorInfo.from_exception(
            RuntimeError("failure"),
            include_traceback=False,
        )

        self.assertIsNone(error.traceback)


class ValidationResultTests(unittest.TestCase):
    def test_success_factory_copies_mutable_inputs(self) -> None:
        warnings = ["legacy path"]
        details = {"functions": ["init", "khHandlebar"]}

        result = ValidationResult.success(
            warnings=warnings,
            details=details,
        )
        warnings.append("new warning")
        details["functions"].append("khPreMarket")

        self.assertEqual(result.warnings, ["legacy path"])
        self.assertEqual(
            result.details,
            {"functions": ["init", "khHandlebar"]},
        )

    def test_valid_result_rejects_errors(self) -> None:
        with self.assertRaises(ValueError):
            ValidationResult(
                valid=True,
                errors=[ErrorInfo("SyntaxError", "invalid syntax")],
            )

    def test_failure_requires_an_error(self) -> None:
        with self.assertRaises(ValueError):
            ValidationResult.failure([])

    def test_nested_error_serializes_to_json(self) -> None:
        result = ValidationResult.failure(
            [ErrorInfo("MissingFunction", "khHandlebar is required")],
            details={"path": "strategy.py"},
        )

        payload = json.loads(result.to_json())

        self.assertFalse(payload["valid"])
        self.assertEqual(
            payload["errors"][0]["error_type"],
            "MissingFunction",
        )
        self.assertEqual(payload["details"]["path"], "strategy.py")

    def test_default_collections_are_not_shared(self) -> None:
        first = ValidationResult.success()
        second = ValidationResult.success()

        first.warnings.append("first only")

        self.assertEqual(second.warnings, [])


class BacktestSummaryTests(unittest.TestCase):
    def test_success_summary(self) -> None:
        summary = BacktestSummary(
            status="success",
            result_dir="/tmp/backtest-result",
            metrics={"total_return": 0.12},
        )

        self.assertTrue(summary.succeeded)
        self.assertEqual(
            summary.to_dict()["metrics"]["total_return"],
            0.12,
        )

    def test_partial_summary_is_not_successful(self) -> None:
        summary = BacktestSummary(
            status="partial",
            warnings=["summary.csv is missing"],
        )

        self.assertFalse(summary.succeeded)

    def test_unknown_status_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            BacktestSummary(status="unknown")


if __name__ == "__main__":
    unittest.main()
