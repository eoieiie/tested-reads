"""Aggregate defender-side player and Operator tendencies."""

from __future__ import annotations

from collections import Counter, defaultdict
from statistics import median
from typing import Any

from pipeline.team_names import team_id as team_identity
from pipeline.zones import spot_of, zone_of

ROLE = {
    **dict.fromkeys(("jett", "phoenix", "reyna", "raze", "yoru", "neon", "iso", "waylay"), "duelist"),
    **dict.fromkeys(("sova", "breach", "skye", "kay/o", "fade", "gekko", "tejo"), "initiator"),
    **dict.fromkeys(("brimstone", "viper", "omen", "astra", "harbor", "clove"), "controller"),
    **dict.fromkeys(("killjoy", "cypher", "sage", "chamber", "deadlock", "vyse", "veto"), "sentinel"),
}


def economy_class(round_data: dict[str, Any], side: str = "defender") -> str | None:
    """Classify a side by its mean loadout value when four values are known."""
    players = round_data.get("players", {})
    values = [
        player["loadout_value"]
        for player in players.values()
        if isinstance(player, dict)
        and player.get("side") == side
        and isinstance(player.get("loadout_value"), (int, float))
        and not isinstance(player.get("loadout_value"), bool)
    ] if isinstance(players, dict) else []
    if len(values) < 4:
        return None
    mean_value = sum(values) / len(values)
    if mean_value < 2_000:
        return "eco"
    if mean_value < 3_900:
        return "force"
    return "full"


def opening_class(round_data: dict[str, Any]) -> str | None:
    """Return whether defenders won or lost the opening kill."""
    first_kill = round_data.get("first_kill")
    if not isinstance(first_kill, dict):
        return None
    if first_kill.get("killer_side") == "defender":
        return "won_opening"
    if first_kill.get("killer_side") == "attacker":
        return "lost_opening"
    return None


def _position_at(
    round_data: dict[str, Any], player_id: str, label: str, offset: float
) -> tuple[int | float, int | float] | None:
    """Return a sample position only when its player is alive at the sample."""
    deaths = round_data.get("deaths", {})
    death_time = deaths.get(player_id) if isinstance(deaths, dict) else None
    if isinstance(death_time, (int, float)) and death_time <= offset:
        return None
    samples = round_data.get("samples", {})
    positions = samples.get(label, {}) if isinstance(samples, dict) else {}
    position = positions.get(player_id) if isinstance(positions, dict) else None
    if (
        isinstance(position, (list, tuple))
        and len(position) >= 2
        and isinstance(position[0], (int, float))
        and isinstance(position[1], (int, float))
    ):
        return position[0], position[1]
    return None


def _top_zone(counts: dict[str, int]) -> str | None:
    """Choose the most frequent zone, resolving ties alphabetically."""
    return min(counts, key=lambda zone: (-counts[zone], zone)) if counts else None


def _zone_summary(counts: Counter[str] | dict[str, int]) -> dict[str, Any]:
    """Summarize zone counts with deterministic top-zone shares."""
    total = sum(counts.values())
    top = _top_zone(dict(counts))
    return {
        "n": total,
        "top_zone": top,
        "share": counts[top] / total if top is not None and total else 0.0,
        "zones": dict(sorted(counts.items())),
    }


def _window(window: str) -> tuple[str, int]:
    """Return the sample label and alive-at offset for a standard window."""
    if window not in {"t15", "t30"}:
        raise ValueError("window must be t15 or t30")
    return window, int(window[1:])


def player_cards(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    window: str = "t15",
    situation: str | None = None,
) -> dict[tuple[str, str, str, str], dict[str, Any]]:
    """Build player-agent zone cards for defender rounds and a selected situation."""
    if situation not in {None, "full", "eco_force", "won_opening", "lost_opening"}:
        raise ValueError("unsupported situation")
    label, offset = _window(window)
    counts: defaultdict[tuple[str, str, str, str], Counter[str]] = defaultdict(Counter)
    metadata: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for round_data in rounds:
        map_name = str(round_data.get("map", "")).lower()
        zone_data = zones.get(map_name)
        if not isinstance(zone_data, dict) or not zone_data.get("sites"):
            continue
        if situation == "full" and economy_class(round_data) != "full":
            continue
        if situation == "eco_force" and economy_class(round_data) not in {"eco", "force"}:
            continue
        if situation in {"won_opening", "lost_opening"} and opening_class(round_data) != situation:
            continue
        sample_label, sample_offset = label, offset
        if situation in {"won_opening", "lost_opening"}:
            first_kill = round_data.get("first_kill", {})
            if not isinstance(first_kill, dict) or not isinstance(first_kill.get("t"), (int, float)):
                continue
            sample_label, sample_offset = "fk10", float(first_kill["t"]) + 10
        players = round_data.get("players", {})
        if not isinstance(players, dict):
            continue
        for player_id, player in players.items():
            if not isinstance(player, dict) or player.get("side") != "defender":
                continue
            team_name = team_identity(player)
            if team_name is None:
                continue
            position = _position_at(round_data, str(player_id), sample_label, sample_offset)
            if position is None:
                continue
            agent = str(player.get("agent") or "unknown").lower()
            key = (team_name, map_name, str(player_id), agent)
            zone = zone_of(position, zone_data["sites"])
            counts[key][zone] += 1
            metadata[key] = {
                "name": player.get("name") or "Unknown player",
                "team": team_name,
                "map": map_name,
                "agent": agent,
            }
    result: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for key, zone_counts in counts.items():
        summary = _zone_summary(zone_counts)
        result[key] = {**metadata[key], **summary}
    return result


