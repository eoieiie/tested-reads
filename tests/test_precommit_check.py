"""Tests for private-data pre-commit checks."""

from __future__ import annotations

import subprocess
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_PYTHON = _ROOT / ".venv/bin/python"


def _check_paths(*paths: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(_PYTHON), str(_ROOT / "tools/precommit_check.py"), *(str(path) for path in paths)],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_precommit_blocks_data_files_grid_json_and_uuids(tmp_path: Path) -> None:
    compressed = tmp_path / "private.zst"
    compressed.write_bytes(b"fake compressed data")
    oversized = tmp_path / "large.txt"
    oversized.write_bytes(b"x" * (1024 * 1024 + 1))
    grid_json = tmp_path / "grid.json"
    state_key = "series" + "State"
    grid_json.write_text("{" + f'"{state_key}": {{}}' + "}", encoding="utf-8")
    uuid_text = tmp_path / "id.txt"
    uuid = "-".join(("123e4567", "e89b", "12d3", "a456", "426614174000"))
    uuid_text.write_text(f"fake-id {uuid}", encoding="utf-8")

    result = _check_paths(compressed, oversized, grid_json, uuid_text)

    assert result.returncode == 1
    assert "blocked extension .zst" in result.stderr
    assert "file exceeds 1 MB" in result.stderr
    assert "unmarked GRID-like content" in result.stderr
    assert "UUID outside web/public/data" in result.stderr


def test_precommit_allows_marked_fake_json(tmp_path: Path) -> None:
    fake_json = tmp_path / "fake.json"
    state_key = "series" + "State"
    sequence_key = "sequence" + "Number"
    fake_marker = "fake-" + "grid-v1"
    fake_json.write_text(
        "{"
        + f'"{state_key}": {{}}, "{sequence_key}": 1, "_fake": "{fake_marker}"'
        + "}",
        encoding="utf-8",
    )

    result = _check_paths(fake_json)

    assert result.returncode == 0
    assert result.stderr == ""


def test_repository_passes_precommit_check() -> None:
    paths = [
        path
        for directory in ("tools", "pipeline", "tests")
        for path in (_ROOT / directory).rglob("*")
        if path.is_file()
    ]
    paths.extend((_ROOT / "README.md", _ROOT / "pyproject.toml"))

    result = _check_paths(*paths)

    assert result.returncode == 0, result.stderr


def test_install_hooks_writes_executable_precommit_hook(tmp_path: Path) -> None:
    repository = tmp_path / "hook-repo"
    repository.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repository, check=True)
    result = subprocess.run(
        [str(_PYTHON), str(_ROOT / "tools/install_hooks.py")],
        cwd=repository,
        capture_output=True,
        text=True,
        check=False,
    )
    hook = repository / ".git/hooks/pre-commit"

    assert result.returncode == 0
    assert hook.is_file()
    assert ".venv/bin/python tools/precommit_check.py" in hook.read_text(encoding="utf-8")
    assert hook.stat().st_mode & 0o111