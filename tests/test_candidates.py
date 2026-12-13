"""Synthetic-round tests for held-out candidate recommendation metrics."""

from __future__ import annotations

from collections import Counter
from typing import Any

from pipeline.candidates import (
    _alive,
    _buy_class,
    _buy_context,
    _duel_spot,
    _duel_spots,
    _first_duel,
    _game_key,
    _make_units,
    _mae_summary,
    _percentile,
    _plant_site,
    _pooled_rate_summary,
    _public_unit_scores,
    _retake_delay,
    _resolve_winners,
    _round_number,
    _sample_position,
    _site_counts,
    _situation_records,
    _team_sides,
    _thin_prediction,
    _top,
    _utility_spots,
    evaluate_all,
    first_duel_spot,
    next_buy,
    opening_timing_stats,
    operator_first_spot,
    retake_timing,
    site_attack_stats,
    thin_site,
    utility_spot,
    weak_situation,
)


_ZONES = {
    "testmap": {
        "sites": [
            {"letter": "A", "x": 0, "y": 0},
            {"letter": "B", "x": 1_000, "y": 0},
        ],
        "callouts": [
            {"x": 0, "y": 0, "super": "A", "region": "A Site"},
            {"x": 1_000, "y": 0, "super": "B", "region": "B Site"},
        ],
    }
}
_CALLOUTS = {"testmap": {"callouts": _ZONES["testmap"]["callouts"]}}


def _round(
    *,
    series: str,
    game: str,
    number: int,
    buy_end: float,
    defender: str,
    attacker: str,
    team_x: int = 50,
    winner: str = "defender",
    opening_winner: str = "opponent",
    opening_time: float = 10,
    plant: bool = True,
    plant_t: float = 25,
    delay: float = 15,
    utility_x: int = 50,
    has_operator: bool = True,
    loadout: int = 4_000,
) -> dict[str, Any]:
    """Build one fake extracted round without raw events or real identifiers."""
    defender_players = {
        f"{defender.lower()}_{index}": {
            "team_name": defender,
            "side": "defender",
            "agent": "killjoy" if index == 1 else "jett",
            "has_operator": has_operator and index == 0,
            "loadout_value": loadout,
        }
        for index in range(5)
    }
    attacker_players = {
        f"{attacker.lower()}_{index}": {
            "team_name": attacker,
            "side": "attacker",
            "agent": "jett",
            "has_operator": False,
            "loadout_value": loadout,
        }
        for index in range(5)
    }
    players = {**defender_players, **attacker_players}
    defender_id = f"{defender.lower()}_0"
    attacker_id = f"{attacker.lower()}_0"
    if opening_winner == "team":
        first_killer, first_victim = defender_id, attacker_id
        killer_xy, victim_xy = [team_x, 0], [950, 0]
        first_killer_side = "defender"
    else:
        first_killer, first_victim = attacker_id, defender_id
        killer_xy, victim_xy = [950, 0], [team_x, 0]
        first_killer_side = "attacker"
    kills = [
        {
            "t": opening_time,
            "killer": first_killer,
            "victim": first_victim,
            "killer_xy": killer_xy,
            "victim_xy": victim_xy,
        },
        {
            "t": plant_t + delay,
            "killer": f"{attacker.lower()}_1",
            "victim": f"{defender.lower()}_1",
            "killer_xy": [950, 0],
            "victim_xy": [team_x, 0],
        },
    ]
    winner_side = "defender" if winner == "defender" else "attacker"
    casts = [
        {"t": 8, "player": f"{defender.lower()}_1", "ability": "turret", "x": 950, "y": 0},
        {"t": 3, "player": f"{defender.lower()}_1", "ability": "turret", "x": utility_x, "y": 0},
        {"t": 2, "player": f"{defender.lower()}_1", "ability": "dash", "x": 50, "y": 0},
    ]
    return {
        "series_id": series,
        "game_id": game,
        "game_index": int(game[-1]) if game[-1:].isdigit() else 0,
        "map": "testmap",
        "round_number": number,
        "buy_end": buy_end,
        "players": players,
        "winner_side": winner_side,
        "first_kill": {"killer_side": first_killer_side, "t": opening_time},
        "kills": kills,
        "plant": [team_x, 0] if plant else None,
        "plant_t": plant_t if plant else None,
        "deaths": {},
        "samples": {
            "t20": {
                **{player_id: [team_x, 0] for player_id in defender_players},
                **{player_id: [950, 0] for player_id in attacker_players},
            },
            "t40": {
                **{player_id: [team_x, 0] for player_id in defender_players},
                **{player_id: [950, 0] for player_id in attacker_players},
            },
        },
        "casts": casts,
    }


