"""Exercise action-oriented plans and first-screen diversity with fake data."""

from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from pipeline.extract import extract_series
from pipeline.export import _movement_at_reference
from pipeline.recommend import _approach_for_spot, _movement_counts, _utility_plan, _weak_spot_action, today_top3
from tools.make_fake_series import make_fake_series


@pytest.fixture
def movement(tmp_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Generate synthetic rounds and replace their positions with controlled samples."""
    source = tmp_path / "movement.zst"
    make_fake_series(source, games=1, rounds_per_game=12, maps=("testmap",))
    rows = extract_series(source)
    info = {"callouts": [
        {"super": "Attacker Side", "region": "Spawn", "x": 0, "y": 0},
        {"super": "C", "region": "Long", "x": 100, "y": 0},
        {"super": "Mid", "region": "Doors", "x": 200, "y": 0},
        {"super": "C", "region": "Garage", "x": 300, "y": 0},
        {"super": "Defender Side", "region": "Spawn", "x": 400, "y": 0},
        {"super": "B", "region": "Main", "x": 500, "y": 0},
    ]}
    for row in rows:
        attacker = next(key for key, player in row["players"].items() if player["side"] == "attacker")
        defender = next(key for key, player in row["players"].items() if player["side"] == "defender")
        row["players"] = {key: row["players"][key] for key in (attacker, defender)}
        row["samples"] = {label: {attacker: pos, defender: [300, 0]} for label, pos in (
            ("t20", [100, 0]), ("t30", [300, 0]), ("t40", [300, 0]))}
    return rows, info


def test_approach_finder_observation_threshold(movement: tuple[list[dict[str, Any]], dict[str, Any]]) -> None:
    """Require at least ten qualifying attacker-rounds."""
    rows, info = movement
    assert _approach_for_spot("C Garage", _movement_counts(rows[:9], info)) is None
    assert _approach_for_spot("C Garage", _movement_counts(rows[:10], info)) == ("C Long", 10, 10)
    assert _approach_for_spot("Missing", _movement_counts(rows, info)) is None
    assert _approach_for_spot("C Garage", Counter()) is None


def test_approach_finder_share_and_ties(movement: tuple[list[dict[str, Any]], dict[str, Any]]) -> None:
    """Require a 40% share and resolve ties deterministically."""
    rows, info = movement
    for index, row in enumerate(rows[:10]):
        attacker = next(key for key, player in row["players"].items() if player["side"] == "attacker")
        row["samples"]["t20"][attacker] = [100 if index < 4 else 200 if index < 7 else 500, 0]
    counts = _movement_counts(rows[:10], info)
    assert _approach_for_spot("C Garage", counts) == ("C Long", 4, 10)
    counts[("C Garage", "C Long")] -= 1
    counts[("C Garage", "B Site")] += 1
    assert _approach_for_spot("C Garage", counts) is None
    assert _approach_for_spot("C Garage", Counter({("C Garage", "Mid Doors"): 5, ("C Garage", "C Long"): 5})) == ("C Long", 5, 10)


def test_approach_finder_excludes_spawns_and_uses_previous_sample(movement: tuple[list[dict[str, Any]], dict[str, Any]]) -> None:
    """Exclude spawns, defenders, unchanged zones and nonadjacent samples."""
    rows, info = movement
    for index, row in enumerate(rows):
        attacker = next(key for key, player in row["players"].items() if player["side"] == "attacker")
        if index < 2:
            row["samples"]["t20"][attacker] = [0 if index == 0 else 400, 0]
        else:
            row["samples"]["t20"][attacker] = [500, 0]
            row["samples"]["t30"][attacker] = [100, 0]
            row["samples"]["t40"][attacker] = [300, 0]
    counts = _movement_counts(rows, info)
    assert _approach_for_spot("C Garage", counts) == ("C Long", 10, 10)
    assert counts[("C Garage", "Attacker Spawn")] == 0
    assert counts[("C Garage", "Defender Spawn")] == 0
    assert counts[("C Garage", "B Main")] == 0
    assert counts[("C Garage", "C Garage")] == 0
    assert _movement_counts(rows, {"callouts": []}) == Counter()
    malformed = deepcopy(rows[2])
    malformed["samples"]["t30"] = {}
    assert _movement_counts([malformed], info) == Counter()


def test_movement_reference_excludes_same_time_future_and_undated(movement: tuple[list[dict[str, Any]], dict[str, Any]]) -> None:
    """Use only league rounds strictly before a historical reference."""
    rows, info = movement
    counts = _movement_counts(rows[:10], info)
    early = datetime(2026, 1, 1, tzinfo=timezone.utc)
    reference = datetime(2026, 1, 2, tzinfo=timezone.utc)
    future = datetime(2026, 1, 3, tzinfo=timezone.utc)
    buckets = {early: counts, reference: counts, future: counts, None: counts}
    assert _movement_at_reference(buckets, reference, True) == counts
    assert _movement_at_reference(buckets, None, True) == Counter()
    assert _movement_at_reference(buckets, None, False) == Counter({key: value * 4 for key, value in counts.items()})


def test_utility_plan_adds_approach_and_preserves_family_actions() -> None:
    assert _utility_plan("turret", "Turret", "C Garage", "Killjoy", "C Long") == (
        "Killjoy sets up Turret from C Garage: attackers usually reach C Garage through C Long; clear C Garage with utility or a drone."
    )
    assert _utility_plan("alarmbot", "Alarmbot", "B Site", "Killjoy", "Mid") == (
        "Killjoy sets up Alarmbot from B Site: attackers usually reach B Site through Mid; at B Site, use a fast entry to trip it, or shoot it if you see it."
    )
    assert _utility_plan("turret", "Turret", "C Garage", "Killjoy") == (
        "Killjoy sets up Turret from C Garage: clear likely angles around C Garage with utility before you walk in."
    )
    assert "attackers usually reach Mid Window through B Main; hold your first peek" in _utility_plan("recon-bolt", "Recon Bolt", "Mid Window", "Sova", "B Main")
    assert "time your entry for when it fades, or take another lane" in _utility_plan("dark-cover", "Dark Cover", "B Site", "Omen", "B Main")
    assert "don't stack at the entry" in _utility_plan("flashpoint", "Flashpoint", "B Site", "Breach", "B Main")
    assert "keep moving on entry and consider a different plant position" in _utility_plan("nanoswarm", "Nanoswarm", "B Site", "Killjoy", "B Main")


@pytest.mark.parametrize(
    ("ability", "display", "verb"),
    [
        ("zero-point", "ZERO/POINT", "throws"),
        ("recon-bolt", "Recon Bolt", "fires"),
        ("curveball", "Curveball", "throws"),
        ("flashpoint", "Flashpoint", "fires"),
        ("owl-drone", "Owl Drone", "uses"),
        ("dark-cover", "Dark Cover", "uses"),
        ("turret", "Turret", "sets up"),
        ("unknown", "Ability", "uses"),
    ],
)
@pytest.mark.parametrize("approach", [None, "B Main"])
def test_utility_plan_uses_ability_specific_verb(ability: str, display: str, verb: str, approach: str | None) -> None:
    """Use natural ability verbs with and without a measured approach."""
    assert _utility_plan(ability, display, "B Site", "Agent", approach).startswith(f"Agent {verb} {display} from B Site:")


def test_weak_spot_actions_cover_all_situations_without_numbers() -> None:
    situations = [f"{side}:opening:{outcome}" for side in ("attacker", "defender") for outcome in ("won", "lost")]
    situations += [f"{side}:buy:{own}_vs_{other}" for side in ("attacker", "defender") for own in ("full", "eco_force") for other in ("full", "eco_force")]
    plans = [_weak_spot_action(situation) for situation in situations]
    assert len(set(plans)) == len(situations)
    assert all(not any(character.isdigit() for character in plan) for plan in plans)
    assert _weak_spot_action("attacker:buy:full_vs_full") == (
        "On full-buy defence rounds, hold your standard setup and play for retakes: their full-buy attacks convert less often than the league."
    )


def test_today_diversifies_only_within_threshold() -> None:
    def card(title: str, score: float, player: str | None, kind: str = "utility") -> dict:
        return {"feature": "c", "kind": kind, "title": title, "headline": title,
                "player": player, "score": score, "validated": True, "k": 80,
                "n": 100, "league_rate": 0.4, "league_n": 100}

    same = [card("one", 10, "A"), card("two", 9, "A"), card("three", 8, "A")]
    other = card("other", 6, "B")
    assert [item["title"] for item in today_top3(same + [other])] == ["one", "two", "other"]
    other["score"] = 5.99
    assert [item["title"] for item in today_top3(same + [other])] == ["one", "two", "three"]
    other["score"] = 10.01
    other["map"] = "Other"
    assert [item["title"] for item in today_top3(same, other_map_items=[other])] == ["one", "two", "three"]
    different_type = card("type", 6, "A", "pistol_utility")
    assert [item["title"] for item in today_top3(same + [different_type])] == ["one", "two", "type"]
    same[1]["player"] = "B"
    assert [item["title"] for item in today_top3(same + [different_type])] == ["one", "two", "three"]