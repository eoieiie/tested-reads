"""Synthetic-round tests for privacy-safe opponent recommendations."""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.extract import extract_series

from pipeline.recommend import (
    _item,
    _match_support,
    _rate,
    _recent_key,
    _score,
    _situation_title,
    _weak_spot_copy,
    _utility_casts,
    _watch_rows,
    attack_plan,
    attack_plan_t20_note,
    candidate_signal_items,
    habit_item,
    today_top3,
    _utility_plan,
    utility_to_clear,
    weak_spots,
    weak_spots_all_maps,
    wilson,
)
from pipeline.names import ability_name, agent_name, map_name, possessive_name
from tools.make_fake_series import make_fake_series


_ZONES = {
    "testmap": {
        "sites": [
            {"letter": "A", "x": 0, "y": 0},
            {"letter": "B", "x": 1_000, "y": 0},
        ],
        "callouts": [
            {"x": 0, "y": 0, "super": "A", "region": "A Main"},
            {"x": 1_000, "y": 0, "super": "B", "region": "B Main"},
        ],
    }
}
_CALLOUTS = {"testmap": {"callouts": _ZONES["testmap"]["callouts"]}}


def _round(
    *,
    number: int,
    defender: str,
    attacker: str,
    winner: str = "defender",
    opening_winner: str = "defender",
    thin_site: str = "B",
    cast_spot: str = "A",
    buy_end: float | None = None,
) -> dict[str, object]:
    """Build a fake extracted round with aggregate-ready positions and casts."""
    players: dict[str, dict[str, object]] = {}
    t20: dict[str, list[int]] = {}
    t40: dict[str, list[int]] = {}
    for index in range(5):
        player_id = f"{defender.lower()}_{index}"
        players[player_id] = {
            "name": f"{defender} Player {index}",
            "team_name": defender,
            "side": "defender",
            "agent": "killjoy" if index == 0 else "jett",
            "loadout_value": 4_000,
        }
        position = [50, 0] if thin_site == "B" else [950, 0]
        t20[player_id] = position
        t40[player_id] = position
    for index in range(5):
        player_id = f"{attacker.lower()}_{index}"
        players[player_id] = {
            "name": f"{attacker} Player {index}",
            "team_name": attacker,
            "side": "attacker",
            "agent": "jett",
            "loadout_value": 4_000,
        }
    cast_player = f"{defender.lower()}_0"
    casts = [
        {
            "player": cast_player,
            "ability": "turret",
            "t": 10,
            "x": 50 if cast_spot == "A" else 950,
            "y": 0,
        }
    ]
    return {
        "series_id": "fake-series",
        "game_id": f"fake-game-{number // 13}",
        "game_index": number // 13,
        "map": "testmap",
        "round_number": number % 13 + 1,
        "buy_end": float(number if buy_end is None else buy_end),
        "started_at": f"2026-01-01T00:{number:02d}:00Z",
        "players": players,
        "samples": {"t20": t20, "t40": t40},
        "deaths": {},
        "casts": casts,
        "plant": [950, 0],
        "winner_side": winner,
        "first_kill": {"killer_side": opening_winner, "t": 10},
    }


def test_score_rate_item_and_situation_title_signs() -> None:
    assert _rate(2, 4) == 0.5
    assert _rate(0, 0) == 0.0
    assert _score(0.75, 0.5, 16) > 0
    assert _score(0.25, 0.5, 16, reverse=True) > 0
    assert _score(0.75, 0.5, 16, reverse=True) < 0
    item = _item(
        feature="f",
        title="weak",
        line="Won 2/8 rounds.",
        k=2,
        n=8,
        league_k=4,
        league_n=8,
        watch=[],
        reverse=True,
    )
    assert item["rate"] == 0.25
    assert item["score"] > 0
    assert _situation_title("defender:opening:lost") == "on defence after losing the opening duel"


