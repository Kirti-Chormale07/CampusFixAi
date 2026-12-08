from datetime import timedelta

import pytest

from campusfix.priority import compute_priority, priority_band
from campusfix.utils import to_iso, utcnow

NOW = utcnow().replace(microsecond=0)


def make_ticket(**overrides):
    base = {
        "vertical": "campus",
        "title": "Broken projector in Lab 2",
        "description": "The projector will not turn on.",
        "category": "IT & Network",
        "building": "Lab Complex",
        "room": "2",
        "severity": 3,
        "safety_risk": 0,
        "affected": 1,
        "created_at": to_iso(NOW - timedelta(hours=10)),
    }
    base.update(overrides)
    return base


def test_higher_severity_scores_higher():
    low = compute_priority(make_ticket(severity=2), NOW)["score"]
    high = compute_priority(make_ticket(severity=5), NOW)["score"]
    assert high > low


def test_safety_flag_adds_exactly_twenty_points():
    normal = compute_priority(make_ticket(safety_risk=0), NOW)["score"]
    unsafe = compute_priority(make_ticket(safety_risk=1), NOW)["score"]
    assert unsafe - normal == pytest.approx(20.0)


def test_affected_uses_log_scale_and_caps_at_fifteen():
    one = compute_priority(make_ticket(affected=1), NOW)["score"]
    fourteen = compute_priority(make_ticket(affected=14), NOW)["score"]
    fifty = compute_priority(make_ticket(affected=50), NOW)["score"]
    five_hundred = compute_priority(make_ticket(affected=500), NOW)["score"]
    assert fourteen > one
    assert fifty >= fourteen
    assert five_hundred - fifty <= 0.05


def test_age_caps_at_72_hours():
    three_days = compute_priority(make_ticket(created_at=to_iso(NOW - timedelta(hours=72))), NOW)["score"]
    ten_days = compute_priority(make_ticket(created_at=to_iso(NOW - timedelta(hours=240))), NOW)["score"]
    assert three_days == pytest.approx(ten_days)


def test_location_criticality_changes_score():
    exam = compute_priority(make_ticket(building="Examination Hall", room="204"), NOW)["score"]
    parking = compute_priority(make_ticket(building="Parking Lot", room=""), NOW)["score"]
    assert exam > parking


def test_explanation_points_add_up_to_score():
    result = compute_priority(make_ticket(severity=4, safety_risk=1, affected=9), NOW)
    total = sum(reason["points"] for reason in result["reasons"])
    assert total == pytest.approx(result["score"], abs=0.3)
    assert "Priority" in result["summary"]
    assert result["band"] in {"Low", "Medium", "High", "Critical"}


def test_priority_bands():
    assert priority_band(90) == "Critical"
    assert priority_band(75) == "High"
    assert priority_band(50) == "Medium"
    assert priority_band(10) == "Low"
