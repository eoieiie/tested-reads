"""Extract round-level scouting records from a GRID event stream."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from compression.zstd import ZstdFile

_PASS_ONE_TOKENS = (
    b"round-started-freezetime",
    b"round-ended-freezetime",
    b"player-completed-plantBomb",
    b"player-completed-defuseBomb",
    b"player-completed-explodeBomb",
    b"player-killed-player",
    b"team-won-round",
    b"series-!started-game",
    b"game-ended-round",
)
_TIMESTAMP_PATTERN = re.compile(rb'"occurredAt"\s*:\s*"([^"]+)"')
_SERIES_STATE_KEY = "series" + "State"


def _epoch(timestamp: str | bytes) -> float:
    """Convert a GRID ISO timestamp into epoch seconds."""
    text = timestamp.decode("ascii") if isinstance(timestamp, bytes) else timestamp
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def _games(state: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the games represented by a full or partial series state."""
    games = state.get("games", [])
    return [game for game in games if isinstance(game, dict)] if isinstance(games, list) else []


def _current_game(state: dict[str, Any]) -> dict[str, Any] | None:
    """Find the last started game that has not finished."""
    games = _games(state)
    for game in reversed(games):
        if game.get("started") is True and game.get("finished") is False:
            return game
    return games[-1] if games else None


def _positions(state: dict[str, Any]) -> dict[str, list[int | float]]:
    """Collect available player positions from team/player state records."""
    result: dict[str, list[int | float]] = {}
    for game in _games(state):
        teams = game.get("teams", [])
        if not isinstance(teams, list):
            continue
        for team in teams:
            if not isinstance(team, dict):
                continue
            players = team.get("players", [])
            if not isinstance(players, list):
                continue
            for player in players:
                if not isinstance(player, dict):
                    continue
                player_id = player.get("id")
                position = player.get("position")
                if (
                    player_id is not None
                    and isinstance(position, dict)
                    and isinstance(position.get("x"), (int, float))
                    and isinstance(position.get("y"), (int, float))
                ):
                    result[str(player_id)] = [position["x"], position["y"]]
    return result


def _players(game: dict[str, Any], spawns: dict[str, list[int | float]]) -> dict[str, dict[str, Any]]:
    """Flatten a game state's teams into extracted player metadata."""
    result: dict[str, dict[str, Any]] = {}
    teams = game.get("teams", [])
    if not isinstance(teams, list):
        return result
    for team in teams:
        if not isinstance(team, dict):
            continue
        team_id = team.get("id")
        team_name = team.get("name")
        side = team.get("side")
        team_players = team.get("players", [])
        if not isinstance(team_players, list):
            continue
        for player in team_players:
            if not isinstance(player, dict) or player.get("id") is None:
                continue
            player_id = str(player["id"])
            character = player.get("character", {})
            if not isinstance(character, dict):
                character = {}
            inventory = player.get("inventory", {})
            items = inventory.get("items", []) if isinstance(inventory, dict) else []
            has_operator = isinstance(items, list) and any(
                isinstance(item, dict) and str(item.get("id", "")).lower() == "operator"
                for item in items
            )
            position = player.get("position", {})
            spawn = spawns.get(player_id)
            if spawn is None and isinstance(position, dict):
                x, y = position.get("x"), position.get("y")
                if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                    spawn = [x, y]
            result[player_id] = {
                "name": player.get("name"),
                "team_id": team_id,
                "team_name": team_name,
                "side": side,
                "agent": character.get("name", character.get("id")),
                "has_operator": has_operator,
                "loadout_value": player.get("loadoutValue"),
                "money": player.get("money"),
                "spawn": spawn,
            }
    return result


def _event_epoch(envelope: dict[str, Any]) -> float:
    """Read an envelope timestamp as epoch seconds."""
    return _epoch(envelope["occurredAt"])


def _sample_targets(round_data: dict[str, Any]) -> list[tuple[str, float]]:
    """Build sample labels and absolute times needed for one round."""
    buy_end = round_data["buy_end"]
    targets = [(f"t{offset}", buy_end + offset) for offset in (10, 15, 20, 30, 40)]
    plant_t = round_data.get("plant_t")
    if plant_t is not None:
        targets.extend(
            (f"p{offset}", buy_end + plant_t + offset)
            for offset in (5, 10, 15, 20)
        )
    first_kill = round_data.get("first_kill_internal")
    if first_kill is not None:
        targets.extend(
            (label, first_kill + offset)
            for label, offset in (("fk5", 5), ("fk10", 10))
        )
    return targets


