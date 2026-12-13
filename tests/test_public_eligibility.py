"""Check the public cast window and recommendation eligibility."""

from pipeline.candidates import utility_cast_in_window
from pipeline.export import _eligible_public_recommendation


def test_utility_cast_window_includes_buy_phase_and_endpoint() -> None:
    assert utility_cast_in_window(-30)
    assert utility_cast_in_window(0)
    assert utility_cast_in_window(20)
    assert not utility_cast_in_window(20.001)
    assert not utility_cast_in_window(None)
    assert not utility_cast_in_window("20")


def test_public_recommendation_requires_item_pass() -> None:
    item = {
        "feature": "c", "kind": "utility", "title": "Read", "k": 80, "n": 100,
        "league_rate": 0.4, "league_n": 100, "validated": True, "passes": True,
    }
    assert _eligible_public_recommendation(item) is not None
    assert _eligible_public_recommendation({**item, "passes": False}) is None
    assert _eligible_public_recommendation({key: value for key, value in item.items() if key != "passes"}) is None