def _fixture(
    *,
    alpha_train_rounds: int = 10,
    latest_rounds: int = 4,
    alpha_team_x: int = 950,
    alpha_train_delay: float = 10,
    alpha_test_delay: float = 15,
) -> list[dict[str, Any]]:
    """Return fake Alpha and Gamma history plus their held-out games."""
    rounds: list[dict[str, Any]] = []
    for game, base, count, team_x, winner, delay in (
        ("old1", 100, alpha_train_rounds, 50, "attacker", alpha_train_delay),
        ("new2", 200, latest_rounds, alpha_team_x, "attacker", alpha_test_delay),
    ):
        rounds.extend(
            _round(
                series="alpha-series",
                game=game,
                number=index,
                buy_end=base + index,
                defender="Alpha",
                attacker="Bravo",
                team_x=team_x,
                winner=winner,
                opening_winner="opponent",
                opening_time=(10, 20, 35)[(index - 1) % 3],
                delay=delay,
            )
            for index in range(1, count + 1)
        )
    for game, base in (("old1", 300), ("new2", 400)):
        rounds.extend(
            _round(
                series="gamma-series",
                game=game,
                number=index,
                buy_end=base + index,
                defender="Gamma",
                attacker="Delta",
                team_x=50,
                winner="defender",
                opening_winner="opponent",
                opening_time=(10, 20, 35)[(index - 1) % 3],
                delay=20,
            )
            for index in range(1, 11 if game == "old1" else latest_rounds + 1)
        )
    for row in rounds:
        row["scheduled_start"] = (
            "2026-01-02T00:00:00Z"
            if row["series_id"] == "alpha-series"
            else "2026-01-01T00:00:00Z"
        )
    return rounds


def test_holdout_units_select_latest_game_order_and_exclude_all_test_games() -> None:
    rounds = _fixture()
    rounds[0]["buy_end"] = 999
    for row in rounds:
        row["scheduled_start"] = "2026-01-01T00:00:00Z"
    units = _make_units(rounds)
    alpha = next(unit for unit in units if unit.team == "Alpha")
    assert _game_key(alpha.test[0]) == ("alpha-series", "new2")
    assert all(_game_key(row) != ("gamma-series", "new2") for row, _ in alpha.league)
    assert any(_game_key(row) == ("alpha-series", "old1") for row, _ in alpha.league)
    assert len(alpha.test) == 4
    assert len(alpha.train) == 10


def test_history_holdout_filters_own_training_but_keeps_all_prior_league_series() -> None:
    rounds = _fixture()
    earlier_alpha = [
        {
            **row,
            "series_id": "alpha-na-2025",
            "game_id": "old-map",
            "game_index": 1,
            "scheduled_start": "2025-06-01T00:00:00Z",
            "event": "Game Changers NA - Split 1 2025",
        }
        for row in rounds
        if row["series_id"] == "alpha-series" and row["game_id"] == "old1"
    ]
    for row in rounds:
        row["event"] = (
            "Game Changers NA - Split 2 2026"
            if row["series_id"] == "alpha-series"
            else "Game Changers Championship - 2025"
        )
    rounds.extend(earlier_alpha)

    na2026 = next(unit for unit in _make_units(rounds, history="na2026") if unit.team == "Alpha")
    all_history = next(unit for unit in _make_units(rounds, history="all") if unit.team == "Alpha")

    assert na2026.test_game == all_history.test_game == ("alpha-series", "new2")
    assert na2026.train == []
    assert {row["series_id"] for row in all_history.train} == {"alpha-na-2025"}
    assert {row["series_id"] for row, _team in na2026.league} == {
        "alpha-na-2025", "gamma-series"
    }


