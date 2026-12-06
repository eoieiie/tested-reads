"""Evaluate additional site, utility, and execution signals on game holdouts."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from pipeline.candidates import (
    _Unit,
    _alive,
    _make_units,
    _plant_site,
    _pooled_rate_summary,
    _public_unit_scores,
    _resolve_winners,
    _round_number,
    _sample_position,
    _team_sides,
    _top,
    _utility_spots,
)
from pipeline.metrics import economy_class
from pipeline.team_names import team_id as team_identity
from pipeline.zones import spot_of, zone_of

_FEATURES = ("p_att", "p_def", "p_util", "s", "q", "x")
_BUY_CLASSES = ("eco", "force", "full", "bonus")
_MIN_TRAIN = {"p_att": 2, "p_def": 2, "p_util": 2, "s": 5, "q": 4, "x": 8}
_SAMPLES = (("t10", 10), ("t15", 15), ("t20", 20), ("t30", 30), ("t40", 40))


def _game_rounds(rounds: list[dict[str, Any]]) -> dict[tuple[str, str], dict[int, dict[str, Any]]]:
    """Index chronologically resolved rounds by game and round number."""
    result: defaultdict[tuple[str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    for row in _resolve_winners(rounds):
        number = _round_number(row)
        if number is not None:
            game = (
                str(row.get("series_id", "")),
                str(row.get("game_id", row.get("game_index", ""))),
            )
            result[game][number] = row
    return result


def _buy_types(
    rounds: list[dict[str, Any]],
) -> dict[str, dict[tuple[str, str, int], str]]:
    """Classify every team's buy, overriding eligible round-three/fifteen buys."""
    result: defaultdict[str, dict[tuple[str, str, int], str]] = defaultdict(dict)
    for game, game_rounds in _game_rounds(rounds).items():
        for number, row in game_rounds.items():
            for team, side in _team_sides(row).items():
                buy = economy_class(row, side)
                if buy is None:
                    continue
                if number in {3, 15} and buy != "full":
                    previous_wins = True
                    for previous_number in (number - 2, number - 1):
                        previous = game_rounds.get(previous_number)
                        previous_side = _team_sides(previous).get(team) if previous else None
                        if (
                            previous is None
                            or previous_side is None
                            or previous.get("winner_side") != previous_side
                        ):
                            previous_wins = False
                            break
                    if previous_wins:
                        result[team][(*game, number)] = "bonus"
                        continue
                result[team][(*game, number)] = buy
    return dict(result)


def _stack_site(
    row: dict[str, Any],
    team: str,
    zones: dict[str, dict[str, Any]],
    *,
    side: str,
    label: str,
    ignore_mid: bool = False,
) -> str | None:
    """Find the most occupied site, splitting midpoint players evenly."""
    zone_data = zones.get(str(row.get("map", "")).lower(), {})
    sites = zone_data.get("sites", []) if isinstance(zone_data, dict) else []
    letters = sorted(
        str(site["letter"])
        for site in sites
        if isinstance(site, dict) and site.get("letter")
    )
    if not letters:
        return None
    counts: Counter[str] = Counter({letter: 0 for letter in letters})
    players = row.get("players", {})
    if not isinstance(players, dict):
        return None
    offset = int(label[1:])
    seen = False
    for player_id, player in players.items():
        if (
            not isinstance(player, dict)
            or team_identity(player) != team
            or player.get("side") != side
            or not _alive(row, str(player_id), offset)
        ):
            continue
        position = _sample_position(row, str(player_id), label)
        if position is None:
            continue
        site = zone_of(position, sites)
        if ignore_mid and site.startswith("Mid ("):
            continue
        seen = True
        if site.startswith("Mid (") and site.endswith(")"):
            band = site[5:-1].split("–")
            if len(band) == 2:
                counts[band[0]] += 0.5
                counts[band[1]] += 0.5
        elif site in counts:
            counts[site] += 1
    return min(counts, key=lambda site: (-counts[site], site)) if seen else None


def _attack_site(
    row: dict[str, Any], team: str, zones: dict[str, dict[str, Any]]
) -> str | None:
    """Use a plant site, else the most occupied non-mid site at t40."""
    zone_data = zones.get(str(row.get("map", "")).lower(), {})
    sites = zone_data.get("sites", []) if isinstance(zone_data, dict) else []
    planted = _plant_site(row.get("plant"), sites)
    if planted is not None:
        return planted
    return _stack_site(
        row, team, zones, side="attacker", label="t40", ignore_mid=True
    )


