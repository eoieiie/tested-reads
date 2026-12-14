"""Synthetic tests for the time-ordered public utility-card evaluation."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import pytest

import pipeline.card_holdout as card_holdout
from pipeline.card_holdout import evaluate, evaluate_game, evaluate_nested, split_blocks
from pipeline.extract import extract_series
from pipeline.placebo import _eligible_source_teams
from pipeline.selection import build_reads, select_today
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
    assert result[0]["use_today"] is True
    assert pooled["use_today"]["cards"] == pooled["cards"]
    assert pooled["use_today"]["rounds"] == pooled["rounds"]
    assert pooled["excluded_no_casts"] == pooled["use_today"]["excluded_no_casts"] == 0

    expanded = deepcopy(rows)
    for row in expanded:
        if row["series_id"] not in {"own1", "own2", "test"}:
            continue
        for player in ("p1", "p2", "p3"):
            row["players"][player] = {**row["players"]["p"], "name": player}
            if row["series_id"] != "test" or player != "p2":
                row["casts"].append({**row["casts"][0], "player": player})
    game_results = evaluate_game(expanded, callouts, "own", "testmap", ("test", "test"), "all")
    assert len(game_results) == 4
    assert sum(item["use_today"] for item in game_results) == 3
    assert sum(item["use_today"] and not item["rounds"] for item in game_results) == 1
    scores = evaluate(expanded, callouts, "all", boot=20)
    assert scores["selected_cards"] == 4
    assert scores["cards"] == 3
    assert scores["excluded_no_casts"] == 1
    assert scores["use_today"]["selected_cards"] == 3
    assert scores["use_today"]["cards"] == 2
    assert scores["use_today"]["excluded_no_casts"] == 1
    assert scores["use_today"]["rounds"] <= scores["rounds"]
    assert scores["use_today"]["rounds"] == sum(item["rounds"] for item in game_results if item["use_today"])
    assert scores["team_maps"] == scores["use_today"]["team_maps"] == 2
    assert scores["card_rounds"] == scores["rounds"] == 9
    assert scores["unique_rounds"] == 3
    assert scores["matches"] == 1
    assert scores["use_today"]["card_rounds"] == 6
    assert scores["use_today"]["unique_rounds"] == 3
    assert scores["use_today"]["matches"] == 1
    assert scores["use_today_reads"] == scores["use_today"]["use_today_reads"] == 3
    assert scores["use_today_by_kind"] == {
        "utility_on_map": 3, "utility_other_map": 0, "attack_plan": 0, "weak_spot": 0, "other": 0,
    }
    validation = {"passed": ["c"], "use_today_features": ["c", "q"]}
    competitor = {"feature": "q", "kind": "execution", "title": "Fake signal", "headline": "Fake signal",
                  "passes": True, "validated": True, "k": 10, "n": 10, "league_k": 1,
                  "league_n": 20, "league_rate": 0.05, "score": 100}
    with patch("pipeline.selection.candidate_signal_items", return_value={"attacks": [competitor], "utility": []}):
        competed = evaluate_game(expanded, callouts, "own", "testmap", ("test", "test"), "all", validation=validation)
        competed_scores = evaluate(expanded, callouts, "all", boot=20, validation=validation)
    assert len(competed) == 4
    assert sum(item["use_today"] for item in competed) == 2
    assert competed_scores["use_today_by_kind"]["other"] == 2
    assert competed_scores["use_today_by_kind"]["utility_on_map"] == 2
    gated = evaluate_game(expanded, callouts, "own", "testmap", ("test", "test"), "all",
                          validation={"passed": [], "use_today_features": ["c"]})
    assert len(gated) == 4
    assert not any(item["use_today"] for item in gated)


def test_public_card_holdout_empty_and_invalid_boot() -> None:
    """Empty samples have no invented rates or confidence interval."""
    result = evaluate([], {}, "all", boot=10)
    assert result["cards"] == result["rounds"] == 0
    assert result["hit_rate"] is None
    assert result["baseline_rate"] is None
    assert result["difference_interval"] == [None, None]
    assert result["use_today"]["cards"] == result["use_today"]["excluded_no_casts"] == 0
    assert result["use_today"]["difference_interval"] == [None, None]
    with pytest.raises(ValueError):
        evaluate([], {}, "all", boot=0)


def test_export_and_holdout_select_the_same_reads(tmp_path: Path) -> None:
    """Share swaps, filling and ordering for synthetic team-map histories."""
    source = tmp_path / "fake.zst"
    make_fake_series(source, games=1, rounds_per_game=1, maps=("alpha",))
    template = extract_series(source)[0]
    rows = {name: [{**deepcopy(template), "map": name}] for name in ("alpha", "beta", "gamma")}
    validation = {"passed": ["c", "a40", "f"], "use_today_features": ["c", "a40", "f"]}
    common = {"passes": True, "validated": True, "k": 10, "n": 10, "league_k": 1,
              "league_n": 20, "league_rate": 0.05, "plan": "Synthetic plan"}
    cards = {
        "alpha": [{**common, "feature": "c", "kind": "utility", "title": title, "headline": title,
                   "score": score, "player": "One", "plan": f"Plan {title}"}
                  for title, score in (("Alpha 1", 10), ("Alpha 2", 9), ("Alpha 3", 8))],
        "beta": [{**common, "feature": "c", "kind": "utility", "title": "Beta", "score": 2,
                  "player": "Two"}],
        "gamma": [],
    }
    attacks = {"beta": [{**common, "feature": "a40", "kind": "attack_plan", "title": "Attack", "score": 3}]}
    weak = {"alpha": [{**common, "feature": "f", "kind": "weak_spot", "title": "Weak", "score": 8,
                        "k": 0, "league_rate": 0.9}]}
    with patch("pipeline.selection.utility_to_clear", side_effect=lambda *args, **kwargs: deepcopy(cards[args[4]])), \
         patch("pipeline.selection.attack_plan", side_effect=lambda *args, **kwargs: deepcopy(attacks.get(args[3], []))), \
         patch("pipeline.selection.weak_spots", side_effect=lambda *args, **kwargs: deepcopy(weak.get(args[2], []))), \
         patch("pipeline.selection.candidate_signal_items", return_value={"attacks": [], "utility": []}):
        cache = {("own", name): build_reads(data, {}, {}, "own", name, validation) for name, data in rows.items()}
        for map_name, expected in (("alpha", ["Alpha 1", "Alpha 2", "Weak"]),
                                   ("beta", ["Beta", "Alpha 1", "Attack"])):
            exported = select_today(cache, "own", map_name, set(validation["use_today_features"]))
            _, held = card_holdout._select_cards(
                rows[map_name], {}, "own", map_name, {}, validation,
                other_training={name: data for name, data in rows.items() if name != map_name},
            )
            assert [item["title"] for item in exported] == [item["title"] for item in held] == expected


def test_other_map_history_is_strictly_before_the_held_out_game(tmp_path: Path) -> None:
    """Apply the same team history rule across maps without future rows."""
    source = tmp_path / "fake.zst"
    make_fake_series(source, games=1, rounds_per_game=1, maps=("alpha",))
    template = extract_series(source)[0]
    rows = []
    for series, map_name, day, team in (("own", "alpha", 1, "own"), ("other", "beta", 2, "own"),
                                        ("league", "beta", 2, "league"), ("test", "alpha", 3, "own"),
                                        ("other", "beta", 4, "own"), ("future", "gamma", 4, "own")):
        row = deepcopy(template)
        row.update(series_id=series, game_id=f"{series}-{day}", map=map_name, scheduled_start=f"2026-01-{day:02d}T00:00:00Z")
        row["players"] = {"p": {"team_id": team, "side": "defender", "name": team, "agent": "killjoy"}}
        rows.append(row)
    with patch.object(card_holdout, "_select_cards", wraps=card_holdout._select_cards) as selector:
        evaluate_game(rows, {}, "own", "alpha", ("test", "test-3"), "all")
    training = selector.call_args.args[0]
    other = selector.call_args.kwargs["other_training"]
    assert {row["series_id"] for row in training} == {"own"}
    assert set(other) == {"beta"}
    assert {row["series_id"] for row in other["beta"]} == {"other", "league"}
    assert all(row["scheduled_start"] < "2026-01-03T00:00:00Z" for row in other["beta"])

    recent_rows = []
    for day in range(1, 8):
        row = deepcopy(rows[0])
        row.update(series_id=f"recent-{day}", game_id=f"recent-{day}",
                   map="alpha" if day == 1 else "beta", scheduled_start=f"2026-01-{day:02d}T00:00:00Z")
        recent_rows.append(row)
    test = deepcopy(rows[3])
    test["scheduled_start"] = "2026-01-20T00:00:00Z"
    with patch.object(card_holdout, "_select_cards", wraps=card_holdout._select_cards) as selector:
        evaluate_game(recent_rows + [test], {}, "own", "alpha", ("test", "test-3"), "recent:6")
    assert selector.call_args.args[0] == []
    assert {row["series_id"] for row in selector.call_args.kwargs["other_training"]["beta"]} == {
        f"recent-{day}" for day in range(2, 8)
    }


def test_read_denominators_include_unscored_kinds(tmp_path: Path) -> None:
    """Count every selected kind even when no selected read can be scored."""
    source = tmp_path / "fake.zst"
    make_fake_series(source, games=1, rounds_per_game=1, maps=("alpha",))
    template = extract_series(source)[0]
    rows = []
    for team in ("one", "two"):
        row = deepcopy(template)
        row.update(series_id=team, game_id=team, scheduled_start="2026-01-03T00:00:00Z")
        row["players"] = {"p": {"team_id": team, "side": "defender", "name": team, "agent": "killjoy"}}
        rows.append(row)
    selected = {
        "one": [{"kind": "utility", "scope": "on_map"}, {"kind": "utility", "scope": "other_map"},
                {"kind": "weak_spot"}],
        "two": [{"kind": "attack_plan"}, {"kind": "pistol_utility"}],
    }
    with patch.object(card_holdout, "_select_cards", side_effect=lambda *args, **kwargs: ([], selected[args[2]])):
        scores = evaluate(rows, {}, "all", boot=1)
    expected = {"utility_on_map": 1, "utility_other_map": 1, "attack_plan": 1, "weak_spot": 1, "other": 1}
    for result in (scores, scores["use_today"]):
        assert result["team_maps"] == 2
        assert result["use_today_reads"] == 5
        assert result["use_today_by_kind"] == expected
        assert result["cards"] == result["card_rounds"] == result["unique_rounds"] == result["matches"] == 0


def test_nested_split_keeps_dates_and_series_together(tmp_path: Path) -> None:
    """The final dates never occur in selection and incomplete dates are excluded."""
    source = tmp_path / "fake.zst"
    make_fake_series(source, games=1, rounds_per_game=1)
    template = extract_series(source)[0]
    rows = []
    for series, date in (("a", 1), ("b", 1), ("c", 2), ("d", 3), ("e", 4), ("f", 5), ("g", 6)):
        row = deepcopy(template)
        row.update(series_id=series, scheduled_start=f"2026-01-{date:02d}T00:00:00Z")
        rows.append(row)
    invalid = deepcopy(rows[0])
    invalid.update(series_id="invalid", scheduled_start="")
    conflicting = deepcopy(rows[0])
    conflicting.update(scheduled_start="2026-01-03T00:00:00Z")
    blocks, excluded = split_blocks(rows + [invalid, conflicting])
    assert excluded == 3
    assert [len(blocks[name]) for name in ("build", "select", "final")] == [2, 2, 2]
    assert max(row["scheduled_start"] for row in blocks["select"]) < min(
        row["scheduled_start"] for row in blocks["final"]
    )
    assert all(row["series_id"] != "a" for block in blocks.values() for row in block)
    insufficient, _ = split_blocks(rows[:3])
    assert all(not block for block in insufficient.values())


def test_nested_card_choice_is_frozen_before_final(tmp_path: Path) -> None:
    """Changing final outcomes changes hits, not selected cards or league counts."""
    source = tmp_path / "fake.zst"
    make_fake_series(source, games=1, rounds_per_game=1, maps=("testmap",))
    template = extract_series(source)[0]
    callouts = {"testmap": {"callouts": [
        {"x": 0, "y": 0, "super": "A", "region": "Main"},
        {"x": 1000, "y": 0, "super": "B", "region": "Main"},
    ]}}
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
    validation = {"passed": ["c"], "use_today_features": ["c"], "features": {}}
    with patch("pipeline.card_holdout._nested_validation", return_value=validation) as select:
        first = evaluate_nested(rows, callouts, "all")
        changed = deepcopy(rows)
        for row in changed:
            if row["series_id"] in {"final1", "final2"}:
                row["casts"][0]["x"] = 1000
        second = evaluate_nested(changed, callouts, "all")
    assert all(not row["series_id"].startswith("final") for row in select.call_args.args[0])
    assert first["selected_features"] == second["selected_features"] == ["c"]
    assert first["cards"] == second["cards"] == 1
    assert first["card_rounds"] == second["card_rounds"] == 6
    assert first["card"]["k"] == 6 and second["card"]["k"] == 0
    assert first["league"] == second["league"]
    assert first["league"]["k"] == 2 and first["league"]["n"] == 4
    assert first["league"]["interval"][0] > 0
    assert first["card"]["interval"][0] > 0
    actual = evaluate_nested(rows, callouts, "all")
    assert actual["status"] == "evaluated"
    assert actual["blocks"]["final"]["rounds"] == 10
    assert evaluate_nested(rows[:1], callouts, "all")["status"] == "insufficient_dates"

    prior = [row for row in rows if not row["series_id"].startswith("final")]
    build_ids = {"own1", "own2", "league"}
    for index in range(4):
        build = deepcopy(next(row for row in prior if row["series_id"] == "own2"))
        build.update(series_id=f"build{index}", game_id=f"build{index}")
        prior.append(build)
        build_ids.add(build["series_id"])
    extra = deepcopy(next(row for row in prior if row["series_id"] == "select"))
    extra.update(series_id="extra", game_id="extra", scheduled_start="2026-01-04T00:00:00Z")
    with patch.object(card_holdout, "evaluate_all", wraps=card_holdout.evaluate_all) as candidates, \
         patch.object(card_holdout, "evaluate_group", wraps=card_holdout.evaluate_group) as placebo:
        card_holdout._nested_validation(prior + [extra], build_ids, {}, callouts, "recent:6")
    units = candidates.call_args.kwargs["_units"]
    own_unit = next(unit for unit in units if unit.team == "own")
    assert own_unit.test_game[0] == "extra"
    assert {row["series_id"] for row in own_unit.train} == build_ids - {"league"}
    assert all(row["series_id"] in build_ids for unit in units for row, _ in unit.league)
    assert {row["series_id"] for row in placebo.call_args.kwargs["_source_rounds"]} == build_ids
    assert "league" in _eligible_source_teams(placebo.call_args.kwargs["_source_rounds"], own_unit)