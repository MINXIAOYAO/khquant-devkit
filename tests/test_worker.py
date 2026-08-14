"""Tests for the abstract Worker interface and validation-only MockWorker."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

from khquant_devkit.callbacks import WorkerCallbacks
from khquant_devkit.schemas import EnvironmentInfo
from khquant_devkit.worker import MockWorker, Worker


class WorkerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_directory.name)
        self.strategy = self.root / "strategy.py"
        self.strategy.write_text(
            "def init(stocks=None, data=None):\n"
            "    pass\n\n"
            "def khHandlebar(data):\n"
            "    return []\n",
            encoding="utf-8",
        )
        self.config = self.root / "strategy.kh"
        self.write_config(self.strategy)
        self.environment = EnvironmentInfo(
            system="Darwin",
            release="test",
            machine="arm64",
            python_version="3.9.6",
            is_windows=False,
            is_macos=True,
            xtquant_available=False,
            qmt_userdata_path=None,
            qmt_available=False,
            oskhquant_root=None,
            oskhquant_available=False,
            can_run_backtest=False,
            warnings=["Real backtests are unavailable in this test."],
            details={"detection_mode": "read_only"},
        )

    def tearDown(self) -> None:
        self.temp_directory.cleanup()

    def write_config(self, strategy_path: Path) -> None:
        payload = {
            "run_mode": "backtest",
            "strategy_file": str(strategy_path),
            "data": {
                "kline_period": "1d",
                "fields": ["time", "close"],
                "stock_list": ["000001.SZ"],
                "dividend_type": "front",
            },
            "backtest": {
                "start_time": "20250101",
                "end_time": "20251231",
                "init_capital": 1_000_000,
                "benchmark": "sh.000300",
            },
        }
        self.config.write_text(
            json.dumps(payload),
            encoding="utf-8",
        )

    def test_worker_is_abstract(self) -> None:
        with self.assertRaises(TypeError):
            Worker()

    def test_valid_task_returns_validated_result(self) -> None:
        logs = []
        progress = []
        completions = []
        worker = MockWorker(environment=self.environment)
        callbacks = WorkerCallbacks(
            on_log=lambda level, message: logs.append((level, message)),
            on_progress=progress.append,
            on_complete=completions.append,
        )

        result = worker.run(
            {
                "strategy": str(self.strategy),
                "config": str(self.config),
            },
            callbacks,
        )

        self.assertEqual(result.status, "validated")
        self.assertTrue(result.validations["strategy"].valid)
        self.assertTrue(result.validations["config"].valid)
        self.assertFalse(result.details["backtest_executed"])
        self.assertEqual(progress, [0, 50, 100])
        self.assertEqual(completions, [result])
        self.assertTrue(logs)
        self.assertNotIn("khFrame", sys.modules)
        self.assertNotIn("xtquant", sys.modules)

    def test_invalid_task_returns_structured_failure(self) -> None:
        errors = []
        worker = MockWorker(environment=self.environment)

        result = worker.run(
            {"strategy": str(self.strategy)},
            WorkerCallbacks(on_error=errors.append),
        )

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.errors[0].error_type, "InvalidTask")
        self.assertEqual(errors, result.errors)
        self.assertFalse(result.details["backtest_executed"])

    def test_invalid_strategy_returns_failed_result(self) -> None:
        self.strategy.write_text(
            "def init(stocks=None, data=None):\n"
            "    pass\n",
            encoding="utf-8",
        )
        worker = MockWorker(environment=self.environment)

        result = worker.run(
            {
                "strategy": str(self.strategy),
                "config": str(self.config),
            }
        )

        self.assertEqual(result.status, "failed")
        self.assertFalse(result.validations["strategy"].valid)
        self.assertTrue(
            any(error.error_type == "MissingFunction" for error in result.errors)
        )

    def test_mismatched_strategy_paths_add_warning(self) -> None:
        other_strategy = self.root / "other.py"
        other_strategy.write_text(
            self.strategy.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        self.write_config(other_strategy)
        worker = MockWorker(environment=self.environment)

        result = worker.run(
            {
                "strategy": str(self.strategy),
                "config": str(self.config),
            }
        )

        self.assertEqual(result.status, "validated")
        self.assertIn(
            "Task strategy path differs from config strategy_file.",
            result.warnings,
        )

    def test_cancel_before_run_returns_cancelled_result(self) -> None:
        worker = MockWorker(environment=self.environment)
        worker.cancel()

        result = worker.run(
            {
                "strategy": str(self.strategy),
                "config": str(self.config),
            }
        )

        self.assertEqual(result.status, "cancelled")
        self.assertFalse(result.details["backtest_executed"])

    def test_worker_result_is_json_serializable(self) -> None:
        worker = MockWorker(environment=self.environment)

        result = worker.run(
            {
                "strategy": str(self.strategy),
                "config": str(self.config),
            }
        )
        payload = json.loads(result.to_json())

        self.assertEqual(payload["status"], "validated")
        self.assertEqual(payload["task"]["strategy"], str(self.strategy))
        self.assertFalse(payload["details"]["backtest_executed"])


if __name__ == "__main__":
    unittest.main()
