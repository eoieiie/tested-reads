"""Constrained reporting helpers for pipeline jobs."""

from __future__ import annotations

import re
import traceback
from pathlib import Path

_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)*$")


def report(name: str, value: int | float | bool) -> None:
    """Print one validated, numeric SAFE record."""
    if not _NAME_PATTERN.fullmatch(name):
        raise ValueError("invalid metric name")
    if isinstance(value, bool):
        kind, rendered = "flag", str(int(value))
    elif isinstance(value, int):
        kind, rendered = "int", str(value)
    elif isinstance(value, float):
        kind, rendered = "float", f"{value:.4f}"
    else:
        raise TypeError("value must be int, float, or bool")
    print(f"SAFE\t{name}\t{kind}\t{rendered}")


def report_error(exc: BaseException) -> None:
    """Print exception type and source locations without exception details."""
    frames = traceback.extract_tb(exc.__traceback__)[-3:]
    locations = ",".join(f"{Path(frame.filename).stem}:{frame.lineno}" for frame in frames)
    print(f"ERR\t{type(exc).__name__}\t{locations or '-'}")