def test_weak_spot_copy_covers_sides_opening_and_buy_situations() -> None:
    cases = (
        ("defender:opening:won", "Their defence after winning the first duel", "If they are on defence after winning the opening duel, your standard plan is the starting point: they won 3 of 8 of these rounds (league 42%)."),
        ("defender:opening:lost", "Their defence after losing the first duel", "If they are on defence after losing the opening duel, your standard plan is the starting point: they won 3 of 8 of these rounds (league 42%)."),
        ("attacker:opening:won", "Their attack after winning the first duel", "If they are on attack after winning the opening duel, your standard plan is the starting point: they won 3 of 8 of these rounds (league 42%)."),
        ("attacker:opening:lost", "Their attack after losing the first duel", "If they are on attack after losing the opening duel, your standard plan is the starting point: they won 3 of 8 of these rounds (league 42%)."),
        ("defender:buy:eco_force_vs_full", "Their eco/force defence vs a full buy", "If they are on defence in eco/force vs full-buy rounds, your standard plan is the starting point: they won 3 of 8 of these rounds (league 42%)."),
        ("defender:buy:full_vs_eco_force", "Their full-buy defence vs your eco/force", "If they are on defence in full-buy vs eco/force rounds, your standard plan is the starting point: they won 3 of 8 of these rounds (league 42%)."),
        ("defender:buy:full_vs_full", "Their full-buy defence vs full buy", "If they are on defence in full-buy vs full-buy rounds, your standard plan is the starting point: they won 3 of 8 of these rounds (league 42%)."),
        ("attacker:buy:eco_force_vs_full", "Their eco/force attack vs a full buy", "If they are on attack in eco/force vs full-buy rounds, your standard plan is the starting point: they won 3 of 8 of these rounds (league 42%)."),
        ("attacker:buy:full_vs_eco_force", "Their full-buy attack vs your eco/force", "If they are on attack in full-buy vs eco/force rounds, your standard plan is the starting point: they won 3 of 8 of these rounds (league 42%)."),
        ("attacker:buy:full_vs_full", "Their full-buy attack vs full buy", "If they attack on a full buy into your full buy, your standard defence is the starting point: they won 3 of 8 of these rounds (league 42%)."),
        ("defender:buy:eco_force_vs_eco_force", "Their eco/force defence vs your eco/force", "If they are on defence in eco/force vs eco/force rounds, your standard plan is the starting point: they won 3 of 8 of these rounds (league 42%)."),
        ("attacker:buy:eco_force_vs_eco_force", "Their eco/force attack vs your eco/force", "If they are on attack in eco/force vs eco/force rounds, your standard plan is the starting point: they won 3 of 8 of these rounds (league 42%)."),
    )

    for situation, expected_headline, expected_plan in cases:
        headline, plan = _weak_spot_copy(situation, 3, 8, 0.42)

        assert headline == expected_headline
        assert plan == expected_plan
        assert plan.startswith("If ")
        assert not any(word in plan.lower() for word in ("set up", "setup", "expect"))
        assert "won 3 of 8" in plan
        assert headline.startswith("Their ")
        if situation.startswith("defender:"):
            assert " defence " in headline
            assert "on attack: they won" not in plan
        else:
            assert " attack " in headline
            assert "on defence: they won" not in plan


def test_weak_spot_detail_uses_the_team_display_name() -> None:
    alpha_defends = _round(number=1, defender="Alpha", attacker="Bravo", winner="attacker", opening_winner="attacker")
    for player in alpha_defends["players"].values():
        player["team_id"] = "53367" if player["team_name"] == "Alpha" else "fake-bravo-id"
    bravo_defends = _round(number=2, defender="Charlie", attacker="Alpha", winner="defender", opening_winner="attacker")
    for player in bravo_defends["players"].values():
        player["team_id"] = "fake-charlie-id" if player["team_name"] == "Charlie" else "53367"

    items = weak_spots(
        [alpha_defends, bravo_defends],
        "53367",
        "testmap",
        team_display_name="2GAME eSports",
    )

    defensive_opening_loss = next(item for item in items if item["headline"] == "Their defence after losing the first duel")
    assert defensive_opening_loss["detail"].startswith("2GAME eSports won 0/1 rounds")
    assert "53367" not in defensive_opening_loss["detail"]
    assert defensive_opening_loss["stat"] == "0% vs league 100% · 0 of 1 won"
    assert defensive_opening_loss["plan"] == "If they are on defence after losing the opening duel, your standard plan is the starting point: they won 0 of 1 of these rounds (league 100%)."
    assert defensive_opening_loss["plan"].startswith("If ")


def test_recommendation_pass_requires_a_sufficient_feature_baseline_and_habit_share() -> None:
    values = {
        "title": "sample",
        "line": "sample line",
        "k": 22,
        "n": 40,
        "league_k": 1,
        "league_n": 20,
        "watch": [],
        "matches_seen": 2,
        "matches_total": 2,
    }
    habit = _item(feature="habit", **values)
    below_habit_share = _item(feature="habit", **{**values, "k": 21})
    attack_with_small_baseline = _item(
        feature="a40", **{**values, "league_k": 10, "league_n": 19}
    )
    utility_at_minimum = _item(
        feature="c", **{**values, "k": 36, "league_k": 8, "league_n": 15}
    )
    utility_below_minimum = _item(
        feature="c", **{**values, "k": 36, "league_k": 8, "league_n": 14}
    )
    zero_rate_baseline = _item(
        feature="a40", **{**values, "league_k": 0, "league_n": 20}
    )

    assert habit["passes"] is True
    assert habit["baseline"] == "available"
    assert below_habit_share["passes"] is False
    assert attack_with_small_baseline["passes"] is False
    assert attack_with_small_baseline["baseline"] == "insufficient"
    assert utility_at_minimum["passes"] is True
    assert utility_below_minimum["passes"] is False
    assert utility_below_minimum["baseline"] == "insufficient"
    assert zero_rate_baseline["passes"] is False
    assert zero_rate_baseline["baseline"] == "insufficient"


