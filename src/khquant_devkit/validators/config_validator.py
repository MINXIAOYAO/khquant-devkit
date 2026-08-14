"""Static validation for khQuant .kh JSON configuration files.

The validator only reads JSON and checks local paths. It does not import
OSkhQuant, connect to MiniQMT, load a strategy module, or run a backtest.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from khquant_devkit.schemas import ErrorInfo, ValidationResult


PathInput = Union[str, os.PathLike]
MISSING = object()
STOCK_CODE_PATTERN = re.compile(r"^[0-9]{6}\.(SH|SZ|BJ)$")

# Fields read directly by OSkhQuant v2.1.4's backtest path, or needed to avoid
# silent fallback behavior.
REQUIRED_FIELDS: Tuple[Tuple[str, object], ...] = (
    ("run_mode", str),
    ("strategy_file", str),
    ("data", dict),
    ("data.kline_period", str),
    ("data.fields", list),
    ("data.stock_list", list),
    ("data.dividend_type", str),
    ("backtest", dict),
    ("backtest.start_time", str),
    ("backtest.end_time", str),
    ("backtest.init_capital", (int, float)),
    ("backtest.benchmark", str),
)


def validate_config(config_path: PathInput) -> ValidationResult:
    """Validate a khQuant .kh JSON configuration file.

    Relative strategy_file paths are resolved from the configuration file's
    directory, never from the process working directory.
    """
    try:
        path = Path(config_path).expanduser().resolve(strict=False)
    except (TypeError, ValueError, OSError) as exception:
        return ValidationResult.failure(
            [ErrorInfo("InvalidPath", f"Invalid config path: {exception}")],
            details={"path": str(config_path)},
        )

    details: Dict[str, Any] = {
        "path": str(path),
        "required_fields": [field for field, _ in REQUIRED_FIELDS],
        "missing_fields": [],
        "invalid_fields": [],
    }
    warnings: List[str] = []

    if path.suffix.lower() != ".kh":
        warnings.append(
            f"Config file uses {path.suffix or 'no'} extension; "
            "khQuant configuration files normally use '.kh'."
        )

    if not path.exists():
        return ValidationResult.failure(
            [ErrorInfo("FileNotFound", f"Config file does not exist: {path}")],
            warnings=warnings,
            details=details,
        )
    if not path.is_file():
        return ValidationResult.failure(
            [ErrorInfo("NotAFile", f"Config path is not a file: {path}")],
            warnings=warnings,
            details=details,
        )

    try:
        with path.open("r", encoding="utf-8-sig") as config_file:
            config = json.load(config_file)
    except json.JSONDecodeError as exception:
        details["json_error"] = {
            "line": exception.lineno,
            "column": exception.colno,
            "position": exception.pos,
        }
        return ValidationResult.failure(
            [
                ErrorInfo(
                    "InvalidJSON",
                    f"Invalid JSON at line {exception.lineno}, "
                    f"column {exception.colno}: {exception.msg}",
                )
            ],
            warnings=warnings,
            details=details,
        )
    except (OSError, UnicodeError) as exception:
        return ValidationResult.failure(
            [ErrorInfo("FileReadError", f"Unable to read config file: {exception}")],
            warnings=warnings,
            details=details,
        )

    if not isinstance(config, dict):
        return ValidationResult.failure(
            [ErrorInfo("InvalidConfigRoot", "Config JSON root must be an object.")],
            warnings=warnings,
            details=details,
        )

    errors: List[ErrorInfo] = []
    _validate_required_fields(config, errors, details)

    start_date = _validate_date_field(
        config, "backtest.start_time", errors, details
    )
    end_date = _validate_date_field(
        config, "backtest.end_time", errors, details
    )
    if start_date is not None and end_date is not None:
        details["date_range"] = {
            "start": start_date.strftime("%Y%m%d"),
            "end": end_date.strftime("%Y%m%d"),
        }
        if start_date > end_date:
            _add_invalid_field(details, "backtest.start_time")
            _add_invalid_field(details, "backtest.end_time")
            errors.append(
                ErrorInfo(
                    "InvalidDateRange",
                    "backtest.start_time must not be later than "
                    "backtest.end_time.",
                )
            )

    _validate_stock_list(config, errors, details)
    _validate_data_fields(config, errors, details)
    _validate_strategy_file(config, path, errors, warnings, details)

    run_mode = _get_nested(config, "run_mode")
    if isinstance(run_mode, str) and run_mode != "backtest":
        warnings.append(
            f"run_mode is {run_mode!r}; khquant-devkit phase one "
            "validates files only and supports no execution mode."
        )

    if errors:
        return ValidationResult.failure(
            errors, warnings=warnings, details=details
        )
    return ValidationResult.success(warnings=warnings, details=details)


def _validate_required_fields(
    config: Dict[str, Any],
    errors: List[ErrorInfo],
    details: Dict[str, Any],
) -> None:
    """Collect missing fields and incompatible field types."""
    for field_path, expected_type in REQUIRED_FIELDS:
        value = _get_nested(config, field_path)
        if value is MISSING:
            details["missing_fields"].append(field_path)
            errors.append(
                ErrorInfo(
                    "MissingField",
                    f"Required config field is missing: {field_path}",
                )
            )
        elif not _matches_type(value, expected_type):
            _add_invalid_field(details, field_path)
            errors.append(
                ErrorInfo(
                    "InvalidFieldType",
                    f"Config field {field_path} has type "
                    f"{type(value).__name__}; expected "
                    f"{_type_name(expected_type)}.",
                )
            )


def _validate_date_field(
    config: Dict[str, Any],
    field_path: str,
    errors: List[ErrorInfo],
    details: Dict[str, Any],
) -> Optional[datetime]:
    """Validate an exact YYYYMMDD date without duplicating missing errors."""
    value = _get_nested(config, field_path)
    if value is MISSING or not isinstance(value, str):
        return None
    if re.fullmatch(r"[0-9]{8}", value) is None:
        _add_invalid_field(details, field_path)
        errors.append(
            ErrorInfo(
                "InvalidDate",
                f"Config field {field_path} must use YYYYMMDD format.",
            )
        )
        return None
    try:
        return datetime.strptime(value, "%Y%m%d")
    except ValueError:
        _add_invalid_field(details, field_path)
        errors.append(
            ErrorInfo(
                "InvalidDate",
                f"Config field {field_path} is not a valid "
                f"calendar date: {value}.",
            )
        )
        return None


def _validate_stock_list(
    config: Dict[str, Any],
    errors: List[ErrorInfo],
    details: Dict[str, Any],
) -> None:
    """Validate A-share stock codes in data.stock_list."""
    stock_list = _get_nested(config, "data.stock_list")
    if stock_list is MISSING or not isinstance(stock_list, list):
        return

    details["stock_count"] = len(stock_list)
    if not stock_list:
        _add_invalid_field(details, "data.stock_list")
        errors.append(
            ErrorInfo(
                "EmptyStockList",
                "Config field data.stock_list must not be empty.",
            )
        )
        return

    invalid_codes = []
    for index, stock_code in enumerate(stock_list):
        if (
            not isinstance(stock_code, str)
            or STOCK_CODE_PATTERN.fullmatch(stock_code) is None
        ):
            invalid_codes.append({"index": index, "value": stock_code})
            errors.append(
                ErrorInfo(
                    "InvalidStockCode",
                    f"data.stock_list[{index}] must match '000001.SZ', "
                    f"'600000.SH', or '430001.BJ'; got {stock_code!r}.",
                )
            )

    if invalid_codes:
        _add_invalid_field(details, "data.stock_list")
        details["invalid_stock_codes"] = invalid_codes


def _validate_data_fields(
    config: Dict[str, Any],
    errors: List[ErrorInfo],
    details: Dict[str, Any],
) -> None:
    """Require a non-empty string list for requested market data fields."""
    fields = _get_nested(config, "data.fields")
    if fields is MISSING or not isinstance(fields, list):
        return
    invalid_items = [
        {"index": index, "value": value}
        for index, value in enumerate(fields)
        if not isinstance(value, str) or not value.strip()
    ]
    if not fields or invalid_items:
        _add_invalid_field(details, "data.fields")
        if invalid_items:
            details["invalid_data_fields"] = invalid_items
        errors.append(
            ErrorInfo(
                "InvalidDataFields",
                "Config field data.fields must be a non-empty list of strings.",
            )
        )


def _validate_strategy_file(
    config: Dict[str, Any],
    config_path: Path,
    errors: List[ErrorInfo],
    warnings: List[str],
    details: Dict[str, Any],
) -> None:
    """Resolve and verify the strategy source path without loading it."""
    strategy_value = _get_nested(config, "strategy_file")
    if strategy_value is MISSING or not isinstance(strategy_value, str):
        return
    if not strategy_value.strip():
        _add_invalid_field(details, "strategy_file")
        errors.append(
            ErrorInfo(
                "InvalidStrategyPath",
                "Config field strategy_file must not be empty.",
            )
        )
        return

    strategy_path = Path(strategy_value).expanduser()
    if not strategy_path.is_absolute():
        strategy_path = config_path.parent / strategy_path
    strategy_path = strategy_path.resolve(strict=False)
    details["strategy_file"] = {
        "configured": strategy_value,
        "resolved": str(strategy_path),
        "exists": strategy_path.exists(),
    }

    if not strategy_path.exists():
        _add_invalid_field(details, "strategy_file")
        errors.append(
            ErrorInfo(
                "StrategyFileNotFound",
                f"Strategy file does not exist: {strategy_path}",
            )
        )
    elif not strategy_path.is_file():
        _add_invalid_field(details, "strategy_file")
        errors.append(
            ErrorInfo(
                "StrategyPathNotAFile",
                f"Strategy path is not a file: {strategy_path}",
            )
        )
    elif strategy_path.suffix.lower() != ".py":
        warnings.append(
            f"strategy_file uses {strategy_path.suffix or 'no'} extension; "
            "khQuant strategies normally use '.py'."
        )


def _get_nested(config: Dict[str, Any], field_path: str) -> Any:
    """Read a dotted field path from nested dictionaries."""
    current: Any = config
    for part in field_path.split("."):
        if not isinstance(current, dict) or part not in current:
            return MISSING
        current = current[part]
    return current


def _matches_type(value: Any, expected_type: object) -> bool:
    """Apply strict-enough type checks for JSON-derived values."""
    if expected_type == (int, float) and isinstance(value, bool):
        return False
    return isinstance(value, expected_type)


def _type_name(expected_type: object) -> str:
    """Format one or more expected Python types for an error message."""
    if isinstance(expected_type, tuple):
        return " or ".join(item.__name__ for item in expected_type)
    return expected_type.__name__


def _add_invalid_field(details: Dict[str, Any], field_path: str) -> None:
    """Append an invalid field once while preserving discovery order."""
    invalid_fields = details["invalid_fields"]
    if field_path not in invalid_fields:
        invalid_fields.append(field_path)
