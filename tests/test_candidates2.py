"""Fake-data tests for the additional candidate signals."""

from __future__ import annotations

from typing import Any

from pipeline.candidates import _Unit
from pipeline.candidates2 import (
    _FEATURES,
    _MIN_TRAIN,
    _attack_site,
    _buy_types,
    _execution_class,
    _feature_observations,
    _game_rounds,
    _score,
    _stack_site,
    _summary,
    evaluate_candidates2,
)
from pipeline.placebo import _score_feature
from pipeline.recommend import candidate_signal_items
from tests.test_candidates import _CALLOUTS, _ZONES, _round


def _round_with_roles(
    series: str,
    game: str,
    number: int,
    *,
    defender: str = "Alpha",
    attacker: str = "Bravo",
    team_x: int = 50,
    loadout: int = 1_000,
    plant: bool = True,
) -> dict[str, Any]:
    row = _round(
        series=series,
        game=game,
        number=number,
        buy_end=float(number),
        defender=defender,
        attacker=attacker,
        team_x=team_x,
        plant=plant,
        loadout=loadout,
    )
    row["plant_t"] = 25 if plant else None
    return row


def _feature_row(feature: str, series: str, game: str, number: int) -> dict[str, Any]:
    attacking = feature in {"p_att", "s", "q", "x"}
    defender, attacker = ("Bravo", "Alpha") if attacking else ("Alpha", "Bravo")
    row = _round_with_roles(
        series,
        game,
        number,
        defender=defender,
        attacker=attacker,
        team_x=950 if attacking else 50,
    )
    if feature in {"q", "x"}:
        row["samples"]["p10"] = {
            player_id: [950, 0]
            for player_id, player in row["players"].items()
            if player["side"] == "attacker"
        }
    if feature == "x":
        for label in ("t10", "t15", "t20", "t30", "t40"):
            row["samples"][label] = {
                player_id: [950, 0]
                for player_id, player in row["players"].items()
                if player["side"] == "attacker"
            }
    return row


def _rename_team(row: dict[str, Any], old: str, new: str) -> None:
    """Rename one synthetic team without changing its player identifiers."""
    for player in row["players"].values():
        if player["team_name"] == old:
            player["team_name"] = new


def _rekey_team(row: dict[str, Any], old: str, new: str) -> None:
    """Change synthetic player IDs and all references for one renamed team."""
    replacements = {
        player_id: player_id.replace(old.lower(), new.lower(), 1)
        for player_id, player in row["players"].items()
        if player["team_name"] == old
    }
    row["players"] = {
        replacements.get(player_id, player_id): {
            **player,
            "team_name": new if player["team_name"] == old else player["team_name"],
        }
        for player_id, player in row["players"].items()
    }
    for cast in row.get("casts", []):
        cast["player"] = replacements.get(cast.get("player"), cast.get("player"))
    row["deaths"] = {
        replacements.get(player_id, player_id): time
        for player_id, time in row.get("deaths", {}).items()
    }
    row["samples"] = {
        label: {replacements.get(player_id, player_id): position for player_id, position in positions.items()}
        for label, positions in row.get("samples", {}).items()
    }


def test_game_round_index_and_bonus_buy_override() -> None:
    rows = [
        _round_with_roles("bonus-series", "bonus-game", number, loadout=1_000)
        for number in (1, 2, 3)
    ]
    assert _game_rounds(rows)[("bonus-series", "bonus-game")].keys() == {1, 2, 3}
    assert _buy_types(rows)["Alpha"][("bonus-series", "bonus-game", 3)] == "bonus"

    rows[1]["winner_side"] = "attacker"
    assert _buy_types(rows)["Alpha"][("bonus-series", "bonus-game", 3)] == "eco"
    for player in rows[2]["players"].values():
        player["loadout_value"] = 2_000
    assert _buy_types(rows)["Alpha"][("bonus-series", "bonus-game", 3)] == "force"
    rows[1]["winner_side"] = "defender"
    for player in rows[2]["players"].values():
        player["loadout_value"] = 3_900
    assert _buy_types(rows)["Alpha"][("bonus-series", "bonus-game", 3)] == "full"