def test_watch_rows_are_recent_id_free_round_references() -> None:
    old = {"series_id": "private-id", "round_number": 1, "buy_end": 1, "game_index": 0}
    new = {"series_id": "private-id", "round_number": 2, "buy_end": 2, "game_index": 1}
    assert _recent_key(new) > _recent_key(old)
    watch = _watch_rows(
        [(old, 20, "old note"), (new, 40, "new note")],
        {"private-id": {"event": "Fake Event", "date": "2026-01-01"}},
    )
    assert watch[0] == {
        "match_group": 1,
        "event": "Fake Event",
        "date": "2026-01-01",
        "map_number": 2,
        "round_number": 2,
        "t": 40,
        "note": "new note",
    }
    assert all(set(row) == {"match_group", "event", "date", "map_number", "round_number", "t", "note"} for row in watch)
    other = {**old, "series_id": "another-private-id", "buy_end": 3}
    assert [row["match_group"] for row in _watch_rows([(old, 1, ""), (new, 1, ""), (other, 1, "")])] == [1, 2, 2]
    serialized = json.dumps(watch)
    assert "private-id" not in serialized
    assert "uuid" not in serialized.lower()
    assert "coordinates" not in serialized.lower()


def test_watch_rows_include_public_match_context_and_only_real_start_clocks(tmp_path: Path) -> None:
    """Show a safe match reference and an actual timezone-aware round start."""
    source = tmp_path / "fake.zst"
    make_fake_series(source, games=1, rounds_per_game=2, maps=("lotus",))
    old, new = extract_series(source)
    old.update(watch_opponent="Fake Bravo", started_at="2026-01-01T22:14:30+01:00")
    new.update(watch_opponent="Fake Bravo", started_at="not a timestamp")
    rows = [
        (old, 20, ""),
        (new, 40, ""),
    ]
    watch = _watch_rows(rows, {"fake-series-01": {"event": "Fake Event", "date": "2026-01-01"}})
    assert watch[0]["opponent"] == "Fake Bravo"
    assert watch[0]["map"] == "Lotus"
    assert "round_start_utc" not in watch[0]
    assert watch[1]["round_start_utc"] == "21:14"
    assert "fake-series-01" not in json.dumps(watch)


def test_attack_plan_builds_validated_items_at_040_only() -> None:
    rounds = [
        _round(number=index + 1, defender="Alpha", attacker="Bravo", winner="attacker")
        for index in range(10)
    ] + [
        _round(
            number=index + 11,
            defender="Bravo",
            attacker="Charlie",
            thin_site="A" if index == 0 else "B",
        )
        for index in range(10)
    ]

    items = attack_plan(rounds, _ZONES, "Alpha", "testmap")

    assert {item["feature"] for item in items} == {"a40"}
    assert {item["title"] for item in items} == {"Thin site 40 s after barriers drop: B"}
    assert all(item["k"] == 10 and item["n"] == 10 for item in items)
    assert all(item["score"] > 0 for item in items)
    assert all(f"{item['k']} of the {item['n']} defence rounds with position samples" in item["line"] for item in items)
    assert {item["validated"] for item in items} == {True}
    assert next(item for item in items if "40 s after barriers drop" in item["title"])["line"] == (
        "On Testmap, site B had the fewest defenders 40 s after barriers drop in 10 of the 10 defence rounds with position samples "
        "(league 90%). Attackers won 10 of 10 rounds where they planted B against them (league 0%)."
    )
    assert items[0]["headline"] == "Site B light 40 s after barriers drop"
    assert items[0]["plan"] == "On a late hit, site B has been their lighter site 40 s after barriers drop."
    assert "20 s after barriers drop" in attack_plan_t20_note(rounds, _ZONES, "Alpha", "testmap")
    assert all(item["site_attack_stats"]["team_n"] == 10 for item in items)
    assert all(item["watch"] and len(item["watch"]) <= 12 for item in items)


