"""Exercise action-oriented plans and first-screen diversity with fake data."""

from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from pipeline.extract import extract_series
from pipeline.export import _movement_at_reference
from pipeline.recommend import _approach_for_spot, _movement_counts, _selected_approach, _utility_plan, _weak_spot_action, today_top3, utility_to_clear
from pipeline.team_names import team_id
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
        row["plant_t"] = None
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


def test_movement_excludes_site_parent_and_postplant_origins(movement: tuple[list[dict[str, Any]], dict[str, Any]]) -> None:
    """Keep only approaches before the plant and outside sites or the parent area."""
    rows, info = movement
    info["callouts"].extend([
        {"super": "A", "region": "Site", "x": 600, "y": 0},
        {"super": "C", "region": "C", "x": 700, "y": 0},
        {"super": "Mid", "region": "Market", "x": 800, "y": 0},
    ])
    for index, row in enumerate(rows):
        attacker = next(key for key, player in row["players"].items() if player["side"] == "attacker")
        row["samples"]["t20"][attacker] = [600 if index < 3 else 700 if index < 6 else 800, 0]
        row["plant_t"] = 25 if index >= 9 else 35
    counts = _movement_counts(rows, info)
    assert counts[("C Garage", "A Site")] == 0
    assert counts[("C Garage", "C")] == 0
    assert counts[("C Garage", "Mid Market")] == 3
    assert _approach_for_spot("C Garage", Counter({("C Garage", "A Site"): 10})) is None


def test_weak_spot_plans_report_measured_counts() -> None:
    """All situation plans explain the measured result without invented tactics."""
    for side in ("attacker", "defender"):
        for condition in ("opening:won", "opening:lost", "buy:full_vs_full", "buy:full_vs_eco_force", "buy:eco_force_vs_full", "buy:eco_force_vs_eco_force"):
            plan = _weak_spot_action(f"{side}:{condition}", 10, 31, 0.53)
            assert "10 of 31" in plan and "league 53%" in plan
            assert plan.startswith("If ")
            assert not any(word in plan.lower() for word in ("set up", "setup", "expect"))
            assert not any(word in plan.lower() for word in ("retake", "crossfire", "trade", "weapon", "contest"))


def test_selected_approach_prefers_opponent_and_falls_back() -> None:
    """Use opponent data only when it meets both support thresholds."""
    league = Counter({("C Garage", "Mid Doors"): 15, ("C Garage", "B Main"): 5})
    opponent = Counter({("C Garage", "C Long"): 4, ("C Garage", "Mid Doors"): 3, ("C Garage", "B Main"): 3})
    assert _selected_approach("C Garage", opponent, league) == ("C Long", 4, 10, "opponent")
    opponent[("C Garage", "C Long")] -= 1
    assert _selected_approach("C Garage", opponent, league) == ("Mid Doors", 15, 20, "league")
    assert _selected_approach("C Garage", Counter(), Counter()) is None


def test_utility_plan_leads_with_approach_and_specific_action() -> None:
    """Describe the caster and approach before the ability-specific response."""
    assert _utility_plan("turret", "Turret", "C Garage", "Killjoy", ("Mid Doors", 6, 11, "opponent"), "Example") == (
        "If Killjoy casts Turret from C Garage early, check the area around C Garage with a drone or utility before you push through Mid Doors."
    )
    assert _utility_plan("alarmbot", "Alarmbot", "B Site", "Killjoy", ("Mid Courtyard", 51, 78, "league")) == (
        "If Killjoy casts Alarmbot from B Site early, clear the area around B Site for the Alarmbot before you enter, or trip it with one entry and trade."
    )
    assert _utility_plan("nanoswarm", "Nanoswarm", "B Site", "Killjoy").endswith(
        "keep moving on entry and clear the area around B Site with utility before you plant."
    )
    assert _utility_plan("recon-bolt", "Recon Bolt", "B Site", "Sova").endswith("hold the first peek until the reveal ends.")
    assert _utility_plan("dark-cover", "Dark Cover", "B Site", "Omen").endswith("time the push for when the smoke fades, or take another lane.")
    assert _utility_plan("flashpoint", "Flashpoint", "B Site", "Breach").endswith("do not stack at the entry; trade from a second angle.")


