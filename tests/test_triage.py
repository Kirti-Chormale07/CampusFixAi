from datetime import timedelta

from campusfix import triage
from campusfix.routing import assign_department, sla_due, sla_hours
from campusfix.utils import redact_identifiers, sanitize_text, to_iso, utcnow

NOW = utcnow().replace(microsecond=0)


def test_english_triage_extracts_category_and_building():
    result = triage.rule_based_triage("campus", "The wifi is not working in the Library")
    assert result["category"] == "IT & Network"
    assert result["building"] == "Library"
    assert result["source"] == "Rules"


def test_hindi_triage_detects_plumbing_and_hostel():
    result = triage.rule_based_triage("campus", "हॉस्टल ब में पानी नहीं आ रहा है")
    assert result["category"] == "Plumbing"
    assert result["building"] == "Hostel B"
    assert result["language"] == "hi"


def test_marathi_triage_detects_language_and_water_issue():
    result = triage.rule_based_triage("campus", "हॉस्टल ब मध्ये पाणी नाही, कृपया लवकर बघा")
    assert result["category"] == "Plumbing"
    assert result["language"] == "mr"


def test_sensitive_report_goes_to_safety():
    result = triage.rule_based_triage("campus", "A group of seniors is ragging a first-year student in Hostel C")
    assert result["sensitive"] is True
    assert result["category"] == "Safety & Security"
    assert result["severity"] >= 4
    assert result["safety_risk"] is True


def test_redaction_removes_identifiers():
    text = "My name is Rohan and my phone is 9876543210, email rohan@example.com, roll no 21CS045."
    clean = redact_identifiers(text)
    assert "9876543210" not in clean
    assert "rohan@example.com" not in clean
    assert "21CS045" not in clean
    assert "Rohan" not in clean
    assert "[email redacted]" in clean


def test_sanitize_text_strips_control_chars_and_caps_length():
    cleaned = sanitize_text("hello\x00 world\n\n\n" + "x" * 5000, max_len=100)
    assert "\x00" not in cleaned
    assert len(cleaned) == 100


def test_sla_windows_and_anonymous_routing():
    assert sla_hours(5) == 2
    assert sla_hours(5, safety_risk=True) == 1
    assert sla_hours(5, vertical="industry") == 1
    assert assign_department("campus", "Electrical") == "Electrical"
    assert assign_department("campus", "Electrical", anonymous=True) == "Safety Cell"
    assert assign_department("industry", "Machine Fault", anonymous=True) == "EHS"


def test_sla_due_is_created_plus_window():
    created = NOW - timedelta(hours=3)
    due = sla_due(created, 4, safety_risk=False, vertical="campus")
    assert due == created + timedelta(hours=4)
