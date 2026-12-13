"""Evaluate candidate scouting recommendations on latest-game holdouts."""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from statistics import median
from typing import Any

from pipeline.chronology import game_order, game_precedes_test, parse_scheduled_start
from pipeline.history import select_team_history, validate_history
from pipeline.metrics import economy_class
from pipeline.team_names import team_id as team_identity
from pipeline.zones import spot_of, zone_of

_UTILITY_ABILITIES = {
    "trapwire", "spycam", "alarmbot", "nanoswarm", "turret", "razorvine",
    "shear", "arc-rose", "sonic-sensor", "gravnet", "trademark",
    "recon-bolt", "owl-drone", "haunt", "prowler", "zero-point",
    "stealth-drone",
}
MIN_WEAK_SITUATION_ROUNDS = 8


@dataclass
class _Unit:
    """One team-map split with team-perspective train, test, and league rounds."""

    team: str
    map_name: str
    test_game: tuple[str, str]
    train: list[dict[str, Any]]
    test: list[dict[str, Any]]
    league: list[tuple[dict[str, Any], str]]
    league_before_test: list[tuple[dict[str, Any], str]] | None = None


def _game_key(round_data: dict[str, Any]) -> tuple[str, str]:
    """Return a stable game identity for an extracted round."""
    game = round_data.get("game_id", round_data.get("game_index", ""))
    return str(round_data.get("series_id", "")), str(game)


def _team_sides(round_data: dict[str, Any]) -> dict[str, str]:
    """Map each represented team to its side in a round."""
    players = round_data.get("players", {})
    if not isinstance(players, dict):
        return {}
    result: dict[str, str] = {}
    for player in players.values():
        if not isinstance(player, dict):
            continue
        team, side = team_identity(player), player.get("side")
        if team and side in {"attacker", "defender"}:
            result[team] = side
    return result


