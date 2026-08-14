"""Tests for Worker callback protocols and exception isolation."""

import unittest

from khquant_devkit.callbacks import WorkerCallbacks
from khquant_devkit.schemas import ErrorInfo, WorkerResult


class CallbackTests(unittest.TestCase):
    def test_callbacks_receive_normalized_events(self) -> None:
        logs = []
        progress = []
        errors = []
        completions = []
        callbacks = WorkerCallbacks(
            on_log=lambda level, message: logs.append((level, message)),
            on_progress=progress.append,
            on_error=errors.append,
            on_complete=completions.append,
        )
        error = ErrorInfo("TestError", "failure")
        result = WorkerResult(status="failed", worker="test", errors=[error])

        callbacks.emit_log("INFO", "hello")
        callbacks.emit_progress(120)
        callbacks.emit_error(error)
        callbacks.emit_complete(result)

        self.assertEqual(logs, [("INFO", "hello")])
        self.assertEqual(progress, [100])
        self.assertEqual(errors, [error])
        self.assertEqual(completions, [result])
        self.assertEqual(callbacks.callback_errors, [])

    def test_callback_exceptions_are_isolated(self) -> None:
        def failing_callback(*args: object) -> None:
            raise RuntimeError("callback failed")

        callbacks = WorkerCallbacks(on_log=failing_callback)

        callbacks.emit_log("INFO", "ignored")

        self.assertEqual(len(callbacks.callback_errors), 1)
        self.assertEqual(
            callbacks.callback_errors[0].error_type,
            "RuntimeError",
        )


if __name__ == "__main__":
    unittest.main()
