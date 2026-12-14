"""Test situation aggregation with generated fake round records."""

from copy import deepcopy

import pytest

from pipeline.extract import extract_series
from pipeline.situations import after_timeout, compositions, game_results, league_cells, map_pool, round_cells, veto_counts
from tools.make_fake_series import make_fake_series


def test_round_cells_classification_and_counts(tmp_path):
    series = tmp_path / "series.zst"
    make_fake_series(series, games=1, rounds_per_game=1)
    original = extract_series(series)[0]
    team = next(iter(original["players"].values()))["team_id"]
    point = original["plant"]
    sites = [{"letter": "A", "x": point[0], "y": point[1]}]
    rounds = []
    context = []
    cases = [(1, 1000, "tied", 0), (2, 1000, "ahead", 1),
             (3, 2500, "behind", 2), (13, 4000, "tied", None),
             (14, 4000, "ahead", 3), (25, 4000, "behind", 0)]
    for number, loadout, score, ults in cases:
        row = deepcopy(original)
        row["round_number"] = number
        side = "defender" if number >= 13 else "attacker"
        other = "attacker" if side == "defender" else "defender"
        for player in row["players"].values():
            player["side"] = side if player["team_id"] == team else other
            player["loadout_value"] = loadout
            player["has_operator"] = player["team_id"] == team
        row["score_before"] = {side: 1 if score == "behind" else 2,
                               other: 1 if score == "ahead" else 2}
        row["winner_side"] = side
        row["first_kill"] = {"killer_side": side}
        row["defuse_t"] = 1
        rounds.append(row)
        if ults is not None:
            context.append({"series_id": row["series_id"], "game_id": row["game_id"],
                            "round_number": number, "ults": {team: ults}, "defuse_begun": True})
    cube = round_cells(rounds, team, context, sites)
    keys = {tuple(cell[:5]) for cell in cube["cells"]}
    assert keys == {("attack", "pistol", "pistol", "tied", "0"),
                    ("attack", "second", "eco", "ahead", "1"),
                    ("attack", "gun", "force", "behind", "2+"),
                    ("defence", "pistol", "pistol", "tied", "?"),
                    ("defence", "second", "full", "ahead", "2+"),
                    ("defence", "gun", "full", "behind", "0")}
    assert sum(cell[5] for cell in cube["cells"]) == len(rounds)
    assert all(cell[5:10] == [1, 1, 1, 1, 1] for cell in cube["cells"])
    assert all(sum(cell[10]) <= cell[5] for cell in cube["cells"])
    assert sum(cell[12][0] for cell in cube["cells"]) == 5
    assert sum(cell[13][0] for cell in cube["cells"]) == 6
    assert len(cube["fields"]) == len(cube["cells"][0]) == 14
    for player in rounds[-1]["players"].values():
        player["loadout_value"] = None
    assert sum(cell[5] for cell in round_cells(rounds, team, context, sites)["cells"]) == 5


@pytest.fixture
def fake_games(tmp_path):
    series = tmp_path / "series.zst"
    make_fake_series(series, games=2, rounds_per_game=3, include_context=True)
    rounds = extract_series(series)
    team = next(iter(rounds[0]["players"].values()))["team_id"]
    teams = {player["team_id"] for player in rounds[0]["players"].values()}
    for row in rounds:
        row["map"] = "fake-map"
        side = next(player["side"] for player in row["players"].values() if player["team_id"] == team)
        other = "defender" if side == "attacker" else "attacker"
        row["score_before"] = {side: 12, other: 8}
        row["winner_side"] = side
    context = [{"series_id": row["series_id"], "game_id": row["game_id"],
                "round_number": row["round_number"], "timeout": row["round_number"] == 1}
               for row in rounds]
    return rounds, team, teams, context


def test_league_cells_adds_both_team_perspectives(fake_games):
    rounds, _, teams, context = fake_games
    cubes = [round_cells(rounds, team, context, []) for team in teams]
    league = league_cells([(rounds, team) for team in teams], context, [])
    assert sum(cell[5] for cell in league["cells"]) == sum(cell[5] for cube in cubes for cell in cube["cells"])
    assert sum(cell[6] for cell in league["cells"]) == sum(cell[6] for cube in cubes for cell in cube["cells"])


def test_after_timeout_counts_both_sides(fake_games):
    rounds, team, teams, context = fake_games
    assert after_timeout([(rounds, team)], context) == {"n": 2, "won": 2}
    assert after_timeout([(rounds, member) for member in teams], context) == {"n": 4, "won": 2}
    assert after_timeout([(rounds, team)], []) == {"n": 0, "won": 0}


def test_game_results_uses_final_score_and_agents(fake_games):
    rounds, team, _, _ = fake_games
    games = game_results(rounds, team)
    assert len(games) == 2
    assert all(game["won"] and len(game["agents"]) == 5 for game in games)
    assert game_results(rounds, "missing") == []


def test_map_pool_counts_games(fake_games):
    rounds, team, _, _ = fake_games
    assert map_pool(rounds, team) == {"fake-map": {"played": 2, "won": 2}}
    assert map_pool([], team) == {}


def test_veto_counts_only_selected_team(fake_games):
    rounds, team, _, _ = fake_games
    context = {rounds[0]["series_id"]: {"veto": [
        {"team_id": team, "action": "ban", "map": "fake-a"},
        {"team_id": team, "action": "pick", "map": "fake-b"},
        {"team_id": "other", "action": "ban", "map": "fake-b"},
        {"team_id": None, "action": "decider", "map": "fake-c"},
    ]}}
    assert veto_counts(rounds, team, context) == {"bans": {"fake-a": 1}, "picks": {"fake-b": 1}, "veto_series": 1}
    assert veto_counts(rounds, team, {}) == {"bans": {}, "picks": {}, "veto_series": 0}


def test_compositions_top_three(fake_games):
    rounds, team, _, _ = fake_games
    games = []
    for index in range(5):
        row = deepcopy(rounds[0])
        row["game_id"] = str(index)
        for player in row["players"].values():
            if player["team_id"] == team:
                player["agent"] = f"{player['agent']}-{index if index < 3 else 3}"
        games.append(row)
    result = compositions(games, team, "fake-map")
    assert len(result) == 3
    assert [entry["played"] for entry in result] == [2, 1, 1]
    assert all(entry["won"] == entry["played"] and len(entry["agents"]) == 5 for entry in result)
    assert compositions(games, team, "other") == []