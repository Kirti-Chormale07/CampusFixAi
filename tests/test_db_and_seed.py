from datetime import timedelta

from campusfix import analytics, db, seed
from campusfix.utils import to_iso, utcnow

NOW = utcnow().replace(microsecond=0)


def ticket_data(**overrides):
    base = {
        "vertical": "campus",
        "title": "Library Wi-Fi not working",
        "description": "No internet in the Library reading room.",
        "category": "IT & Network",
        "department": "IT",
        "building": "Library",
        "room": "",
        "severity": 4,
        "safety_risk": 0,
        "affected": 1,
        "status": "open",
        "sla_due": to_iso(NOW + timedelta(hours=3)),
        "created_at": to_iso(NOW - timedelta(hours=1)),
        "reporter_token": "test-token",
    }
    base.update(overrides)
    return base


def test_merge_report_increments_affected_and_keeps_child(temp_db):
    parent = db.create_ticket(ticket_data(affected=14))
    child_data = ticket_data(
        title="Wi-Fi down in library",
        description="Internet not working in the library.",
        created_at=to_iso(NOW),
    )
    updated, child = db.merge_report(parent, child_data, added_affected=2)
    assert updated["affected"] == 16
    assert child["status"] == "merged"
    assert child["parent_id"] == parent["id"]
    events = db.get_events(parent["id"])
    assert any(event["kind"] == "duplicate" for event in events)


def test_sla_scan_escalates_once_and_drafts_message(temp_db):
    ticket = db.create_ticket(
        ticket_data(
            severity=5,
            created_at=to_iso(NOW - timedelta(hours=10)),
            sla_due=to_iso(NOW - timedelta(hours=8)),
        )
    )
    escalated = analytics.scan_sla("campus", NOW)
    assert len(escalated) == 1
    refreshed = db.get_ticket(ticket["id"])
    assert refreshed["status"] == "escalated"
    assert ticket["public_id"] in refreshed["escalation_message"]
    assert analytics.scan_sla("campus", NOW) == []


def test_seed_creates_sample_patterns_and_redacts_anonymous(temp_db):
    inserted = seed.seed_sample(reset=True, now=NOW)
    assert inserted >= 78
    assert db.count_tickets() > inserted
    anonymous = db.list_anonymous("campus")
    assert len(anonymous) == 3
    joined = " ".join(ticket["description"] + " " + ticket["title"] for ticket in anonymous)
    for secret in ("9876543210", "rohan@example.com", "21CS045"):
        assert secret not in joined
    alerts = analytics.predictive_alerts("campus", NOW)
    assert alerts
    assert any("Projector" in alert["title"] or "IT & Network" in alert["title"] for alert in alerts)
    stats = analytics.dashboard_stats("campus", NOW)
    assert stats["active"] > 0
    assert stats["critical_active"] >= 1
    active = db.list_tickets("campus", statuses=["open", "in_progress", "escalated", "reopened"])
    assert any(ticket["affected"] >= 14 for ticket in active)
    markdown, source = analytics.weekly_report("campus", NOW)
    assert "Weekly Operations Brief" in markdown or "Weekly" in markdown
    assert source