def league_default(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    map: str,
    agent: str,
    exclude_team: str,
    window: str = "t15",
) -> dict[str, Any]:
    """Return an agent's zone distribution for other teams on one map."""
    label, offset = _window(window)
    map_name = map.lower()
    zone_data = zones.get(map_name)
    counts: Counter[str] = Counter()
    if not isinstance(zone_data, dict) or not zone_data.get("sites"):
        return _zone_summary(counts)
    target_agent = agent.lower()
    for round_data in rounds:
        if str(round_data.get("map", "")).lower() != map_name:
            continue
        players = round_data.get("players", {})
        if not isinstance(players, dict):
            continue
        for player_id, player in players.items():
            if (
                not isinstance(player, dict)
                or player.get("side") != "defender"
                or team_identity(player) == exclude_team
                or str(player.get("agent") or "unknown").lower() != target_agent
            ):
                continue
            position = _position_at(round_data, str(player_id), label, offset)
            if position is not None:
                counts[zone_of(position, zone_data["sites"])] += 1
    return _zone_summary(counts)


def operator_preset(
    rounds: list[dict[str, Any]], zones: dict[str, dict[str, Any]]
) -> dict[tuple[str, str], dict[str, Any]]:
    """Summarize Operator holders, position windows, direction, and changes."""
    grouped: defaultdict[tuple[str, str], dict[str, Any]] = defaultdict(
        lambda: {
            "defence_n": 0,
            "operator_rounds": [],
            "holders": Counter(),
            "holder_info": {},
            "spots": {"t10": Counter(), "t30": Counter()},
            "zones": {"t15": Counter(), "t30": Counter()},
            "spot_n": Counter(),
            "forward": {"0_20": Counter(), "20_40": Counter()},
            "engagement_spots": Counter(),
            "engagement_times": [],
        }
    )
    spawn_sums: defaultdict[tuple[str, str], list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    for row in rounds:
        map_name = str(row.get("map", "")).lower()
        players = row.get("players", {})
        if not map_name or not isinstance(players, dict):
            continue
        for player in players.values():
            if not isinstance(player, dict):
                continue
            side = player.get("side")
            spawn = player.get("spawn")
            if (
                side in {"attacker", "defender"}
                and isinstance(spawn, (list, tuple))
                and len(spawn) >= 2
                and isinstance(spawn[0], (int, float))
                and isinstance(spawn[1], (int, float))
            ):
                total = spawn_sums[(map_name, str(side))]
                total[0] += spawn[0]
                total[1] += spawn[1]
                total[2] += 1

    for round_data in rounds:
        map_name = str(round_data.get("map", "")).lower()
        zone_data = zones.get(map_name)
        players = round_data.get("players", {})
        if not isinstance(zone_data, dict) or not zone_data.get("sites") or not isinstance(players, dict):
            continue
        defenders: defaultdict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
        for player_id, player in players.items():
            if not isinstance(player, dict) or player.get("side") != "defender":
                continue
            identifier = team_identity(player)
            if identifier is not None:
                defenders[identifier].append((str(player_id), player))
        for identifier, roster in defenders.items():
            key = (identifier, map_name)
            record = grouped[key]
            record["defence_n"] += 1
            holders = sorted(
                (item for item in roster if item[1].get("has_operator")),
                key=lambda item: item[0],
            )
            if not holders:
                continue
            player_id, holder_data = holders[0]
            holder_name = str(holder_data.get("name") or "Unknown player")
            agent = str(holder_data.get("agent") or "unknown").lower()
            record["holders"][player_id] += 1
            record["holder_info"][player_id] = {"player": holder_name, "agent": agent}
            record["operator_rounds"].append(
                (str(round_data.get("series_id", "")), str(round_data.get("game_id", "")), int(round_data.get("round_number", 0) or 0), player_id)
            )
            positions = (
                (
                    "t10",
                    "0_20",
                    _position_at(round_data, player_id, "t15", 15)
                    or _position_at(round_data, player_id, "t10", 10),
                ),
                ("t30", "20_40", _position_at(round_data, player_id, "t30", 30)),
            )
            for label, window, position in positions:
                if position is None:
                    continue
                zone_label = "t15" if label == "t10" else "t30"
                record["zones"][zone_label][zone_of(position, zone_data["sites"])] += 1
                callouts = zone_data.get("callouts", [])
                if callouts:
                    spot = spot_of(position, {"callouts": callouts})
                    record["spots"][label][spot] += 1
                    record["spot_n"][label] += 1
                    record["forward"][window]["n"] += 1
                    defender_spawn = spawn_sums.get((map_name, "defender"), [0.0, 0.0, 0.0])
                    attacker_spawn = spawn_sums.get((map_name, "attacker"), [0.0, 0.0, 0.0])
                    if defender_spawn[2] and attacker_spawn[2]:
                        origin = (defender_spawn[0] / defender_spawn[2], defender_spawn[1] / defender_spawn[2])
                        destination = (attacker_spawn[0] / attacker_spawn[2], attacker_spawn[1] / attacker_spawn[2])
                        dx, dy = destination[0] - origin[0], destination[1] - origin[1]
                        length = (dx * dx + dy * dy) ** 0.5
                        sites = [site for site in zone_data["sites"] if isinstance(site, dict)]
                        if length and sites:
                            nearest = min(
                                sites,
                                key=lambda site: (position[0] - site["x"]) ** 2 + (position[1] - site["y"]) ** 2,
                            )
                            projection = ((position[0] - origin[0]) * dx + (position[1] - origin[1]) * dy) / length
                            site_projection = ((nearest["x"] - origin[0]) * dx + (nearest["y"] - origin[1]) * dy) / length
                            record["forward"][window]["k"] += projection > site_projection + 1_000

            kills = round_data.get("kills", [])
            engagements = [
                kill
                for kill in kills
                if isinstance(kill, dict)
                and (str(kill.get("killer")) == player_id or str(kill.get("victim")) == player_id)
                and isinstance(kill.get("t"), (int, float))
            ] if isinstance(kills, list) else []
            first = min(engagements, key=lambda kill: kill["t"], default=None)
            if first is not None:
                coordinate_key = "killer_xy" if str(first.get("killer")) == player_id else "victim_xy"
                coordinates = first.get(coordinate_key)
                callouts = zone_data.get("callouts", [])
                if isinstance(coordinates, (list, tuple)) and len(coordinates) >= 2 and callouts:
                    record["engagement_spots"][spot_of((coordinates[0], coordinates[1]), {"callouts": callouts})] += 1
                    record["engagement_times"].append(float(first["t"]))

    result: dict[tuple[str, str], dict[str, Any]] = {}
    for key, record in grouped.items():
        operator_rounds = record["operator_rounds"]
        operator_n = len(operator_rounds)
        common_holder = min(record["holders"], key=lambda player: (-record["holders"][player], player)) if record["holders"] else None
        common_changes = sum(player_id != common_holder for _series, _game, _number, player_id in operator_rounds)
        by_game: defaultdict[tuple[str, str], list[tuple[int, str]]] = defaultdict(list)
        for series, game, number, player_id in operator_rounds:
            by_game[(series, game)].append((number, player_id))
        previous_n = previous_changes = 0
        for games in by_game.values():
            ordered = sorted(games)
            for previous, current in zip(ordered, ordered[1:]):
                previous_n += 1
                previous_changes += previous[1] != current[1]

        position_windows: dict[str, Any] = {}
        for label, window in (("t10", "0_20"), ("t30", "20_40")):
            spots = record["spots"][label]
            sample_n = record["spot_n"][label]
            ordered_spots = sorted(spots.items(), key=lambda item: (-item[1], item[0]))
            position_windows[label] = {
                "n": sample_n,
                "top_spots": [
                    {"name": spot, "k": count, "n": sample_n}
                    for spot, count in ordered_spots[:3]
                ],
                "spots": dict(sorted(spots.items())),
            }
        positions = {
            "0_20": {
                "k": record["forward"]["0_20"]["k"],
                "n": record["forward"]["0_20"]["n"],
            },
            "20_40": {
                "k": record["forward"]["20_40"]["k"],
                "n": record["forward"]["20_40"]["n"],
            },
        }
        holder_rows = [
            {
                **record["holder_info"][player_id],
                "rounds": count,
                "share": count / operator_n if operator_n else 0.0,
            }
            for player_id, count in sorted(record["holders"].items(), key=lambda item: (-item[1], item[0]))
        ]
        times = record["engagement_times"]
        legacy_windows: dict[str, Any] = {}
        for label, counts in record["zones"].items():
            legacy_windows[label] = _zone_summary(counts)
            top_two = sum(sorted(counts.values(), reverse=True)[:2])
            legacy_windows[label]["top_two_share"] = top_two / legacy_windows[label]["n"] if legacy_windows[label]["n"] else 0.0
        result[key] = {
            "defence_rounds": {"operator_k": operator_n, "operator_n": record["defence_n"]},
            "holders": holder_rows,
            "position_windows": position_windows,
            "forward": positions,
            "holder_changes": {
                "common": {"k": common_changes, "n": operator_n},
                "previous_operator": {"k": previous_changes, "n": previous_n},
            },
            "note": "Descriptive, not a prediction. Holder = player with an Operator at the end of the buy phase; mid-round pickups are not visible in the data.",
            "holder": record["holder_info"][common_holder]["player"] if common_holder is not None else None,
            "agent": record["holder_info"][common_holder]["agent"] if common_holder is not None else None,
            "holder_n": operator_n,
            **legacy_windows,
            "engagements": {
                "spots": dict(sorted(record["engagement_spots"].items())),
                "median_time": median(times) if times else None,
            },
        }
    return result