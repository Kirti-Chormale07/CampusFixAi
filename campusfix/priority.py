"""Transparent, auditable priority scoring.

Score = severity (40) + safety risk (20) + people affected (15)
        + time unresolved (15) + location criticality (10)
"""

from __future__ import annotations

import json
import math
from datetime import datetime
from typing import Any

from .config import PRIORITY_WEIGHTS, SLA_AGE_CAP_HOURS
from .utils import humanize_duration, minutes_since
from .verticals import location_criticality

CATEGORY_RISK_WORDS = {
    "fire": "fire hazard",
    "smoke": "smoke hazard",
    "spark": "electrical sparking",
    "shock": "electric shock risk",
    "short circuit": "short-circuit risk",
    "live wire": "live wire",
    "gas": "gas hazard",
    "collapse": "structural collapse risk",
    "ragging": "ragging / harassment",
    "harassment": "harassment",
    "unsafe": "unsafe condition",
    "accident": "accident risk",
}


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def priority_band(score: float) -> str:
    if score >= 85:
        return "Critical"
    if score >= 70:
        return "High"
    if score >= 45:
        return "Medium"
    return "Low"


def compute_priority(
    ticket: dict[str, Any] | Any,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Return score, factor breakdown, explanation and band.

    ``ticket`` can be a dict or a sqlite3.Row-like mapping.
    """
    get = ticket.get if hasattr(ticket, "get") else (lambda key, default=None: ticket[key])
    severity = int(get("severity", 3) or 3)
    safety_risk = bool(get("safety_risk", 0))
    affected = max(0, int(get("affected", 1) or 0))
    building = get("building", "") or ""
    description = get("description", "") or ""
    title = get("title", "") or ""
    created_at = get("created_at")

    sev_points = PRIORITY_WEIGHTS["severity"] * ((max(1, min(5, severity)) - 1) / 4)
    safety_points = PRIORITY_WEIGHTS["safety"] if safety_risk else 0.0
    # log scale: 1 report ~0 pts, 14 reports ~10.4, 50+ reports = full 15
    affected_points = PRIORITY_WEIGHTS["affected"] * min(
        1.0, math.log2(affected + 1) / math.log2(51)
    )
    age_minutes = minutes_since(created_at, now)
    age_points = PRIORITY_WEIGHTS["age"] * min(1.0, age_minutes / (SLA_AGE_CAP_HOURS * 60))
    criticality = location_criticality(get("vertical", "campus"), building, f"{title} {description}")
    location_points = PRIORITY_WEIGHTS["location"] * criticality

    score = round(_clamp(sev_points + safety_points + affected_points + age_points + location_points), 1)

    severity_labels = {1: "minor", 2: "low", 3: "moderate", 4: "high", 5: "critical"}
    reasons = [
        {
            "factor": "Severity",
            "points": round(sev_points, 1),
            "max": PRIORITY_WEIGHTS["severity"],
            "why": f"{severity_labels.get(severity, 'moderate').capitalize()} severity ({severity}/5)",
        },
        {
            "factor": "Safety risk",
            "points": round(safety_points, 1),
            "max": PRIORITY_WEIGHTS["safety"],
            "why": "Safety / sensitive report" if safety_risk else "No safety flag",
        },
        {
            "factor": "People affected",
            "points": round(affected_points, 1),
            "max": PRIORITY_WEIGHTS["affected"],
            "why": f"{affected} report{'s' if affected != 1 else ''} merged into this incident",
        },
        {
            "factor": "Time unresolved",
            "points": round(age_points, 1),
            "max": PRIORITY_WEIGHTS["age"],
            "why": f"Open for {humanize_duration(age_minutes)} (caps at {SLA_AGE_CAP_HOURS}h)",
        },
        {
            "factor": "Location criticality",
            "points": round(location_points, 1),
            "max": PRIORITY_WEIGHTS["location"],
            "why": f"{building or 'General area'} · {criticality:.2f} criticality",
        },
    ]

    risk_word = _risk_phrase(title, description)
    bits = []
    if safety_risk:
        bits.append(risk_word or "safety risk")
    if building:
        bits.append(building)
    if affected > 1:
        bits.append(f"{affected} reports")
    if age_minutes >= 24:
        bits.append(f"unresolved {humanize_duration(age_minutes)}")
    detail = " + ".join(bits[:3])
    summary = f"Priority {int(round(score))}: {detail}" if detail else f"Priority {int(round(score))}"

    return {
        "score": score,
        "band": priority_band(score),
        "reasons": reasons,
        "summary": summary,
        "criticality": criticality,
        "age_minutes": round(age_minutes, 1),
        "formula": (
            "severity×40 + safety×20 + affected×15 + age×15 + location×10"
        ),
    }


def _risk_phrase(title: str, description: str) -> str | None:
    haystack = f"{title} {description}".lower()
    for word, phrase in CATEGORY_RISK_WORDS.items():
        if word in haystack:
            return phrase
    return None


def priority_json(ticket: dict[str, Any] | Any, now: datetime | None = None) -> str:
    return json.dumps(compute_priority(ticket, now)["reasons"], ensure_ascii=False)
