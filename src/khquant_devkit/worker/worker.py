"""Worker abstraction and a cross-platform validation-only MockWorker."""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from typing import Any, Mapping, Optional

from khquant_devkit.callbacks import WorkerCallbacks
from khquant_devkit.environment import detect_environment
from khquant_devkit.schemas import (
    EnvironmentInfo,
    ErrorInfo,
    WorkerResult,
    WorkerTask,
)
from khquant_devkit.validators import validate_config, validate_strategy


class Worker(ABC):
    """Abstract interface implemented by mock and future Windows workers."""

    @abstractmethod
    def run(
        self,
        task: Mapping[str, Any],
        callbacks: Optional[WorkerCallbacks] = None,
    ) -> WorkerResult:
        """Process one task and return a standard WorkerResult."""

    @abstractmethod
    def cancel(self) -> None:
        """Request cooperative cancellation of the active task."""


class MockWorker(Worker):
    """Validate task artifacts without importing or running OSkhQuant."""

    def __init__(
        self,
        environment: Optional[EnvironmentInfo] = None,
    ) -> None:
        self.environment = environment
        self._cancel_event = threading.Event()

    def run(
        self,
        task: Mapping[str, Any],
        callbacks: Optional[WorkerCallbacks] = None,
    ) -> WorkerResult:
        callback_set = callbacks or WorkerCallbacks()
        environment = self.environment or detect_environment()
        callback_set.emit_log("INFO", "MockWorker task started.")
        callback_set.emit_progress(0)

        try:
            normalized_task = WorkerTask.from_mapping(task)
        except (TypeError, ValueError) as exception:
            error = ErrorInfo(
                error_type="InvalidTask",
                message=str(exception),
            )
            result = WorkerResult(
                status="failed",
                worker=type(self).__name__,
                environment=environment,
                errors=[error],
                warnings=list(environment.warnings),
                details={"backtest_executed": False},
            )
            callback_set.emit_error(error)
            callback_set.emit_complete(result)
            self._cancel_event.clear()
            return result

        if self._cancel_event.is_set():
            result = self._cancelled_result(normalized_task, environment)
            callback_set.emit_log("WARNING", "MockWorker task cancelled.")
            callback_set.emit_complete(result)
            self._cancel_event.clear()
            return result

        strategy_result = validate_strategy(normalized_task.strategy)
        callback_set.emit_log("INFO", "Strategy static validation completed.")
        callback_set.emit_progress(50)

        if self._cancel_event.is_set():
            result = self._cancelled_result(normalized_task, environment)
            callback_set.emit_log("WARNING", "MockWorker task cancelled.")
            callback_set.emit_complete(result)
            self._cancel_event.clear()
            return result

        config_result = validate_config(normalized_task.config)
        callback_set.emit_log("INFO", "Config static validation completed.")
        callback_set.emit_progress(100)

        validations = {
            "strategy": strategy_result,
            "config": config_result,
        }
        errors = [
            ErrorInfo(
                error_type=error.error_type,
                message=f"{name}: {error.message}",
                traceback=error.traceback,
            )
            for name, validation in validations.items()
            for error in validation.errors
        ]
        warnings = list(environment.warnings)
        warnings.extend(
            f"{name}: {warning}"
            for name, validation in validations.items()
            for warning in validation.warnings
        )

        strategy_config_path = config_result.details.get(
            "strategy_file", {}
        ).get("resolved")
        if (
            strategy_config_path
            and strategy_result.details.get("path")
            and strategy_config_path != strategy_result.details["path"]
        ):
            warnings.append(
                "Task strategy path differs from config strategy_file."
            )

        status = "validated" if not errors else "failed"
        result = WorkerResult(
            status=status,
            worker=type(self).__name__,
            task=normalized_task,
            environment=environment,
            validations=validations,
            errors=errors,
            warnings=warnings,
            details={
                "backtest_executed": False,
                "mode": "static_validation_only",
            },
        )

        for error in errors:
            callback_set.emit_error(error)
        callback_set.emit_log(
            "INFO" if status == "validated" else "ERROR",
            f"MockWorker task finished with status {status}.",
        )
        callback_set.emit_complete(result)
        self._cancel_event.clear()
        return result

    def cancel(self) -> None:
        """Set a cooperative cancellation flag."""
        self._cancel_event.set()

    @staticmethod
    def _cancelled_result(
        task: WorkerTask,
        environment: EnvironmentInfo,
    ) -> WorkerResult:
        return WorkerResult(
            status="cancelled",
            worker="MockWorker",
            task=task,
            environment=environment,
            warnings=list(environment.warnings),
            details={
                "backtest_executed": False,
                "mode": "static_validation_only",
            },
        )