def test_utility_to_clear_uses_casts_by_twenty_and_league_share() -> None:
    rounds = [
        _round(number=index + 1, defender="Alpha", attacker="Bravo", cast_spot="A")
        for index in range(6)
    ] + [
        _round(
            number=index + 7,
            defender="Bravo",
            attacker="Charlie",
            cast_spot="A" if index == 0 else "B",
        )
        for index in range(6)
    ]
    rounds[0]["casts"].append({"player": "alpha_1_0", "ability": "turret", "t": 25, "x": 50, "y": 0})

    raw_casts = _utility_casts(rounds, _CALLOUTS, "testmap")
    items = utility_to_clear(rounds, _ZONES, _CALLOUTS, "Alpha", "testmap")

    assert len(raw_casts) == 12
    assert len(items) == 1
    item = items[0]
    assert item["feature"] == "c"
    assert item["k"] == item["n"] == 6
    assert item["league_k"] == 1 and item["league_n"] == 6
    assert item["score"] > 0
    assert item["line"] == (
        "Alpha Player 0 (Killjoy) cast Turret from A Main in 6 of the 6 defence rounds "
        "where they used it before or within 20 s after barriers drop "
        "(league Killjoy on Testmap: 17%)."
    )
    assert item["plan"] == "If Killjoy casts Turret from A Main early, check the area around A Main with a drone or utility before you push."
    assert item["stat"] == "100% vs league 17% · 6 of 6 rounds"
    assert item["action"] == "Check the area around A Main with a drone or utility before you push."
    assert item["validated"] is True
    assert item["watch"] and all("id" not in row for row in item["watch"])


def test_utility_families_cover_exported_abilities_and_produce_distinct_plans() -> None:
    """Classify every eligible export ability and choose actions without object locations."""
    from pipeline.candidates import _UTILITY_ABILITIES
    from pipeline.recommend import _ABILITY_FAMILIES, _utility_plan

    assert _UTILITY_ABILITIES <= _ABILITY_FAMILIES.keys()
    assert _ABILITY_FAMILIES["turret"] == _ABILITY_FAMILIES["alarmbot"] == _ABILITY_FAMILIES["nanoswarm"] == "placed"
    assert _ABILITY_FAMILIES["recon-bolt"] == "recon"
    assert _ABILITY_FAMILIES["dark-cover"] == "smoke"
    assert _ABILITY_FAMILIES["flashpoint"] == "contact"
    plans = [_utility_plan(ability, ability.title(), "C Garage", "Killjoy") for ability in ("turret", "alarmbot", "nanoswarm")]
    assert len(set(plans)) == 3
    assert all(plan.startswith("If Killjoy casts ") and "from C Garage early" in plan for plan in plans)
    assert "check the area around Mid before you commit" in _utility_plan("unknown", "Unknown", "Mid", "Agent")
    assert all(not any(word in plan.lower() for word in ("set up", "setup", "expect")) for plan in plans)


def test_utility_title_counts_all_matched_casts_at_threshold() -> None:
    """Use all counted casts at the selected spot, including zero as post-drop."""
    rounds = [_round(number=i + 1, defender="Alpha", attacker="Bravo", cast_spot="A") for i in range(15)]
    for row in rounds:
        row["casts"][0]["t"] = -1
    for row in rounds[-3:]:
        row["casts"][0]["t"] = 0
    item = utility_to_clear(rounds, _ZONES, _CALLOUTS, "Alpha", "testmap")[0]
    assert item["headline"] == "Cast from A Main · Turret"
    assert "before or within 20 s after barriers drop" in item["line"]
    assert item["watch"] and {row["t"] for row in item["watch"]} == {-1, 0}
    rounds[0]["casts"][0]["t"] = 1
    item = utility_to_clear(rounds, _ZONES, _CALLOUTS, "Alpha", "testmap")[0]
    assert item["headline"] == "Cast from A Main · Turret"
    assert any(row["t"] >= 0 for row in item["watch"])


def test_utility_watch_rows_use_each_selected_cast_time(tmp_path: Path) -> None:
    """Keep the matched earliest cast, including buy-phase and fractional times."""
    source = tmp_path / "fake.zst"
    make_fake_series(source, games=1, rounds_per_game=6, maps=("testmap",))
    rounds = extract_series(source)[:3]
    times = [-4, 0, 7.25]
    for row, time in zip(rounds, times, strict=True):
        row["round_number"] = 1
        row["casts"] = [
            {"player": "fake-p06", "ability": "turret", "t": time + 1, "x": 950, "y": 0},
            {"player": "fake-p06", "ability": "turret", "t": time, "x": 50, "y": 0},
        ]

    utility = utility_to_clear(rounds, _ZONES, _CALLOUTS, "fake-t2", "testmap")
    pistol = candidate_signal_items(
        rounds, _ZONES, _CALLOUTS, "fake-t2", "testmap", usable_features={"p_util"}
    )["utility"]

    assert len(utility) == len(pistol) == 1
    assert [row["t"] for row in utility[0]["watch"]] == list(reversed(times))
    assert [row["t"] for row in pistol[0]["watch"]] == list(reversed(times))