def _resolve_winners(rounds: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Infer missing outcomes from adjacent score snapshots or round-end events."""
    resolved = list(rounds)
    games: defaultdict[tuple[str, str], list[int]] = defaultdict(list)
    for index, round_data in enumerate(rounds):
        games[_game_key(round_data)].append(index)
    for indices in games.values():
        by_number = {
            rounds[index].get("round_number"): index
            for index in indices
            if isinstance(rounds[index].get("round_number"), int)
        }
        for index in indices:
            round_data = rounds[index]
            if round_data.get("winner_side") in {"attacker", "defender"}:
                continue
            winner_side = None
            number = round_data.get("round_number")
            next_index = by_number.get(number + 1) if isinstance(number, int) else None
            if next_index is not None:
                next_round = rounds[next_index]
                current_sides = _team_sides(round_data)
                next_sides = _team_sides(next_round)
                current_score = round_data.get("score_before", {})
                next_score = next_round.get("score_before", {})
                if isinstance(current_score, dict) and isinstance(next_score, dict):
                    before = {
                        team: current_score[side]
                        for team, side in current_sides.items()
                        if side in current_score and isinstance(current_score[side], (int, float))
                    }
                    after = {
                        team: next_score[side]
                        for team, side in next_sides.items()
                        if side in next_score and isinstance(next_score[side], (int, float))
                    }
                    deltas = {
                        team: after[team] - score
                        for team, score in before.items()
                        if team in after
                    }
                    winners = [team for team, delta in deltas.items() if delta == 1]
                    if len(deltas) == 2 and len(winners) == 1 and sorted(deltas.values()) == [0, 1]:
                        winner_side = current_sides.get(winners[0])
            if winner_side is None:
                if round_data.get("defuse_t") is not None:
                    winner_side = "defender"
                elif round_data.get("explode_t") is not None:
                    winner_side = "attacker"
            if winner_side in {"attacker", "defender"}:
                resolved[index] = {**round_data, "winner_side": winner_side}
    return resolved


def _make_units(
    rounds: list[dict[str, Any]], *, history: str | None = None
) -> list[_Unit]:
    """Build latest-game team-map holdouts and exclude all held-out games."""
    if history is not None:
        history = validate_history(history)
    rounds = _resolve_winners(rounds)
    rows_by_map: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    team_games: defaultdict[tuple[str, str], defaultdict[tuple[str, str], list[dict[str, Any]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    game_orders: dict[tuple[str, str], tuple[int, int, str]] = {}
    series_starts: dict[str, Any] = {}
    for round_data in rounds:
        map_name = str(round_data.get("map", "")).lower()
        if not map_name:
            continue
        rows_by_map[map_name].append(round_data)
        game_key = _game_key(round_data)
        series_id = game_key[0]
        scheduled_start = parse_scheduled_start(round_data.get("scheduled_start"))
        if scheduled_start is not None:
            previous_start = series_starts.get(series_id)
            if previous_start is None or scheduled_start < previous_start:
                series_starts[series_id] = scheduled_start
        game_orders[game_key] = min(
            game_orders.get(game_key, game_order(round_data)), game_order(round_data)
        )
        event = str(round_data.get("event", ""))
        if history == "na2026" and not (
            event.startswith("Game Changers NA - ") and "2026" in event
        ):
            continue
        for team in _team_sides(round_data):
            group_key = (team, map_name)
            team_games[group_key][game_key].append(round_data)

    test_games: dict[tuple[str, str], tuple[str, str]] = {}
    excluded: defaultdict[str, set[tuple[str, str]]] = defaultdict(set)
    for (team, map_name), games in team_games.items():
        if len(games) < 2:
            continue
        selected = max(
            games,
            key=lambda game: (
                series_starts.get(game[0]) is not None,
                series_starts.get(game[0]) or parse_scheduled_start("1970-01-01T00:00:00Z"),
                game[0],
                game_orders.get(game, (1, 0, game[1])),
                game,
            ),
        )
        test_games[(team, map_name)] = selected
        excluded[map_name].add(selected)

    units: list[_Unit] = []
    for (team, map_name), test_game in sorted(test_games.items()):
        games = team_games[(team, map_name)]

        def precedes(game: tuple[str, str]) -> bool:
            """Return whether a game is strictly earlier than this unit's test game."""
            return game_precedes_test(game, test_game, series_starts, game_orders)

        if history is None:
            train = [
                row
                for key, game_rows in games.items()
                if key != test_game and precedes(key)
                for row in game_rows
            ]
        else:
            test_start = series_starts.get(test_game[0])
            if test_start is None:
                train = []
            else:
                selected_history = {
                    str(row.get("series_id", ""))
                    for row in select_team_history(
                        rounds, team, test_start.isoformat(), history
                    )
                }
                train = [
                    row
                    for key, game_rows in games.items()
                    if key[0] in selected_history and key != test_game and precedes(key)
                    for row in game_rows
                ]
        test = list(games[test_game])
        league: list[tuple[dict[str, Any], str]] = []
        league_before_test: list[tuple[dict[str, Any], str]] = []
        for row in rows_by_map[map_name]:
            row_game = _game_key(row)
            if history is None:
                if not precedes(row_game):
                    continue
            else:
                row_start = series_starts.get(row_game[0])
                test_start = series_starts.get(test_game[0])
                if row_start is None or test_start is None or row_start >= test_start:
                    continue
            others = [(row, other_team) for other_team in _team_sides(row) if other_team != team]
            league_before_test.extend(others)
            if history is not None or row_game not in excluded[map_name]:
                league.extend(others)
        units.append(
            _Unit(team, map_name, test_game, train, test, league, league_before_test)
        )
    return units


def _top(counts: Counter[str], limit: int = 1) -> list[str]:
    """Return the most frequent labels, with alphabetical tie breaking."""
    return sorted(counts, key=lambda label: (-counts[label], label))[:limit]


def _percentile(values: list[float], probability: float) -> float | None:
    """Interpolate a percentile from sorted or unsorted values."""
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * probability
    lower = math.floor(index)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)


def _pooled_rate_summary(
    scores: list[dict[str, Any]],
    *,
    unit_count: int | None = None,
) -> dict[str, Any]:
    """Pool hit counts and bootstrap the difference of rates by unit."""
    model_k = sum(int(item["model_k"]) for item in scores)
    model_n = sum(int(item["model_n"]) for item in scores)
    base_k = sum(int(item["base_k"]) for item in scores)
    base_n = sum(int(item["base_n"]) for item in scores)
    model_rate = model_k / model_n if model_n else None
    base_rate = base_k / base_n if base_n else None
    difference = model_rate - base_rate if model_rate is not None and base_rate is not None else None
    samples: list[float] = []
    if scores and difference is not None:
        rng = random.Random(7)
        clusters: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
        for index, item in enumerate(scores):
            clusters[str(item.get("series_id", f"unit-{index}"))].append(item)
        series_scores = list(clusters.values())
        for _ in range(1_000):
            selected = [
                item
                for _ in series_scores
                for item in series_scores[rng.randrange(len(series_scores))]
            ]
            sampled_model_n = sum(int(item["model_n"]) for item in selected)
            sampled_base_n = sum(int(item["base_n"]) for item in selected)
            if not sampled_model_n or not sampled_base_n:
                continue
            sampled_model = sum(int(item["model_k"]) for item in selected) / sampled_model_n
            sampled_base = sum(int(item["base_k"]) for item in selected) / sampled_base_n
            samples.append(sampled_model - sampled_base)
    return {
        "model_k": model_k,
        "model_n": model_n,
        "base_k": base_k,
        "base_n": base_n,
        "model_rate": model_rate,
        "base_rate": base_rate,
        "diff": difference,
        "diff_lo": _percentile(samples, 0.025),
        "diff_hi": _percentile(samples, 0.975),
        "units": len(scores) if unit_count is None else unit_count,
    }