def _round_record(
    series_id: str,
    game: dict[str, Any],
    round_number: int,
    started_at: str,
    started_epoch: float,
    state: dict[str, Any],
) -> dict[str, Any]:
    """Create an intermediate record for a started round."""
    game_id = str(game["id"])
    map_data = game.get("map", {})
    map_name = map_data.get("name") if isinstance(map_data, dict) else None
    spawns = _positions(state)
    teams = game.get("teams", [])
    score_before: dict[str, int] = {"attacker": 0, "defender": 0}
    if isinstance(teams, list):
        for team in teams:
            if isinstance(team, dict) and team.get("side") in {"attacker", "defender"}:
                score_before[team["side"]] = int(team.get("score", 0))
    return {
        "series_id": series_id,
        "game_id": game_id,
        "map": map_name,
        "round_number": round_number,
        "started_at": started_at,
        "started_epoch": started_epoch,
        "buy_end": None,
        "score_before": score_before,
        "players": _players(game, spawns),
        "plant": None,
        "plant_t": None,
        "planter": None,
        "winner_side": None,
        "defuse_t": None,
        "explode_t": None,
        "kill_events": [],
        "samples": {},
        "first_kill_internal": None,
    }


def extract_series(path: str | Path) -> list[dict[str, Any]]:
    """Stream a compressed GRID JSONL series twice and return extracted rounds."""
    source = Path(path)
    rounds: list[dict[str, Any]] = []
    round_by_game: dict[tuple[str, str], dict[str, Any]] = {}
    round_numbers: defaultdict[tuple[str, str], int] = defaultdict(int)
    first_game_seen: dict[tuple[str, str], tuple[float, int]] = {}
    rolled_back: set[tuple[str, str]] = set()

    with ZstdFile(source, "rb") as stream:
        for line in stream:
            if not any(token in line for token in _PASS_ONE_TOKENS):
                continue
            envelope = json.loads(line)
            series_id = str(envelope["seriesId"])
            event_epoch = _event_epoch(envelope)
            for event in envelope.get("events", []):
                if not isinstance(event, dict):
                    continue
                state = event.get(_SERIES_STATE_KEY, {})
                if not isinstance(state, dict):
                    state = {}
                game_list = _games(state)
                for state_game in game_list:
                    if state_game.get("id") is not None:
                        game_key = (series_id, str(state_game["id"]))
                        if game_key not in first_game_seen:
                            first_game_seen[game_key] = (event_epoch, len(first_game_seen))

                event_type = event.get("type")
                if event_type == "series-!started-game":
                    target = event.get("target", {})
                    if isinstance(target, dict) and target.get("id") is not None:
                        rolled_back.add((series_id, str(target["id"])))
                    continue

                game = _current_game(state)
                if game is None or game.get("id") is None:
                    continue
                game_key = (series_id, str(game["id"]))
                current_round = round_by_game.get(game_key)

                if event_type == "round-started-freezetime":
                    round_numbers[game_key] += 1
                    started_at = str(envelope["occurredAt"])
                    actor = event.get("actor", {})
                    round_id = str(actor.get("id", envelope.get("correlationId", round_numbers[game_key])))
                    record = _round_record(
                        series_id,
                        game,
                        round_numbers[game_key],
                        started_at,
                        event_epoch,
                        state,
                    )
                    record["round_id"] = round_id
                    record["correlation_id"] = envelope.get("correlationId")
                    rounds.append(record)
                    round_by_game[game_key] = record
                    continue

                if current_round is None:
                    continue
                if event_type == "round-ended-freezetime":
                    current_round["buy_end"] = event_epoch
                    starting_money = {
                        player_id: player_data.get("money")
                        for player_id, player_data in current_round["players"].items()
                    }
                    spawns = {
                        player_id: player_data["spawn"]
                        for player_id, player_data in current_round["players"].items()
                        if player_data.get("spawn") is not None
                    }
                    current_round["players"] = _players(game, spawns)
                    for player_id, money in starting_money.items():
                        if player_id in current_round["players"]:
                            current_round["players"][player_id]["money"] = money
                elif event_type == "player-completed-plantBomb":
                    actor = event.get("actor", {})
                    actor_id = str(actor.get("id")) if isinstance(actor, dict) else ""
                    current_round["plant"] = _positions(state).get(actor_id)
                    buy_end = current_round["buy_end"]
                    current_round["plant_t"] = (
                        round(event_epoch - buy_end, 2) if buy_end is not None else None
                    )
                    current_round["planter"] = actor_id
                elif event_type == "team-won-round":
                    actor = event.get("actor", {})
                    actor_id = str(actor.get("id")) if isinstance(actor, dict) else ""
                    winning_team = next(
                        (
                            team
                            for team in game.get("teams", [])
                            if isinstance(team, dict) and str(team.get("id")) == actor_id
                        ),
                        None,
                    )
                    if winning_team is not None:
                        current_round["winner_side"] = winning_team.get("side")
                elif event_type == "player-completed-defuseBomb":
                    buy_end = current_round["buy_end"]
                    current_round["defuse_t"] = (
                        round(event_epoch - buy_end, 2) if buy_end is not None else None
                    )
                elif event_type == "player-completed-explodeBomb":
                    buy_end = current_round["buy_end"]
                    current_round["explode_t"] = (
                        round(event_epoch - buy_end, 2) if buy_end is not None else None
                    )
                elif event_type == "player-killed-player":
                    actor = event.get("actor", {})
                    target = event.get("target", {})
                    if not isinstance(actor, dict) or not isinstance(target, dict):
                        continue
                    killer, victim = actor.get("id"), target.get("id")
                    if killer is None or victim is None:
                        continue
                    positions = _positions(state)
                    current_round["kill_events"].append(
                        {
                            "epoch": event_epoch,
                            "killer": str(killer),
                            "victim": str(victim),
                            "killer_xy": positions.get(str(killer)),
                            "victim_xy": positions.get(str(victim)),
                        }
                    )
                elif event_type == "game-ended-round":
                    continue

    output_rounds: list[dict[str, Any]] = []
    sample_requests: list[tuple[int, str, float]] = []
    for round_index, record in enumerate(rounds):
        game_key = (record["series_id"], record["game_id"])
        if game_key in rolled_back or record["buy_end"] is None:
            continue
        players = record["players"]
        kill_output: list[dict[str, Any]] = []
        deaths: dict[str, float] = {}
        first_valid_kill: dict[str, Any] | None = None
        for kill_event in sorted(record["kill_events"], key=lambda kill: kill["epoch"]):
            relative_time = round(kill_event["epoch"] - record["buy_end"], 2)
            kill_output.append(
                {
                    "t": relative_time,
                    "killer": kill_event["killer"],
                    "victim": kill_event["victim"],
                    "killer_xy": kill_event["killer_xy"],
                    "victim_xy": kill_event["victim_xy"],
                }
            )
            deaths[kill_event["victim"]] = relative_time
            killer_info = players.get(kill_event["killer"], {})
            victim_info = players.get(kill_event["victim"], {})
            if (
                kill_event["killer"] != kill_event["victim"]
                and killer_info.get("team_id") != victim_info.get("team_id")
                and first_valid_kill is None
            ):
                first_valid_kill = {
                    "t": relative_time,
                    "killer_side": killer_info.get("side"),
                }
                record["first_kill_internal"] = kill_event["epoch"]
        game_index = sorted(
            (
                (seen_at, order, candidate_series, candidate_game)
                for (candidate_series, candidate_game), (seen_at, order) in first_game_seen.items()
                if (candidate_series, candidate_game) not in rolled_back
            )
        )
        index_by_game = {
            (candidate_series, candidate_game): index
            for index, (_, _, candidate_series, candidate_game) in enumerate(game_index)
        }
        result = {
            "series_id": record["series_id"],
            "game_id": record["game_id"],
            "game_index": index_by_game[game_key],
            "map": record["map"],
            "round_number": record["round_number"],
            "started_at": record["started_at"],
            "buy_end": float(record["buy_end"]),
            "score_before": record["score_before"],
            "players": players,
            "plant": record["plant"],
            "plant_t": record["plant_t"],
            "planter": record["planter"],
            "winner_side": record["winner_side"],
            "defuse_t": record["defuse_t"],
            "explode_t": record["explode_t"],
            "casts": [],
            "kills": kill_output,
            "first_kill": first_valid_kill,
            "deaths": deaths,
            "samples": {},
        }
        record["output"] = result
        output_rounds.append(result)
        for label, target_epoch in _sample_targets(record):
            result["samples"][label] = {}
            sample_requests.append((round_index, label, target_epoch))

    requests_by_time = [(round_index, label, target) for round_index, label, target in sample_requests]
    best_samples: dict[tuple[int, str], tuple[float, dict[str, list[int | float]]]] = {}
    if requests_by_time:
        with ZstdFile(source, "rb") as stream:
            for line in stream:
                timestamp_match = _TIMESTAMP_PATTERN.search(line[:400])
                if timestamp_match is None:
                    continue
                event_epoch = _epoch(timestamp_match.group(1))
                matching_requests = [
                    (round_index, label, target_epoch)
                    for round_index, label, target_epoch in requests_by_time
                    if abs(event_epoch - target_epoch) <= 1.0
                ]
                if not matching_requests:
                    continue
                envelope = json.loads(line)
                positions: dict[str, list[int | float]] = {}
                for event in envelope.get("events", []):
                    if not isinstance(event, dict):
                        continue
                    state = event.get(_SERIES_STATE_KEY, {})
                    if isinstance(state, dict):
                        positions = _positions(state)
                    if positions:
                        break
                if not positions:
                    continue
                for round_index, label, target_epoch in matching_requests:
                    distance = abs(event_epoch - target_epoch)
                    request_key = (round_index, label)
                    old_sample = best_samples.get(request_key)
                    if old_sample is None or distance < old_sample[0]:
                        best_samples[request_key] = (distance, positions)

    for (round_index, label), (_, positions) in best_samples.items():
        rounds[round_index]["output"]["samples"][label] = positions
    return output_rounds