def test_utility_card_prefers_defender_rounds_over_league(movement: tuple[list[dict[str, Any]], dict[str, Any]]) -> None:
    """Export the preferred approach and its scope on the utility card."""
    rows, info = movement
    for row in rows:
        defender = next(key for key, player in row["players"].items() if player["side"] == "defender")
        for player in row["players"].values():
            player["team_id"] = f"fake-{player['side']}"
        row["players"][defender]["agent"] = "killjoy"
        row["casts"] = [{"player": defender, "ability": "turret", "t": 10, "x": 300, "y": 0}]
    defender = next(player for player in rows[0]["players"].values() if player["side"] == "defender")
    team = team_id(defender)
    league = Counter({("C Garage", "Mid Doors"): 20})
    card = utility_to_clear(rows, {}, {"testmap": info}, team, "testmap", movement_counts=league, team_display_name="Example")[0]
    assert (card["approach_scope"], card["approach_k"], card["approach_n"]) == ("opponent", 12, 12)
    assert card["plan"].startswith("If Killjoy casts Turret from C Garage early,")
    assert card["action"] == "Check the area around C Garage with a drone or utility before you push through C Long."
    assert card["stat"] == "100% vs league 0% · 6 of 6 rounds"
    assert "(12 of 12)" not in card["plan"]
    fallback = utility_to_clear(rows[:9], {}, {"testmap": info}, team, "testmap", movement_counts=league)[0]
    assert (fallback["approach_scope"], fallback["approach_k"], fallback["approach_n"]) == ("league", 20, 20)
    assert "before you push through Mid Doors" in fallback["plan"]
    assert "(20 of 20)" not in fallback["plan"]


def test_utility_plan_adds_approach_and_preserves_family_actions() -> None:
    assert _utility_plan("turret", "Turret", "C Garage", "Killjoy", ("C Long", 10, 12, "opponent"), "Example") == (
        "If Killjoy casts Turret from C Garage early, check the area around C Garage with a drone or utility before you push through C Long."
    )
    assert _utility_plan("alarmbot", "Alarmbot", "B Site", "Killjoy", ("Mid", 10, 11, "league")) == (
        "If Killjoy casts Alarmbot from B Site early, clear the area around B Site for the Alarmbot before you enter, or trip it with one entry and trade."
    )
    assert _utility_plan("turret", "Turret", "C Garage", "Killjoy") == (
        "If Killjoy casts Turret from C Garage early, check the area around C Garage with a drone or utility before you push."
    )
    assert "Sova casts Recon Bolt" in _utility_plan("recon-bolt", "Recon Bolt", "Mid Window", "Sova")
    assert "time the push for when the smoke fades" in _utility_plan("dark-cover", "Dark Cover", "B Site", "Omen")
    assert "trade from a second angle" in _utility_plan("flashpoint", "Flashpoint", "B Site", "Breach")
    assert "Killjoy casts Nanoswarm from B Site early" in _utility_plan("nanoswarm", "Nanoswarm", "B Site", "Killjoy")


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
@pytest.mark.parametrize("approach", [None, ("B Main", 10, 12, "league")])
def test_utility_plan_uses_ability_specific_verb(ability: str, display: str, verb: str, approach: tuple[str, int, int, str] | None) -> None:
    """Use natural ability verbs with and without a measured approach."""
    plan = _utility_plan(ability, display, "B Site", "Agent", approach)
    assert f"If Agent casts {display} from B Site early," in plan
    assert ("through B Main" in plan) == (approach is not None and ability == "turret")
    assert plan.count(".") == 1
    assert not any(word in plan.lower() for word in ("set up", "setup", "expect", "there"))


def test_weak_spot_actions_cover_all_situations_with_numbers() -> None:
    situations = [f"{side}:opening:{outcome}" for side in ("attacker", "defender") for outcome in ("won", "lost")]
    situations += [f"{side}:buy:{own}_vs_{other}" for side in ("attacker", "defender") for own in ("full", "eco_force") for other in ("full", "eco_force")]
    plans = [_weak_spot_action(situation, 10, 31, 0.53) for situation in situations]
    assert len(set(plans)) == len(situations)
    assert all("10 of 31" in plan and "league 53%" in plan for plan in plans)
    assert _weak_spot_action("attacker:buy:full_vs_full", 10, 31, 0.53) == (
        "If they attack on a full buy into your full buy, your standard defence is the starting point: they won 10 of 31 of these rounds (league 53%)."
    )
    assert _weak_spot_action("attacker:opening:lost", 10, 31, 0.53).startswith("If they are on attack after losing the opening duel,")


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