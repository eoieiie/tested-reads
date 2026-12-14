"""Tests for the public text safety checker using fake exports."""

from __future__ import annotations

import json
from pathlib import Path

from tools.check_public_text import check_public_text

_ROOT = Path(__file__).resolve().parents[1]
_FAKE_UUID = "-".join(("123e4567", "e89b", "12d3", "a456", "426614174000"))


def test_public_text_checker_counts_unsafe_fake_fields(tmp_path: Path) -> None:
    public = tmp_path / "public"
    public.mkdir()
    (public / "index.json").write_text(
        json.dumps(
            {
                "groups": {"vct": [{"team": "123"}]},
                "today": [{
                    "detail": "Rounds 4/8, 55%, 2024, 0:20; source code 4837.",
                    "action": "Check source code 4837.",
                    "note": f"private {_FAKE_UUID}",
                }],
            }
        ),
        encoding="utf-8",
    )
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "app.js").write_text('const copy = "Unknown ID 9876";', encoding="utf-8")
    (dist / "index.html").write_text("<p>Build 6412</p>", encoding="utf-8")

    counts = check_public_text(public, dist)

    assert counts["files"] == 3
    assert counts["uuids"] == 1
    assert counts["numeric_team_names"] == 1
    assert counts["long_text_numbers"] == 4
    assert counts["long_text_numbers"] > 3
    assert counts["invalid_json"] == 0


def test_public_text_checker_allows_k_n_percent_year_and_time(tmp_path: Path) -> None:
    public = tmp_path / "public"
    public.mkdir()
    (public / "index.json").write_text(
        json.dumps({"headline": "You won 5/8 rounds (55%, 2024, 0:20)."}),
        encoding="utf-8",
    )

    counts = check_public_text(public, tmp_path / "missing-dist")

    assert counts["long_text_numbers"] == 0
    assert counts["uuids"] == 0
    assert counts["numeric_team_names"] == 0


def test_public_text_checker_scans_player_habit_labels(tmp_path: Path) -> None:
    public = tmp_path / "public"
    players = public / "players"
    players.mkdir(parents=True)
    (players / "cloud9.json").write_text(
        json.dumps({"roster": [{"habits": [{"label": "Source code 4837"}]}]}),
        encoding="utf-8",
    )

    counts = check_public_text(public, tmp_path / "missing-dist")

    assert counts["files"] == 1
    assert counts["long_text_numbers"] == 1


def test_public_text_checker_scans_committed_public_data() -> None:
    counts = check_public_text(_ROOT / "web" / "public" / "data", _ROOT / "web" / "dist")

    assert counts["uuids"] == 0
    assert counts["numeric_team_names"] == 0
    assert counts["long_text_numbers"] == 0
    assert counts["invalid_json"] == 0