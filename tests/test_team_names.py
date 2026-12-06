"""Tests for stable GRID team IDs and collision-safe display names."""

from __future__ import annotations

from pathlib import Path

from pipeline.team_names import display_team_names, load_team_names, team_id


def test_team_id_prefers_grid_identifier_and_falls_back_to_name() -> None:
    assert team_id({"team_id": 17, "team_name": "Renamed"}) == "17"
    assert team_id({"team_id": 0, "team_name": "Renamed"}) == "0"
    assert team_id({"team_name": "Name only"}) == "Name only"
    assert team_id({}) is None


def test_metadata_names_and_unique_ordinal_cleaning(tmp_path: Path) -> None:
    metadata = tmp_path / "teams.csv"
    metadata.write_text(
        "title,team_id,name,other_names\n"
        "First,one,Renamed Club,Old Club\n"
        "Second,two,Team One (1),\n"
        "Third,three,Cloud9,\n"
        "Fourth,four,Cloud9 (1),\n",
        encoding="utf-8",
    )
    names = load_team_names(metadata)
    rounds = [
        {
            "players": {
                "p1": {"team_id": "one", "team_name": "Old Club"},
                "p2": {"team_id": "two", "team_name": "Another old name"},
                "p3": {"team_id": "three", "team_name": "Cloud9"},
                "p4": {"team_id": "four", "team_name": "Cloud9 (1)"},
            }
        }
    ]

    assert display_team_names(rounds, names) == {
        "four": "Cloud9 (1)",
        "one": "Renamed Club",
        "three": "Cloud9",
        "two": "Team One",
    }