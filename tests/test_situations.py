"""Test situation aggregation with generated fake round records."""

from copy import deepcopy

from pipeline.extract import extract_series
from pipeline.situations import round_cells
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