def _execution_class(
    row: dict[str, Any], team: str, zones: dict[str, dict[str, Any]]
) -> str:
    """Classify the earliest same-site group of two alive attackers by sample time."""
    for label, offset in _SAMPLES:
        zone_data = zones.get(str(row.get("map", "")).lower(), {})
        sites = zone_data.get("sites", []) if isinstance(zone_data, dict) else []
        if not sites:
            continue
        players = row.get("players", {})
        positions: Counter[str] = Counter()
        samples = row.get("samples", {})
        time_samples = samples.get(label, {}) if isinstance(samples, dict) else {}
        if not isinstance(players, dict) or not isinstance(time_samples, dict):
            continue
        for player_id, player in players.items():
            if (
                isinstance(player, dict)
                and team_identity(player) == team
                and player.get("side") == "attacker"
                and _alive(row, str(player_id), offset)
            ):
                position = _sample_position(row, str(player_id), label)
                if position is None:
                    continue
                site = zone_of(position, sites)
                if site in {str(entry.get("letter")) for entry in sites if isinstance(entry, dict)}:
                    positions[site] += 1
        if positions and max(positions.values()) >= 2:
            return "fast" if offset <= 20 else "mid"
    return "slow"


def _feature_observations(
    feature: str,
    observations: list[tuple[dict[str, Any], str]],
    zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    buy_types: dict[str, dict[tuple[str, str, int], str]],
) -> list[tuple[Any, Any, Any]]:
    """Return (model key, league key, observed label) values for a signal."""
    result: list[tuple[Any, Any, Any]] = []
    for row, team in observations:
        number = _round_number(row)
        pistol = number in {1, 13}
        sides = _team_sides(row)
        side = sides.get(team)
        map_name = str(row.get("map", "")).lower()
        zone_data = zones.get(map_name, {})
        sites = zone_data.get("sites", []) if isinstance(zone_data, dict) else []
        if feature == "p_att" and pistol and side == "attacker":
            site = _plant_site(row.get("plant"), sites)
            if site is not None:
                result.append(("site", "site", site))
        elif feature == "p_def" and pistol and side == "defender":
            site = _stack_site(row, team, zones, side="defender", label="t20")
            if site is not None:
                result.append(("site", "site", site))
        elif feature == "p_util" and pistol and side == "defender":
            for player_id, agent, ability, spot in _utility_spots([(row, team)], callouts):
                result.append(((player_id, ability), (agent, ability), spot))
        elif feature == "s" and side == "attacker":
            site = _attack_site(row, team, zones)
            game = (
                str(row.get("series_id", "")),
                str(row.get("game_id", row.get("game_index", ""))),
            )
            buy_class = buy_types.get(team, {}).get((*game, number)) if number else None
            if site is not None and buy_class is not None:
                result.append(((buy_class,), (buy_class,), site))
        elif feature == "q" and side == "attacker" and row.get("plant") is not None:
            site = _plant_site(row.get("plant"), sites)
            players = row.get("players", {})
            map_callouts = callouts.get(map_name, {})
            if site is None or not isinstance(players, dict) or not map_callouts.get("callouts"):
                continue
            for player_id, player in players.items():
                if (
                    not isinstance(player, dict)
                    or team_identity(player) != team
                    or player.get("side") != "attacker"
                ):
                    continue
                postplant_offset = row.get("plant_t", 0)
                if not isinstance(postplant_offset, (int, float)):
                    continue
                postplant_offset += 10
                position = _sample_position(row, str(player_id), "p10")
                if position is None or not _alive(row, str(player_id), postplant_offset):
                    continue
                agent = str(player.get("agent") or "unknown").lower()
                spot = spot_of(position, map_callouts)
                result.append(((str(player_id), agent, site), (agent, site), spot))
        elif feature == "x" and side == "attacker":
            result.append(("class", "class", _execution_class(row, team, zones)))
    return result


