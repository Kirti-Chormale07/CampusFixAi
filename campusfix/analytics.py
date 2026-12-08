"""Dashboard aggregates, SLA scanning, predictions and weekly reports."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import mean
from typing import Any

from . import gemini
from .config import gemini_enabled
from .db import add_event, db, row_to_dict
from .priority import compute_priority, priority_band
from .routing import escalation_message
from .utils import humanize_duration, minutes_since, parse_dt, to_iso, utcnow

ACTIVE_STATUSES = ("open", "in_progress", "reopened", "escalated")
DONE_STATUSES = ("resolved",)


def refresh_priorities(vertical: str, now: datetime | None = None) -> int:
    """Recompute stored priority for active tickets so age is always current."""
    now = now or utcnow()
    updated = 0
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM tickets WHERE vertical = ? AND status IN (?,?,?,?)",
            (vertical, *ACTIVE_STATUSES),
        ).fetchall()
        for row in rows:
            ticket = row_to_dict(row)
            if not ticket:
                continue
            result = compute_priority(ticket, now)
            conn.execute(
                "UPDATE tickets SET priority = ?, priority_reasons = ? WHERE id = ?",
                (result["score"], json.dumps(result["reasons"], ensure_ascii=False), ticket["id"]),
            )
            updated += 1
    return updated


def scan_sla(vertical: str, now: datetime | None = None) -> list[dict[str, Any]]:
    """Auto-escalate every active ticket past its SLA. Returns escalated tickets."""
    now = now or utcnow()
    escalated: list[dict[str, Any]] = []
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM tickets WHERE vertical = ? AND status IN (?,?,?) "
            "AND sla_due IS NOT NULL AND sla_due < ?",
            (vertical, "open", "in_progress", "reopened", to_iso(now)),
        ).fetchall()
        for row in rows:
            ticket = row_to_dict(row)
            if not ticket:
                continue
            message = escalation_message(ticket, now)
            conn.execute(
                "UPDATE tickets SET status = 'escalated', escalation_message = ?, updated_at = ? WHERE id = ?",
                (message, to_iso(now), ticket["id"]),
            )
            add_event(
                ticket["id"],
                "escalated",
                f"SLA breached. Auto-escalated to {ticket['department']}. AI draft: {message[:180]}…",
                conn=conn,
            )
            ticket["status"] = "escalated"
            ticket["escalation_message"] = message
            escalated.append(ticket)
    return escalated


def dashboard_stats(vertical: str, now: datetime | None = None) -> dict[str, Any]:
    now = now or utcnow()
    week_ago = to_iso(now - timedelta(days=7))
    with db() as conn:
        active = conn.execute(
            "SELECT COUNT(*) n, COALESCE(SUM(affected), 0) affected, "
            "COALESCE(SUM(safety_risk), 0) safety FROM tickets "
            "WHERE vertical = ? AND status IN (?,?,?,?) AND anonymous = 0",
            (vertical, *ACTIVE_STATUSES),
        ).fetchone()
        critical = conn.execute(
            "SELECT COUNT(*) n FROM tickets WHERE vertical = ? AND status IN (?,?,?,?) "
            "AND priority >= 85 AND anonymous = 0",
            (vertical, *ACTIVE_STATUSES),
        ).fetchone()
        resolved_week = conn.execute(
            "SELECT COUNT(*) n FROM tickets WHERE vertical = ? AND status = 'resolved' "
            "AND resolved_at >= ? AND anonymous = 0",
            (vertical, week_ago),
        ).fetchone()
        avg_fix = conn.execute(
            "SELECT AVG(resolution_minutes) v FROM tickets WHERE vertical = ? AND status = 'resolved' "
            "AND resolved_at >= ? AND resolution_minutes IS NOT NULL",
            (vertical, week_ago),
        ).fetchone()
        breaches = conn.execute(
            "SELECT COUNT(*) n FROM tickets WHERE vertical = ? AND status IN (?,?,?,?) "
            "AND sla_due IS NOT NULL AND sla_due < ? AND anonymous = 0",
            (vertical, *ACTIVE_STATUSES, to_iso(now)),
        ).fetchone()
        anonymous = conn.execute(
            "SELECT COUNT(*) n FROM tickets WHERE vertical = ? AND anonymous = 1 AND status IN (?,?,?,?)",
            (vertical, *ACTIVE_STATUSES),
        ).fetchone()
        reopened = conn.execute(
            "SELECT COUNT(*) n FROM tickets WHERE vertical = ? AND status = 'reopened'",
            (vertical,),
        ).fetchone()
        preventive = conn.execute(
            "SELECT COUNT(*) n FROM tickets WHERE vertical = ? AND is_preventive = 1 AND status IN (?,?,?,?)",
            (vertical, *ACTIVE_STATUSES),
        ).fetchone()
        total = conn.execute(
            "SELECT COUNT(*) n FROM tickets WHERE vertical = ? AND status != 'merged'", (vertical,)
        ).fetchone()

    avg_minutes = float(avg_fix["v"] or 0) if avg_fix else 0.0
    return {
        "active": int(active["n"] or 0),
        "affected": int(active["affected"] or 0),
        "safety_active": int(active["safety"] or 0),
        "critical_active": int(critical["n"] or 0) if critical else 0,
        "resolved_week": int(resolved_week["n"] or 0) if resolved_week else 0,
        "avg_fix_minutes": avg_minutes,
        "avg_fix_text": humanize_duration(avg_minutes),
        "sla_breaches": int(breaches["n"] or 0) if breaches else 0,
        "anonymous_active": int(anonymous["n"] or 0) if anonymous else 0,
        "reopened": int(reopened["n"] or 0) if reopened else 0,
        "preventive_active": int(preventive["n"] or 0) if preventive else 0,
        "total": int(total["n"] or 0) if total else 0,
    }


def heatmap_data(vertical: str, now: datetime | None = None) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            "SELECT building, COALESCE(NULLIF(floor, ''), '—') AS floor, COUNT(*) n, "
            "COALESCE(SUM(affected), 0) affected, "
            "COALESCE(SUM(CASE WHEN priority >= 85 THEN 1 ELSE 0 END), 0) critical "
            "FROM tickets WHERE vertical = ? AND status IN (?,?,?,?) AND anonymous = 0 "
            "GROUP BY building, floor ORDER BY building, floor",
            (vertical, *ACTIVE_STATUSES),
        ).fetchall()
        return [dict(row) for row in rows]


def category_breakdown(vertical: str) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            "SELECT category, COUNT(*) n, COALESCE(SUM(affected), 0) affected "
            "FROM tickets WHERE vertical = ? AND status IN (?,?,?,?) AND anonymous = 0 "
            "GROUP BY category ORDER BY n DESC",
            (vertical, *ACTIVE_STATUSES),
        ).fetchall()
        return [dict(row) for row in rows]


def department_performance(vertical: str, now: datetime | None = None) -> list[dict[str, Any]]:
    since = to_iso((now or utcnow()) - timedelta(days=60))
    with db() as conn:
        rows = conn.execute(
            "SELECT department, COUNT(*) total, "
            "SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END) resolved, "
            "SUM(CASE WHEN status = 'reopened' THEN 1 ELSE 0 END) reopened, "
            "AVG(CASE WHEN status = 'resolved' THEN resolution_minutes END) avg_minutes "
            "FROM tickets WHERE vertical = ? AND status != 'merged' AND created_at >= ? "
            "GROUP BY department ORDER BY total DESC",
            (vertical, since),
        ).fetchall()
    out = []
    for row in rows:
        total = int(row["total"] or 0)
        resolved = int(row["resolved"] or 0)
        reopened = int(row["reopened"] or 0)
        # Reliability punishes reopens and unresolved backlog.
        score = 100.0
        if total:
            score -= (reopened / total) * 70
            score -= (max(0, total - resolved) / total) * 20
        out.append(
            {
                "department": row["department"],
                "total": total,
                "resolved": resolved,
                "reopened": reopened,
                "avg_minutes": float(row["avg_minutes"] or 0),
                "reliability": round(max(0.0, min(100.0, score)), 1),
            }
        )
    out.sort(key=lambda item: item["reliability"], reverse=True)
    return out


def trend_data(vertical: str, days: int = 14, now: datetime | None = None) -> list[dict[str, Any]]:
    now = now or utcnow()
    start = (now - timedelta(days=days - 1)).date()
    created: Counter[str] = Counter()
    resolved: Counter[str] = Counter()
    with db() as conn:
        rows = conn.execute(
            "SELECT created_at, resolved_at FROM tickets WHERE vertical = ? AND status != 'merged' "
            "AND (created_at >= ? OR resolved_at >= ?)",
            (vertical, to_iso(datetime.combine(start, datetime.min.time())), to_iso(now - timedelta(days=days))),
        ).fetchall()
    for row in rows:
        c = parse_dt(row["created_at"])
        if c and c.date() >= start:
            created[c.date().isoformat()] += 1
        r = parse_dt(row["resolved_at"])
        if r and r.date() >= start:
            resolved[r.date().isoformat()] += 1
    series = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        key = day.isoformat()
        series.append({"date": key, "created": created[key], "resolved": resolved[key]})
    return series


def weekly_stats(vertical: str, now: datetime | None = None) -> dict[str, Any]:
    now = now or utcnow()
    start = now - timedelta(days=7)
    start_iso = to_iso(start)
    with db() as conn:
        new_count = conn.execute(
            "SELECT COUNT(*) n FROM tickets WHERE vertical = ? AND created_at >= ? AND status != 'merged'",
            (vertical, start_iso),
        ).fetchone()["n"]
        resolved = conn.execute(
            "SELECT COUNT(*) n, AVG(resolution_minutes) avg_minutes FROM tickets "
            "WHERE vertical = ? AND status = 'resolved' AND resolved_at >= ?",
            (vertical, start_iso),
        ).fetchone()
        top = conn.execute(
            "SELECT category, building, COUNT(*) n FROM tickets "
            "WHERE vertical = ? AND created_at >= ? AND status != 'merged' AND anonymous = 0 "
            "GROUP BY category, building ORDER BY n DESC, category LIMIT 3",
            (vertical, start_iso),
        ).fetchall()
        worst = conn.execute(
            "SELECT building, COUNT(*) n, SUM(CASE WHEN status IN (?,?,?,?) THEN 1 ELSE 0 END) active "
            "FROM tickets WHERE vertical = ? AND created_at >= ? AND status != 'merged' AND anonymous = 0 "
            "GROUP BY building ORDER BY active DESC, n DESC LIMIT 1",
            (vertical, *ACTIVE_STATUSES, start_iso),
        ).fetchone()
        breaches = conn.execute(
            "SELECT COUNT(*) n FROM tickets WHERE vertical = ? AND status = 'escalated' AND created_at >= ?",
            (vertical, start_iso),
        ).fetchone()["n"]
        anonymous = conn.execute(
            "SELECT COUNT(*) n FROM tickets WHERE vertical = ? AND anonymous = 1 AND created_at >= ?",
            (vertical, start_iso),
        ).fetchone()["n"]
        affected = conn.execute(
            "SELECT COALESCE(SUM(affected), 0) a FROM tickets WHERE vertical = ? AND created_at >= ? AND status != 'merged'",
            (vertical, start_iso),
        ).fetchone()["a"]
        categories = conn.execute(
            "SELECT category, COUNT(*) n FROM tickets WHERE vertical = ? AND created_at >= ? "
            "AND status != 'merged' AND anonymous = 0 GROUP BY category ORDER BY n DESC LIMIT 5",
            (vertical, start_iso),
        ).fetchall()
    return {
        "start": to_iso(start),
        "end": to_iso(now),
        "new": int(new_count or 0),
        "resolved": int(resolved["n"] or 0),
        "avg_fix_minutes": float(resolved["avg_minutes"] or 0),
        "top_recurring": [dict(row) for row in top],
        "worst_building": dict(worst) if worst else None,
        "breaches": int(breaches or 0),
        "anonymous": int(anonymous or 0),
        "affected": int(affected or 0),
        "categories": [dict(row) for row in categories],
    }


def _weekday_patterns(vertical: str, now: datetime, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    since = now - timedelta(days=90)
    groups: dict[tuple[str, str], list[datetime]] = defaultdict(list)
    for row in rows:
        created = parse_dt(row.get("created_at"))
        if created and created >= since:
            groups[(row["category"], row["building"] or "General Area")].append(created)
    alerts = []
    weekday_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    for (category, building), dates in groups.items():
        if len(dates) < 5:
            continue
        counts = Counter(d.weekday() for d in dates)
        top_day, top_count = counts.most_common(1)[0]
        share = top_count / len(dates)
        if top_count >= 3 and share >= 0.45:
            previous_day = weekday_names[(top_day - 1) % 7]
            alerts.append(
                {
                    "kind": "weekday",
                    "category": category,
                    "building": building,
                    "room": "",
                    "title": f"{building} · {category} spikes on {weekday_names[top_day]}s",
                    "detail": f"{top_count} of {len(dates)} reports in the last 90 days fell on "
                    f"{weekday_names[top_day]}s ({share:.0%}). This is a repeating weekly pattern, not a one-off.",
                    "recommendation": f"Schedule a preventive {category.lower()} check on "
                    f"{previous_day} before the next spike.",
                    "confidence": min(0.95, 0.5 + share / 2),
                    "count": len(dates),
                }
            )
    return alerts


def _recurring_alerts(vertical: str, now: datetime, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    since = now - timedelta(days=60)
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        created = parse_dt(row.get("created_at"))
        if not created or created < since or row.get("status") == "merged":
            continue
        room = (row.get("room") or "").strip()
        groups[(row["category"], row.get("building") or "General Area", room)].append(row)

    alerts = []
    for (category, building, room), tickets in groups.items():
        dates = sorted({parse_dt(t.get("created_at")).date() for t in tickets if parse_dt(t.get("created_at"))})
        if len(dates) < 3:
            continue
        intervals = [(b - a).days for a, b in zip(dates, dates[1:]) if (b - a).days > 0]
        avg_interval = mean(intervals) if intervals else 14
        last = datetime.combine(dates[-1], datetime.min.time())
        next_due = last + timedelta(days=max(2, round(avg_interval)))
        days_until = (next_due - now).days
        if days_until > 12:
            continue
        where = f"room {room}" if room else building
        window = "overdue" if days_until < 0 else f"in ~{max(1, days_until)} day(s)"
        alerts.append(
            {
                "kind": "recurring",
                "category": category,
                "building": building,
                "room": room,
                "title": f"{building}{' · ' + room if room else ''} · {category} keeps returning",
                "detail": f"{len(tickets)} reports in 60 days, averaging one every {max(2, round(avg_interval))} days. "
                f"Last seen {dates[-1].strftime('%d %b')}; next failure likely {window}.",
                "recommendation": f"Inspect {where} now and replace the failing component instead of patching it again.",
                "confidence": min(0.97, 0.55 + len(tickets) * 0.06),
                "count": len(tickets),
            }
        )
    return alerts


def _spike_alerts(vertical: str, now: datetime, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    last_week = now - timedelta(days=7)
    prev_week = now - timedelta(days=14)
    recent: Counter[tuple[str, str]] = Counter()
    prior: Counter[tuple[str, str]] = Counter()
    for row in rows:
        created = parse_dt(row.get("created_at"))
        if not created:
            continue
        key = (row["category"], row.get("building") or "General Area")
        if created >= last_week:
            recent[key] += 1
        elif created >= prev_week:
            prior[key] += 1
    alerts = []
    for (category, building), count in recent.items():
        old = prior.get((category, building), 0)
        if count >= 3 and count >= max(2, old * 1.8) and count > old:
            alerts.append(
                {
                    "kind": "spike",
                    "category": category,
                    "building": building,
                    "room": "",
                    "title": f"Rising volume · {category} in {building}",
                    "detail": f"{count} reports this week vs {old} last week. The trend is accelerating.",
                    "recommendation": "Do a targeted inspection and check whether one root cause is generating multiple reports.",
                    "confidence": 0.7,
                    "count": count,
                }
            )
    return alerts


def predictive_alerts(vertical: str, now: datetime | None = None) -> list[dict[str, Any]]:
    now = now or utcnow()
    with db() as conn:
        rows = [
            row_to_dict(row) or {}
            for row in conn.execute(
                "SELECT * FROM tickets WHERE vertical = ? AND created_at >= ? AND status != 'merged'",
                (vertical, to_iso(now - timedelta(days=90))),
            ).fetchall()
        ]
    alerts = _recurring_alerts(vertical, now, rows)
    alerts += _weekday_patterns(vertical, now, rows)
    alerts += _spike_alerts(vertical, now, rows)
    # Keep the strongest unique alert per category+building+kind.
    seen = set()
    unique = []
    for alert in sorted(alerts, key=lambda a: (a["kind"] == "recurring", a["confidence"]), reverse=True):
        key = (alert["category"], alert["building"], alert["kind"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(alert)
    return unique[:6]


def weekly_report(vertical: str, now: datetime | None = None) -> tuple[str, str]:
    """Return (markdown, source). AI narrative when configured, otherwise a solid template."""
    stats = weekly_stats(vertical, now)
    v_name = "Campus" if vertical == "campus" else "Plant"
    top_lines = "\n".join(
        f"{i}. {item['category']} — {item['building']} ({item['n']} reports)"
        for i, item in enumerate(stats["top_recurring"], start=1)
    ) or "1. No recurring clusters this week."
    worst = stats["worst_building"]
    worst_line = (
        f"{worst['building']} — {worst['active']} active of {worst['n']} new reports"
        if worst
        else "No block stood out this week."
    )
    avg = humanize_duration(stats["avg_fix_minutes"]) if stats["avg_fix_minutes"] else "no resolved tickets yet"
    fallback = f"""## {v_name}Fix AI — Weekly Operations Brief

