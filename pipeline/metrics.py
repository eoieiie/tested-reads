"""Aggregate defender-side player and Operator tendencies."""

from __future__ import annotations

from collections import Counter, defaultdict
from statistics import median
from typing import Any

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
            team_name = player.get("team_name")
            if not isinstance(team_name, str) or not team_name:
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
                or player.get("team_name") == exclude_team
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
    """Summarize defender Operator holders' zones and first combat engagements."""
    grouped: defaultdict[tuple[str, str], dict[str, Any]] = defaultdict(
        lambda: {
            "holders": Counter(),
            "holder_agents": Counter(),
            "windows": {"t15": Counter(), "t30": Counter()},
            "engagement_spots": Counter(),
            "engagement_times": [],
        }
    )
    for round_data in rounds:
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
                or not player.get("has_operator")
            ):
                continue
            team_name = player.get("team_name")
            if not isinstance(team_name, str) or not team_name:
                continue
            key = (team_name, map_name)
            record = grouped[key]
            holder_name = str(player.get("name") or "Unknown player")
            record["holders"][holder_name] += 1
            record["holder_agents"][str(player.get("agent") or "unknown")] += 1
            for window in ("t15", "t30"):
                position = _position_at(round_data, str(player_id), window, int(window[1:]))
                if position is not None:
                    record["windows"][window][zone_of(position, zone_data["sites"])] += 1
            kills = round_data.get("kills", [])
            engagements = [
                kill
                for kill in kills
                if isinstance(kill, dict)
                and (str(kill.get("killer")) == str(player_id) or str(kill.get("victim")) == str(player_id))
                and isinstance(kill.get("t"), (int, float))
            ] if isinstance(kills, list) else []
            first = min(engagements, key=lambda kill: kill["t"], default=None)
            if first is None:
                continue
            coordinate_key = "killer_xy" if str(first.get("killer")) == str(player_id) else "victim_xy"
            coordinates = first.get(coordinate_key)
            if not isinstance(coordinates, (list, tuple)) or len(coordinates) < 2:
                continue
            callouts = zone_data.get("callouts", [])
            if not callouts:
                continue
            spot = spot_of((coordinates[0], coordinates[1]), {"callouts": callouts})
            record["engagement_spots"][spot] += 1
            record["engagement_times"].append(float(first["t"]))

    result: dict[tuple[str, str], dict[str, Any]] = {}
    for key, record in grouped.items():
        windows: dict[str, Any] = {}
        for window, counts in record["windows"].items():
            summary = _zone_summary(counts)
            top_two = sum(sorted(counts.values(), reverse=True)[:2])
            summary["top_two_share"] = top_two / summary["n"] if summary["n"] else 0.0
            windows[window] = summary
        holder = min(record["holders"], key=lambda name: (-record["holders"][name], name))
        times = record["engagement_times"]
        result[key] = {
            "holder": holder,
            "agent": min(record["holder_agents"], key=lambda name: (-record["holder_agents"][name], name)),
            "holder_n": sum(record["holders"].values()),
            **windows,
            "engagements": {
                "spots": dict(sorted(record["engagement_spots"].items())),
                "median_time": median(times) if times else None,
            },
        }
    return result