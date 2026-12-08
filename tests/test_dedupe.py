from datetime import timedelta

from campusfix.dedupe import find_duplicate, duplicate_hints
from campusfix.utils import to_iso, utcnow

NOW = utcnow().replace(microsecond=0)


def candidate(**overrides):
    base = {
        "id": 1,
        "public_id": "CF-1001",
        "vertical": "campus",
        "title": "Library Wi-Fi not working",
        "description": "No internet in the Library reading room.",
        "category": "IT & Network",
        "building": "Library",
        "room": "",
        "status": "open",
        "parent_id": None,
        "created_at": to_iso(NOW - timedelta(hours=2)),
    }
    base.update(overrides)
    return base


def test_same_issue_same_place_is_duplicate():
    result = find_duplicate(
        [candidate()],
        vertical="campus",
        category="IT & Network",
        title="Library wifi is down",
        description="Internet not working in Library.",
        building="Library",
        room="",
        now=NOW,
    )
    assert result is not None
    assert result[0]["public_id"] == "CF-1001"
    assert result[1] >= 0.62


def test_different_issue_same_place_is_not_duplicate():
    result = find_duplicate(
        [candidate()],
        vertical="campus",
        category="Housekeeping",
        title="Washroom not cleaned",
        description="The Library washroom is dirty and smells.",
        building="Library",
        room="",
        now=NOW,
    )
    assert result is None


def test_same_category_different_equipment_is_not_duplicate():
    projector = candidate(
        title="Projector not working in Lab 2",
        description="The projector will not turn on.",
        category="IT & Network",
        building="Lab Complex",
        room="2",
    )
    result = find_duplicate(
        [projector],
        vertical="campus",
        category="IT & Network",
        title="Wi-Fi is down in Lab 2",
        description="Students cannot connect to the internet in Lab 2.",
        building="Lab Complex",
        room="2",
        now=NOW,
    )
    assert result is None


def test_old_ticket_outside_window_is_not_duplicate():
    result = find_duplicate(
        [candidate(created_at=to_iso(NOW - timedelta(hours=90)))],
        vertical="campus",
        category="IT & Network",
        title="Library wifi is down",
        description="Internet not working in Library.",
        building="Library",
        room="",
        now=NOW,
    )
    assert result is None


def test_strong_text_match_works_when_location_is_unknown():
    result = find_duplicate(
        [candidate(building="", room="")],
        vertical="campus",
        category="IT & Network",
        title="Library Wi-Fi not working",
        description="No internet in the Library reading room.",
        building="",
        room="",
        now=NOW,
    )
    assert result is not None


def test_hints_include_lower_confidence_matches():
    hints = duplicate_hints(
        [candidate(title="Wi-Fi down in library", description="No internet access.")],
        vertical="campus",
        category="IT & Network",
        title="Library Wi-Fi down",
        description="No internet.",
        building="Library",
        room="",
        now=NOW,
    )
    assert hints
    assert hints[0]["similarity"] < 1.0