**Period:** last 7 days · **Prepared for:** {'Principal' if vertical == 'campus' else 'Plant Manager'}

### Headline
The {v_name.lower()} logged **{stats['new']} new reports** and closed **{stats['resolved']}**. Average fix time was **{avg}**. **{stats['breaches']} ticket(s)** breached SLA and **{stats['anonymous']} anonymous safety report(s)** were routed to the restricted authority view.

### Top 3 recurring issues
{top_lines}

### Worst block
{worst_line}

### Recommended actions
1. Assign a named owner to the worst block and review it at the morning stand-up.
2. Convert the top recurring cluster into a preventive maintenance task instead of another reactive fix.
3. Clear the {stats['breaches']} SLA breach(es) before adding new work.
4. Ask reporters to confirm fixes; reopened tickets are the clearest signal of a quality problem.

*Generated by CampusFix AI · numbers come directly from the live ticket database.*
"""
    if not gemini_enabled():
        return fallback, "Rule-based template"

    prompt = f"""Write a concise weekly operations brief for the {'college principal' if vertical == 'campus' else 'plant manager'}.
Use the JSON data below and do not invent numbers. Markdown, 220-320 words, with these sections:
Headline, Top 3 recurring issues, Worst block, Resolution performance, Recommended actions (3 bullets).
Be direct and operational. Mention the average fix time and SLA breaches.