def extract_casts(supplement_path: str | Path | None, rounds: list[dict[str, Any]]) -> None:
    """Attach in-range ability casts from one compressed supplement to rounds."""
    for round_data in rounds:
        round_data["casts"] = []
        round_data["gap_exceeded"] = None
    if supplement_path is None:
        return
    source = Path(supplement_path)
    if not source.is_file():
        return

    eligible_rounds = [
        round_data
        for round_data in rounds
        if round_data.get("buy_end") is not None and round_data.get("started_at") is not None
    ]
    for round_data in eligible_rounds:
        round_data["gap_exceeded"] = False
    with ZstdFile(source, "rb") as stream:
        for line in stream:
            cast = json.loads(line)
            cast_series = str(cast.get("series_id", ""))
            cast_game = str(cast.get("game_id", ""))
            cast_epoch = _epoch(cast["occurred_at"])
            candidates = [
                round_data
                for round_data in eligible_rounds
                if round_data["series_id"] == cast_series
                and round_data["game_id"] == cast_game
                and _epoch(round_data["started_at"]) <= cast_epoch
            ]
            if not candidates:
                continue
            round_data = max(candidates, key=lambda item: _epoch(item["started_at"]))
            if cast.get("quality") == "gap_exceeded":
                round_data["gap_exceeded"] = True
            relative_time = round(cast_epoch - round_data["buy_end"], 2)
            if not -30 <= relative_time <= 60:
                continue
            position_source = cast.get("interpolated", {})
            position = position_source.get("position") if isinstance(position_source, dict) else None
            if cast.get("quality") == "gap_exceeded":
                position = None
                frames = [
                    frame
                    for frame in (cast.get("frame_before"), cast.get("frame_after"))
                    if isinstance(frame, dict)
                    and isinstance(frame.get("position"), dict)
                    and isinstance(frame.get("offset_ms"), (int, float))
                ]
                if frames:
                    position = min(
                        frames,
                        key=lambda frame: abs(frame.get("offset_ms", float("inf"))),
                    )["position"]
            if not isinstance(position, dict):
                continue
            x, y = position.get("x"), position.get("y")
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                continue
            round_data["casts"].append(
                {
                    "t": relative_time,
                    "player": str(cast.get("player_id", "")),
                    "ability": cast.get("ability"),
                    "slot": cast.get("slot"),
                    "x": x,
                    "y": y,
                }
            )


def backfill_sampling_gaps(
    rounds: list[dict[str, Any]], data_directory: Path, supplement_name: str,
) -> None:
    """Recover missing gap flags from a supplement without changing saved casts."""
    if not supplement_name or all(isinstance(row.get("gap_exceeded"), bool) for row in rounds):
        return
    name = Path(supplement_name)
    paths = [name] if name.is_absolute() else [
        data_directory / name,
        data_directory / "val-ability-supplements" / name,
        data_directory / "val" / name,
    ]
    source = next((path for path in paths if path.is_file()), None)
    if source is None:
        return
    copies = [row.copy() for row in rounds]
    extract_casts(source, copies)
    for row, copy in zip(rounds, copies):
        if not isinstance(row.get("gap_exceeded"), bool):
            row["gap_exceeded"] = copy["gap_exceeded"]


def sampling_gap_quality(rounds: list[dict[str, Any]]) -> dict[str, int]:
    """Count rounds with observed cast-sampling gaps and unknown quality status."""
    return {
        "gap_exceeded_rounds": sum(row.get("gap_exceeded") is True for row in rounds),
        "gap_status_unknown_rounds": sum(not isinstance(row.get("gap_exceeded"), bool) for row in rounds),
    }