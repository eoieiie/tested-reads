"""Generate deterministic, fake GRID-like event streams for tests and demos."""

from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from compression.zstd import compress


def make_fake_series(
    path: str | Path,
    seed: int = 0,
    games: int = 1,
    rounds_per_game: int = 6,
) -> None:
    """Write a deterministic fake event stream as zstd-compressed JSON Lines."""
    if games < 1 or rounds_per_game < 1:
        raise ValueError("games and rounds_per_game must be positive")

    rng = random.Random(seed)
    output: list[str] = []
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    sequence_number = 0
    teams = [
        {"id": "fake-t1", "name": "Fake Alpha"},
        {"id": "fake-t2", "name": "Fake Bravo"},
    ]
    players = [
        {
            "id": f"fake-p{index:02d}",
            "name": f"Player{index:02d}",
            "type": "player",
            "teamId": "fake-t1" if index <= 5 else "fake-t2",
        }
        for index in range(1, 11)
    ]
    characters = ["Jett", "Sova", "Sage", "Omen", "Killjoy", "Raze", "Skye", "Cypher", "Viper", "Breach"]
    abilities = ["dash", "recon", "heal", "smoke", "turret", "blast", "flash", "trap", "wall", "stun"]
    weapons = ["vandal", "phantom", "spectre", "bulldog", "guardian"]

    for game_number in range(1, games + 1):
        series_id = f"fake-series-{game_number:02d}"
        for round_number in range(1, rounds_per_game + 1):
            switched = round_number > rounds_per_game / 2
            side_by_team = {
                "fake-t1": "defender" if switched else "attacker",
                "fake-t2": "attacker" if switched else "defender",
            }
            round_id = f"fake-g{game_number:02d}-r{round_number:02d}"
            starting_players = [
                {**player, "side": side_by_team[str(player["teamId"])]} for player in players
            ]
            round_players: list[dict[str, object]] = []
            for player in players:
                player_state: dict[str, object] = {
                    **player,
                    "side": side_by_team[str(player["teamId"])],
                }
                round_players.append(player_state)

            defender_indices = [
                index for index, player in enumerate(round_players) if player["side"] == "defender"
            ]
            operator_holder = (
                rng.choice(defender_indices)
                if round_number % 2 == 0 or rounds_per_game == 1
                else None
            )
            for index, player_state in enumerate(round_players):
                inventory_id = "operator" if index == operator_holder else rng.choice(weapons)
                player_state.update(
                    {
                        "inventory": {"items": [{"id": inventory_id}]},
                        "loadoutValue": rng.randrange(1_000, 5_001),
                        "character": {
                            "id": f"fake-agent-{index + 1:02d}",
                            "name": characters[index],
                        },
                        "position": {"x": rng.randrange(0, 101), "y": rng.randrange(0, 101)},
                    }
                )

            teams_state = [
                {
                    **team,
                    "side": side_by_team[str(team["id"])],
                    "playerIds": [
                        str(player["id"])
                        for player in round_players
                        if player["teamId"] == team["id"]
                    ],
                }
                for team in teams
            ]
            full_state: dict[str, object] = {
                "game": {"id": f"fake-game-{game_number:02d}", "roundNumber": round_number},
                "teams": teams_state,
                "players": round_players,
            }
            partial_state = {
                "players": [
                    {
                        "id": player["id"],
                        "name": player["name"],
                        "position": player["position"],
                    }
                    for player in round_players
                ]
            }
            attackers = [player for player in round_players if player["side"] == "attacker"]
            defenders = [player for player in round_players if player["side"] == "defender"]
            events: list[tuple[dict[str, str], str, dict[str, str], dict[str, object], bool]] = [
                (
                    {"id": round_id, "type": "round"},
                    "started",
                    {"id": "freezetime", "type": "freezetime"},
                    {"game": full_state["game"], "teams": teams_state, "players": starting_players},
                    True,
                ),
                (
                    {"id": round_id, "type": "round"},
                    "ended",
                    {"id": "freezetime", "type": "freezetime"},
                    full_state,
                    True,
                ),
            ]

            for _ in range(3):
                actor = rng.choice(round_players)
                events.append(
                    (
                        {"id": str(actor["id"]), "type": "player"},
                        "used",
                        {"id": rng.choice(abilities), "type": "ability"},
                        partial_state,
                        False,
                    )
                )
            for _ in range(3):
                actor = rng.choice(attackers)
                target = rng.choice(defenders)
                events.append(
                    (
                        {"id": str(actor["id"]), "type": "player"},
                        "damaged",
                        {"id": str(target["id"]), "type": "player"},
                        partial_state,
                        False,
                    )
                )

            killer = rng.choice(attackers)
            victim = rng.choice(defenders)
            events.append(
                (
                    {"id": str(killer["id"]), "type": "player"},
                    "killed",
                    {"id": str(victim["id"]), "type": "player"},
                    partial_state,
                    False,
                )
            )
            if round_number % 3 == 1:
                planter = rng.choice(attackers)
                events.append(
                    (
                        {"id": str(planter["id"]), "type": "player"},
                        "completed",
                        {"id": "fake-plant", "type": "plantBomb"},
                        full_state,
                        True,
                    )
                )
            events.append(
                (
                    {"id": f"fake-game-{game_number:02d}", "type": "game"},
                    "ended",
                    {"id": round_id, "type": "round"},
                    full_state,
                    True,
                )
            )

            for actor, action, target, series_state, includes_full_state in events:
                sequence_number += 1
                event = {
                    "id": f"fake-event-{sequence_number:05d}",
                    "type": f"{actor['type']}-{action}-{target['type']}",
                    "actor": actor,
                    "action": action,
                    "target": target,
                    "seriesState": series_state,
                    "seriesStateDelta": {} if includes_full_state else series_state,
                    "includesFullState": includes_full_state,
                }
                envelope = {
                    "id": f"fake-envelope-{sequence_number:05d}",
                    "correlationId": f"fake-correlation-{game_number:02d}-{round_number:02d}",
                    "occurredAt": timestamp.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                    "seriesId": series_id,
                    "sequenceNumber": sequence_number,
                    "events": [event],
                    "_fake": "fake-grid-v1",
                }
                output.append(json.dumps(envelope, separators=(",", ":"), sort_keys=True))
                timestamp += timedelta(milliseconds=1)

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    data = ("\n".join(output) + "\n").encode("utf-8")
    destination.write_bytes(compress(data))


def main() -> None:
    """Parse command-line options and generate the requested stream."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--games", type=int, default=1)
    parser.add_argument("--rounds-per-game", type=int, default=6)
    args = parser.parse_args()
    make_fake_series(args.path, args.seed, args.games, args.rounds_per_game)


if __name__ == "__main__":
    main()