def test_defensive_midpoint_counts_and_alive_filter() -> None:
    row = _round_with_roles("stack-series", "stack-game", 1)
    row["samples"]["t20"] = {
        "alpha_0": [0, 0],
        "alpha_1": [1_000, 0],
        "alpha_2": [1_000, 0],
        "alpha_3": [500, 0],
        "alpha_4": [1_000, 0],
    }
    row["deaths"]["alpha_4"] = 20
    assert _stack_site(row, "Alpha", _ZONES, side="defender", label="t20") == "B"
    row["deaths"]["alpha_2"] = 20
    assert _stack_site(row, "Alpha", _ZONES, side="defender", label="t20") == "A"


def test_attack_fallback_ignores_mid_band_and_skips_empty_site_rows() -> None:
    row = _round_with_roles("attack-series", "attack-game", 4, plant=False)
    row["samples"]["t40"] = {
        "bravo_0": [500, 0],
        "bravo_1": [500, 0],
        "bravo_2": [500, 0],
        "bravo_3": [500, 0],
        "bravo_4": [500, 0],
    }
    assert _attack_site(row, "Bravo", _ZONES) is None
    row["samples"]["t40"]["bravo_0"] = [1_000, 0]
    assert _attack_site(row, "Bravo", _ZONES) == "B"


def test_execution_uses_earliest_site_group_of_alive_attackers() -> None:
    row = _round_with_roles("exec-series", "exec-game", 4)
    row["samples"].update(
        {
            "t10": {
                **{f"bravo_{index}": [500, 0] for index in range(2, 5)},
                "bravo_0": [1_000, 0],
                "bravo_1": [1_000, 0],
            },
            "t15": {f"bravo_{index}": [500, 0] for index in range(5)},
            "t20": {f"bravo_{index}": [500, 0] for index in range(5)},
            "t30": {f"bravo_{index}": [0, 0] for index in range(5)},
            "t40": {f"bravo_{index}": [0, 0] for index in range(5)},
        }
    )
    row["deaths"]["bravo_0"] = 10
    row["deaths"]["bravo_1"] = 30
    row["deaths"]["bravo_2"] = 30
    assert _execution_class(row, "Bravo", _ZONES) == "mid"


def test_feature_observation_definitions_and_pistol_scope() -> None:
    row = _feature_row("p_att", "signal-series", "signal-game", 1)
    row["plant"] = [1_000, 0]
    row["samples"]["t20"] = {f"alpha_{index}": [0, 0] for index in range(5)}
    row["samples"]["p10"] = {f"alpha_{index}": [1_000, 0] for index in range(5)}
    defense_row = _feature_row("p_def", "signal-series", "defense-game", 1)
    buy_types = _buy_types([row])

    assert _feature_observations("p_att", [(row, "Alpha")], _ZONES, _CALLOUTS, buy_types) == [
        ("site", "site", "B")
    ]
    assert _feature_observations("p_att", [(row, "Bravo")], _ZONES, _CALLOUTS, buy_types) == []
    assert _feature_observations("p_def", [(defense_row, "Alpha")], _ZONES, _CALLOUTS, buy_types) == [
        ("site", "site", "A")
    ]
    assert _feature_observations("p_util", [(defense_row, "Alpha")], _ZONES, _CALLOUTS, buy_types)
    assert _feature_observations("s", [(row, "Alpha")], _ZONES, _CALLOUTS, buy_types) == [
        (("eco",), ("eco",), "B")
    ]
    assert _feature_observations("q", [(row, "Alpha")], _ZONES, _CALLOUTS, buy_types)
    row["samples"].update(
        {
            "t10": {f"alpha_{index}": [1_000, 0] for index in range(5)},
            "t15": {f"alpha_{index}": [1_000, 0] for index in range(5)},
            "t20": {f"alpha_{index}": [1_000, 0] for index in range(5)},
            "t30": {f"alpha_{index}": [1_000, 0] for index in range(5)},
            "t40": {f"alpha_{index}": [1_000, 0] for index in range(5)},
        }
    )
    assert _feature_observations("x", [(row, "Alpha")], _ZONES, _CALLOUTS, buy_types) == [
        ("class", "class", "fast")
    ]
    row["round_number"] = 2
    assert _feature_observations("p_att", [(row, "Alpha")], _ZONES, _CALLOUTS, buy_types) == []


