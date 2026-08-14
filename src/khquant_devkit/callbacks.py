"""Typed callback protocols shared by mock and future real workers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Protocol, runtime_checkable

from khquant_devkit.schemas import ErrorInfo, WorkerResult


@runtime_checkable
class LogCallback(Protocol):
    """Receive one structured log message."""

    def __call__(self, level: str, message: str) -> None:
        ...


@runtime_checkable
class ProgressCallback(Protocol):
    """Receive integer progress in the inclusive range 0 to 100."""

    def __call__(self, progress: int) -> None:
        ...


@runtime_checkable
class CompletionCallback(Protocol):
    """Receive the final WorkerResult exactly once."""

    def __call__(self, result: WorkerResult) -> None:
        ...


@runtime_checkable
class ErrorCallback(Protocol):
    """Receive a structured task error."""

    def __call__(self, error: ErrorInfo) -> None:
        ...


@dataclass
class WorkerCallbacks:
    """Optional callbacks with exception isolation for Worker implementations."""

    on_log: Optional[LogCallback] = None
    on_progress: Optional[ProgressCallback] = None
    on_complete: Optional[CompletionCallback] = None
    on_error: Optional[ErrorCallback] = None
    callback_errors: List[ErrorInfo] = field(default_factory=list, init=False)

    def emit_log(self, level: str, message: str) -> None:
        self._invoke(self.on_log, level, message)

    def emit_progress(self, progress: int) -> None:
        normalized = max(0, min(100, int(progress)))
        self._invoke(self.on_progress, normalized)

    def emit_complete(self, result: WorkerResult) -> None:
        self._invoke(self.on_complete, result)

    def emit_error(self, error: ErrorInfo) -> None:
        self._invoke(self.on_error, error)

    def _invoke(self, callback: object, *args: object) -> None:
        if callback is None:
            return
        try:
            callback(*args)
        except Exception as exception:
            self.callback_errors.append(
                ErrorInfo.from_exception(
                    exception,
                    include_traceback=False,
                )
            )
