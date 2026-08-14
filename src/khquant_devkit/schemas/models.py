"""Shared, JSON-serializable response models.

This module deliberately depends only on the Python standard library. It can be
used by validators and result parsers without importing OSkhQuant, xtquant, or
executing strategy code.
"""

from __future__ import annotations

import json
import traceback as traceback_module
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence


class SerializableModel:
    """Provide a consistent serialization interface for response models."""

    def to_dict(self) -> Dict[str, Any]:
        """Return a deep, JSON-compatible dictionary representation."""
        return asdict(self)

    def to_json(
        self,
        *,
        ensure_ascii: bool = False,
        indent: Optional[int] = None,
    ) -> str:
        """Serialize the model as JSON."""
        return json.dumps(
            self.to_dict(),
            ensure_ascii=ensure_ascii,
            indent=indent,
        )


@dataclass
class ErrorInfo(SerializableModel):
    """Structured error information shared by all devkit modules."""

    error_type: str
    message: str
    traceback: Optional[str] = None

    @classmethod
    def from_exception(
        cls,
        exception: BaseException,
        *,
        include_traceback: bool = True,
    ) -> "ErrorInfo":
        """Create structured error information from an exception."""
        traceback_text: Optional[str] = None
        if include_traceback:
            traceback_text = "".join(
                traceback_module.format_exception(
                    type(exception),
                    exception,
                    exception.__traceback__,
                )
            )

        return cls(
            error_type=type(exception).__name__,
            message=str(exception),
            traceback=traceback_text,
        )


@dataclass
class ValidationResult(SerializableModel):
    """Unified response returned by strategy and config validators."""

    valid: bool
    errors: List[ErrorInfo] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Prevent contradictory successful validation responses."""
        if self.valid and self.errors:
            raise ValueError(
                "A valid ValidationResult cannot contain errors."
            )

    @classmethod
    def success(
        cls,
        *,
        warnings: Optional[Sequence[str]] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> "ValidationResult":
        """Create a successful validation response."""
        return cls(
            valid=True,
            warnings=list(warnings or ()),
            details=deepcopy(details or {}),
        )

    @classmethod
    def failure(
        cls,
        errors: Sequence[ErrorInfo],
        *,
        warnings: Optional[Sequence[str]] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> "ValidationResult":
        """Create a failed validation response."""
        error_list = list(errors)
        if not error_list:
            raise ValueError(
                "A failed ValidationResult must contain at least one error."
            )

        return cls(
            valid=False,
            errors=error_list,
            warnings=list(warnings or ()),
            details=deepcopy(details or {}),
        )


@dataclass
class BacktestSummary(SerializableModel):
    """Unified summary returned by backtest result parsers."""

    VALID_STATUSES = frozenset({"success", "partial", "failed"})

    status: str
    result_dir: Optional[str] = None
    metrics: Dict[str, Any] = field(default_factory=dict)
    trade_count: int = 0
    date_range: Dict[str, Optional[str]] = field(
        default_factory=lambda: {"start": None, "end": None}
    )
    warnings: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Validate the finite set of supported parser statuses."""
        if self.status not in self.VALID_STATUSES:
            allowed = ", ".join(sorted(self.VALID_STATUSES))
            raise ValueError(
                f"Unsupported backtest status {self.status!r}; "
                f"expected one of: {allowed}."
            )
        if self.trade_count < 0:
            raise ValueError("trade_count must not be negative.")
        if set(self.date_range) != {"start", "end"}:
            raise ValueError(
                "date_range must contain exactly 'start' and 'end'."
            )

    @property
    def succeeded(self) -> bool:
        """Return whether the result was parsed without missing data."""
        return self.status == "success"


@dataclass
class EnvironmentInfo(SerializableModel):
    """Structured description of local khQuant execution capabilities."""

    system: str
    release: str
    machine: str
    python_version: str
    is_windows: bool
    is_macos: bool
    xtquant_available: bool
    qmt_userdata_path: Optional[str]
    qmt_available: bool
    oskhquant_root: Optional[str]
    oskhquant_available: bool
    can_run_backtest: bool
    warnings: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class WorkerTask(SerializableModel):
    """Normalized input accepted by Worker implementations."""

    strategy: str
    config: str

    @classmethod
    def from_mapping(cls, task: Mapping[str, Any]) -> "WorkerTask":
        """Validate and normalize a mapping into a WorkerTask."""
        if not isinstance(task, Mapping):
            raise ValueError("Worker task must be a mapping.")

        values: Dict[str, str] = {}
        for field_name in ("strategy", "config"):
            value = task.get(field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"Worker task field {field_name!r} must be a "
                    "non-empty string."
                )
            values[field_name] = value
        return cls(**values)


@dataclass
class WorkerResult(SerializableModel):
    """Standard result returned by real and mock Worker implementations."""

    VALID_STATUSES = frozenset({"validated", "failed", "cancelled"})

    status: str
    worker: str
    task: Optional[WorkerTask] = None
    environment: Optional[EnvironmentInfo] = None
    validations: Dict[str, ValidationResult] = field(default_factory=dict)
    errors: List[ErrorInfo] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Enforce consistent worker status and error combinations."""
        if self.status not in self.VALID_STATUSES:
            allowed = ", ".join(sorted(self.VALID_STATUSES))
            raise ValueError(
                f"Unsupported worker status {self.status!r}; "
                f"expected one of: {allowed}."
            )
        if self.status == "validated" and self.errors:
            raise ValueError(
                "A validated WorkerResult cannot contain errors."
            )