def test_all_candidate_minimums_gate_heldout_predictions() -> None:
    for feature in _FEATURES:
        train = [_feature_row(feature, "train-series", "train-game", 1)]
        test = [_feature_row(feature, "test-series", "test-game", 1)]
        league_row = _feature_row(feature, "league-series", "league-game", 1)
        _rename_team(league_row, "Alpha", "Gamma")
        unit = _Unit(
            "Alpha",
            "testmap",
            ("test-series", "test-game"),
            train,
            test,
            [(league_row, "Gamma")],
        )
        all_rounds = train + test + [league_row]
        score = _score(
            feature,
            unit,
            "Alpha",
            train,
            _ZONES,
            _CALLOUTS,
            _buy_types(all_rounds),
        )
        assert _MIN_TRAIN[feature] > 1
        assert score["model_n"] == 0

        enough_train = [
            _feature_row(feature, "enough-train", f"train-{index}", 1)
            for index in range(_MIN_TRAIN[feature])
        ]
        enough_unit = _Unit(
            "Alpha",
            "testmap",
            ("test-series", "test-game"),
            enough_train,
            test,
            [(league_row, "Gamma")],
        )
        enough_score = _score(
            feature,
            enough_unit,
            "Alpha",
            enough_train,
            _ZONES,
            _CALLOUTS,
            _buy_types(enough_train + test + [league_row]),
        )
        assert enough_score["model_n"] == (5 if feature == "q" else 1)


def test_placebo_personal_predictions_transfer_by_agent_and_ability_or_site() -> None:
    for feature in ("p_util", "q"):
        train = [
            _feature_row(feature, "source-series", f"source-{index}", 1)
            for index in range(_MIN_TRAIN[feature])
        ]
        for row in train:
            _rekey_team(row, "Alpha", "Gamma")
        test = [_feature_row(feature, "target-series", "target-game", 1)]
        league = _feature_row(feature, "league-series", "league-game", 1)
        _rekey_team(league, "Alpha", "Delta")
        unit = _Unit(
            "Alpha",
            "testmap",
            ("target-series", "target-game"),
            train,
            test,
            [(league, "Delta")],
        )
        score = _score(
            feature,
            unit,
            "Gamma",
            train,
            _ZONES,
            _CALLOUTS,
            _buy_types(train + test + [league]),
        )
        assert score["model_n"] > 0


def test_new_candidate_placebo_uses_positive_team_minus_baseline_direction() -> None:
    train_real = [
        _feature_row("p_att", "real-series", f"real-{index}", 1)
        for index in range(2)
    ]
    train_placebo = [
        _feature_row("p_att", "placebo-series", f"placebo-{index}", 1)
        for index in range(2)
    ]
    for row in train_real:
        row["plant"] = [1_000, 0]
    for row in train_placebo:
        row["plant"] = [0, 0]
        _rename_team(row, "Alpha", "Gamma")
    test = _feature_row("p_att", "target-series", "target-game", 1)
    test["plant"] = [1_000, 0]
    baseline = _feature_row("p_att", "baseline-series", "baseline-game", 1)
    baseline["plant"] = [0, 0]
    _rename_team(baseline, "Alpha", "League")
    unit = _Unit(
        "Alpha",
        "testmap",
        ("target-series", "target-game"),
        train_real,
        [test],
        [(baseline, "League")],
    )
    all_rounds = train_real + train_placebo + [test, baseline]
    buy_types = _buy_types(all_rounds)
    real = _score_feature(
        "p_att", unit, "Alpha", train_real, _ZONES, _CALLOUTS, buy_types=buy_types
    )
    placebo = _score_feature(
        "p_att", unit, "Gamma", train_placebo, _ZONES, _CALLOUTS, buy_types=buy_types
    )
    assert real["model_k"] - real["base_k"] == 1
    assert placebo["model_k"] - placebo["base_k"] == 0
    assert real["model_k"] - real["base_k"] > placebo["model_k"] - placebo["base_k"]