DATA:
{json.dumps(stats, indent=2, ensure_ascii=False)}
"""
    try:
        text = gemini.generate_prose(
            prompt,
            system="You are an operations analyst writing an executive brief grounded strictly in the supplied data.",
            temperature=0.35,
        )
        return text.strip(), "Gemini"
    except Exception:  # noqa: BLE001
        return fallback, "Rule-based template (AI unavailable)"


def assistant_context(vertical: str, now: datetime | None = None) -> dict[str, Any]:
    now = now or utcnow()
    with db() as conn:
        open_by_building = conn.execute(
            "SELECT building, COUNT(*) n, COALESCE(SUM(affected), 0) affected FROM tickets "
            "WHERE vertical = ? AND status IN (?,?,?,?) AND anonymous = 0 GROUP BY building ORDER BY n DESC",
            (vertical, *ACTIVE_STATUSES),
        ).fetchall()
        open_by_category = conn.execute(
            "SELECT category, COUNT(*) n FROM tickets WHERE vertical = ? AND status IN (?,?,?,?) "
            "AND anonymous = 0 GROUP BY category ORDER BY n DESC",
            (vertical, *ACTIVE_STATUSES),
        ).fetchall()
        known = conn.execute(
            "SELECT public_id, title, category, building, room, status, sla_due, affected, severity "
            "FROM tickets WHERE vertical = ? AND status IN (?,?,?,?) AND anonymous = 0 "
            "ORDER BY priority DESC LIMIT 20",
            (vertical, *ACTIVE_STATUSES),
        ).fetchall()
        resolved_recent = conn.execute(
            "SELECT public_id, title, category, building, resolved_at FROM tickets "
            "WHERE vertical = ? AND status = 'resolved' AND anonymous = 0 ORDER BY resolved_at DESC LIMIT 10",
            (vertical,),
        ).fetchall()
    stats = dashboard_stats(vertical, now)
    return {
        "now": to_iso(now),
        "stats": stats,
        "open_by_building": [dict(r) for r in open_by_building],
        "open_by_category": [dict(r) for r in open_by_category],
        "known_open": [dict(r) for r in known],
        "recently_resolved": [dict(r) for r in resolved_recent],
    }