def _score(
    feature: str,
    unit: _Unit,
    model_team: str,
    train: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    buy_types: dict[str, dict[tuple[str, str, int], str]],
) -> dict[str, Any]:
    """Score one real or alternate-team prediction on a held-out unit."""
    train_rows = [(row, model_team) for row in train]
    league_rows = unit.league
    test_rows = [(row, unit.team) for row in unit.test]
    train_observations = _feature_observations(
        feature, train_rows, zones, callouts, buy_types
    )
    league_observations = _feature_observations(
        feature, league_rows, zones, callouts, buy_types
    )
    test_observations = _feature_observations(
        feature, test_rows, zones, callouts, buy_types
    )
    model_counts: defaultdict[Any, Counter[Any]] = defaultdict(Counter)
    league_counts: defaultdict[Any, Counter[Any]] = defaultdict(Counter)
    for model_key, league_key, label in train_observations:
        prediction_key = (
            league_key
            if model_team != unit.team and feature in {"p_util", "q"}
            else model_key
        )
        model_counts[prediction_key][label] += 1
    for _model_key, league_key, label in league_observations:
        league_counts[league_key][label] += 1
    model_k = model_n = base_k = base_n = 0
    by_class: defaultdict[str, dict[str, int]] = defaultdict(
        lambda: {"model_k": 0, "model_n": 0, "base_k": 0, "base_n": 0}
    )
    for model_key, league_key, actual in test_observations:
        prediction_key = (
            league_key
            if model_team != unit.team and feature in {"p_util", "q"}
            else model_key
        )
        model_prediction = _top(model_counts[prediction_key])
        base_prediction = _top(league_counts[league_key])
        if (
            sum(model_counts[prediction_key].values()) < _MIN_TRAIN[feature]
            or not base_prediction
        ):
            continue
        model_hit = model_prediction[0] == actual
        base_hit = base_prediction[0] == actual
        model_k += model_hit
        model_n += 1
        base_k += base_hit
        base_n += 1
        if feature == "s":
            buy_class = str(model_key[0])
            values = by_class[buy_class]
            values["baseline_n"] = sum(league_counts[(buy_class,)].values())
            values["model_k"] += model_hit
            values["model_n"] += 1
            values["base_k"] += base_hit
            values["base_n"] += 1
    return {
        "team": unit.team,
        "map": unit.map_name,
        "series_id": unit.test_game[0],
        "model_k": model_k,
        "model_n": model_n,
        "base_k": base_k,
        "base_n": base_n,
        "baseline_n": len(league_observations),
        "by_class": dict(by_class),
    }


def _summary(scores: list[dict[str, Any]]) -> dict[str, Any]:
    """Pool held-out hits and series-cluster bootstrap intervals."""
    pooled = _pooled_rate_summary(scores)
    pooled["by_unit"] = _public_unit_scores(scores)
    return pooled


def evaluate_candidates2(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    *,
    _units: list[_Unit] | None = None,
) -> dict[str, dict[str, Any]]:
    """Evaluate the six new candidate signals over latest-game holdouts."""
    resolved = _resolve_winners(rounds)
    units = _units if _units is not None else _make_units(resolved)
    buy_types = _buy_types(resolved)
    scores_by_feature: dict[str, list[dict[str, Any]]] = {
        feature: [] for feature in _FEATURES
    }
    class_scores: defaultdict[str, defaultdict[str, list[dict[str, Any]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for unit in units:
        for feature in _FEATURES:
            score = _score(
                feature,
                unit,
                unit.team,
                unit.train,
                zones,
                callouts,
                buy_types,
            )
            scores_by_feature[feature].append(score)
            for buy_class in _BUY_CLASSES:
                counts = score["by_class"].get(
                    buy_class,
                    {
                        "model_k": 0,
                        "model_n": 0,
                        "base_k": 0,
                        "base_n": 0,
                        "baseline_n": 0,
                    },
                )
                class_scores[feature][buy_class].append(
                    {
                        **counts,
                        "team": unit.team,
                        "map": unit.map_name,
                        "series_id": unit.test_game[0],
                        "baseline_n": counts.get("baseline_n", 0),
                    }
                )
    results = {feature: _summary(scores) for feature, scores in scores_by_feature.items()}
    results["s"]["classes"] = {
        buy_class: _summary(class_scores["s"][buy_class])
        for buy_class in _BUY_CLASSES
    }
    return results