def test_date_order_beats_file_order_and_cross_series_buy_end() -> None:
    rounds = _fixture()
    for row in rounds:
        row["scheduled_start"] = (
            "2026-02-01T00:00:00Z"
            if row["series_id"] == "alpha-series"
            else "2026-01-01T00:00:00Z"
        )
        if row["series_id"] == "gamma-series":
            row["buy_end"] += 1_000_000
    rounds.reverse()

    alpha = next(unit for unit in _make_units(rounds) if unit.team == "Alpha")

    assert alpha.test_game == ("alpha-series", "new2")
    assert any(
        _game_key(row) == ("gamma-series", "new2")
        for row, _ in alpha.league_before_test
    )
    assert {
        row["series_id"]
        for row, team in alpha.league
        if _team_sides(row).get(team) == "defender"
    } == {"gamma-series"}
    assert _team_sides(alpha.test[0]) == {"Alpha": "defender", "Bravo": "attacker"}


def test_missing_winners_are_inferred_from_score_snapshots_and_end_events() -> None:
    first = _round(
        series="x", game="g1", number=1, buy_end=1, defender="Alpha", attacker="Bravo"
    )
    first["winner_side"] = None
    first["score_before"] = {"attacker": 0, "defender": 0}
    second = _round(
        series="x", game="g1", number=2, buy_end=2, defender="Bravo", attacker="Alpha"
    )
    second["winner_side"] = None
    second["score_before"] = {"attacker": 0, "defender": 1}
    second["explode_t"] = 30
    third = _round(
        series="x", game="g2", number=1, buy_end=3, defender="Alpha", attacker="Bravo"
    )
    third["winner_side"] = None
    third["defuse_t"] = 40
    resolved = _resolve_winners([first, second, third])
    assert resolved[0]["winner_side"] == "attacker"
    assert resolved[1]["winner_side"] == "attacker"
    assert resolved[2]["winner_side"] == "defender"
    assert first["winner_side"] is None


def test_site_alive_mid_band_tie_rules_and_sample_positions() -> None:
    row = _round(
        series="x", game="g1", number=1, buy_end=1, defender="Alpha", attacker="Bravo"
    )
    row["samples"]["t20"]["alpha_0"] = [500, 0]
    row["samples"]["t40"]["alpha_1"] = [50, 0]
    row["deaths"] = {"alpha_1": 20, "alpha_2": 25}
    counts20, n20 = _site_counts([(row, "Alpha")], _ZONES, "t20")
    counts40, n40 = _site_counts([(row, "Alpha")], _ZONES, "t40")
    assert n20 == n40 == 1
    assert counts20["A"] == 3.5 and counts20["B"] == 0.5
    assert counts40["A"] == 3 and counts40["B"] == 0
    assert _alive(row, "alpha_1", 20) is False
    assert _alive(row, "alpha_2", 20) is True
    assert _sample_position(row, "alpha_0", "t20") == (500.0, 0.0)
    assert _sample_position(row, "missing", "t20") is None
    empty_row = _round(
        series="x", game="g1", number=1, buy_end=1, defender="Alpha", attacker="Bravo"
    )
    empty_row["samples"]["t20"] = {}
    assert _thin_prediction([(empty_row, "Alpha")], _ZONES, "t20") == "A"
    assert _top(Counter({"B": 1, "A": 1}), 2) == ["A", "B"]


def test_thin_site_uses_train_or_league_and_hits_test_minimum() -> None:
    rounds = _fixture()
    result = thin_site(rounds, _ZONES, "t20")
    alpha = next(item for item in result["by_unit"] if item["team"] == "Alpha")
    assert alpha["model_n"] == 4
    assert alpha["base_n"] == 4
    assert result["units"] == len(result["by_unit"])
    assert result["diff_lo"] <= result["diff"] <= result["diff_hi"]
    assert thin_site(rounds, _ZONES, "t40")["model_n"] > 0


def test_site_attack_stats_and_plant_site_count_attacker_wins() -> None:
    rounds = _fixture()
    stats = site_attack_stats(rounds, _ZONES, "Alpha", "TESTMAP")
    assert stats["A"]["team_n"] == 10
    assert stats["A"]["team_k"] == 10
    assert stats["A"]["league_n"] == 14
    assert stats["A"]["league_k"] == 0
    assert _plant_site([950, 0], _ZONES["testmap"]["sites"]) == "B"
    assert _plant_site(None, _ZONES["testmap"]["sites"]) is None