def test_utility_and_pistol_cards_use_measured_approach(tmp_path: Path) -> None:
    """Use the same aggregate evidence for ordinary and pistol utility cards."""
    from collections import Counter

    source = tmp_path / "fake.zst"
    make_fake_series(source, games=1, rounds_per_game=6, maps=("testmap",))
    rounds = extract_series(source)[:3]
    for row in rounds:
        row["round_number"] = 1
        row["casts"] = [{"player": "fake-p06", "ability": "turret", "t": 0, "x": 50, "y": 0}]
    counts = Counter({("A Main", "B Main"): 8, ("A Main", "Mid"): 2})
    ordinary = utility_to_clear(rounds, _ZONES, _CALLOUTS, "fake-t2", "testmap", movement_counts=counts)
    pistol = candidate_signal_items(
        rounds, _ZONES, _CALLOUTS, "fake-t2", "testmap", usable_features={"p_util"}, movement_counts=counts
    )["utility"]
    assert len(ordinary) == len(pistol) == 1
    for item in ordinary + pistol:
        assert item["approach"] == {"zone": "B Main", "k": 8, "n": 10}
        assert "before you push through B Main" in item["plan"]
        assert "(8 of 10)" not in item["plan"]
        assert (item["approach_k"], item["approach_n"], item["approach_scope"]) == (8, 10, "league")
    assert ordinary[0]["plan"].startswith("If ")
    assert pistol[0]["plan"].startswith("On pistol rounds, if ")
    assert pistol[0]["action"].endswith("through B Main.")


def test_watch_rows_omit_unmeasured_moments() -> None:
    """Do not export a fabricated moment when no observation has one."""
    watch = _watch_rows([({"round_number": 1}, None, "no moment")])
    assert "t" not in watch[0]


def test_utility_plans_distinguish_placed_and_thrown_abilities() -> None:
    assert _utility_plan("trapwire", "Trapwire", "A Main") == (
        "If The player casts Trapwire from A Main early, check the area around A Main for Trapwire before you commit, or enter from another lane."
    )
    assert _utility_plan("recon-bolt", "Recon Bolt", "Mid Window") == (
        "If The player casts Recon Bolt from Mid Window early, hold the first peek until the reveal ends."
    )


def test_unknown_utility_uses_the_thrown_plan() -> None:
    assert _utility_plan("unknown-ability", "Unknown Ability", "Mid Window") == (
        "If The player casts Unknown Ability from Mid Window early, check the area around Mid Window before you commit, or enter from another lane."
    )
    assert "cast spot" not in _utility_plan("unknown-ability", "Unknown Ability", "Mid Window")


def test_weak_spots_require_eight_rounds_and_score_league_minus_team() -> None:
    team_rounds = [
        _round(
            number=index + 1,
            defender="Alpha",
            attacker="Bravo",
            winner="attacker",
            opening_winner="attacker",
        )
        for index in range(8)
    ]
    league_rounds = [
        _round(
            number=index + 9,
            defender="Bravo",
            attacker="Charlie",
            winner="attacker" if index == 0 else "defender",
            opening_winner="attacker",
        )
        for index in range(8)
    ]

    items = weak_spots(team_rounds + league_rounds, "Alpha", "testmap")

    opening_loss = next(item for item in items if "losing the opening" in item["title"].lower())
    assert opening_loss["k"] == 0
    assert opening_loss["n"] == 8
    assert opening_loss["league_k"] == 7
    assert opening_loss["league_n"] == 8
    assert opening_loss["score"] > 0
    assert opening_loss["line"] == (
        "Alpha won 0/8 rounds on defence after losing the opening duel on Testmap "
        "(league 88%)."
    )
    assert opening_loss["validated"] is True
    assert opening_loss["watch"] and len(opening_loss["watch"]) <= 12


def test_weak_spots_keep_candidates_without_a_usable_league_baseline() -> None:
    team_rounds = [
        _round(
            number=index + 1,
            defender="Alpha",
            attacker="Bravo",
            winner="attacker",
            opening_winner="attacker",
        )
        for index in range(8)
    ]

    items = weak_spots(team_rounds, "Alpha", "testmap")
    opening_loss = next(item for item in items if "losing the opening" in item["title"].lower())

    assert opening_loss["league_n"] == 0
    assert opening_loss["baseline"] == "insufficient"
    assert opening_loss["passes"] is False


def test_display_names_and_unknown_identifier_fallbacks() -> None:
    assert agent_name("kay/o") == "KAY/O"
    assert agent_name("killjoy") == "Killjoy"
    assert agent_name("vyse") == "Vyse"
    assert agent_name("unknown-agent") == "Unknown Agent"
    assert {
        identifier: ability_name(identifier)
        for identifier in (
            "zero-point",
            "trapwire",
            "alarmbot",
            "turret",
            "recon-bolt",
            "spycam",
            "nanoswarm",
            "owl-drone",
            "haunt",
            "prowler",
            "razorvine",
            "shear",
            "arc-rose",
            "sonic-sensor",
            "gravnet",
            "trademark",
            "stealth-drone",
        )
    } == {
        "zero-point": "ZERO/POINT",
        "trapwire": "Trapwire",
        "alarmbot": "Alarmbot",
        "turret": "Turret",
        "recon-bolt": "Recon Bolt",
        "spycam": "Spycam",
        "nanoswarm": "Nanoswarm",
        "owl-drone": "Owl Drone",
        "haunt": "Haunt",
        "prowler": "Prowler",
        "razorvine": "Razorvine",
        "shear": "Shear",
        "arc-rose": "Arc Rose",
        "sonic-sensor": "Sonic Sensor",
        "gravnet": "GravNet",
        "trademark": "Trademark",
        "stealth-drone": "Stealth Drone",
    }
    assert ability_name("unknown-ability") == "Unknown Ability"
    assert map_name("abyss") == "Abyss"
    assert map_name("new-map") == "New Map"


