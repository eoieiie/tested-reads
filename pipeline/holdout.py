"""Evaluate player zone cards against latest-game and league baselines."""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from typing import Any

from pipeline.metrics import ROLE, _position_at, _top_zone
from pipeline.zones import zone_of


def evaluate(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    seed: int = 7,
    boot: int = 1_000,
    window: str = "t15",
) -> dict[str, Any]:
    """Evaluate latest-game predictions using player-resampled bootstrap intervals."""
    if boot < 1:
        raise ValueError("boot must be positive")
    if window not in {"t15", "t30"}:
        raise ValueError("window must be t15 or t30")
    offset = int(window[1:])
    team_games: defaultdict[tuple[str, str], dict[tuple[str, str], float]] = defaultdict(dict)
    team_rounds: defaultdict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    game_tokens: dict[int, tuple[str, str]] = {}
    for round_index, round_data in enumerate(rounds):
        game_key = (
            str(round_data.get("series_id", "")),
            str(round_data.get("game_id", round_data.get("game_index", ""))),
        )
        game_tokens[round_index] = game_key
        map_name = str(round_data.get("map", "")).lower()
        players = round_data.get("players", {})
        if not isinstance(players, dict):
            continue
        for team_name in sorted(
            {
                str(player.get("team_name"))
                for player in players.values()
                if isinstance(player, dict)
                and player.get("side") == "defender"
                and isinstance(player.get("team_name"), str)
                and player.get("team_name")
            }
        ):
            group_key = (team_name, map_name)
            team_rounds[group_key].append(round_data)
            previous = team_games[group_key].get(game_key)
            buy_end = float(round_data.get("buy_end") or 0)
            team_games[group_key][game_key] = max(previous or buy_end, buy_end)

    test_games: dict[tuple[str, str], tuple[str, str]] = {}
    excluded_test_games: set[tuple[str, tuple[str, str]]] = set()
    for group_key, games in team_games.items():
        if len(games) < 2:
            continue
        test_game = max(games, key=lambda game: (games[game], game))
        test_games[group_key] = test_game
        excluded_test_games.add((group_key[1], test_game))

    counts_train: defaultdict[tuple[str, str, str, str], Counter[str]] = defaultdict(Counter)
    for group_key, group_rounds in team_rounds.items():
        own_test_game = test_games.get(group_key)
        for round_data in group_rounds:
            game_key = (
                str(round_data.get("series_id", "")),
                str(round_data.get("game_id", round_data.get("game_index", ""))),
            )
            if own_test_game is not None and game_key == own_test_game:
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
                    or player.get("team_name") != group_key[0]
                ):
                    continue
                position = _position_at(round_data, str(player_id), window, offset)
                if position is None:
                    continue
                agent = str(player.get("agent") or "unknown").lower()
                counts_train[(group_key[0], map_name, str(player_id), agent)][
                    zone_of(position, zone_data["sites"])
                ] += 1

    league_zones: defaultdict[tuple[str, str, str], Counter[str]] = defaultdict(Counter)
    map_zones: defaultdict[str, Counter[str]] = defaultdict(Counter)
    role_team_zones: defaultdict[tuple[str, str, str, str], Counter[str]] = defaultdict(Counter)
    for round_index, round_data in enumerate(rounds):
        map_name = str(round_data.get("map", "")).lower()
        game_key = game_tokens[round_index]
        if (map_name, game_key) in excluded_test_games:
            continue
        zone_data = zones.get(map_name)
        players = round_data.get("players", {})
        if not isinstance(zone_data, dict) or not zone_data.get("sites") or not isinstance(players, dict):
            continue
        for player_id, player in players.items():
            if not isinstance(player, dict) or player.get("side") != "defender":
                continue
            team_name = player.get("team_name")
            if not isinstance(team_name, str) or not team_name:
                continue
            position = _position_at(round_data, str(player_id), window, offset)
            if position is None:
                continue
            zone = zone_of(position, zone_data["sites"])
            agent = str(player.get("agent") or "unknown").lower()
            role = ROLE.get(agent, "unknown")
            map_zones[map_name][zone] += 1
            role_team_zones[(map_name, role, team_name, "role")][zone] += 1
            league_zones[(map_name, agent, team_name)][zone] += 1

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
        }
    )
    test_round_ids: set[tuple[str, tuple[str, str], str]] = set()
    player_ids: set[tuple[str, str, str]] = set()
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
            players = round_data.get("players", {})
            if not isinstance(players, dict):
                continue
            for player_id, player in players.items():
                if (
                    not isinstance(player, dict)
                    or player.get("side") != "defender"
                    or player.get("team_name") != team_name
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
                for (base_map, base_agent, base_team), base_counts in league_zones.items():
                    if base_map == map_name and base_agent == agent and base_team != team_name:
                        outsider_agent_counts.update(base_counts)
                current_role = ROLE.get(agent, "unknown")
                for (base_map, base_role, base_team, _), base_counts in role_team_zones.items():
                    if base_map == map_name and base_role == current_role and base_team != team_name:
                        outsider_role_counts.update(base_counts)
                league_zone = _top_zone(dict(outsider_agent_counts))
                card_zone = train_top if train_n >= 5 else league_zone
                if card_zone is not None:
                    card_data["card_n"] += 1
                    if actual_zone == card_zone:
                        card_data["card_hits"] += 1
                        card_data["test_hits"] += 1
                agent_zone = _top_zone(dict(outsider_agent_counts))
                if agent_zone is not None:
                    card_data["agent_n"] += 1
                    if actual_zone == agent_zone:
                        card_data["agent_hits"] += 1
                map_zone = _top_zone(dict(map_zones[map_name]))
                if map_zone is not None:
                    card_data["map_n"] += 1
                    if actual_zone == map_zone:
                        card_data["map_hits"] += 1
                role_zone = _top_zone(dict(outsider_role_counts))
                if role_zone is not None:
                    card_data["role_n"] += 1
                    if actual_zone == role_zone:
                        card_data["role_hits"] += 1

    by_card: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for key, observations in player_data.items():
        train_counts = counts_train[key]
        train_n = sum(train_counts.values())
        train_top = _top_zone(dict(train_counts))
        train_share = train_counts[train_top] / train_n if train_top is not None and train_n else 0.0
        team_name, map_name, _, agent = key
        outsider_zones: Counter[str] = Counter()
        for (base_map, base_agent, base_team), base_counts in league_zones.items():
            if base_map == map_name and base_agent == agent and base_team != team_name:
                outsider_zones.update(base_counts)
        league_n = sum(outsider_zones.values())
        by_card[key] = {
            "train_n": train_n,
            "train_share": train_share,
            "test_n": observations["test_n"],
            "test_hits": observations["test_hits"],
            "league_share": outsider_zones.get(train_top, 0) / league_n if train_top and league_n else 0.0,
            "league_zones": dict(sorted(outsider_zones.items())),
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
        """Pool scores and bootstrap player observations with replacement."""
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
        rate_samples: dict[str, list[float]] = {"card": [], "agent": [], "diff": []}
        if stats:
            rng = random.Random(seed)
            for _ in range(boot):
                sampled = [stats[rng.randrange(len(stats))] for _ in stats]
                sampled_card_n = sum(item["card_n"] for item in sampled)
                sampled_agent_n = sum(item["agent_n"] for item in sampled)
                sampled_card = (
                    sum(item["card_hits"] for item in sampled) / sampled_card_n
                    if sampled_card_n
                    else None
                )
                sampled_agent = (
                    sum(item["agent_hits"] for item in sampled) / sampled_agent_n
                    if sampled_agent_n
                    else None
                )
                if sampled_card is not None:
                    rate_samples["card"].append(sampled_card)
                if sampled_agent is not None:
                    rate_samples["agent"].append(sampled_agent)
                if sampled_card is not None and sampled_agent is not None:
                    rate_samples["diff"].append(sampled_card - sampled_agent)

        def interval(metric: str) -> tuple[float | None, float | None]:
            values = sorted(rate_samples[metric])
            point = rates[metric]
            if not values or point is None:
                return None, None
            lower_index = (len(values) - 1) * 0.025
            upper_index = (len(values) - 1) * 0.975
            lower_floor, upper_floor = math.floor(lower_index), math.floor(upper_index)
            lower = values[lower_floor] + (values[min(lower_floor + 1, len(values) - 1)] - values[lower_floor]) * (lower_index - lower_floor)
            upper = values[upper_floor] + (values[min(upper_floor + 1, len(values) - 1)] - values[upper_floor]) * (upper_index - upper_floor)
            return min(lower, point), max(upper, point)

        card_interval = interval("card")
        agent_interval = interval("agent")
        diff_interval = interval("diff")
        return {
            "card": rates["card"],
            "agent": rates["agent"],
            "diff": rates["diff"],
            "card_lo": card_interval[0],
            "card_hi": card_interval[1],
            "agent_lo": agent_interval[0],
            "agent_hi": agent_interval[1],
            "diff_lo": diff_interval[0],
            "diff_hi": diff_interval[1],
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