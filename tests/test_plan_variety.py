"""Exercise action-oriented plans and first-screen diversity with fake data."""

from pipeline.recommend import _approach_for_spot, _utility_plan, _weak_spot_action, today_top3


def test_approach_finder_uses_spawn_direction_and_attacker_region() -> None:
    info = {"callouts": [
        {"super": "Attacker Side", "region": "Spawn", "x": 0, "y": 0},
        {"super": "C", "region": "Long", "x": 6000, "y": 0},
        {"super": "C", "region": "Garage", "x": 10000, "y": 0},
        {"super": "C", "region": "Site", "x": 11000, "y": 0},
    ]}
    assert _approach_for_spot("C Garage", info) == "C Long"
    assert _approach_for_spot("Missing", info) is None
    assert _approach_for_spot("C Garage", {"callouts": info["callouts"][2:]}) is None
    no_spawn = {"callouts": [info["callouts"][0], info["callouts"][2], {"super": "Attacker Side", "region": "Lobby", "x": 9000, "y": 0}]}
    assert _approach_for_spot("C Garage", no_spawn) == "Attacker Lobby"
    assert _approach_for_spot("C Garage", {"callouts": no_spawn["callouts"][1:]}) is None


def test_approach_finder_haven_public_callouts() -> None:
    """Avoid nearby callouts that make too little progress towards attacker spawn."""
    info = {"callouts": [
        {"super": "A", "region": "Long", "x": 6210, "y": -6901},
        {"super": "A", "region": "Site", "x": 6309, "y": -9226},
        {"super": "B", "region": "Site", "x": 1885, "y": -9231},
        {"super": "C", "region": "Window", "x": -10, "y": -8993},
        {"super": "C", "region": "Garage", "x": 180, "y": -8000},
        {"super": "Mid", "region": "Doors", "x": 151, "y": -6263},
        {"super": "Mid", "region": "Courtyard", "x": 1822, "y": -6713},
        {"super": "Mid", "region": "Window", "x": 1950, "y": -5568},
        {"super": "Attacker Side", "region": "Spawn", "x": 1742, "y": -2643},
        {"super": "Defender Side", "region": "Spawn", "x": 2946, "y": -12715},
    ]}
    assert _approach_for_spot("C Garage", info) == "Mid Doors"
    assert _approach_for_spot("B Site", info) == "Mid Courtyard"


def test_approach_finder_prioritizes_region_then_distance_and_excludes_spawns() -> None:
    """Use the 1000-unit boundary and region priority before distance."""
    info = {"callouts": [
        {"super": "Attacker Side", "region": "Spawn", "x": 0, "y": 0},
        {"super": "Defender Side", "region": "Spawn", "x": 9000, "y": 0},
        {"super": "A", "region": "Site", "x": 10000, "y": 0},
        {"super": "A", "region": "Near", "x": 9001, "y": 0},
        {"super": "A", "region": "Far", "x": 7000, "y": 0},
        {"super": "Mid", "region": "Doors", "x": 9000, "y": 0},
        {"super": "B", "region": "Main", "x": 9000, "y": 0},
    ]}
    assert _approach_for_spot("A Site", info) == "A Far"
    info["callouts"][4]["x"] = 9000
    assert _approach_for_spot("A Site", info) == "A Far"
    info["callouts"][4]["x"] = 9001
    assert _approach_for_spot("A Site", info) == "Mid Doors"
    info["callouts"][5]["x"] = 9001
    assert _approach_for_spot("A Site", info) == "B Main"
    info["callouts"][6]["x"] = 9001
    assert _approach_for_spot("A Site", info) is None


def test_utility_plan_adds_approach_and_preserves_family_actions() -> None:
    assert _utility_plan("turret", "Turret", "C Garage", "Killjoy", "C Long") == (
        "Killjoy sets up Turret from C Garage: before you push from C Long, clear C Garage with utility or a drone."
    )
    assert _utility_plan("alarmbot", "Alarmbot", "B Site", "Killjoy", "Mid") == (
        "Killjoy sets up Alarmbot from B Site: before you push from Mid, use a fast entry to trip it, or shoot it if you see it."
    )
    assert _utility_plan("turret", "Turret", "C Garage", "Killjoy") == (
        "Killjoy sets up Turret from C Garage: clear likely angles with utility before you walk in."
    )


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