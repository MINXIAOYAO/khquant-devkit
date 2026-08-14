"""Read-only inspection of local khQuant execution capabilities."""

from __future__ import annotations

import importlib.util
import os
import platform
import sys
from pathlib import Path
from typing import Optional, Union

from khquant_devkit.schemas import EnvironmentInfo


PathInput = Union[str, os.PathLike]


def detect_environment(
    *,
    oskhquant_root: Optional[PathInput] = None,
    qmt_userdata_path: Optional[PathInput] = None,
) -> EnvironmentInfo:
    """Inspect local capabilities without importing xtquant or OSkhQuant."""
    system = platform.system()
    is_windows = system == "Windows"
    is_macos = system == "Darwin"
    xtquant_available = importlib.util.find_spec("xtquant") is not None

    project_path = _resolve_optional_path(oskhquant_root)
    qmt_path = _resolve_optional_path(qmt_userdata_path)

    required_project_files = ("khFrame.py", "khConfig.py", "khTrade.py")
    project_files = {
        filename: bool(project_path and (project_path / filename).is_file())
        for filename in required_project_files
    }
    oskhquant_available = bool(
        project_path
        and project_path.is_dir()
        and all(project_files.values())
    )
    qmt_path_available = bool(qmt_path and qmt_path.is_dir())
    qmt_available = is_windows and xtquant_available and qmt_path_available
    can_run_backtest = (
        is_windows
        and xtquant_available
        and qmt_available
        and oskhquant_available
    )

    warnings = []
    if not is_windows:
        warnings.append(
            "Real khQuant backtests require a Windows environment."
        )
    if not xtquant_available:
        warnings.append(
            "xtquant is not available; no module was imported during detection."
        )
    if not oskhquant_available:
        warnings.append(
            "A usable OSkhQuant source root was not provided or detected."
        )
    if not qmt_available:
        warnings.append(
            "A usable Windows MiniQMT userdata directory was not detected."
        )

    return EnvironmentInfo(
        system=system,
        release=platform.release(),
        machine=platform.machine(),
        python_version=platform.python_version(),
        is_windows=is_windows,
        is_macos=is_macos,
        xtquant_available=xtquant_available,
        qmt_userdata_path=str(qmt_path) if qmt_path else None,
        qmt_available=qmt_available,
        oskhquant_root=str(project_path) if project_path else None,
        oskhquant_available=oskhquant_available,
        can_run_backtest=can_run_backtest,
        warnings=warnings,
        details={
            "python_executable": sys.executable,
            "oskhquant_required_files": project_files,
            "qmt_userdata_path_exists": qmt_path_available,
            "detection_mode": "read_only",
        },
    )


def _resolve_optional_path(value: Optional[PathInput]) -> Optional[Path]:
    """Resolve an optional path without requiring it to exist."""
    if value is None:
        return None
    try:
        return Path(value).expanduser().resolve(strict=False)
    except (TypeError, ValueError, OSError):
        return None