def test_possessive_names_ending_in_s_use_only_an_apostrophe() -> None:
    assert possessive_name("Sentinels") == "Sentinels'"
    assert possessive_name("Asuna") == "Asuna's"


def test_weak_spot_situations_use_the_eight_supported_descriptions() -> None:
    assert [
        _situation_title(situation)
        for situation in (
            "defender:opening:lost",
            "defender:opening:won",
            "attacker:opening:lost",
            "attacker:opening:won",
            "defender:buy:full_vs_full",
            "defender:buy:full_vs_eco_force",
            "defender:buy:eco_force_vs_full",
            "attacker:buy:full_vs_full",
            "attacker:buy:full_vs_eco_force",
            "attacker:buy:eco_force_vs_full",
        )
    ] == [
        "on defence after losing the opening duel",
        "on defence after winning the opening duel",
        "on attack after losing the opening duel",
        "on attack after winning the opening duel",
        "on defence in full-buy vs full-buy rounds",
        "on defence in full-buy vs eco/force rounds",
        "on defence in eco/force vs full-buy rounds",
        "on attack in full-buy vs full-buy rounds",
        "on attack in full-buy vs eco/force rounds",
        "on attack in eco/force vs full-buy rounds",
    ]


def test_today_top3_requires_standout_and_feature_validation() -> None:
    items = [
        {"feature": "a40", "kind": "attack_plan", "title": "Thin site at 0:40: B", "score": 5, "passes": False, "validated": True, "k": 80, "n": 100, "league_rate": 0.4, "league_n": 100},
        {"feature": "c", "kind": "utility", "title": "League-like", "score": 4, "passes": True, "validated": True, "k": 50, "n": 100, "league_rate": 0.5, "league_n": 100},
        {"feature": "a40", "kind": "attack_plan", "title": "Unvalidated", "score": 6, "passes": True, "validated": False, "k": 80, "n": 100, "league_rate": 0.4, "league_n": 100},
    ]

    selected = today_top3(items)

    assert [item["title"] for item in selected] == ["Thin site at 0:40: B"]
    assert [item["use_today"] for item in items] == [True, False, False]
    assert selected[0]["passes"] is False


def test_today_top3_selects_a_standout_attack_plan() -> None:
    qualifying = {
        "feature": "a40",
        "kind": "attack_plan",
        "title": "Thin site at 0:40: A",
        "score": 5,
        "passes": False,
        "validated": True,
        "k": 80,
        "n": 100,
        "league_rate": 0.4,
        "league_n": 100,
    }
    assert today_top3([qualifying]) == [qualifying]

    below_share = {
        **qualifying,
        "passes": False,
        "k": 50,
        "league_rate": 0.5,
    }
    assert today_top3([below_share]) == []
    assert below_share["use_today"] is False

    invalid_feature = {
        **qualifying,
        "validated": False,
    }
    assert today_top3([invalid_feature]) == []
    assert invalid_feature["use_today"] is False


def test_today_top3_prioritizes_three_of_a_kind_and_never_fills_with_habits() -> None:
    items = [
        {"feature": "c", "kind": "utility", "title": "Utility 1", "score": 8, "passes": True, "validated": True, "k": 80, "n": 100, "league_rate": 0.4, "league_n": 100},
        {"feature": "c", "kind": "utility", "title": "Utility 2", "score": 7, "passes": True, "validated": True, "k": 80, "n": 100, "league_rate": 0.4, "league_n": 100},
        {"feature": "c", "kind": "utility", "title": "Utility 3", "score": 6, "passes": True, "validated": True, "k": 80, "n": 100, "league_rate": 0.4, "league_n": 100},
        {"feature": "c", "kind": "utility", "title": "Failed utility", "score": 9, "passes": False, "validated": True, "k": 50, "n": 100, "league_rate": 0.5, "league_n": 100},
        {"feature": "a40", "kind": "attack_plan", "title": "Insufficient baseline", "score": 7.5, "passes": True, "validated": True, "baseline": "insufficient"},
        {"feature": "habit", "kind": "habit", "title": "Habit 1", "score": 5, "passes": True, "validated": True},
        {"feature": "habit", "kind": "habit", "title": "Habit 2", "score": 4, "passes": True, "validated": True},
        {"feature": "b", "kind": "other", "title": "Unvalidated feature", "score": 10, "passes": True, "validated": True},
    ]

    selected = today_top3(items)

    assert [item["title"] for item in selected] == ["Utility 1", "Utility 2", "Utility 3"]
    assert [item["use_today"] for item in items] == [True, True, True, False, False, False, False, False]


