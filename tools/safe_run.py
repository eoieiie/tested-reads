"""Run a pipeline job privately and expose only approved summary lines."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

_MODULE_PATTERN = re.compile(r"^pipeline(\.[a-z0-9_]+)+$")
_SAFE_LINE_PATTERN = re.compile(
    r"^SAFE\t([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)*)\t(int|float|flag)\t"
    r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)$"
)
_ERROR_LINE_PATTERN = re.compile(
    r"^ERR\t[A-Za-z_][A-Za-z0-9_]*\t(?:-|[A-Za-z0-9_]+:[0-9]+(?:,[A-Za-z0-9_]+:[0-9]+)*)$"
)


def main(argv: list[str] | None = None) -> int:
    """Run one valid pipeline module and print only allowed result lines."""
    arguments = sys.argv[1:] if argv is None else argv
    if not arguments or not _MODULE_PATTERN.fullmatch(arguments[0]):
        print("refusing invalid pipeline module", file=sys.stderr)
        return 2

    log_value = os.environ.get("C9_LOG_DIR")
    if not log_value:
        print("C9_LOG_DIR is required", file=sys.stderr)
        return 2
    repository = Path(__file__).resolve().parent.parent
    log_directory = Path(log_value).expanduser().resolve()
    if log_directory.is_relative_to(repository):
        print("C9_LOG_DIR must be outside the repository", file=sys.stderr)
        return 2

    try:
        log_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(log_directory, 0o700)
    except OSError:
        print("unable to create C9_LOG_DIR", file=sys.stderr)
        return 2

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    log_path = log_directory / f"{arguments[0]}_{timestamp}.log"
    command = [sys.executable, "-m", arguments[0], *arguments[1:]]
    taskpolicy = shutil.which("taskpolicy")
    if taskpolicy:
        command = [taskpolicy, "-c", "background", *command]
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        log_descriptor = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(log_descriptor, "wb") as log_file:
            log_file.write(result.stdout)
    except OSError:
        print("unable to run pipeline job or write its log", file=sys.stderr)
        return 2

    safe_name_patterns: list[re.Pattern[str]] = []
    names_path = Path(__file__).with_name("safe_names.txt")
    for line in names_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            safe_name_patterns.append(re.compile(stripped))

    for line in result.stdout.decode("utf-8", errors="replace").splitlines():
        safe_match = _SAFE_LINE_PATTERN.fullmatch(line)
        if safe_match and any(pattern.fullmatch(safe_match.group(1)) for pattern in safe_name_patterns):
            print(line)
        elif _ERROR_LINE_PATTERN.fullmatch(line):
            print(line)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())