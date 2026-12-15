"""The frozen final test picks cards from earlier dates only and scores the latest block once."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import pytest

import pipeline.frozen_final as frozen_final
from pipeline.extract import extract_series
from pipeline.frozen_final import check_lock, evaluate_frozen, file_hashes, frozen_cards, load_lock
from pipeline.history import validate_history
from pipeline.jobs.frozen_final_job import run
from tools.make_fake_series import make_fake_series

CALLOUTS = {"testmap": {"callouts": [
    {"x": 0, "y": 0, "super": "A", "region": "Main"},
    {"x": 1000, "y": 0, "super": "B", "region": "Main"},
]}}


def _rows(tmp_path: Path) -> list[dict]:
    source = tmp_path / "fake.zst"
    make_fake_series(source, games=1, rounds_per_game=1, maps=("testmap",))
    template = extract_series(source)[0]
    rows = []
    for series, day, team, count in (("own1", 1, "own", 10), ("own2", 2, "own", 10),
                                      ("league", 2, "league", 20), ("select", 3, "own", 1),
                                      ("other", 4, "league", 1), ("final1", 5, "own", 3),
                                      ("final2", 6, "own", 3), ("final_other", 5, "fresh", 4)):
        for i in range(count):
            row = deepcopy(template)
            row.update(series_id=series, game_id=series, game_index=1, round_number=i + 1,
                       scheduled_start=f"2026-01-{day:02d}T00:00:00Z", event="Game Changers NA - 2026")
            row["players"] = {"p": {"team_id": team, "name": team, "side": "defender", "agent": "killjoy"}}
            spot = 0 if team == "own" or (team == "league" and i < 4) or (team == "fresh" and i < 2) else 1000
            row["casts"] = [{"player": "p", "ability": "turret", "t": 20, "x": spot, "y": 0}]
            rows.append(row)
    return rows


def _final(rows: list[dict]) -> list[dict]:
    return [row for row in rows if row["series_id"].startswith("final")]


def test_frozen_training_rows_are_strictly_before_the_held_out_block(tmp_path: Path) -> None:
    """Every row the card rules see is older than the first held-out match and from another series."""
    rows = _rows(tmp_path)
    seen: list[dict] = []
    original = frozen_final._select_cards

    def spy(training, *args, **kwargs):
        seen.extend(training)
        return original(training, *args, **kwargs)

    with patch("pipeline.frozen_final._select_cards", side_effect=spy):
        result = evaluate_frozen(rows, CALLOUTS, "all", boot=50)
    held_out = {row["series_id"] for row in _final(rows)}
    assert seen
    assert not {row["series_id"] for row in seen} & held_out
    assert max(row["scheduled_start"] for row in seen) < min(row["scheduled_start"] for row in _final(rows))
    assert result["status"] == "evaluated"
    assert result["final_matches"] == 3
    assert result["prior_matches"] == 5


def test_changing_held_out_outcomes_never_changes_the_frozen_cards(tmp_path: Path) -> None:
    """Cards, players and spots stay the same when every held-out cast moves; only hits change."""
    rows = _rows(tmp_path)
    changed = deepcopy(rows)
    for row in changed:
        if row["series_id"] in {"final1", "final2", "final_other"}:
            row["casts"][0]["x"] = 1000
    prior = [row for row in rows if not row["series_id"].startswith("final")]
    first = frozen_cards(prior, _final(rows), CALLOUTS, "all")
    second = frozen_cards([row for row in changed if not row["series_id"].startswith("final")], _final(changed), CALLOUTS, "all")
    assert [(team, map_name, card["player_id"], card["spot"]) for team, map_name, card in first] == \
        [(team, map_name, card["player_id"], card["spot"]) for team, map_name, card in second]
    before = evaluate_frozen(rows, CALLOUTS, "all", boot=50)
    after = evaluate_frozen(changed, CALLOUTS, "all", boot=50)
    assert before["selected_cards"] == after["selected_cards"] == 1
    assert before["card"]["k"] == 6 and before["card"]["n"] == 6
    assert after["card"]["k"] == 0 and after["card"]["n"] == 6
    assert before["league"]["k"] == 2 and before["league"]["n"] == 4
    assert before["difference"] == pytest.approx(0.5)
    assert before["difference_interval"][0] is not None


def test_frozen_rule_is_fixed_in_advance() -> None:
    """The lock names feature c only, valid histories and existing rule files, and they still match."""
    lock = load_lock()
    assert lock["feature"] == ["c"]
    assert frozen_final.FROZEN_VALIDATION["use_today_features"] == ["c"]
    assert all(validate_history(value) for value in lock["history"].values())
    root = Path(frozen_final.__file__).resolve().parent.parent
    assert all((root / name).is_file() for name in lock["rule_files"])
    assert check_lock(lock, root) == []


def test_job_refuses_changed_rules_and_a_second_scoring(tmp_path: Path) -> None:
    """A changed rule file or an existing result stops the job before any data is read."""
    root = tmp_path / "repo"
    (root / "pipeline").mkdir(parents=True)
    (root / "pipeline" / "rule.py").write_text("x = 1\n")
    lock = {"rule_files": file_hashes(root, ["pipeline/rule.py"]), "history": {"vct": "all", "gc": "na2026"}}
    work = tmp_path / "work"
    (work / "insights").mkdir(parents=True)
    (work / "insights" / "frozen_final.json").write_text(json.dumps({"done": True}))
    with pytest.raises(FileExistsError):
        run(work, tmp_path / "data", lock, root)
    (root / "pipeline" / "rule.py").write_text("x = 2\n")
    with pytest.raises(ValueError, match="rule files changed"):
        run(work, tmp_path / "data", lock, root)
    assert json.loads((work / "insights" / "frozen_final.json").read_text()) == {"done": True}


def test_too_few_dates_are_not_scored(tmp_path: Path) -> None:
    """Without three distinct dates nothing is held out and nothing is scored."""
    rows = _rows(tmp_path)
    result = evaluate_frozen(rows[:1], CALLOUTS, "all", boot=50)
    assert result["status"] == "insufficient_dates"
    assert result["cards"] == 0