def test_candidate_summary_and_empty_evaluation_cover_every_signal() -> None:
    summary = _summary(
        [
            {
                "team": "Alpha",
                "map": "testmap",
                "series_id": "fake-series",
                "model_k": 3,
                "model_n": 4,
                "base_k": 1,
                "base_n": 4,
                "baseline_n": 8,
            }
        ]
    )
    assert summary["model_rate"] == 0.75
    assert summary["base_rate"] == 0.25
    assert summary["by_unit"][0]["baseline_n"] == 8
    results = evaluate_candidates2([], _ZONES, _CALLOUTS, _units=[])
    assert set(results) == {*_FEATURES, "s"}  # s includes its per-class summaries.
    assert set(results["s"]["classes"]) == {"eco", "force", "full", "bonus"}


def test_candidate_signal_items_build_only_requested_features() -> None:
    rows: list[dict[str, Any]] = []
    for game in ("pistol-one", "pistol-two"):
        for number, attacker in ((1, "Alpha"), (13, "Bravo")):
            row = _round_with_roles(
                "alpha-series",
                game,
                number,
                defender="Bravo" if attacker == "Alpha" else "Alpha",
                attacker=attacker,
                team_x=1_000 if attacker == "Alpha" else 0,
            )
            row["samples"]["p10"] = {
                f"{attacker.lower()}_{index}": [1_000, 0] for index in range(5)
            }
            rows.append(row)
    for index in range(8):
        row = _round_with_roles(
            "alpha-series",
            "attack-game",
            index + 2,
            defender="Bravo",
            attacker="Alpha",
            team_x=1_000,
            loadout=1_000,
        )
        row["samples"]["p10"] = {
            f"alpha_{player}": [1_000, 0] for player in range(5)
        }
        for label in ("t10", "t15", "t20", "t30", "t40"):
            row["samples"][label] = {
                f"alpha_{player}": [1_000, 0] for player in range(5)
            }
        rows.append(row)
    for index in range(10):
        for number in (1, 2, 3, 4, 5, 6, 7, 8):
            row = _round_with_roles(
                "league-series",
                f"league-game-{index}",
                number,
                defender="Delta",
                attacker="Gamma",
                team_x=0,
                loadout=1_000,
            )
            row["plant"] = [1_000, 0]
            row["samples"]["p10"] = {
                f"gamma_{player}": [0, 0] for player in range(5)
            }
            for label in ("t10", "t15", "t20", "t30", "t40"):
                row["samples"][label] = {
                    f"gamma_{player}": [0, 0] for player in range(5)
                }
            rows.append(row)
    result = candidate_signal_items(
        rows,
        _ZONES,
        _CALLOUTS,
        "Alpha",
        "testmap",
        usable_features=set(_FEATURES),
    )
    items = result["attacks"] + result["utility"]
    assert {item["feature"] for item in items} == set(_FEATURES)
    assert all(item["k"] > 0 and item["n"] >= _MIN_TRAIN[item["feature"]] for item in items)
    assert all(item["league_n"] > 0 and item["watch"] for item in items)
    assert all(item["side"] in {"their_attack", "their_defence"} for item in items)
    for row in rows:
        row["event"] = (
            "Game Changers NA - Split 1 2026"
            if row["series_id"] == "alpha-series"
            else "Game Changers Championship - 2025"
        )
        row["scheduled_start"] = (
            "2026-06-01T00:00:00Z"
            if row["series_id"] == "alpha-series"
            else "2026-05-01T00:00:00Z"
        )
    history_result = candidate_signal_items(
        rows,
        _ZONES,
        _CALLOUTS,
        "Alpha",
        "testmap",
        usable_features=set(_FEATURES),
        history="na2026",
        reference_time="2026-07-01T00:00:00Z",
        team_names={"Alpha": "Fake Alpha", "Bravo": "Fake Bravo"},
    )
    assert {item["feature"] for item in history_result["attacks"] + history_result["utility"]} == set(
        _FEATURES
    )
    assert all(
        row["opponent"] == "Fake Bravo"
        for item in history_result["attacks"] + history_result["utility"]
        for row in item["watch"]
    )
    eco_items = candidate_signal_items(
        rows,
        _ZONES,
        _CALLOUTS,
        "Alpha",
        "testmap",
        usable_features={"s"},
        usable_classes={"eco"},
    )
    assert {item["buy_class"] for item in eco_items["attacks"]} == {"eco"}