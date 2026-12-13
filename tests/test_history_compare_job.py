"""Synthetic aggregate tests for history comparison coverage summaries."""

from __future__ import annotations

import json

from pipeline.jobs.history_compare_job import _coverage_summary, _write_private_json


def test_coverage_summary_counts_usable_on_map_cards_for_fixed_sets(tmp_path) -> None:
    team_file = tmp_path / "teams" / "alpha" / "ascent.json"
    team_file.parent.mkdir(parents=True)
    team_file.write_text(
        json.dumps(
            {
                "team": "Alpha",
                "map": "Ascent",
                "today": [
                    {"feature": "c", "scope": "on_map"},
                    {"feature": "f", "scope": "other_map"},
                ],
            }
        ),
        encoding="utf-8",
    )

    coverage = _coverage_summary(
        tmp_path,
        {("Alpha", "ascent"), ("Bravo", "ascent")},
        {("Alpha", "ascent")},
        {"c"},
    )

    assert coverage["i"] == {
        "team_maps": 2,
        "covered_team_maps": 1,
        "coverage_share": 0.5,
        "mean_on_map_cards": 0.5,
        "use_today_counts": {"0": 1, "1": 0, "2": 1, "3": 0},
    }
    assert coverage["ii"]["coverage_share"] == 1.0


def test_write_private_json_writes_aggregated_file_with_private_permissions(tmp_path) -> None:
    destination = tmp_path / "insights" / "history.json"

    _write_private_json(destination, {"gc": "all", "vct": "all"})

    assert json.loads(destination.read_text(encoding="utf-8")) == {"gc": "all", "vct": "all"}
    assert destination.stat().st_mode & 0o777 == 0o600