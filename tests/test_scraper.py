"""
tests/test_scraper.py
Run with: pytest tests/ -v
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../src"))

import pytest
from scraper import extract_match_id, transform_events


# ── extract_match_id ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("url, expected", [
    ("https://www.whoscored.com/Matches/1903270/Live/England-Liverpool-Arsenal", 1903270),
    ("https://www.whoscored.com/matches/1903270/live/england-liverpool-arsenal", 1903270),
    ("https://www.whoscored.com/matches/1974943/live/europe-champions-league",   1974943),
    ("https://www.whoscored.com/Teams/26/Fixtures/England-Liverpool", None),
    ("https://google.com", None),
])
def test_extract_match_id(url, expected):
    assert extract_match_id(url) == expected


# ── transform_events ──────────────────────────────────────────────────────────

def raw_event(overrides=None) -> dict:
    base = {
        "id": 1, "eventId": 101, "minute": 10, "second": 30.0,
        "teamId": 26, "playerId": 999,
        "x": 85.0, "y": 50.0, "endX": 90.0, "endY": 50.0,
        "qualifiers": [], "isTouch": True, "isShot": False,
        "isGoal": False, "cardType": False,
        "blockedX": None, "blockedY": None,
        "goalMouthZ": None, "goalMouthY": None,
        "period":      {"displayName": "FirstHalf"},
        "type":        {"displayName": "Pass"},
        "outcomeType": {"displayName": "Successful"},
    }
    if overrides:
        base.update(overrides)
    return base


def test_basic():
    df = transform_events([raw_event()], match_id=12345)
    assert not df.empty
    assert df["match_id"].iloc[0] == 12345
    assert df["type_display_name"].iloc[0] == "Pass"


def test_drops_events_without_player():
    df = transform_events([raw_event(), raw_event({"playerId": None})], match_id=1)
    assert len(df) == 1


def test_removes_offside():
    df = transform_events([
        raw_event(),
        raw_event({"type": {"displayName": "OffsideGiven"}}),
    ], match_id=1)
    assert len(df) == 1
    assert "OffsideGiven" not in df["type_display_name"].values


def test_bool_columns():
    df = transform_events([raw_event({"isShot": True, "isGoal": True})], match_id=1)
    assert bool(df["is_shot"].iloc[0]) is True
    assert bool(df["is_goal"].iloc[0]) is True


def test_match_id_applied_to_all():
    df = transform_events([raw_event(), raw_event({"id": 2, "eventId": 102})], match_id=99999)
    assert (df["match_id"] == 99999).all()