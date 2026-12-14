"""Check committed public exports and built assets for unsafe text values."""

from __future__ import annotations

import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_UUID = re.compile(r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
_NUMERIC_TEAM = re.compile(r"(?i)[\"'](?:team|team_name)[\"']\s*:\s*[\"']\d+[\"']")
_NUMBER = re.compile(r"(?<![\w])\d{4,}(?![\w])")
_ALLOWED = tuple(
    re.compile(pattern)
    for pattern in (
        r"(?<!\d)\d+/\d+(?!\d)",
        r"(?<!\d)\d+(?:\.\d+)?%",
        r"(?<!\d)(?:1\d{3}|2\d{3})(?!\d)",
        r"(?<!\d)\d{1,2}:\d{2}(?::\d{2})?(?!\d)",
    )
)
_TEXT_KEYS = {"headline", "stat", "detail", "plan", "action", "line", "note", "title", "name", "label", "description"}
_JS_STRING = re.compile(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`", re.DOTALL)


class _VisibleText(HTMLParser):
    """Collect visible HTML text without parsing or executing markup."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _number_violations(text: str) -> int:
    """Count standalone long numbers not covered by approved formats."""
    text = _UUID.sub(lambda match: " " * (match.end() - match.start()), text)
    allowed_spans = [match.span() for pattern in _ALLOWED for match in pattern.finditer(text)]
    return sum(
        not any(start <= number.start() and number.end() <= end for start, end in allowed_spans)
        for number in _NUMBER.finditer(text)
    )


def _walk_json(value: Any, key: str, counts: Counter[str]) -> None:
    """Inspect identifiers and text fields recursively in a decoded JSON value."""
    if isinstance(value, dict):
        for child_key, child in value.items():
            _walk_json(child, str(child_key).casefold(), counts)
    elif isinstance(value, list):
        for child in value:
            _walk_json(child, key, counts)
    elif isinstance(value, str):
        if key in {"team", "team_name"} and value.strip().isdigit():
            counts["numeric_team_names"] += 1
        if key in _TEXT_KEYS or key.endswith("summary") or key.endswith("summaries"):
            counts["long_text_numbers"] += _number_violations(value)


def _source_strings(text: str, suffix: str) -> list[str]:
    """Extract visible HTML text or JS string literals from a built asset."""
    if suffix == ".html":
        parser = _VisibleText()
        parser.feed(text)
        return parser.parts
    return [match.group(0)[1:-1] for match in _JS_STRING.finditer(text)]


def check_public_text(public_directory: Path, dist_directory: Path) -> Counter[str]:
    """Scan public JSON and present dist JS/HTML/JSON assets, returning counts."""
    counts: Counter[str] = Counter()
    public_files = sorted(public_directory.rglob("*.json")) if public_directory.is_dir() else []
    dist_files = (
        sorted(
            path
            for path in dist_directory.rglob("*")
            if path.is_file() and path.suffix.lower() in {".js", ".html", ".json"}
        )
        if dist_directory.is_dir()
        else []
    )
    counts["files"] = len(public_files) + len(dist_files)
    for path in public_files:
        try:
            text = path.read_text(encoding="utf-8")
            counts["uuids"] += len(_UUID.findall(text))
            value = json.loads(text)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            counts["invalid_json"] += 1
            continue
        _walk_json(value, "", counts)
    for path in dist_files:
        text = path.read_text(encoding="utf-8", errors="replace")
        counts["uuids"] += len(_UUID.findall(text))
        if path.suffix.lower() == ".json":
            try:
                _walk_json(json.loads(text), "", counts)
            except json.JSONDecodeError:
                counts["invalid_json"] += 1
            continue
        counts["numeric_team_names"] += len(_NUMERIC_TEAM.findall(text))
        for value in _source_strings(text, path.suffix.lower()):
            counts["long_text_numbers"] += _number_violations(value)
    return counts


def main() -> int:
    """Print aggregate violation counts and exit nonzero when any are found."""
    counts = check_public_text(_ROOT / "web" / "public" / "data", _ROOT / "web" / "dist")
    print(
        "public-text-check "
        f"files={counts['files']} uuids={counts['uuids']} "
        f"numeric_team_names={counts['numeric_team_names']} "
        f"long_text_numbers={counts['long_text_numbers']} invalid_json={counts['invalid_json']}"
    )
    return int(any(counts[key] for key in ("uuids", "numeric_team_names", "long_text_numbers", "invalid_json")))


if __name__ == "__main__":
    raise SystemExit(main())