def test_first_duel_operator_duel_spots_and_tie_breaks() -> None:
    rounds = _fixture()
    row = rounds[0]
    assert _first_duel(row, "Alpha")[1] == "alpha_0"
    assert _duel_spot(row, "Alpha", _CALLOUTS) == "A Site"
    assert _duel_spot(row, "Alpha", _CALLOUTS, operator_only=True) == "A Site"
    assert _duel_spots([(row, "Alpha")], _CALLOUTS) == ["A Site"]
    assert first_duel_spot(rounds, _ZONES, _CALLOUTS)["model_n"] > 0
    assert operator_first_spot(rounds, _ZONES, _CALLOUTS)["model_n"] > 0
    fallback = first_duel_spot(_fixture(alpha_train_rounds=4), _ZONES, _CALLOUTS)
    alpha = next(item for item in fallback["by_unit"] if item["team"] == "Alpha")
    assert alpha["model_k"] == alpha["base_k"]


def test_opening_timing_stats_use_defender_buckets() -> None:
    stats = opening_timing_stats(_fixture(), "Alpha", "testmap")
    assert stats["0_15"]["team_n"] == 6
    assert stats["15_30"]["team_n"] == 4
    assert stats["30_plus"]["team_n"] == 4
    assert stats["0_15"]["team_k"] == 0
    assert stats["0_15"]["league_n"] > 0


def test_utility_uses_first_approved_cast_and_falls_back_below_five() -> None:
    rounds = _fixture(alpha_train_rounds=4)
    assert _utility_spots([(rounds[0], "Alpha")], _CALLOUTS) == [
        ("alpha_1", "killjoy", "turret", "A Site")
    ]
    result = utility_spot(rounds, _ZONES, _CALLOUTS)
    alpha = next(item for item in result["by_unit"] if item["team"] == "Alpha")
    assert alpha["model_n"] > 0
    assert alpha["model_k"] == alpha["base_k"]


def test_buy_context_classification_and_pistol_rounds_are_skipped() -> None:
    rounds = _fixture(alpha_train_rounds=15, latest_rounds=15)
    by_game: dict[tuple[str, str], dict[int, dict[str, Any]]] = {}
    for row in rounds:
        by_game.setdefault(_game_key(row), {})[row["round_number"]] = row
    old_rounds = by_game[("alpha-series", "old1")]
    assert _buy_class(old_rounds[1], "Alpha") == "full"
    assert _buy_context(old_rounds[2], "Alpha", by_game) == (False, "full")
    assert _round_number(old_rounds[1]) == 1
    result = next_buy(rounds)
    alpha = next(item for item in result["by_unit"] if item["team"] == "Alpha")
    assert alpha["model_n"] == 13
    assert alpha["base_n"] == 13
    fallback_rounds = _fixture(alpha_train_rounds=4)
    for row in fallback_rounds:
        if row["series_id"] == "gamma-series":
            row["winner_side"] = "attacker"
    fallback = next_buy(fallback_rounds)
    fallback_alpha = next(item for item in fallback["by_unit"] if item["team"] == "Alpha")
    assert fallback_alpha["model_n"] == 3
    assert fallback_alpha["model_k"] == fallback_alpha["base_k"]
    old_rounds[1]["winner_side"] = None
    assert _buy_context(old_rounds[2], "Alpha", by_game) is None


def test_retake_delay_median_mae_and_bootstrap_are_reproducible() -> None:
    rounds = _fixture()
    assert _retake_delay(rounds[0], "Alpha") == 10
    result = retake_timing(rounds)
    alpha = next(item for item in result["by_unit"] if item["team"] == "Alpha")
    assert alpha["model_sum"] / alpha["model_n"] == 3.75
    assert alpha["base_sum"] / alpha["base_n"] == 6.25
    assert alpha["model_n"] == 4
    fallback = retake_timing(_fixture(alpha_train_rounds=4))
    fallback_alpha = next(item for item in fallback["by_unit"] if item["team"] == "Alpha")
    assert fallback_alpha["model_sum"] == fallback_alpha["base_sum"]
    scores = [
        {"model_sum": 2.0, "model_n": 1, "base_sum": 4.0, "base_n": 1},
        {"model_sum": 8.0, "model_n": 2, "base_sum": 2.0, "base_n": 2},
    ]
    assert _mae_summary(scores) == _mae_summary(scores)


