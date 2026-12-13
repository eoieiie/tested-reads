"""Evaluate player zone cards against latest-game and league baselines."""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from typing import Any

from pipeline.chronology import game_order, game_precedes_test, parse_scheduled_start
from pipeline.history import select_team_history, validate_history
from pipeline.metrics import ROLE, _position_at, _top_zone
from pipeline.team_names import team_id as team_identity
from pipeline.zones import zone_of


def _cluster_bootstrap_intervals(
    series_scores: dict[str, dict[str, int]], boot: int = 1_000, seed: int = 7
) -> dict[str, float | None]:
    """Return pooled card, agent, and difference percentile intervals by series."""
    rng = random.Random(seed)
    samples: dict[str, list[float]] = {"card": [], "agent": [], "diff": []}
    clusters = list(series_scores.values())
    for _ in range(boot):
        selected = [clusters[rng.randrange(len(clusters))] for _ in clusters] if clusters else []
        card_n = sum(item["card_n"] for item in selected)
        agent_n = sum(item["agent_n"] for item in selected)
        card = sum(item["card_hits"] for item in selected) / card_n if card_n else None
        agent = sum(item["agent_hits"] for item in selected) / agent_n if agent_n else None
        if card is not None:
            samples["card"].append(card)
        if agent is not None:
            samples["agent"].append(agent)
        if card is not None and agent is not None:
            samples["diff"].append(card - agent)

    def percentile(values: list[float], probability: float) -> float | None:
        """Interpolate one percentile using the (n - 1) convention."""
        if not values:
            return None
        ordered = sorted(values)
        position = (len(ordered) - 1) * probability
        lower = math.floor(position)
        upper = min(lower + 1, len(ordered) - 1)
        return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)

    return {
        f"{name}_{bound}": percentile(values, probability)
        for name, values in samples.items()
        for bound, probability in (("lo", 0.025), ("hi", 0.975))
    }