def _mae_summary(scores: list[dict[str, Any]]) -> dict[str, Any]:
    """Pool absolute errors and bootstrap model-minus-baseline MAE by unit."""
    model_sum = sum(float(item["model_sum"]) for item in scores)
    base_sum = sum(float(item["base_sum"]) for item in scores)
    model_n = sum(int(item["model_n"]) for item in scores)
    base_n = sum(int(item["base_n"]) for item in scores)
    model_mae = model_sum / model_n if model_n else None
    base_mae = base_sum / base_n if base_n else None
    difference = model_mae - base_mae if model_mae is not None and base_mae is not None else None
    samples: list[float] = []
    if scores and difference is not None:
        rng = random.Random(7)
        clusters: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
        for index, item in enumerate(scores):
            clusters[str(item.get("series_id", f"unit-{index}"))].append(item)
        series_scores = list(clusters.values())
        for _ in range(1_000):
            selected = [
                item
                for _ in series_scores
                for item in series_scores[rng.randrange(len(series_scores))]
            ]
            sampled_model_n = sum(int(item["model_n"]) for item in selected)
            sampled_base_n = sum(int(item["base_n"]) for item in selected)
            if not sampled_model_n or not sampled_base_n:
                continue
            sampled_model = sum(float(item["model_sum"]) for item in selected) / sampled_model_n
            sampled_base = sum(float(item["base_sum"]) for item in selected) / sampled_base_n
            samples.append(sampled_model - sampled_base)
    return {
        "model_mae": model_mae,
        "base_mae": base_mae,
        "model_n": model_n,
        "base_n": base_n,
        "n": model_n,
        "diff": difference,
        "diff_lo": _percentile(samples, 0.025),
        "diff_hi": _percentile(samples, 0.975),
        "units": len(scores),
    }


def _unit_counts(
    unit: _Unit,
    model_k: int,
    model_n: int,
    base_k: int,
    base_n: int,
    baseline_n: int = 0,
) -> dict[str, Any]:
    """Return aggregate-only scores for one team-map unit."""
    return {
        "team": unit.team,
        "map": unit.map_name,
        "model_k": model_k,
        "model_n": model_n,
        "base_k": base_k,
        "base_n": base_n,
        "baseline_n": baseline_n,
        "series_id": unit.test_game[0],
    }