def test_weak_situation_selects_train_supported_situations_and_counts_negative_gap() -> None:
    rounds = _fixture()
    result = weak_situation(rounds)
    alpha = next(item for item in result["by_unit"] if item["team"] == "Alpha")
    assert alpha["model_n"] == 4
    assert alpha["model_k"] == 0
    assert alpha["base_n"] >= 8
    assert result["negative_gap_n"] > 0
    assert result["negative_gap_k"] > 0
    assert _situation_records(rounds[0], "Alpha")["defender:opening:lost"] is False
    below_minimum = weak_situation(_fixture(alpha_train_rounds=7))
    below_alpha = next(item for item in below_minimum["by_unit"] if item["team"] == "Alpha")
    assert below_alpha["model_n"] == below_alpha["base_n"] == 0
    invalid_winner = dict(rounds[0], winner_side=None)
    assert _situation_records(invalid_winner, "Alpha") == {}


def test_percentiles_pooled_rates_and_candidate_collection() -> None:
    assert _percentile([], 0.5) is None
    assert _percentile([4.0, 0.0], 0.25) == 1.0
    score_rows = [
        {"model_k": 1, "model_n": 2, "base_k": 0, "base_n": 2},
        {"model_k": 0, "model_n": 1, "base_k": 1, "base_n": 1},
    ]
    assert _pooled_rate_summary(score_rows) == _pooled_rate_summary(score_rows)
    result = evaluate_all(_fixture(), _ZONES, _CALLOUTS)
    assert set(result) == {"a20", "a40", "b", "bop", "c", "d", "e", "f"}
    assert all("units" in candidate for candidate in result.values())


def test_league_reference_ignores_series_after_the_test_series() -> None:
    rounds = _fixture()
    for row in rounds:
        row["scheduled_start"] = "2026-01-01" if row["series_id"] == "alpha-series" else "2025-12-01"
    rounds.extend(
        _round(
            series="future-series",
            game="future1",
            number=index,
            buy_end=500 + index,
            defender="Future",
            attacker="Other",
            team_x=950,
        )
        for index in range(1, 11)
    )
    for row in rounds:
        if row["series_id"] == "future-series":
            row["scheduled_start"] = "2026-02-01"

    alpha = next(unit for unit in _make_units(rounds) if unit.team == "Alpha")

    assert alpha.test_game == ("alpha-series", "new2")
    assert {
        row["series_id"]
        for row, team in alpha.league
        if _team_sides(row).get(team) == "defender"
    } == {"gamma-series"}


def test_holdout_groups_team_name_changes_by_grid_id() -> None:
    rounds = _fixture()
    for row in rounds:
        if row["series_id"] != "alpha-series":
            continue
        for player in row["players"].values():
            if player["team_name"] == "Alpha":
                player["team_id"] = "stable-alpha"
                player["team_name"] = "Old Alpha" if row["game_id"] == "old1" else "New Alpha"

    alpha = next(unit for unit in _make_units(rounds) if unit.team == "stable-alpha")

    assert len(alpha.train) == 10
    assert len(alpha.test) == 4
    assert all(
        player["team_name"] != "Alpha"
        for player in alpha.test[0]["players"].values()
        if player.get("team_id") == "stable-alpha"
    )


def test_cluster_bootstrap_resamples_series_and_is_reproducible() -> None:
    scores = [
        {"model_k": 1, "model_n": 1, "base_k": 0, "base_n": 1, "series_id": "dominant"}
        for _ in range(10)
    ] + [
        {"model_k": 0, "model_n": 1, "base_k": 1, "base_n": 1, "series_id": "small"}
    ]

    first = _pooled_rate_summary(scores)
    second = _pooled_rate_summary(scores)
    unit_bootstrap = _pooled_rate_summary(
        [{key: value for key, value in score.items() if key != "series_id"} for score in scores]
    )

    assert first == second
    assert first["diff_hi"] - first["diff_lo"] > unit_bootstrap["diff_hi"] - unit_bootstrap["diff_lo"]


def test_public_unit_scores_strip_internal_series_cluster_keys() -> None:
    assert _public_unit_scores([{"team": "Alpha", "series_id": "fake-series", "model_n": 4}]) == [
        {"team": "Alpha", "model_n": 4}
    ]