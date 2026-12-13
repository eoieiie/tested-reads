"""Exercise action-oriented plans and first-screen diversity with fake data."""

from pipeline.recommend import _approach_for_spot, _utility_plan, _weak_spot_action, today_top3


def test_approach_finder_uses_spawn_direction_and_attacker_region() -> None:
    info = {"callouts": [
        {"super": "Attacker Side", "region": "Spawn", "x": 0, "y": 0},
        {"super": "C", "region": "Long", "x": 6, "y": 0},
        {"super": "C", "region": "Garage", "x": 10, "y": 0},
        {"super": "C", "region": "Site", "x": 11, "y": 0},
    ]}
    assert _approach_for_spot("C Garage", info) == "C Long"
    assert _approach_for_spot("Missing", info) is None
    assert _approach_for_spot("C Garage", {"callouts": info["callouts"][2:]}) is None
    no_spawn = {"callouts": [info["callouts"][2], {"super": "Attacker Side", "region": "Lobby", "x": 9, "y": 0}]}
    assert _approach_for_spot("C Garage", no_spawn) == "Attacker Lobby"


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