def _public_unit_scores(scores: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove internal cluster identifiers from aggregate unit results."""
    return [
        {key: value for key, value in score.items() if key != "series_id"}
        for score in scores
    ]


def _alive(round_data: dict[str, Any], player_id: str, offset: int) -> bool:
    """Return whether a player is alive at a sample offset."""
    deaths = round_data.get("deaths", {})
    death_time = deaths.get(player_id) if isinstance(deaths, dict) else None
    return not isinstance(death_time, (int, float)) or death_time > offset


def _sample_position(round_data: dict[str, Any], player_id: str, label: str) -> tuple[float, float] | None:
    """Return a numeric sampled player position."""
    samples = round_data.get("samples", {})
    positions = samples.get(label, {}) if isinstance(samples, dict) else {}
    position = positions.get(player_id) if isinstance(positions, dict) else None
    if (
        isinstance(position, (list, tuple))
        and len(position) >= 2
        and isinstance(position[0], (int, float))
        and isinstance(position[1], (int, float))
    ):
        return float(position[0]), float(position[1])
    return None


def _site_counts(
    observations: list[tuple[dict[str, Any], str]],
    zones: dict[str, dict[str, Any]],
    label: str,
) -> tuple[Counter[str], int]:
    """Sum alive defender site occupancy, splitting each Mid band evenly."""
    counts: Counter[str] = Counter()
    round_count = 0
    offset = int(label[1:])
    for round_data, team in observations:
        players = round_data.get("players", {})
        if not isinstance(players, dict):
            continue
        zone_data = zones.get(str(round_data.get("map", "")).lower())
        sites = zone_data.get("sites", []) if isinstance(zone_data, dict) else []
        letters = [str(site["letter"]) for site in sites if isinstance(site, dict) and site.get("letter")]
        if not letters:
            continue
        round_count += 1
        for player_id, player in players.items():
            if (
                not isinstance(player, dict)
                or team_identity(player) != team
                or player.get("side") != "defender"
                or not _alive(round_data, str(player_id), offset)
            ):
                continue
            position = _sample_position(round_data, str(player_id), label)
            if position is None:
                continue
            zone = zone_of(position, sites)
            if zone.startswith("Mid (") and zone.endswith(")"):
                band = zone[5:-1].split("–")
                if len(band) == 2:
                    counts[band[0]] += 0.5
                    counts[band[1]] += 0.5
            elif zone in letters:
                counts[zone] += 1
        for letter in letters:
            counts.setdefault(letter, 0)
    return counts, round_count


def _thin_prediction(
    observations: list[tuple[dict[str, Any], str]], zones: dict[str, dict[str, Any]], label: str
) -> str | None:
    """Find the site with the lowest average defender occupancy."""
    totals, round_count = _site_counts(observations, zones, label)
    if not round_count or not totals:
        return None
    return min(totals, key=lambda site: (totals[site] / round_count, site))


def thin_site(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    label: str,
    *,
    _units: list[_Unit] | None = None,
) -> dict[str, Any]:
    """Evaluate the team-specific thinnest defensive site at t20 or t40."""
    if label not in {"t20", "t40"}:
        raise ValueError("label must be t20 or t40")
    units = _units if _units is not None else _make_units(rounds)
    scores: list[dict[str, Any]] = []
    for unit in units:
        train = [(row, unit.team) for row in unit.train if _team_sides(row).get(unit.team) == "defender"]
        test = [(row, unit.team) for row in unit.test if _team_sides(row).get(unit.team) == "defender"]
        league = [(row, team) for row, team in unit.league if _team_sides(row).get(team) == "defender"]
        base_prediction = _thin_prediction(league, zones, label)
        _, baseline_n = _site_counts(league, zones, label)
        model_prediction = _thin_prediction(train, zones, label) or base_prediction
        model_k = model_n = base_k = base_n = 0
        if model_prediction is not None and base_prediction is not None:
            for row, team in test:
                counts, _ = _site_counts([(row, team)], zones, label)
                if not counts:
                    continue
                actual = min(counts, key=lambda site: (counts[site], site))
                model_k += model_prediction == actual
                base_k += base_prediction == actual
                model_n += 1
                base_n += 1
        scores.append(_unit_counts(unit, model_k, model_n, base_k, base_n, baseline_n))
    return {**_pooled_rate_summary(scores), "by_unit": _public_unit_scores(scores)}


def _plant_site(plant: Any, sites: list[dict[str, Any]]) -> str | None:
    """Return the nearest named site for a valid plant coordinate."""
    if not isinstance(plant, (list, tuple)) or len(plant) < 2:
        return None
    if not all(isinstance(value, (int, float)) for value in plant[:2]):
        return None
    valid = [site for site in sites if isinstance(site, dict) and "letter" in site]
    if not valid:
        return None
    nearest = min(
        valid,
        key=lambda site: (
            (plant[0] - site["x"]) ** 2 + (plant[1] - site["y"]) ** 2,
            str(site["letter"]),
        ),
    )
    return str(nearest["letter"])


def site_attack_stats(
    rounds: list[dict[str, Any]], zones: dict[str, dict[str, Any]], team: str, map: str
) -> dict[str, dict[str, int]]:
    """Count attacker wins by plant site against a team and other defenders."""
    rounds = _resolve_winners(rounds)
    map_name = map.lower()
    zone_data = zones.get(map_name, {})
    sites = zone_data.get("sites", []) if isinstance(zone_data, dict) else []
    site_letters = sorted(str(site["letter"]) for site in sites if isinstance(site, dict) and site.get("letter"))
    counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for round_data in rounds:
        if str(round_data.get("map", "")).lower() != map_name or round_data.get("plant") is None:
            continue
        site = _plant_site(round_data.get("plant"), sites)
        if site is None:
            continue
        sides = _team_sides(round_data)
        defending = next((name for name, side in sides.items() if side == "defender"), None)
        if defending is None or round_data.get("winner_side") not in {"attacker", "defender"}:
            continue
        label = "team" if defending == team else "league"
        counts[site][f"{label}_n"] += 1
        counts[site][f"{label}_k"] += round_data.get("winner_side") == "attacker"
    return {
        site: {
            "team_k": counts[site]["team_k"],
            "team_n": counts[site]["team_n"],
            "league_k": counts[site]["league_k"],
            "league_n": counts[site]["league_n"],
        }
        for site in site_letters
    }


def _first_duel(
    round_data: dict[str, Any], team: str, *, operator_only: bool = False
) -> tuple[dict[str, Any], str] | None:
    """Find the first enemy kill involving the team, optionally a holder."""
    players = round_data.get("players", {})
    kills = round_data.get("kills", [])
    if not isinstance(players, dict) or not isinstance(kills, list):
        return None
    ordered = sorted(
        (kill for kill in kills if isinstance(kill, dict) and isinstance(kill.get("t"), (int, float))),
        key=lambda kill: kill["t"],
    )
    for kill in ordered:
        killer_id, victim_id = str(kill.get("killer", "")), str(kill.get("victim", ""))
        killer, victim = players.get(killer_id), players.get(victim_id)
        if not isinstance(killer, dict) or not isinstance(victim, dict):
            continue
        killer_team, victim_team = team_identity(killer), team_identity(victim)
        if killer_team == victim_team or team not in {killer_team, victim_team}:
            continue
        team_id = killer_id if killer_team == team else victim_id
        team_player = killer if killer_team == team else victim
        if operator_only and not team_player.get("has_operator"):
            continue
        return kill, team_id
    return None


def _duel_spot(
    round_data: dict[str, Any],
    team: str,
    callouts: dict[str, dict[str, Any]],
    *,
    operator_only: bool = False,
) -> str | None:
    """Return the map callout at the team's first-duel position."""
    duel = _first_duel(round_data, team, operator_only=operator_only)
    if duel is None:
        return None
    kill, team_player_id = duel
    coordinate_key = "killer_xy" if str(kill.get("killer")) == team_player_id else "victim_xy"
    coordinates = kill.get(coordinate_key)
    map_callouts = callouts.get(str(round_data.get("map", "")).lower(), {})
    if (
        not isinstance(coordinates, (list, tuple))
        or len(coordinates) < 2
        or not isinstance(map_callouts, dict)
        or not map_callouts.get("callouts")
    ):
        return None
    return spot_of((coordinates[0], coordinates[1]), map_callouts)


def _duel_spots(
    observations: list[tuple[dict[str, Any], str]],
    callouts: dict[str, dict[str, Any]],
    *,
    operator_only: bool = False,
) -> list[str]:
    """Collect valid first-duel callouts for team-perspective observations."""
    result: list[str] = []
    for row, team in observations:
        spot = _duel_spot(row, team, callouts, operator_only=operator_only)
        if spot is not None:
            result.append(spot)
    return result


def _spot_candidate(
    rounds: list[dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    *,
    operator_only: bool,
    units: list[_Unit] | None = None,
) -> dict[str, Any]:
    """Evaluate two common defensive first-duel callouts."""
    units = units if units is not None else _make_units(rounds)
    scores: list[dict[str, Any]] = []
    for unit in units:
        train = [(row, unit.team) for row in unit.train if _team_sides(row).get(unit.team) == "defender"]
        test = [(row, unit.team) for row in unit.test if _team_sides(row).get(unit.team) == "defender"]
        league = [(row, team) for row, team in unit.league if _team_sides(row).get(team) == "defender"]
        league_spots = _duel_spots(league, callouts, operator_only=operator_only)
        base_prediction = set(_top(Counter(league_spots), 2))
        train_spots = _duel_spots(train, callouts, operator_only=operator_only)
        model_prediction = (
            set(_top(Counter(train_spots), 2)) if len(train_spots) >= 8 else set(base_prediction)
        )
        test_spots = _duel_spots(test, callouts, operator_only=operator_only)
        common_spots = [spot for spot in test_spots if base_prediction]
        model_k = sum(spot in model_prediction for spot in common_spots)
        base_k = sum(spot in base_prediction for spot in common_spots)
        scores.append(_unit_counts(unit, model_k, len(common_spots), base_k, len(common_spots)))
    return {**_pooled_rate_summary(scores), "by_unit": _public_unit_scores(scores)}


def first_duel_spot(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    *,
    _units: list[_Unit] | None = None,
) -> dict[str, Any]:
    """Evaluate the two most common defensive first-duel spots."""
    del zones
    return _spot_candidate(rounds, callouts, operator_only=False, units=_units)


def operator_first_spot(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    *,
    _units: list[_Unit] | None = None,
) -> dict[str, Any]:
    """Evaluate the two most common defensive Operator-holder duel spots."""
    del zones
    return _spot_candidate(rounds, callouts, operator_only=True, units=_units)


def opening_timing_stats(
    rounds: list[dict[str, Any]], team: str, map: str
) -> dict[str, dict[str, int]]:
    """Count defensive opening-duel wins by elapsed-time bucket."""
    map_name = map.lower()
    counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for round_data in rounds:
        if str(round_data.get("map", "")).lower() != map_name:
            continue
        sides = _team_sides(round_data)
        defender = next((name for name, side in sides.items() if side == "defender"), None)
        if defender is None:
            continue
        duel = _first_duel(round_data, defender)
        if duel is None:
            continue
        kill, team_player_id = duel
        when = float(kill["t"])
        if when < 0:
            continue
        bucket = "0_15" if when <= 15 else "15_30" if when <= 30 else "30_plus"
        label = "team" if defender == team else "league"
        won = str(kill.get("killer", "")) == team_player_id
        counts[bucket][f"{label}_n"] += 1
        counts[bucket][f"{label}_k"] += won
    return {
        bucket: {
            "team_k": counts[bucket]["team_k"],
            "team_n": counts[bucket]["team_n"],
            "league_k": counts[bucket]["league_k"],
            "league_n": counts[bucket]["league_n"],
        }
        for bucket in ("0_15", "15_30", "30_plus")
    }


def utility_cast_in_window(time: Any) -> bool:
    """Match the evaluation window, including casts before barriers drop."""
    return isinstance(time, (int, float)) and not time > 20


def _utility_spots(
    observations: list[tuple[dict[str, Any], str]],
    callouts: dict[str, dict[str, Any]],
) -> list[tuple[str, str, str, str]]:
    """Return player-agent-ability callout observations through t20."""
    observations_out: list[tuple[str, str, str, str]] = []
    for round_data, team in observations:
        players = round_data.get("players", {})
        casts = round_data.get("casts", [])
        if not isinstance(players, dict) or not isinstance(casts, list):
            continue
        earliest: dict[tuple[str, str], dict[str, Any]] = {}
        for cast in casts:
            if (
                not isinstance(cast, dict)
                or cast.get("ability") not in _UTILITY_ABILITIES
                or not utility_cast_in_window(cast.get("t"))
            ):
                continue
            player_id = str(cast.get("player", ""))
            player = players.get(player_id)
            if (
                not isinstance(player, dict)
                or team_identity(player) != team
                or player.get("side") != "defender"
            ):
                continue
            key = (player_id, str(cast["ability"]))
            if key not in earliest or cast["t"] < earliest[key]["t"]:
                earliest[key] = cast
        map_callouts = callouts.get(str(round_data.get("map", "")).lower(), {})
        if not isinstance(map_callouts, dict) or not map_callouts.get("callouts"):
            continue
        for (player_id, ability), cast in earliest.items():
            x, y = cast.get("x"), cast.get("y")
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                continue
            player = players[player_id]
            agent = str(player.get("agent") or "unknown").lower()
            observations_out.append((player_id, agent, ability, spot_of((x, y), map_callouts)))
    return observations_out


def utility_spot(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    *,
    _units: list[_Unit] | None = None,
) -> dict[str, Any]:
    """Evaluate per-player, per-ability defensive utility callouts."""
    del zones
    units = _units if _units is not None else _make_units(rounds)
    scores: list[dict[str, Any]] = []
    for unit in units:
        train_observations = [(row, unit.team) for row in unit.train]
        test_observations = [(row, unit.team) for row in unit.test]
        train = _utility_spots(train_observations, callouts)
        test = _utility_spots(test_observations, callouts)
        league = _utility_spots(unit.league, callouts)
        train_counts: defaultdict[tuple[str, str], Counter[str]] = defaultdict(Counter)
        league_counts: defaultdict[tuple[str, str], Counter[str]] = defaultdict(Counter)
        for player_id, _agent, ability, spot in train:
            train_counts[(player_id, ability)][spot] += 1
        for _player_id, agent, ability, spot in league:
            league_counts[(agent, ability)][spot] += 1
        model_k = model_n = base_k = base_n = 0
        for row in unit.test:
            players = row.get("players", {})
            if not isinstance(players, dict):
                continue
            row_observations = _utility_spots([(row, unit.team)], callouts)
            for player_id, agent, ability, spot in row_observations:
                base_prediction = _top(league_counts[(agent, ability)])
                if not base_prediction:
                    continue
                personal = train_counts[(player_id, ability)]
                model_prediction = _top(personal) if sum(personal.values()) >= 5 else base_prediction
                model_k += bool(model_prediction and spot == model_prediction[0])
                base_k += spot == base_prediction[0]
                model_n += 1
                base_n += 1
        scores.append(_unit_counts(unit, model_k, model_n, base_k, base_n, len(league)))
    return {**_pooled_rate_summary(scores), "by_unit": _public_unit_scores(scores)}


def _buy_class(round_data: dict[str, Any], team: str) -> str | None:
    """Classify a team’s mean loadout value in a round."""
    side = _team_sides(round_data).get(team)
    return economy_class(round_data, side) if side else None


def _round_number(round_data: dict[str, Any]) -> int | None:
    """Return a valid integer round number."""
    number = round_data.get("round_number")
    return int(number) if isinstance(number, int) and not isinstance(number, bool) else None


def _buy_context(
    round_data: dict[str, Any],
    team: str,
    rounds_by_game: dict[tuple[str, str], dict[int, dict[str, Any]]],
) -> tuple[bool, str] | None:
    """Return previous-round win status and buy class for a team."""
    number = _round_number(round_data)
    if number is None or number <= 1:
        return None
    previous = rounds_by_game.get(_game_key(round_data), {}).get(number - 1)
    if previous is None:
        return None
    previous_winner = previous.get("winner_side")
    if previous_winner not in {"attacker", "defender"}:
        return None
    previous_side = _team_sides(previous).get(team)
    previous_class = _buy_class(previous, team)
    if previous_side is None or previous_class is None:
        return None
    won_previous = previous_winner == previous_side
    return won_previous, previous_class


def next_buy(rounds: list[dict[str, Any]], *, _units: list[_Unit] | None = None) -> dict[str, Any]:
    """Evaluate team buy-class predictions from the previous round context."""
    rounds = _resolve_winners(rounds)
    units = _units if _units is not None else _make_units(rounds)
    rounds_by_game: defaultdict[tuple[str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    for row in rounds:
        number = _round_number(row)
        if number is not None:
            rounds_by_game[_game_key(row)][number] = row
    scores: list[dict[str, Any]] = []
    for unit in units:
        train_counts: defaultdict[tuple[bool, str], Counter[str]] = defaultdict(Counter)
        league_counts: defaultdict[tuple[bool, str], Counter[str]] = defaultdict(Counter)
        for row in unit.train:
            number = _round_number(row)
            if number in {1, 13}:
                continue
            context = _buy_context(row, unit.team, rounds_by_game)
            actual = _buy_class(row, unit.team)
            if context is not None and actual is not None:
                train_counts[context][actual] += 1
        for row, team in unit.league:
            number = _round_number(row)
            if number in {1, 13}:
                continue
            context = _buy_context(row, team, rounds_by_game)
            actual = _buy_class(row, team)
            if context is not None and actual is not None:
                league_counts[context][actual] += 1
        model_k = model_n = base_k = base_n = 0
        for row in unit.test:
            number = _round_number(row)
            if number in {1, 13}:
                continue
            context = _buy_context(row, unit.team, rounds_by_game)
            actual = _buy_class(row, unit.team)
            base_prediction = _top(league_counts[context]) if context is not None else []
            if context is None or actual is None or not base_prediction:
                continue
            personal = train_counts[context]
            model_prediction = _top(personal) if sum(personal.values()) >= 5 else base_prediction
            model_k += model_prediction[0] == actual
            base_k += base_prediction[0] == actual
            model_n += 1
            base_n += 1
        scores.append(_unit_counts(unit, model_k, model_n, base_k, base_n))
    return {**_pooled_rate_summary(scores), "by_unit": _public_unit_scores(scores)}


def _retake_delay(round_data: dict[str, Any], team: str) -> float | None:
    """Find the first post-plant kill involving a nearby defending player."""
    plant = round_data.get("plant")
    plant_time = round_data.get("plant_t")
    players = round_data.get("players", {})
    kills = round_data.get("kills", [])
    if (
        not isinstance(plant, (list, tuple))
        or len(plant) < 2
        or not all(isinstance(value, (int, float)) for value in plant[:2])
        or not isinstance(plant_time, (int, float))
        or not isinstance(players, dict)
        or not isinstance(kills, list)
    ):
        return None
    for kill in sorted(
        (item for item in kills if isinstance(item, dict) and isinstance(item.get("t"), (int, float))),
        key=lambda item: item["t"],
    ):
        if kill["t"] <= plant_time:
            continue
        nearby = False
        for participant, coordinate_key in (
            (str(kill.get("killer", "")), "killer_xy"),
            (str(kill.get("victim", "")), "victim_xy"),
        ):
            player = players.get(participant)
            coordinates = kill.get(coordinate_key)
            if (
                isinstance(player, dict)
                and team_identity(player) == team
                and player.get("side") == "defender"
                and isinstance(coordinates, (list, tuple))
                and len(coordinates) >= 2
                and math.hypot(coordinates[0] - plant[0], coordinates[1] - plant[1]) <= 2_000
            ):
                nearby = True
                break
        if nearby:
            return float(kill["t"] - plant_time)
    return None


def retake_timing(rounds: list[dict[str, Any]], *, _units: list[_Unit] | None = None) -> dict[str, Any]:
    """Evaluate team median retake contact delay using mean absolute error."""
    units = _units if _units is not None else _make_units(rounds)
    scores: list[dict[str, Any]] = []
    for unit in units:
        train_delays = [
            delay
            for row in unit.train
            if _team_sides(row).get(unit.team) == "defender"
            and (delay := _retake_delay(row, unit.team)) is not None
        ]
        league_delays = [
            delay
            for row, team in unit.league
            if _team_sides(row).get(team) == "defender"
            and (delay := _retake_delay(row, team)) is not None
        ]
        if not league_delays:
            scores.append({"team": unit.team, "map": unit.map_name, "model_sum": 0.0, "model_n": 0, "base_sum": 0.0, "base_n": 0, "series_id": unit.test_game[0]})
            continue
        base_prediction = float(median(league_delays))
        model_prediction = float(median(train_delays)) if len(train_delays) >= 5 else base_prediction
        test_delays = [
            delay
            for row in unit.test
            if _team_sides(row).get(unit.team) == "defender"
            and (delay := _retake_delay(row, unit.team)) is not None
        ]
        scores.append(
            {
                "team": unit.team,
                "map": unit.map_name,
                "model_sum": sum(abs(model_prediction - delay) for delay in test_delays),
                "model_n": len(test_delays),
                "base_sum": sum(abs(base_prediction - delay) for delay in test_delays),
                "base_n": len(test_delays),
                "series_id": unit.test_game[0],
            }
        )
    return {**_mae_summary(scores), "by_unit": _public_unit_scores(scores)}


def _situation_records(round_data: dict[str, Any], team: str) -> dict[str, bool]:
    """Return supported opening and buy-matchup win outcomes for a team."""
    sides = _team_sides(round_data)
    side = sides.get(team)
    if side is None or round_data.get("winner_side") not in {"attacker", "defender"}:
        return {}
    won = round_data.get("winner_side") == side
    result: dict[str, bool] = {}
    first_kill = round_data.get("first_kill")
    if isinstance(first_kill, dict) and first_kill.get("killer_side") in {"attacker", "defender"}:
        opening = "won" if first_kill["killer_side"] == side else "lost"
        result[f"{side}:opening:{opening}"] = won
    opponent = next((name for name in sides if name != team), None)
    if opponent is not None:
        own_class, opponent_class = _buy_class(round_data, team), _buy_class(round_data, opponent)
        if own_class is not None and opponent_class is not None:
            own_group = "full" if own_class == "full" else "eco_force"
            other_group = "full" if opponent_class == "full" else "eco_force"
            if own_group == "full" or other_group == "full":
                result[f"{side}:buy:{own_group}_vs_{other_group}"] = won
    return result


def weak_situation(rounds: list[dict[str, Any]], *, _units: list[_Unit] | None = None) -> dict[str, Any]:
    """Evaluate the weakest train-supported side/opening/economy situation."""
    units = _units if _units is not None else _make_units(rounds)
    scores: list[dict[str, Any]] = []
    negative_k = negative_n = 0
    for unit in units:
        train_counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
        league_counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
        league = unit.league_before_test or unit.league
        for row in unit.train:
            for situation, won in _situation_records(row, unit.team).items():
                train_counts[situation]["n"] += 1
                train_counts[situation]["k"] += won
        for row, team in league:
            for situation, won in _situation_records(row, team).items():
                league_counts[situation]["n"] += 1
                league_counts[situation]["k"] += won
        eligible = [
            situation
            for situation, counts in train_counts.items()
            if (
                counts["n"] >= MIN_WEAK_SITUATION_ROUNDS
                and league_counts[situation]["n"] >= MIN_WEAK_SITUATION_ROUNDS
            )
        ]
        if not eligible:
            scores.append(_unit_counts(unit, 0, 0, 0, 0))
            continue
        weakest = min(
            eligible,
            key=lambda situation: (
                train_counts[situation]["k"] / train_counts[situation]["n"]
                - league_counts[situation]["k"] / league_counts[situation]["n"],
                situation,
            ),
        )
        test_wins = test_n = 0
        for row in unit.test:
            if weakest in _situation_records(row, unit.team):
                test_wins += _situation_records(row, unit.team)[weakest]
                test_n += 1
        league_wins = league_n = 0
        for row, team in league:
            situation_result = _situation_records(row, team)
            if weakest in situation_result:
                league_wins += situation_result[weakest]
                league_n += 1
        scores.append(_unit_counts(unit, test_wins, test_n, league_wins, league_n, league_n))
        if test_n and league_n:
            negative_n += 1
            negative_k += test_wins / test_n < league_wins / league_n
    summary = _pooled_rate_summary(scores)
    summary["negative_gap_k"] = negative_k
    summary["negative_gap_n"] = negative_n
    summary["negative_gap_share"] = negative_k / negative_n if negative_n else None
    summary["by_unit"] = _public_unit_scores(scores)
    return summary


def evaluate_all(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    *,
    history: str | None = None,
    _units: list[_Unit] | None = None,
) -> dict[str, dict[str, Any]]:
    """Return all seven candidate evaluations for one competition group."""
    units = _units if _units is not None else _make_units(rounds, history=history)
    return {
        "a20": thin_site(rounds, zones, "t20", _units=units),
        "a40": thin_site(rounds, zones, "t40", _units=units),
        "b": first_duel_spot(rounds, zones, callouts, _units=units),
        "bop": operator_first_spot(rounds, zones, callouts, _units=units),
        "c": utility_spot(rounds, zones, callouts, _units=units),
        "d": next_buy(rounds, _units=units),
        "e": retake_timing(rounds, _units=units),
        "f": weak_situation(rounds, _units=units),
    }