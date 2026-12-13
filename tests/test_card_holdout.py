"""Synthetic tests for the time-ordered public utility-card evaluation."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest

from pipeline.card_holdout import evaluate, evaluate_game
from pipeline.extract import extract_series
from tools.make_fake_series import make_fake_series


def test_public_card_holdout_uses_only_prior_selection_and_test_casts(tmp_path: Path) -> None:
    """Keep the selected spot and league fixed when later data is added."""
    source = tmp_path / "fake.zst"
    make_fake_series(source, games=1, rounds_per_game=2, maps=("testmap",))
    template = extract_series(source)[0]
    callouts = {"testmap": {"callouts": [
        {"x": 0, "y": 0, "super": "A", "region": "Main"},
        {"x": 1000, "y": 0, "super": "B", "region": "Main"},
    ]}}
    rows = []
    for series, day, team, count in (("own1", 1, "own", 10), ("own2", 2, "own", 10),
                                      ("league", 3, "league", 20), ("test", 4, "own", 4)):
        for i in range(count):
            row = deepcopy(template)
            row.update(series_id=series, game_id=series, game_index=1, round_number=i + 1,
                       scheduled_start=f"2026-01-{day:02d}T00:00:00Z", event="Game Changers NA - 2026")
            row["players"] = {"p": {"team_id": team, "name": team, "side": "defender", "agent": "killjoy"}}
            spot = 0 if team == "own" and (series != "test" or i < 2) or team == "league" and i < 4 else 1000
            row["casts"] = [{"player": "p", "ability": "turret", "t": 20, "x": spot, "y": 0}]
            if series == "test" and i == 3:
                row["casts"][0]["t"] = 21
            rows.append(row)

    result = evaluate_game(rows, callouts, "own", "testmap", ("test", "test"), "all")
    assert len(result) == 1
    assert result[0]["hits"] == 2
    assert result[0]["rounds"] == 3
    assert result[0]["league_rate"] == pytest.approx(0.2)
    later = deepcopy(rows[-4:])
    for row in later:
        row.update(series_id="later", game_id="later", scheduled_start="2026-01-05T00:00:00Z")
    assert evaluate_game(rows + later, callouts, "own", "testmap", ("test", "test"), "all") == result
    pooled = evaluate(rows, callouts, "all", boot=20)
    assert pooled["cards"] == 1
    assert pooled["rounds"] == 3
    assert pooled["hit_rate"] == pytest.approx(2 / 3)
    assert pooled["baseline_rate"] == pytest.approx(0.2)
    assert pooled["difference"] == pytest.approx(2 / 3 - 0.2)
    assert pooled["difference_interval"] == pytest.approx([2 / 3 - 0.2] * 2)


def test_public_card_holdout_empty_and_invalid_boot() -> None:
    """Empty samples have no invented rates or confidence interval."""
    result = evaluate([], {}, "all", boot=10)
    assert result["cards"] == result["rounds"] == 0
    assert result["hit_rate"] is None
    assert result["baseline_rate"] is None
    assert result["difference_interval"] == [None, None]
    with pytest.raises(ValueError):
        evaluate([], {}, "all", boot=0)