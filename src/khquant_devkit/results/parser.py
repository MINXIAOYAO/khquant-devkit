"""Parse an OSkhQuant backtest result directory without importing OSkhQuant."""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from khquant_devkit.schemas import BacktestSummary


PathInput = Union[str, os.PathLike]
SUPPORTED_FILES = (
    "summary.csv",
    "trades.csv",
    "daily_stats.csv",
    "config.csv",
)


@dataclass
class _CsvData:
    """Internal representation of a readable CSV file."""

    fieldnames: List[str]
    rows: List[Dict[str, str]]


def parse_backtest_result(result_dir: PathInput) -> BacktestSummary:
    """Parse standard khQuant result CSV files into a BacktestSummary."""
    warnings: List[str] = []
    try:
        directory = Path(result_dir).expanduser().resolve(strict=False)
    except (TypeError, ValueError, OSError) as exception:
        return BacktestSummary(
            status="failed",
            result_dir=str(result_dir),
            warnings=[f"Invalid result directory path: {exception}"],
        )

    if not directory.exists():
        return BacktestSummary(
            status="failed",
            result_dir=str(directory),
            warnings=[f"Backtest result directory does not exist: {directory}"],
        )
    if not directory.is_dir():
        return BacktestSummary(
            status="failed",
            result_dir=str(directory),
            warnings=[f"Backtest result path is not a directory: {directory}"],
        )

    loaded: Dict[str, Optional[_CsvData]] = {}
    for filename in SUPPORTED_FILES:
        loaded[filename] = _read_csv(directory / filename, warnings)

    readable_count = sum(item is not None for item in loaded.values())
    if readable_count == 0:
        return BacktestSummary(
            status="failed",
            result_dir=str(directory),
            warnings=warnings
            or ["No supported backtest result files were found."],
        )

    incomplete = readable_count != len(SUPPORTED_FILES)
    metrics: Dict[str, Any] = {}

    summary_data = loaded["summary.csv"]
    if summary_data is not None:
        if summary_data.rows:
            metrics.update(_coerce_row(summary_data.rows[0]))
            if len(summary_data.rows) > 1:
                warnings.append(
                    "summary.csv contains multiple rows; only the first row "
                    "was used."
                )
        else:
            warnings.append("summary.csv contains no metric rows.")
            incomplete = True

    trades_data = loaded["trades.csv"]
    trade_count = len(trades_data.rows) if trades_data is not None else 0
    if trades_data is not None and not trades_data.rows:
        warnings.append("trades.csv contains no trade records.")

    daily_data = loaded["daily_stats.csv"]
    daily_rows: Sequence[Dict[str, str]] = ()
    if daily_data is not None:
        daily_rows = daily_data.rows
        metrics["daily_stats_count"] = len(daily_rows)
        if not daily_rows:
            warnings.append("daily_stats.csv contains no daily records.")
            incomplete = True
        elif "date" not in daily_data.fieldnames:
            warnings.append("daily_stats.csv is missing the 'date' column.")
            incomplete = True

    config_data = loaded["config.csv"]
    config_row: Dict[str, Any] = {}
    if config_data is not None:
        if config_data.rows:
            config_row = _coerce_row(config_data.rows[0])
            metrics["config"] = config_row
            if len(config_data.rows) > 1:
                warnings.append(
                    "config.csv contains multiple rows; only the first row "
                    "was used."
                )
        else:
            warnings.append("config.csv contains no configuration rows.")
            incomplete = True

    date_range = _extract_date_range(daily_rows, config_row, warnings)
    if date_range["start"] is None or date_range["end"] is None:
        incomplete = True

    return BacktestSummary(
        status="partial" if incomplete else "success",
        result_dir=str(directory),
        metrics=metrics,
        trade_count=trade_count,
        date_range=date_range,
        warnings=warnings,
    )


def _read_csv(path: Path, warnings: List[str]) -> Optional[_CsvData]:
    """Read one UTF-8 CSV file and convert failures into warnings."""
    if not path.exists():
        warnings.append(f"Missing result file: {path.name}")
        return None
    if not path.is_file():
        warnings.append(f"Result path is not a file: {path.name}")
        return None

    try:
        with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
            reader = csv.DictReader(csv_file)
            if reader.fieldnames is None:
                warnings.append(f"{path.name} has no CSV header.")
                return _CsvData(fieldnames=[], rows=[])
            fieldnames = [
                field.strip() if field is not None else ""
                for field in reader.fieldnames
            ]
            rows = [
                {
                    (key.strip() if key is not None else ""): value
                    for key, value in row.items()
                }
                for row in reader
            ]
            return _CsvData(fieldnames=fieldnames, rows=rows)
    except (OSError, UnicodeError, csv.Error) as exception:
        warnings.append(f"Unable to read {path.name}: {exception}")
        return None


def _coerce_row(row: Dict[str, str]) -> Dict[str, Any]:
    """Convert common CSV scalar strings into JSON-friendly Python values."""
    return {
        key: _coerce_scalar(value)
        for key, value in row.items()
        if key
    }


def _coerce_scalar(value: Optional[str]) -> Any:
    """Convert empty, integer, and floating-point CSV values."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if re.fullmatch(r"[+-]?[0-9]+", text):
        try:
            return int(text)
        except ValueError:
            pass
    if re.fullmatch(
        r"[+-]?(?:[0-9]+\.[0-9]*|[0-9]*\.[0-9]+|[0-9]+)"
        r"(?:[eE][+-]?[0-9]+)?",
        text,
    ):
        try:
            return float(text)
        except ValueError:
            pass
    return text


def _extract_date_range(
    daily_rows: Sequence[Dict[str, str]],
    config_row: Dict[str, Any],
    warnings: List[str],
) -> Dict[str, Optional[str]]:
    """Prefer actual daily dates, falling back to configured dates."""
    parsed_dates: List[datetime] = []
    invalid_daily_dates = 0
    for row in daily_rows:
        raw_date = row.get("date")
        parsed = _parse_date(raw_date)
        if parsed is not None:
            parsed_dates.append(parsed)
        elif raw_date not in (None, ""):
            invalid_daily_dates += 1

    if invalid_daily_dates:
        warnings.append(
            f"daily_stats.csv contains {invalid_daily_dates} unrecognized "
            "date value(s)."
        )
    if parsed_dates:
        return {
            "start": min(parsed_dates).strftime("%Y-%m-%d"),
            "end": max(parsed_dates).strftime("%Y-%m-%d"),
        }

    start = _parse_date(config_row.get("start_time"))
    end = _parse_date(config_row.get("end_time"))
    if start is not None and end is not None:
        warnings.append(
            "Date range was derived from config.csv because daily statistics "
            "did not provide usable dates."
        )
        return {
            "start": start.strftime("%Y-%m-%d"),
            "end": end.strftime("%Y-%m-%d"),
        }

    warnings.append(
        "Unable to determine the backtest date range from daily_stats.csv "
        "or config.csv."
    )
    return {"start": None, "end": None}


def _parse_date(value: Any) -> Optional[datetime]:
    """Parse khQuant's common date and datetime representations."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None

    candidates: Tuple[Tuple[str, str], ...] = (
        (text, "%Y%m%d"),
        (text[:10], "%Y-%m-%d"),
        (text[:10], "%Y/%m/%d"),
    )
    for candidate, date_format in candidates:
        try:
            return datetime.strptime(candidate, date_format)
        except ValueError:
            continue
    return None
