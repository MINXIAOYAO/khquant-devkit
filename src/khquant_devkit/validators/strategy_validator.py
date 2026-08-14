"""Static validation for khQuant Python strategy files.

The validator reads and parses source code only. It never imports the strategy,
executes module-level statements, or connects to OSkhQuant.
"""

from __future__ import annotations

import ast
import os
import tokenize
from collections import Counter
from pathlib import Path
from typing import Dict, List, Union

from khquant_devkit.schemas import ErrorInfo, ValidationResult


PathInput = Union[str, os.PathLike]
REQUIRED_FUNCTIONS = ("init", "khHandlebar")


def validate_strategy(strategy_path: PathInput) -> ValidationResult:
    """Validate a khQuant strategy with static AST analysis.

    Args:
        strategy_path: Path to a Python strategy source file.

    Returns:
        ValidationResult: Structured errors, warnings, and discovered details.
    """
    try:
        path = Path(strategy_path).expanduser().resolve(strict=False)
    except (TypeError, ValueError, OSError) as exception:
        return ValidationResult.failure(
            [
                ErrorInfo(
                    error_type="InvalidPath",
                    message=f"Invalid strategy path: {exception}",
                )
            ],
            details={"path": str(strategy_path)},
        )

    details: Dict[str, object] = {
        "path": str(path),
        "functions": [],
        "required_functions": {
            function_name: False
            for function_name in REQUIRED_FUNCTIONS
        },
    }

    if not path.exists():
        return ValidationResult.failure(
            [
                ErrorInfo(
                    error_type="FileNotFound",
                    message=f"Strategy file does not exist: {path}",
                )
            ],
            details=details,
        )

    if not path.is_file():
        return ValidationResult.failure(
            [
                ErrorInfo(
                    error_type="NotAFile",
                    message=f"Strategy path is not a file: {path}",
                )
            ],
            details=details,
        )

    try:
        with tokenize.open(str(path)) as source_file:
            source = source_file.read()
    except (OSError, UnicodeError, SyntaxError) as exception:
        return ValidationResult.failure(
            [
                ErrorInfo(
                    error_type="FileReadError",
                    message=f"Unable to read strategy file: {exception}",
                )
            ],
            details=details,
        )

    try:
        syntax_tree = ast.parse(source, filename=str(path))
    except SyntaxError as exception:
        details["syntax_error"] = {
            "line": exception.lineno,
            "offset": exception.offset,
            "text": exception.text.rstrip()
            if exception.text
            else None,
        }
        return ValidationResult.failure(
            [
                ErrorInfo(
                    error_type="SyntaxError",
                    message=_format_syntax_error(exception),
                )
            ],
            details=details,
        )

    function_nodes = [
        node
        for node in syntax_tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    function_names = [node.name for node in function_nodes]
    function_counts = Counter(function_names)

    details["functions"] = [
        {
            "name": node.name,
            "line": node.lineno,
            "async": isinstance(node, ast.AsyncFunctionDef),
        }
        for node in function_nodes
    ]
    details["required_functions"] = {
        function_name: function_name in function_counts
        for function_name in REQUIRED_FUNCTIONS
    }

    errors: List[ErrorInfo] = []
    warnings: List[str] = []

    for function_name in REQUIRED_FUNCTIONS:
        if function_name not in function_counts:
            errors.append(
                ErrorInfo(
                    error_type="MissingFunction",
                    message=(
                        "Required top-level function "
                        f"{function_name!r} was not found."
                    ),
                )
            )
        elif function_counts[function_name] > 1:
            warnings.append(
                f"Top-level function {function_name!r} is defined "
                f"{function_counts[function_name]} times; the last "
                "definition will replace earlier definitions."
            )

    async_required_functions = sorted(
        node.name
        for node in function_nodes
        if isinstance(node, ast.AsyncFunctionDef)
        and node.name in REQUIRED_FUNCTIONS
    )
    if async_required_functions:
        warnings.append(
            "Required strategy functions are asynchronous and may not be "
            "compatible with the synchronous OSkhQuant callback contract: "
            + ", ".join(async_required_functions)
            + "."
        )

    if errors:
        return ValidationResult.failure(
            errors,
            warnings=warnings,
            details=details,
        )

    return ValidationResult.success(
        warnings=warnings,
        details=details,
    )


def _format_syntax_error(exception: SyntaxError) -> str:
    """Return a concise syntax error message with source location."""
    location = []
    if exception.lineno is not None:
        location.append(f"line {exception.lineno}")
    if exception.offset is not None:
        location.append(f"column {exception.offset}")

    suffix = f" ({', '.join(location)})" if location else ""
    return f"{exception.msg}{suffix}"
