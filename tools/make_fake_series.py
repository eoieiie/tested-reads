"""Generate deterministic, fake GRID-like event streams for tests and demos."""

from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from compression.zstd import ZstdDecompressor, compress


def make_fake_series(
    path: str | Path,
    seed: int = 0,
    games: int = 2,
    rounds_per_game: int = 12,
    maps: tuple[str, ...] = ("fakemapa", "fakemapb"),
    rollback_game: bool = False,
    player_card_bias: bool = False,
    include_context: bool = False,
) -> None:
    """Write a deterministic fake event stream as zstd-compressed JSON Lines."""
    if games < 1 or rounds_per_game < 1:
        raise ValueError("games and rounds_per_game must be positive")
    if not maps or any(not map_name for map_name in maps):
        raise ValueError("maps must contain non-empty names")

    rng = random.Random(seed)
    output: list[str] = []
    sequence_number = 0
    series_id = "fake-series-01"
    teams = [
        {"id": "fake-t1", "name": "Fake Alpha"},
        {"id": "fake-t2", "name": "Fake Bravo"},
    ]
    players = [
        {
            "id": f"fake-p{index:02d}",
            "name": f"Player{index:02d}",
            "team_id": "fake-t1" if index <= 5 else "fake-t2",
        }
        for index in range(1, 11)
    ]
    agents = ("killjoy", "jett", "omen", "sova", "raze")
    abilities = ("dash", "recon", "smoke", "turret", "blast")
    weapons = ("vandal", "phantom", "spectre", "bulldog", "guardian")
    base_time = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def emit(
        game_number: int,
        round_number: int,
        at: datetime,
        actor: dict[str, str],
        action: str,
        target: dict[str, str],
        state: dict[str, Any],
        full_state: bool,
    ) -> None:
        nonlocal sequence_number
        sequence_number += 1
        event = {
            "id": f"fake-event-{sequence_number:05d}",
            "type": f"{actor['type']}-{action}-{target['type']}",
            "actor": actor,
            "action": action,
            "target": target,
            "seriesState": state,
            "seriesStateDelta": {} if full_state else state,
            "includesFullState": full_state,
        }
        envelope = {
            "id": f"fake-envelope-{sequence_number:05d}",
            "correlationId": f"fake-correlation-{game_number:02d}-{round_number:02d}",
            "occurredAt": at.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "seriesId": series_id,
            "sequenceNumber": sequence_number,
            "events": [event],
            "_fake": "fake-grid-v1",
        }
        output.append(json.dumps(envelope, separators=(",", ":")))

    def make_full_state(game_history: list[dict[str, Any]]) -> dict[str, Any]:
        return {"id": series_id, "games": game_history}

    def map_definition(map_name: str, map_index: int) -> dict[str, Any]:
        if map_name == "fakemapa":
            sites = ((2200, 2400), (7600, 7600))
        elif map_name == "fakemapb":
            sites = ((2400, 7600), (7600, 2400))
        else:
            sites = ((2200, 2200 + (map_index % 3) * 400), (7600, 7600 - (map_index % 3) * 400))
        return {
            "id": f"fake-map-{map_name}",
            "name": map_name,
            "bounds": {"min": {"x": 0, "y": 0}, "max": {"x": 10000, "y": 10000}},
            "sites": sites,
        }

    def position_for(
        player_index: int,
        elapsed: float,
        side: str,
        site: tuple[int, int],
        spawns: list[tuple[int, int]],
        offsets: list[tuple[int, int]],
    ) -> dict[str, int]:
        team_index = 0 if side == "attacker" else 1
        start = (spawns[team_index][0] + offsets[player_index][0], spawns[team_index][1] + offsets[player_index][1])
        fraction = min(max(elapsed / 60.0, 0.0), 1.0)
        return {
            "x": round(start[0] + (site[0] - start[0]) * fraction),
            "y": round(start[1] + (site[1] - start[1]) * fraction),
        }

    game_history: list[dict[str, Any]] = []
    if rollback_game:
        rollback_map = map_definition(maps[0], 0)
        rollback_map.pop("sites")
        rollback_teams = []
        for team_index, team in enumerate(teams):
            side = "attacker" if team_index == 0 else "defender"
            team_players = []
            for player_index, player in enumerate(players):
                if player["team_id"] != team["id"]:
                    continue
                agent = agents[player_index % len(agents)]
                team_players.append(
                    {
                        "id": player["id"],
                        "name": player["name"],
                        "character": {"id": f"fake-agent-{agent}", "name": agent},
                        "inventory": {
                            "items": [
                                {
                                    "id": "vandal",
                                    "name": "Vandal",
                                    "quantity": 1,
                                    "equipped": True,
                                    "stashed": False,
                                    "statePath": "inventory.vandal",
                                }
                            ]
                        },
                        "loadoutValue": 0,
                        "position": {"x": 1200 if team_index == 0 else 8800, "y": 5000},
                        "alive": True,
                    }
                )
            rollback_teams.append(
                {"id": team["id"], "name": team["name"], "side": side, "players": team_players}
            )
        rollback_game_state = {
            "id": "fake-game-rollback",
            "sequenceNumber": 0,
            "started": True,
            "finished": False,
            "map": rollback_map,
            "teams": rollback_teams,
        }
        rollback_state = make_full_state([rollback_game_state])
        emit(
            0,
            0,
            base_time,
            {"id": series_id, "type": "series"},
            "started",
            {"id": rollback_game_state["id"], "type": "game"},
            rollback_state,
            True,
        )
        emit(
            0,
            0,
            base_time + timedelta(milliseconds=1),
            {"id": series_id, "type": "series"},
            "!started",
            {"id": rollback_game_state["id"], "type": "game"},
            rollback_state,
            True,
        )

    for game_index in range(games):
        game_number = game_index + 1
        game_id = f"fake-game-{game_number:02d}"
        if game_history:
            game_history[-1]["finished"] = True
        selected_map = map_definition(maps[game_index % len(maps)], game_index)
        site_centers = selected_map.pop("sites")
        agent_for_player = [agents[index % len(agents)] for index in range(len(players))]
        current_game: dict[str, Any] = {
            "id": game_id,
            "sequenceNumber": game_number,
            "started": True,
            "finished": False,
            "map": selected_map,
            "teams": [],
        }
        game_history.append(current_game)
        game_start = base_time + timedelta(seconds=(rounds_per_game * 85 + 10) * game_index)
        scores = {str(team["id"]): 0 for team in teams}
        if rollback_game and game_index == 0:
            game_start += timedelta(milliseconds=2)

        if include_context:
            for action, actor in (("banned", teams[0]), ("picked", teams[1])):
                emit(game_number, 0, game_start, {**actor, "type": "team"}, action,
                     {"id": selected_map["id"], "name": selected_map["name"], "type": "map"},
                     make_full_state(game_history), True)
            emit(game_number, 0, game_start, {"id": series_id, "type": "series"}, "picked",
                 {"id": selected_map["id"], "name": selected_map["name"], "type": "map"},
                 make_full_state(game_history), True)

        for round_number in range(1, rounds_per_game + 1):
            start_at = game_start + timedelta(seconds=(round_number - 1) * 85)
            switched = round_number > rounds_per_game / 2
            side_by_team = {
                "fake-t1": "defender" if switched else "attacker",
                "fake-t2": "attacker" if switched else "defender",
            }
            site = site_centers[(round_number - 1) % len(site_centers)]
            spawns = [(1200, 5000), (8800, 5000)]
            offsets = [(rng.randrange(-180, 181), rng.randrange(-180, 181)) for _ in players]
            operator_holder = None
            if round_number % 3 == 0:
                defender_ids = [
                    index for index, player in enumerate(players)
                    if side_by_team[str(player["team_id"])] == "defender"
                ]
                operator_holder = rng.choice(defender_ids)
            loadouts = [rng.randrange(1_000, 5_001) for _ in players]
            weapons_for_player = [rng.choice(weapons) for _ in players]
            if operator_holder is not None:
                weapons_for_player[operator_holder] = "operator"
            money_for_player = [rng.randrange(800, 8_001) for _ in players]

            def round_players(elapsed: float, planted: bool = False) -> list[dict[str, Any]]:
                round_result: list[dict[str, Any]] = []
                for player_index, player in enumerate(players):
                    side = side_by_team[str(player["team_id"])]
                    position = position_for(player_index, elapsed, side, site, spawns, offsets)
                    if player_card_bias and side == "defender" and (
                        player_index == 0 or (player_index == 5 and round_number % 5 == 0)
                    ):
                        position = {"x": site_centers[0][0], "y": site_centers[0][1]}
                    if planted and player_index == planter_index:
                        position = {
                            "x": site[0] + rng.randrange(-200, 201),
                            "y": site[1] + rng.randrange(-200, 201),
                        }
                    items = [
                        {
                            "id": weapons_for_player[player_index],
                            "name": weapons_for_player[player_index].title(),
                            "quantity": 1,
                            "equipped": True,
                            "stashed": False,
                            "statePath": f"inventory.{weapons_for_player[player_index]}",
                        }
                    ]
                    round_result.append(
                        {
                            "id": player["id"],
                            "name": player["name"],
                            "character": {
                                "id": f"fake-agent-{agent_for_player[player_index]}",
                                "name": agent_for_player[player_index],
                            },
                            "inventory": {"items": items},
                            **({"abilities": [{"name": "fake-ultimate", "ready": player_index % 2 == 0},
                                               {"name": "fake-other", "ready": True}]} if include_context else {}),
                            "loadoutValue": loadouts[player_index],
                            "money": max(
                                0,
                                money_for_player[player_index]
                                - int(elapsed * (player_index + 1)),
                            ),
                            "position": position,
                            "alive": True,
                        }
                    )
                return round_result

            attackers = [
                index for index, player in enumerate(players)
                if side_by_team[str(player["team_id"])] == "attacker"
            ]
            defenders = [
                index for index, player in enumerate(players)
                if side_by_team[str(player["team_id"])] == "defender"
            ]
            killer_index = rng.choice(attackers)
            victim_index = rng.choice(defenders)
            planter_index = rng.choice(attackers)

            def state_for(elapsed: float, planted: bool = False) -> dict[str, Any]:
                current_players = round_players(elapsed, planted)
                teams_state = [
                    {
                        "id": team["id"],
                        "name": team["name"],
                        "side": side_by_team[str(team["id"])],
                        "score": scores[str(team["id"])],
                        "players": [
                            current_players[player_index]
                            for player_index, player in enumerate(players)
                            if player["team_id"] == team["id"]
                        ],
                    }
                    for team in teams
                ]
                current_game["teams"] = teams_state
                return make_full_state(game_history)

            starting_state = state_for(0)
            emit(
                game_number,
                round_number,
                start_at,
                {"id": f"fake-g{game_number:02d}-r{round_number:02d}", "type": "round"},
                "started",
                {"id": "freezetime", "type": "freezetime"},
                starting_state,
                True,
            )
            if include_context and round_number % 2 == 1:
                emit(game_number, round_number, start_at + timedelta(seconds=5),
                     {"id": "freezetime", "type": "freezetime"}, "started",
                     {"id": "fake-timeout", "type": "timeout"}, starting_state, True)
            buy_state = state_for(15)
            emit(
                game_number,
                round_number,
                start_at + timedelta(seconds=15),
                {"id": f"fake-g{game_number:02d}-r{round_number:02d}", "type": "round"},
                "ended",
                {"id": "freezetime", "type": "freezetime"},
                buy_state,
                True,
            )

            partial_events: list[tuple[float, str, int, int | None]] = [
                (5, "ability", rng.choice(range(10)), None),
                (10, "kill", killer_index, victim_index),
                (15, "ability", rng.choice(range(10)), None),
                (20, "damage", rng.choice(attackers), rng.choice(defenders)),
                (25, "ability", rng.choice(range(10)), None),
                (30, "damage", rng.choice(attackers), rng.choice(defenders)),
                (35, "collect", rng.choice(range(10)), None),
                (40, "collect", rng.choice(range(10)), None),
                (45, "collect", rng.choice(range(10)), None),
                (50, "damage", rng.choice(attackers), rng.choice(defenders)),
                (60, "collect", rng.choice(range(10)), None),
            ]
            for offset, event_kind, actor_index, target_index in partial_events:
                elapsed = 15 + offset
                state_players = round_players(elapsed)
                partial_teams = [
                    {
                        "id": team["id"],
                        "name": team["name"],
                        "side": side_by_team[str(team["id"])],
                        "players": [
                            {"id": state_players[player_index]["id"], "position": state_players[player_index]["position"]}
                            for player_index, player in enumerate(players)
                            if player["team_id"] == team["id"]
                        ],
                    }
                    for team in teams
                ]
                partial_state = {"id": series_id, "games": [{"id": game_id, "teams": partial_teams}]}
                actor = {"id": str(players[actor_index]["id"]), "type": "player"}
                if event_kind == "ability":
                    action = "used"
                    target = {"id": rng.choice(abilities), "type": "ability"}
                elif event_kind == "damage":
                    action = "damaged"
                    target = {"id": str(players[target_index]["id"]), "type": "player"}
                elif event_kind == "kill":
                    action = "killed"
                    target = {"id": str(players[target_index]["id"]), "type": "player"}
                else:
                    action = "collected"
                    target = {"id": "fake-armor", "type": "item"}
                emit(
                    game_number,
                    round_number,
                    start_at + timedelta(seconds=elapsed),
                    actor,
                    action,
                    target,
                    partial_state,
                    False,
                )
                if round_number % 3 == 1 and offset == 30:
                    plant_state = state_for(45.1, planted=True)
                    planter = players[planter_index]
                    emit(
                        game_number,
                        round_number,
                        start_at + timedelta(seconds=45.1),
                        {"id": str(planter["id"]), "type": "player"},
                        "completed",
                        {"id": "fake-plant", "type": "plantBomb"},
                        plant_state,
                        True,
                    )
                    if include_context:
                        emit(game_number, round_number, start_at + timedelta(seconds=46),
                             {"id": str(players[victim_index]["id"]), "type": "player"},
                             "completed", {"id": "fake-defuse-start", "type": "beginDefuseBomb"},
                             plant_state, True)
            end_elapsed = 80
            end_state = state_for(end_elapsed)
            round_state = {"id": series_id, "games": [end_state["games"][-1]]}
            winner_team = rng.choice(teams)
            if round_number % 6 == 1:
                emit(
                    game_number,
                    round_number,
                    start_at + timedelta(seconds=76),
                    {"id": str(players[planter_index]["id"]), "type": "player"},
                    "completed",
                    {"id": "fake-defuse", "type": "defuseBomb"},
                    round_state,
                    False,
                )
            elif round_number % 6 == 4:
                emit(
                    game_number,
                    round_number,
                    start_at + timedelta(seconds=76),
                    {"id": str(players[planter_index]["id"]), "type": "player"},
                    "completed",
                    {"id": "fake-explode", "type": "explodeBomb"},
                    round_state,
                    False,
                )
            emit(
                game_number,
                round_number,
                start_at + timedelta(seconds=77),
                {"id": str(winner_team["id"]), "type": "team"},
                "won",
                {"id": f"fake-g{game_number:02d}-r{round_number:02d}", "type": "round"},
                round_state,
                False,
            )
            emit(
                game_number,
                round_number,
                start_at + timedelta(seconds=end_elapsed),
                {"id": game_id, "type": "game"},
                "ended",
                {"id": f"fake-g{game_number:02d}-r{round_number:02d}", "type": "round"},
                end_state,
                True,
            )
            scores[str(winner_team["id"])] += 1

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    data = ("\n".join(output) + "\n").encode("utf-8")
    destination.write_bytes(compress(data))


