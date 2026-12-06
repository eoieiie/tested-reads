"""Install the repository's pre-commit data guard."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    """Write an executable pre-commit hook in the current Git repository."""
    try:
        root_result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        print("not inside a Git repository", file=sys.stderr)
        return 1

    root = Path(root_result.stdout.strip())
    hooks_directory = root / ".git" / "hooks"
    try:
        hooks_directory.mkdir(parents=True, exist_ok=True)
        hook = hooks_directory / "pre-commit"
        hook.write_text(
            '#!/bin/sh\n'
            'cd "$(git rev-parse --show-toplevel)" || exit 1\n'
            'exec .venv/bin/python tools/precommit_check.py\n',
            encoding="utf-8",
        )
        os.chmod(hook, 0o755)
    except OSError:
        print("unable to install pre-commit hook", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())