def test_today_top3_marks_extra_passing_on_map_cards_as_coach_eligible() -> None:
    """Keep the top three while exposing other gated standouts for personalization."""
    items = [
        {"feature": "c", "kind": "utility", "title": f"Utility {score}", "score": score,
         "validated": True, "k": 80, "n": 100, "league_rate": 0.4, "league_n": 100}
        for score in range(5, 1, -1)
    ]
    excluded = {**items[-1], "feature": "s", "title": "Ungated"}
    selected = today_top3(items + [excluded], use_today_features={"c"})
    assert [item["title"] for item in selected] == ["Utility 5", "Utility 4", "Utility 3"]
    assert items[-1]["use_today"] is True
    assert items[-1]["scope"] == "on_map"
    assert excluded["use_today"] is False


def test_today_top3_fills_in_on_map_all_maps_other_map_then_descriptive_order() -> None:
    on_map = {
        "feature": "c", "kind": "utility", "title": "On map", "score": 8,
        "passes": True, "validated": True, "baseline": "available", "k": 80, "n": 100, "league_rate": 0.4, "league_n": 100,
    }
    all_maps = {
        "feature": "f", "kind": "weak_spot", "title": "All maps", "score": 4,
        "passes": True, "validated": True, "baseline": "available", "scope": "all_maps",
    }
    other_map = {
        "feature": "c", "kind": "utility", "title": "Other map", "score": 7,
        "passes": True, "validated": True, "baseline": "available", "map": "Lotus", "k": 80, "n": 100, "league_rate": 0.4, "league_n": 100,
    }
    descriptive = {
        "feature": "f", "kind": "weak_spot", "title": "Not selected", "score": 9,
        "passes": False, "validated": False, "baseline": "available", "n": 8,
        "k": 0, "rate": 0.0, "league_rate": 0.6, "league_n": 25,
    }
    attack_observation = {
        "feature": "a40", "kind": "attack_plan", "title": "Thin site", "score": 6,
        "passes": True, "validated": True, "k": 80, "n": 100, "league_rate": 0.4, "league_n": 100,
    }

    selected = today_top3(
        [on_map, descriptive, attack_observation], all_maps_items=[all_maps], other_map_items=[other_map]
    )

    assert [item["title"] for item in selected] == ["On map", "Other map", "Thin site"]
    assert [item["scope"] for item in selected] == ["on_map", "other_map", "on_map"]
    assert all("descriptive" not in item and "note" not in item for item in selected)
    assert descriptive["use_today"] is False
    assert "use_today" not in all_maps


def test_today_top3_does_not_fill_with_a_nonstandout_gap() -> None:
    items = [
        {
            "feature": "a40", "kind": "attack_plan", "title": "Thin site", "score": -1,
            "passes": False, "validated": True, "baseline": "available", "n": 8,
            "k": 4, "rate": 0.5, "league_rate": 0.5, "league_n": 25,
        },
        {
            "feature": "f", "kind": "weak_spot", "title": "Small gap", "score": 1,
            "passes": False, "validated": True, "baseline": "available", "n": 8,
            "k": 4, "rate": 0.5, "league_rate": 0.5, "league_n": 25,
        },
    ]

    selected = today_top3(items)

    assert selected == []
    assert [item["use_today"] for item in items] == [False, False]
    assert all("descriptive" not in item and "note" not in item for item in selected)


def test_today_top3_limits_features_and_fills_other_map_standouts() -> None:
    also_common = {
        "feature": "a40", "kind": "attack_plan", "title": "Common site", "score": 8,
        "passes": True, "validated": True, "baseline": "available", "team_specific": False,
        "k": 2, "n": 8, "rate": 0.25, "league_rate": 0.5, "league_n": 24,
    }
    pooled_common = {
        "feature": "f", "kind": "weak_spot", "title": "Pooled weakness", "score": 9,
        "passes": True, "validated": True, "baseline": "available", "team_specific": False,
        "k": 0, "n": 100, "league_rate": 0.8, "league_n": 100,
    }
    other_common = {
        "feature": "c", "kind": "utility", "title": "Other-map utility", "score": 10,
        "passes": True, "validated": True, "baseline": "available", "team_specific": False,
        "k": 80, "n": 100, "league_rate": 0.4, "league_n": 100, "map": "Ascent",
    }

    selected = today_top3(
        [also_common],
        all_maps_items=[pooled_common],
        other_map_items=[other_common],
        use_today_features={"c"},
    )

    assert selected == [other_common]
    assert other_common["scope"] == "other_map"
    assert other_common["map"] == "Ascent"
    assert also_common["use_today"] is False
    assert "use_today" not in pooled_common
    assert other_common["use_today"] is True
    assert "descriptive" not in other_common and "note" not in other_common