def make_fake_supplement(
    series_path: str | Path,
    out_path: str | Path,
    seed: int = 0,
    include_context: bool = False,
) -> None:
    """Write deterministic fake ability casts for rounds in a generated series."""
    rng = random.Random(seed)
    text = ZstdDecompressor().decompress(Path(series_path).read_bytes()).decode("utf-8")
    round_starts: dict[str, dict[str, Any]] = {}
    rounds: list[dict[str, Any]] = []
    for line in text.splitlines():
        envelope = json.loads(line)
        for event in envelope.get("events", []):
            if event.get("type") != "round-started-freezetime":
                continue
            game = event["seriesState"]["games"][-1]
            round_starts[envelope["correlationId"]] = {
                "series_id": envelope["seriesId"],
                "game_id": game["id"],
                "started_at": datetime.fromisoformat(envelope["occurredAt"].replace("Z", "+00:00")),
                "players": [
                    player["id"]
                    for team in game["teams"]
                    for player in team["players"]
                ],
            }
        if envelope["correlationId"] in round_starts:
            for event in envelope.get("events", []):
                if event.get("type") == "round-ended-freezetime":
                    rounds.append(round_starts[envelope["correlationId"]])

    records: list[str] = []
    for round_index, round_data in enumerate(rounds):
        for cast_index, offset in enumerate((10, 35)):
            occurred_at = round_data["started_at"] + timedelta(seconds=offset)
            x, y = rng.randrange(1_000, 9_001), rng.randrange(1_000, 9_001)
            gap_exceeded = (round_index + cast_index) % 2 == 0
            records.append(
                json.dumps(
                    {
                        "series_id": round_data["series_id"],
                        "game_id": round_data["game_id"],
                        "grid_event_id": f"fake-cast-{round_index:04d}-{cast_index}",
                        "in_grid": True,
                        "occurred_at": occurred_at.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                        "player_id": rng.choice(round_data["players"]),
                        "ability": rng.choice(("dash", "recon", "smoke", "turret")),
                        "slot": rng.choice(("ability1", "ability2", "signature", "ultimate")),
                        "charges_consumed": 1,
                        "frame_before": {
                            "offset_ms": -125,
                            "position": {"x": x - 10, "y": y - 10, "z": 0},
                        },
                        "frame_after": {
                            "offset_ms": 250,
                            "position": {"x": x + 10, "y": y + 10, "z": 0},
                        },
                        "interpolated": {"position": {"x": x, "y": y, "z": 0}},
                        "quality": "gap_exceeded" if gap_exceeded else "interpolated",
                    },
                    separators=(",", ":"),
                )
            )
    if include_context:
        records.append(json.dumps({**json.loads(records[0]), "_fake": "fake-grid-v1", "ability": "fake-ultimate", "slot": "ULTIMATE"}))
    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(compress(("\n".join(records) + "\n").encode("utf-8")))


def main() -> None:
    """Parse command-line options and generate the requested stream."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--games", type=int, default=2)
    parser.add_argument("--rounds-per-game", type=int, default=12)
    parser.add_argument("--rollback-game", action="store_true")
    args = parser.parse_args()
    make_fake_series(
        args.path,
        args.seed,
        args.games,
        args.rounds_per_game,
        rollback_game=args.rollback_game,
    )


if __name__ == "__main__":
    main()