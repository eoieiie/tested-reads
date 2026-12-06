"""Reject private data and unmarked GRID-like content from commits."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

_BLOCKED_EXTENSIONS = {".zst", ".jsonl", ".parquet", ".sqlite", ".duckdb", ".csv"}
_UUID_PATTERN = re.compile(
    r"(?i)(?<![0-9a-f])[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?![0-9a-f])"
)
_ROOT = Path(__file__).resolve().parent.parent
_MAX_FILE_SIZE = 1024 * 1024


def main(argv: list[str] | None = None) -> int:
    """Check explicit paths, or staged paths when no arguments are given."""
    paths = sys.argv[1:] if argv is None else argv
    if not paths:
        try:
            result = subprocess.run(
                ["git", "diff", "--cached", "--name-only"],
                cwd=_ROOT,
                capture_output=True,
                text=True,
                check=True,
            )
        except (OSError, subprocess.CalledProcessError):
            print("unable to read staged paths", file=sys.stderr)
            return 1
        paths = result.stdout.splitlines()

    failures = 0
    for value in paths:
        supplied_path = Path(value)
        file_path = supplied_path if supplied_path.is_absolute() else _ROOT / supplied_path
        if not file_path.is_file():
            continue
        try:
            relative_path = file_path.resolve().relative_to(_ROOT)
            display_path = relative_path.as_posix()
            is_public_data = display_path.startswith("web/public/data/")
        except ValueError:
            display_path = str(supplied_path)
            is_public_data = False

        reasons: list[str] = []
        extension = file_path.suffix.lower()
        if extension in _BLOCKED_EXTENSIONS and not (extension == ".csv" and is_public_data):
            reasons.append(f"blocked extension {extension}")
        try:
            size = file_path.stat().st_size
            if size > _MAX_FILE_SIZE:
                reasons.append("file exceeds 1 MB")
                content = b""
            else:
                content = file_path.read_bytes()
        except OSError:
            continue

        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            text = None
        if text is not None:
            if ("seriesState" in text or "sequenceNumber" in text) and "fake-grid-v1" not in text:
                reasons.append("unmarked GRID-like content")
            if not is_public_data and _UUID_PATTERN.search(text):
                reasons.append("UUID outside web/public/data")
        for reason in reasons:
            print(f"{display_path}: {reason}", file=sys.stderr)
            failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())