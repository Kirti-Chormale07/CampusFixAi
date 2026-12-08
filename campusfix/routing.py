"""Routing, SLA windows and escalation / closure copy."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .config import SLA_HOURS, SENSITIVE_SLA_HOURS
from .utils import humanize_duration, minutes_since, parse_dt, utcnow
from .verticals import department_for, get_vertical, safety_department

STATUS_LABELS = {
    "open": "🟡 Open",
    "in_progress": "🔵 In progress",
    "escalated": "🔴 Escalated",
    "resolved": "🟢 Resolved",
    "reopened": "🟠 Reopened",
    "merged": "🔗 Merged",
}

STATUS_ORDER = ["open", "in_progress", "escalated", "reopened", "resolved", "merged"]


def assign_department(vertical: str | None, category: str, anonymous: bool = False) -> str:
    if anonymous:
        return safety_department(vertical)
    return department_for(vertical, category)


def sla_hours(severity: int, safety_risk: bool = False, vertical: str | None = None) -> int:
    if safety_risk:
        return SENSITIVE_SLA_HOURS
    # Industrial safety / machine criticality gets a slightly tighter clock.
    if get_vertical(vertical)["key"] == "industry":
        return max(1, SLA_HOURS.get(int(severity), 8) - 1)
    return SLA_HOURS.get(int(severity), 8)


def sla_due(created_at: datetime | str, severity: int, safety_risk: bool = False, vertical: str | None = None) -> datetime:
    created = parse_dt(created_at) or utcnow()
    return created + timedelta(hours=sla_hours(severity, safety_risk, vertical))


def escalation_message(ticket: dict[str, Any], now: datetime | None = None) -> str:
    now = now or utcnow()
    age = humanize_duration(minutes_since(ticket.get("created_at"), now))
    due = ticket.get("sla_due", "the SLA deadline")
    return (
        f"ESCALATION · {ticket.get('public_id', 'Ticket')} — {ticket.get('title', 'Untitled')}\n"
        f"The {ticket.get('department', 'department')} SLA has been breached. "
        f"This {ticket.get('severity', 3)}/5 severity issue has been open for {age} "
        f"and affects {ticket.get('affected', 1)} report(s).\n"
        f"Location: {ticket.get('building') or 'unassigned'}"
        f"{' · room ' + str(ticket['room']) if ticket.get('room') else ''}. "
        f"Original deadline: {due}.\n"
        f"Action required: assign an owner, post a root cause and give an ETA within 30 minutes. "
        f"Please update the ticket status so the reporter and duty officer can see progress."
    )


def closure_message(ticket: dict[str, Any]) -> str:
    where = ticket.get("building") or "the reported area"
    if ticket.get("room"):
        where += f", {ticket['room']}"
    return (
        f"Update on {ticket.get('public_id', 'your report')}: {ticket.get('title', 'the issue')} "
        f"at {where} has been marked resolved by {ticket.get('department', 'the team')}. "
        f"Thanks for flagging it — this is how the campus gets fixed faster. "
        f"If it is not actually fixed, reopen it from My reports and it will go straight back to the department."
    )


def reopen_message(ticket: dict[str, Any]) -> str:
    return (
        f"{ticket.get('public_id', 'Ticket')} was reopened by the reporter. "
        f"The issue is not actually fixed, so the SLA restarts and the department reliability score takes a hit. "
        f"Owner: {ticket.get('department', 'department')}."
    )


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status.title())