def test_today_top3_selects_only_the_highest_scoring_other_map_item() -> None:
    other_maps = [
        {
            "feature": "c", "kind": "utility", "title": f"Cross-map signal {score}",
            "score": score, "passes": True, "validated": True, "baseline": "available",
            "k": 80, "n": 100, "league_rate": 0.4, "league_n": 100, "map": f"Map {score}",
        }
        for score in (3, 9, 6)
    ]

    selected = today_top3([], other_map_items=other_maps)

    assert [item["title"] for item in selected] == ["Cross-map signal 9"]
    assert selected[0]["scope"] == "other_map"
    assert [item["use_today"] for item in other_maps] == [False, True, False]


def test_today_top3_uses_standout_wilson_items_in_the_new_priority_order() -> None:
    on_map_utility = {
        "feature": "c", "kind": "utility", "title": "On-map utility", "score": 1,
        "validated": True, "passes": False, "k": 80, "n": 100, "league_rate": 0.4,
        "league_n": 100,
    }
    other_map_utility = {
        **on_map_utility, "title": "Other-map utility", "map": "Sunset", "score": 9,
    }
    on_map_attack = {
        "feature": "a40", "kind": "attack_plan", "title": "On-map attack", "score": 8,
        "validated": True, "passes": False, "k": 20, "n": 100, "league_rate": 0.4,
        "league_n": 100,
    }
    on_map_weak_spot = {
        **on_map_attack, "feature": "f", "kind": "weak_spot", "title": "On-map weak spot",
    }
    no_standout = {
        **on_map_utility, "title": "League-like utility", "k": 50, "league_rate": 0.5,
    }

    selected = today_top3(
        [on_map_utility, on_map_attack, on_map_weak_spot, no_standout],
        other_map_items=[other_map_utility],
        use_today_features={"c"},
    )

    assert [item["title"] for item in selected] == [
        "On-map utility", "Other-map utility", "On-map attack",
    ]
    assert [item["scope"] for item in selected] == ["on_map", "other_map", "on_map"]
    assert no_standout["use_today"] is False


def test_weak_spots_all_maps_weights_each_league_map_by_team_rounds() -> None:
    rounds = []
    for index in range(10):
        row = _round(number=index + 1, defender="Alpha", attacker="Bravo", winner="attacker")
        row["map"] = "testmap"
        row["series_id"] = "alpha-lotus"
        rounds.append(row)
    for index in range(10):
        row = _round(number=index + 1, defender="Alpha", attacker="Bravo", winner="attacker")
        row["map"] = "othermap"
        row["series_id"] = "alpha-abyss"
        rounds.append(row)
    for index in range(10):
        row = _round(number=index + 1, defender="Gamma", attacker="Delta", winner="defender")
        row["map"] = "testmap"
        row["series_id"] = "league-lotus"
        rounds.append(row)
    for index in range(30):
        row = _round(number=index + 1, defender="Gamma", attacker="Delta", winner="defender")
        row["map"] = "othermap"
        row["series_id"] = "league-abyss"
        rounds.append(row)

    items = weak_spots_all_maps(rounds, "Alpha", ["testmap", "othermap"])

    assert items
    assert all(item["scope"] == "all_maps" for item in items)
    assert all(item["league_n"] == 20 for item in items)


def test_wilson_match_support_and_habit_item_apply_card_evidence_rules() -> None:
    lower, upper = wilson(0, 8)
    assert lower == 0.0 and 0.30 < upper < 0.35
    assert _match_support({"one": (3, 3), "two": (0, 3), "short": (1, 2)}, 0.5) == (1, 2)
    rounds = []
    for series_id in ("one", "two"):
        for index in range(10):
            row = _round(number=index + 1, defender="Alpha", attacker="Bravo")
            row["series_id"] = series_id
            row["samples"]["t15"] = row["samples"]["t20"]
            rounds.append(row)
    habit = habit_item(
        {
            "team": "Alpha",
            "map": "testmap",
            "player": "Alpha Player 0",
            "agent": "killjoy",
            "zone": "A",
            "k": 18,
            "n": 20,
            "league_k": 0,
            "league_n": 20,
        },
        rounds,
        _ZONES,
        validated=False,
    )
    assert habit["kind"] == "habit" and habit["passes"] is False
    assert habit["baseline"] == "insufficient"
    assert habit["validated"] is False
    assert habit["matches_seen"] == habit["matches_total"] == 2
    assert habit["plan"] == "Check A first for Alpha Player 0 around 15 s after barriers drop."