def evaluate(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    seed: int = 7,
    boot: int = 1_000,
    window: str = "t15",
    history: str | None = None,
) -> dict[str, Any]:
    """Evaluate latest-game predictions using series-cluster bootstrap intervals."""
    if boot < 1:
        raise ValueError("boot must be positive")
    if window not in {"t15", "t30"}:
        raise ValueError("window must be t15 or t30")
    if history is not None:
        history = validate_history(history)
    offset = int(window[1:])
    team_games: defaultdict[tuple[str, str], dict[tuple[str, str], tuple[int, int, str]]] = defaultdict(dict)
    team_rounds: defaultdict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    game_tokens: dict[int, tuple[str, str]] = {}
    series_starts: dict[str, Any] = {}
    game_orders: dict[tuple[str, str], tuple[int, int, str]] = {}
    for round_index, round_data in enumerate(rounds):
        game_key = (
            str(round_data.get("series_id", "")),
            str(round_data.get("game_id", round_data.get("game_index", ""))),
        )
        game_tokens[round_index] = game_key
        scheduled_start = parse_scheduled_start(round_data.get("scheduled_start"))
        if scheduled_start is not None:
            previous_start = series_starts.get(game_key[0])
            if previous_start is None or scheduled_start < previous_start:
                series_starts[game_key[0]] = scheduled_start
        game_orders[game_key] = min(
            game_orders.get(game_key, game_order(round_data)), game_order(round_data)
        )
        map_name = str(round_data.get("map", "")).lower()
        players = round_data.get("players", {})
        if not isinstance(players, dict):
            continue
        for team_name in sorted(
            {
                team_identity(player)
                for player in players.values()
                if isinstance(player, dict)
                and player.get("side") == "defender"
                and team_identity(player)
            }
        ):
            if history == "na2026":
                event = str(round_data.get("event", ""))
                if not (event.startswith("Game Changers NA - ") and "2026" in event):
                    continue
            group_key = (team_name, map_name)
            team_rounds[group_key].append(round_data)
            team_games[group_key][game_key] = game_orders[game_key]

    test_games: dict[tuple[str, str], tuple[str, str]] = {}
    for group_key, games in team_games.items():
        if len(games) < 2:
            continue
        test_game = max(
            games,
            key=lambda game: (
                series_starts.get(game[0]) is not None,
                series_starts.get(game[0]) or parse_scheduled_start("1970-01-01T00:00:00Z"),
                game[0],
                games[game],
                game,
            ),
        )
        test_games[group_key] = test_game

    counts_train: defaultdict[tuple[str, str, str, str], Counter[str]] = defaultdict(Counter)
    for group_key, group_rounds in team_rounds.items():
        own_test_game = test_games.get(group_key)
        selected_history: set[str] | None = None
        if history is not None and own_test_game is not None:
            test_start = series_starts.get(own_test_game[0])
            if test_start is not None:
                selected_history = {
                    str(row.get("series_id", ""))
                    for row in select_team_history(
                        rounds, group_key[0], test_start.isoformat(), history
                    )
                }
        for round_data in group_rounds:
            game_key = (
                str(round_data.get("series_id", "")),
                str(round_data.get("game_id", round_data.get("game_index", ""))),
            )
            if own_test_game is not None:
                if history is None:
                    if not game_precedes_test(game_key, own_test_game, series_starts, game_orders):
                        continue
                elif game_key[0] not in (selected_history or set()):
                    continue
            map_name = str(round_data.get("map", "")).lower()
            zone_data = zones.get(map_name)
            if not isinstance(zone_data, dict) or not zone_data.get("sites"):
                continue
            players = round_data.get("players", {})
            if not isinstance(players, dict):
                continue
            for player_id, player in players.items():
                if (
                    not isinstance(player, dict)
                    or player.get("side") != "defender"
                    or team_identity(player) != group_key[0]
                ):
                    continue
                position = _position_at(round_data, str(player_id), window, offset)
                if position is None:
                    continue
                agent = str(player.get("agent") or "unknown").lower()
                counts_train[(group_key[0], map_name, str(player_id), agent)][
                    zone_of(position, zone_data["sites"])
                ] += 1

    player_data: defaultdict[tuple[str, str, str, str], dict[str, Any]] = defaultdict(
        lambda: {
            "test_n": 0,
            "test_hits": 0,
            "card_hits": 0,
            "card_n": 0,
            "agent_hits": 0,
            "agent_n": 0,
            "map_hits": 0,
            "map_n": 0,
            "role_hits": 0,
            "role_n": 0,
            "test_rounds": set(),
            "series_scores": defaultdict(
                lambda: {
                    "card_hits": 0,
                    "card_n": 0,
                    "agent_hits": 0,
                    "agent_n": 0,
                    "map_hits": 0,
                    "map_n": 0,
                    "role_hits": 0,
                    "role_n": 0,
                }
            ),
        }
    )
    test_round_ids: set[tuple[str, tuple[str, str], str]] = set()
    player_ids: set[tuple[str, str, str]] = set()
    league_zones: dict[tuple[str, str], defaultdict[tuple[str, str, str], Counter[str]]] = {}
    map_zones: dict[tuple[str, str], Counter[str]] = {}
    role_team_zones: dict[tuple[str, str], defaultdict[tuple[str, str, str, str], Counter[str]]] = {}
    all_agent_zones: defaultdict[tuple[str, str, str], Counter[str]] = defaultdict(Counter)
    for row in rounds:
        map_name = str(row.get("map", "")).lower()
        zone_data = zones.get(map_name)
        players = row.get("players", {})
        if not isinstance(zone_data, dict) or not zone_data.get("sites") or not isinstance(players, dict):
            continue
        for player_id, player in players.items():
            if not isinstance(player, dict) or player.get("side") != "defender":
                continue
            player_team = team_identity(player)
            if player_team is None:
                continue
            position = _position_at(row, str(player_id), window, offset)
            if position is None:
                continue
            agent = str(player.get("agent") or "unknown").lower()
            all_agent_zones[(map_name, agent, player_team)][zone_of(position, zone_data["sites"])] += 1

    for group_key, test_game in test_games.items():
        group_league: defaultdict[tuple[str, str, str], Counter[str]] = defaultdict(Counter)
        group_role: defaultdict[tuple[str, str, str, str], Counter[str]] = defaultdict(Counter)
        group_map: Counter[str] = Counter()
        for round_index, row in enumerate(rounds):
            if str(row.get("map", "")).lower() != group_key[1]:
                continue
            row_game = game_tokens[round_index]
            if history is None:
                if not game_precedes_test(row_game, test_game, series_starts, game_orders):
                    continue
            else:
                row_start = series_starts.get(row_game[0])
                test_start = series_starts.get(test_game[0])
                if row_start is None or test_start is None or row_start >= test_start:
                    continue
            players = row.get("players", {})
            zone_data = zones.get(group_key[1])
            if not isinstance(zone_data, dict) or not zone_data.get("sites") or not isinstance(players, dict):
                continue
            for player_id, player in players.items():
                if (
                    not isinstance(player, dict)
                    or player.get("side") != "defender"
                    or team_identity(player) == group_key[0]
                ):
                    continue
                position = _position_at(row, str(player_id), window, offset)
                if position is None:
                    continue
                zone = zone_of(position, zone_data["sites"])
                agent = str(player.get("agent") or "unknown").lower()
                role = ROLE.get(agent, "unknown")
                group_map[zone] += 1
                player_team = team_identity(player)
                if player_team is None:
                    continue
                group_role[(group_key[1], role, player_team, "role")][zone] += 1
                group_league[(group_key[1], agent, player_team)][zone] += 1
        league_zones[group_key] = group_league
        role_team_zones[group_key] = group_role
        map_zones[group_key] = group_map

    for group_key, test_game in test_games.items():
        team_name, map_name = group_key
        zone_data = zones.get(map_name)
        if not isinstance(zone_data, dict) or not zone_data.get("sites"):
            continue
        for round_data in team_rounds[group_key]:
            game_key = (
                str(round_data.get("series_id", "")),
                str(round_data.get("game_id", round_data.get("game_index", ""))),
            )
            if game_key != test_game:
                continue
            round_number = str(round_data.get("round_number", ""))
            test_round_ids.add((map_name, game_key, round_number))
            series_id = game_key[0]
            players = round_data.get("players", {})
            if not isinstance(players, dict):
                continue
            for player_id, player in players.items():
                if (
                    not isinstance(player, dict)
                    or player.get("side") != "defender"
                    or team_identity(player) != team_name
                ):
                    continue
                position = _position_at(round_data, str(player_id), window, offset)
                if position is None:
                    continue
                actual_zone = zone_of(position, zone_data["sites"])
                agent = str(player.get("agent") or "unknown").lower()
                key = (team_name, map_name, str(player_id), agent)
                card_data = player_data[key]
                card_data["test_n"] += 1
                card_data["test_rounds"].add((map_name, game_key, round_number))
                player_ids.add((team_name, map_name, str(player_id)))
                train_counts = counts_train[key]
                train_n = sum(train_counts.values())
                train_top = _top_zone(dict(train_counts))
                train_share = train_counts[train_top] / train_n if train_top and train_n else 0.0
                outsider_agent_counts: Counter[str] = Counter()
                outsider_role_counts: Counter[str] = Counter()
                for (base_map, base_agent, base_team), base_counts in league_zones[group_key].items():
                    if base_map == map_name and base_agent == agent and base_team != team_name:
                        outsider_agent_counts.update(base_counts)
                current_role = ROLE.get(agent, "unknown")
                for (base_map, base_role, base_team, _), base_counts in role_team_zones[group_key].items():
                    if base_map == map_name and base_role == current_role and base_team != team_name:
                        outsider_role_counts.update(base_counts)
                league_zone = _top_zone(dict(outsider_agent_counts))
                card_zone = train_top if train_n >= 5 else league_zone
                if card_zone is not None:
                    card_data["card_n"] += 1
                    if actual_zone == card_zone:
                        card_data["card_hits"] += 1
                        card_data["test_hits"] += 1
                    series_score = card_data["series_scores"][series_id]
                    series_score["card_n"] += 1
                    series_score["card_hits"] += actual_zone == card_zone
                agent_zone = _top_zone(dict(outsider_agent_counts))
                if agent_zone is not None:
                    card_data["agent_n"] += 1
                    if actual_zone == agent_zone:
                        card_data["agent_hits"] += 1
                    series_score = card_data["series_scores"][series_id]
                    series_score["agent_n"] += 1
                    series_score["agent_hits"] += actual_zone == agent_zone
                map_zone = _top_zone(dict(map_zones[group_key]))
                if map_zone is not None:
                    card_data["map_n"] += 1
                    if actual_zone == map_zone:
                        card_data["map_hits"] += 1
                    series_score = card_data["series_scores"][series_id]
                    series_score["map_n"] += 1
                    series_score["map_hits"] += actual_zone == map_zone
                role_zone = _top_zone(dict(outsider_role_counts))
                if role_zone is not None:
                    card_data["role_n"] += 1
                    if actual_zone == role_zone:
                        card_data["role_hits"] += 1
                    series_score = card_data["series_scores"][series_id]
                    series_score["role_n"] += 1
                    series_score["role_hits"] += actual_zone == role_zone

    by_card: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for key, observations in player_data.items():
        train_counts = counts_train[key]
        train_n = sum(train_counts.values())
        train_top = _top_zone(dict(train_counts))
        train_share = train_counts[train_top] / train_n if train_top is not None and train_n else 0.0
        team_name, map_name, _, agent = key
        outsider_zones: Counter[str] = Counter()
        habit_outsider_zones: Counter[str] = Counter()
        for (base_map, base_agent, base_team), base_counts in league_zones[(team_name, map_name)].items():
            if base_map == map_name and base_agent == agent and base_team != team_name:
                outsider_zones.update(base_counts)
        for (base_map, base_agent, base_team), base_counts in all_agent_zones.items():
            if base_map == map_name and base_agent == agent and base_team != team_name:
                habit_outsider_zones.update(base_counts)
        league_n = sum(outsider_zones.values())
        by_card[key] = {
            "train_n": train_n,
            "train_share": train_share,
            "test_n": observations["test_n"],
            "test_hits": observations["test_hits"],
            "league_share": outsider_zones.get(train_top, 0) / league_n if train_top and league_n else 0.0,
            "league_zones": dict(sorted(outsider_zones.items())),
            "habit_league_zones": dict(sorted(habit_outsider_zones.items())),
        }

    all_keys = list(player_data)
    strong_keys = [
        key
        for key in player_data
        if by_card[key]["train_n"] >= 8
        and by_card[key]["train_share"] >= 0.70
        and by_card[key]["test_n"] >= 5
    ]

    def summary(keys: list[tuple[str, str, str, str]]) -> dict[str, Any]:
        """Pool scores and bootstrap all test observations by series."""
        player_units: defaultdict[tuple[str, str, str], dict[str, Any]] = defaultdict(
            lambda: {
                "test_n": 0,
                "test_rounds": set(),
                "card_hits": 0,
                "card_n": 0,
                "agent_hits": 0,
                "agent_n": 0,
                "map_hits": 0,
                "map_n": 0,
                "role_hits": 0,
                "role_n": 0,
            }
        )
        for key in keys:
            identity = key[:3]
            source = player_data[key]
            unit = player_units[identity]
            for field in (
                "test_n",
                "card_hits",
                "card_n",
                "agent_hits",
                "agent_n",
                "map_hits",
                "map_n",
                "role_hits",
                "role_n",
            ):
                unit[field] += source[field]
            unit["test_rounds"].update(source["test_rounds"])
        stats = list(player_units.values())
        card_hits = sum(item["card_hits"] for item in stats)
        card_n = sum(item["card_n"] for item in stats)
        agent_hits = sum(item["agent_hits"] for item in stats)
        agent_n = sum(item["agent_n"] for item in stats)
        map_hits = sum(item["map_hits"] for item in stats)
        map_n = sum(item["map_n"] for item in stats)
        role_hits = sum(item["role_hits"] for item in stats)
        role_n = sum(item["role_n"] for item in stats)
        rates = {
            "card": card_hits / card_n if card_n else None,
            "agent": agent_hits / agent_n if agent_n else None,
            "baseline_map": map_hits / map_n if map_n else None,
            "baseline_role": role_hits / role_n if role_n else None,
        }
        rates["diff"] = rates["card"] - rates["agent"] if rates["card"] is not None and rates["agent"] is not None else None
        by_series: defaultdict[str, dict[str, int]] = defaultdict(
            lambda: {
                "card_hits": 0,
                "card_n": 0,
                "agent_hits": 0,
                "agent_n": 0,
            }
        )
        for key in keys:
            for series_id, series_score in player_data[key]["series_scores"].items():
                for field in ("card_hits", "card_n", "agent_hits", "agent_n"):
                    by_series[series_id][field] += series_score[field]
        intervals = _cluster_bootstrap_intervals(dict(by_series), boot, seed)
        return {
            "card": rates["card"],
            "agent": rates["agent"],
            "diff": rates["diff"],
            "card_lo": intervals["card_lo"],
            "card_hi": intervals["card_hi"],
            "agent_lo": intervals["agent_lo"],
            "agent_hi": intervals["agent_hi"],
            "diff_lo": intervals["diff_lo"],
            "diff_hi": intervals["diff_hi"],
            "rounds": len(set().union(*(item["test_rounds"] for item in stats))) if stats else 0,
            "players": len(stats),
            "baseline_map": rates["baseline_map"],
            "baseline_role": rates["baseline_role"],
        }

    def pooled_rate(field_hits: str, field_n: str) -> float | None:
        denominator = sum(item[field_n] for item in player_data.values())
        return sum(item[field_hits] for item in player_data.values()) / denominator if denominator else None

    return {
        "card": pooled_rate("card_hits", "card_n"),
        "baseline_map": pooled_rate("map_hits", "map_n"),
        "baseline_agent": pooled_rate("agent_hits", "agent_n"),
        "baseline_role": pooled_rate("role_hits", "role_n"),
        "test_rounds": len(test_round_ids),
        "test_players": len(player_ids),
        "strong": summary(strong_keys),
        "all": summary(all_keys),
        "by_card": by_card,
    }