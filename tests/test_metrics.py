"""Tests for defender-side scouting metrics using synthetic round records."""

from __future__ import annotations

from pipeline.metrics import (
    ROLE,
    _alive_at,
    _position_at,
    _top_zone,
    _window,
    _zone_summary,
    economy_class,
    league_default,
    opening_class,
    operator_preset,
    player_cards,
)


_SITES = [
    {"letter": "A", "x": 0, "y": 0},
    {"letter": "B", "x": 1_000, "y": 0},
]
_CALLOUTS = [
    {"x": 0, "y": 0, "super": "A", "region": "A Site"},
    {"x": 1_000, "y": 0, "super": "B", "region": "B Site"},
]
_ZONES = {"testmap": {"sites": _SITES, "callouts": _CALLOUTS}}


def _round(
    *,
    team: str = "Alpha",
    series: str = "s1",
    game: str = "g1",
    game_index: int = 0,
    number: int = 1,
    buy_end: float = 100.0,
    positions: dict[str, tuple[int, int]] | None = None,
    players: dict[str, dict[str, object]] | None = None,
    deaths: dict[str, float] | None = None,
    first_kill: dict[str, object] | None = None,
    kills: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    """Build a fake extracted round with two zone positions."""
    coordinates = positions or {"p1": (50, 0), "p2": (950, 0)}
    player_data = players or {
        "p1": {
            "name": "Player One",
            "team_name": team,
            "team_id": team,
            "side": "defender",
            "agent": "jett",
            "has_operator": False,
            "loadout_value": 4_000,
        },
        "p2": {
            "name": "Player Two",
            "team_name": team,
            "team_id": team,
            "side": "defender",
            "agent": "omen",
            "has_operator": False,
            "loadout_value": 4_000,
        },
    }
    return {
        "series_id": series,
        "game_id": game,
        "game_index": game_index,
        "map": "testmap",
        "round_number": number,
        "buy_end": buy_end,
        "started_at": f"2026-01-01T00:{number:02d}:00Z",
        "players": player_data,
        "samples": {
            "t15": {key: list(value) for key, value in coordinates.items()},
            "t30": {key: list(value) for key, value in coordinates.items()},
            "fk10": {key: list(value) for key, value in coordinates.items()},
        },
        "deaths": deaths or {},
        "first_kill": first_kill,
        "kills": kills or [],
    }


def _add_defenders(round_data: dict[str, object], count: int, value: int) -> None:
    """Add enough synthetic defender metadata and samples for economy filters."""
    players = round_data["players"]
    samples = round_data["samples"]
    for index in range(3, count + 1):
        player_id = f"p{index}"
        players[player_id] = {
            "name": f"Player {index}",
            "team_name": "Alpha",
            "team_id": "Alpha",
            "side": "defender",
            "agent": "sova",
            "has_operator": False,
            "loadout_value": value,
        }
        for sample in samples.values():
            sample[player_id] = [50, 0]


def test_role_table_and_economy_boundaries_and_opening_classes() -> None:
    assert ROLE["waylay"] == "duelist"
    assert ROLE["tejo"] == "initiator"
    assert ROLE["veto"] == "sentinel"
    round_data = _round(
        players={
            f"p{index}": {
                "name": f"P{index}",
                "team_name": "Alpha",
                "side": "defender",
                "agent": "unknown-agent",
                "loadout_value": 1_999,
            }
            for index in range(4)
        }
    )
    assert economy_class(round_data) == "eco"
    for player in round_data["players"].values():
        player["loadout_value"] = 2_000
    assert economy_class(round_data) == "force"
    for player in round_data["players"].values():
        player["loadout_value"] = 3_900
    assert economy_class(round_data) == "full"
    assert economy_class(round_data, side="attacker") is None
    round_data["players"]["extra"] = {
        "side": "defender",
        "loadout_value": None,
    }
    assert economy_class(round_data) == "full"
    round_data["players"].pop("extra")
    round_data["players"].pop("p0")
    assert economy_class(round_data) is None
    assert opening_class({"first_kill": {"killer_side": "defender"}}) == "won_opening"
    assert opening_class({"first_kill": {"killer_side": "attacker"}}) == "lost_opening"
    assert opening_class({"first_kill": None}) is None


def test_metric_sample_and_count_helpers() -> None:
    round_data = _round(deaths={"p1": 15, "p2": 16})

    assert _position_at(round_data, "p1", "t15", 14) == (50, 0)
    assert _position_at(round_data, "p1", "t15", 15) is None
    assert _position_at(round_data, "p2", "t15", 15) == (950, 0)
    assert _position_at(round_data, "missing", "t15", 15) is None
    assert _top_zone({"B": 2, "A": 2}) == "A"
    assert _zone_summary({"B": 1, "A": 3}) == {
        "n": 4,
        "top_zone": "A",
        "share": 0.75,
        "zones": {"A": 3, "B": 1},
    }
    assert _window("t30") == ("t30", 30)


def test_player_cards_exclude_dead_and_apply_situation_filters() -> None:
    eco_round = _round(
        number=1,
        deaths={"p1": 15, "p2": 16},
        first_kill={"killer_side": "defender", "t": 4},
    )
    for player in eco_round["players"].values():
        player["loadout_value"] = 1_500
    _add_defenders(eco_round, 4, 1_500)
    full_round = _round(
        number=2,
        buy_end=200,
        positions={"p1": (950, 0), "p2": (50, 0)},
        first_kill={"killer_side": "attacker", "t": 4},
    )
    _add_defenders(full_round, 4, 4_000)

    cards = player_cards([eco_round, full_round], _ZONES)
    p1 = next(value for key, value in cards.items() if key[2] == "p1")
    assert p1["n"] == 1
    assert p1["zones"] == {"B": 1}
    assert p1["name"] == "Player One"
    eco_cards = player_cards([eco_round, full_round], _ZONES, situation="eco_force")
    assert all(value["n"] == 1 for value in eco_cards.values())
    won_cards = player_cards([eco_round, full_round], _ZONES, situation="won_opening")
    assert all(value["n"] == 1 for value in won_cards.values())
    lost_cards = player_cards([eco_round, full_round], _ZONES, situation="lost_opening")
    assert all(value["n"] == 1 for value in lost_cards.values())
    full_cards = player_cards([eco_round, full_round], _ZONES, situation="full")
    assert all(value["n"] == 1 for value in full_cards.values())
    full_round["samples"]["t30"]["p1"] = [50, 0]
    late_cards = player_cards([full_round], _ZONES, window="t30")
    p1_late = next(value for key, value in late_cards.items() if key[2] == "p1")
    assert p1_late["top_zone"] == "A"


def test_player_cards_opening_positions_and_league_default_excludes_team() -> None:
    opening_round = _round(
        positions={"p1": (50, 0), "p2": (950, 0)},
        first_kill={"killer_side": "defender", "t": 5},
    )
    opening_round["samples"]["fk10"]["p1"] = [950, 0]
    own = player_cards([opening_round], _ZONES, situation="won_opening")
    p1 = next(value for key, value in own.items() if key[2] == "p1")
    assert p1["top_zone"] == "B"
    other_team = _round(team="Bravo", positions={"p1": (950, 0), "p2": (950, 0)})
    default = league_default([opening_round, other_team], _ZONES, "testmap", "jett", "Alpha")
    assert default == {"n": 1, "top_zone": "B", "share": 1.0, "zones": {"B": 1}}
    assert league_default([opening_round], _ZONES, "testmap", "jett", "Alpha")["n"] == 0


def test_operator_preset_counts_zones_and_first_engagement() -> None:
    holder = {
        "name": "Player One",
        "team_name": "Alpha",
        "team_id": "Alpha",
        "side": "defender",
        "agent": "jett",
        "has_operator": True,
        "loadout_value": 4_700,
    }
    round_data = _round(
        players={"p1": holder, "p2": {**holder, "name": "Player Two", "has_operator": False}},
        kills=[
            {"t": 12.0, "killer": "other", "victim": "p1", "victim_xy": [950, 0]},
            {"t": 20.0, "killer": "p1", "victim": "enemy", "killer_xy": [50, 0]},
        ],
    )

    preset = operator_preset([round_data], _ZONES)[("Alpha", "testmap")]

    assert preset["holder"] == "Player One"
    assert preset["t15"]["zones"] == {"A": 1}
    assert preset["t30"]["zones"] == {"A": 1}
    assert preset["engagements"] == {"spots": {"B Site": 1}, "median_time": 12.0}


def test_operator_preset_reports_holder_shares_windows_and_main_holder() -> None:
    rounds = []
    for number, holder_id in ((1, "p1"), (2, "p1"), (3, "p2")):
        players = {
            "p1": {"name": "Player One", "team_id": "Alpha", "side": "defender", "agent": "jett", "has_operator": holder_id == "p1", "spawn": [0, 0]},
            "p2": {"name": "Player Two", "team_id": "Alpha", "side": "defender", "agent": "omen", "has_operator": holder_id == "p2", "spawn": [0, 0]},
            "enemy": {"name": "Opponent", "team_id": "Bravo", "side": "attacker", "agent": "jett", "has_operator": False, "spawn": [10_000, 0]},
        }
        row = _round(
            players=players,
            number=number,
            positions={"p1": (2_500, 0), "p2": (2_500, 0)},
        )
        row["samples"]["t10"] = {"p1": [2_500, 0], "p2": [2_500, 0]}
        row["series_id"] = "series-one"
        row["game_id"] = "game-one"
        rounds.append(row)

    preset = operator_preset(rounds, _ZONES)[("Alpha", "testmap")]

    assert preset["defence_rounds"] == {"operator_k": 3, "operator_n": 3}
    assert preset["holders"] == [
        {"player": "Player One", "agent": "jett", "rounds": 2, "share": 2 / 3},
        {"player": "Player Two", "agent": "omen", "rounds": 1, "share": 1 / 3},
    ]
    assert preset["position_windows"]["t10"]["top_spots"] == [{"name": "B Site", "k": 3, "n": 3}]
    assert preset["forward"]["0_20"] == {"k": 3, "n": 3}
    assert preset["forward"]["20_40"] == {"k": 3, "n": 3}
    assert preset["main_holder"] == {
        "name": "Player One",
        "agent": "jett",
        "k": 2,
        "n": 3,
    }
    assert preset["others_k"] == 1
    assert preset["fallback"] == "all_maps"
    assert preset["all_maps"]["defence_rounds"] == preset["defence_rounds"]
    assert preset["note"] == "Holder: player with an Operator at the end of the buy phase."


def test_operator_windows_count_one_preferred_or_fallback_sample_per_round() -> None:
    rounds = []
    for number, early_t10, early_t15, late_t30 in (
        (1, [2_500, 0], [50, 0], [2_500, 0]),
        (2, [2_500, 0], None, [50, 0]),
        (3, [50, 0], [950, 0], [2_500, 0]),
    ):
        players = {
            "holder": {
                "name": "Player One",
                "team_id": "Alpha",
                "side": "defender",
                "agent": "jett",
                "has_operator": True,
                "spawn": [0, 0],
            },
            "enemy": {
                "name": "Opponent",
                "team_id": "Bravo",
                "side": "attacker",
                "agent": "jett",
                "has_operator": False,
                "spawn": [10_000, 0],
            },
        }
        round_data = _round(players=players, number=number)
        round_data["samples"] = {
            "t10": {"holder": early_t10},
            "t15": {"holder": early_t15} if early_t15 is not None else {},
            "t30": {"holder": late_t30},
        }
        rounds.append(round_data)

    preset = operator_preset(rounds, _ZONES)[("Alpha", "testmap")]

    assert preset["position_windows"]["t10"] == {
        "n": 3,
        "top_spots": [
            {"name": "B Site", "k": 2, "n": 3},
            {"name": "A Site", "k": 1, "n": 3},
        ],
        "spots": {"A Site": 1, "B Site": 2},
    }
    assert preset["position_windows"]["t30"]["n"] == 3
    assert preset["forward"]["0_20"] == {"k": 1, "n": 3}
    assert preset["forward"]["20_40"] == {"k": 2, "n": 3}


def test_operator_window_denominators_count_alive_holders_without_positions() -> None:
    holder = {
        "name": "Player One",
        "team_id": "Alpha",
        "side": "defender",
        "agent": "jett",
        "has_operator": True,
        "spawn": [0, 0],
    }
    enemy = {
        "name": "Opponent",
        "team_id": "Bravo",
        "side": "attacker",
        "agent": "jett",
        "has_operator": False,
        "spawn": [10_000, 0],
    }
    dead_at_t30 = _round(players={"holder": holder, "enemy": enemy}, deaths={"holder": 25})
    dead_at_t30["samples"] = {
        "t10": {"holder": [50, 0]},
        "t15": {"holder": [50, 0]},
        "t30": {"holder": [50, 0]},
    }
    alive_without_early_samples = _round(players={"holder": holder, "enemy": enemy}, number=2)
    alive_without_early_samples["samples"] = {"t10": {}, "t15": {}, "t30": {"holder": [950, 0]}}

    preset = operator_preset([dead_at_t30, alive_without_early_samples], _ZONES)[("Alpha", "testmap")]

    assert preset["position_windows"]["t10"]["n"] == 2
    assert preset["position_windows"]["t10"]["top_spots"] == [{"name": "A Site", "k": 1, "n": 2}]
    assert preset["forward"]["0_20"]["n"] == 2
    assert preset["position_windows"]["t30"]["n"] == 1
    assert preset["forward"]["20_40"]["n"] == 1


def test_operator_preset_pools_all_maps_for_small_map_fallback() -> None:
    first = _round()
    second = _round(number=2)
    first["players"]["p1"]["has_operator"] = True
    second["players"]["p1"]["has_operator"] = True
    second["map"] = "othermap"
    zones = {**_ZONES, "othermap": _ZONES["testmap"]}

    presets = operator_preset([first, second], zones)
    preset = presets[("Alpha", "testmap")]

    assert preset["fallback"] == "all_maps"
    assert preset["all_maps"]["defence_rounds"]["operator_k"] == 2
    assert preset["all_maps"]["position_windows"]["t10"]["n"] == 2
    assert presets[("Alpha", "all_maps")]["main_holder"]["n"] == 2


def test_alive_at_window_uses_death_time() -> None:
    assert _alive_at({"deaths": {"p1": 15}}, "p1", 15) is False
    assert _alive_at({"deaths": {"p1": 16}}, "p1", 15) is True
    assert _alive_at({}, "p1", 30) is True