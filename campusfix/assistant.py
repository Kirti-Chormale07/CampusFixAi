"""'Ask the Campus' assistant: grounded rule-based answers + optional Gemini."""

from __future__ import annotations

import json
import re
from typing import Any

from . import gemini
from .analytics import assistant_context
from .config import gemini_enabled
from .db import get_ticket
from .triage import detect_category
from .utils import countdown_text, humanize_duration
from .verticals import building_from_text, categories, get_vertical

STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "in", "on", "at", "of", "to", "for",
    "and", "or", "how", "many", "much", "what", "which", "who", "where", "when", "why",
    "do", "does", "did", "can", "could", "should", "would", "i", "we", "my", "our",
    "there", "any", "known", "issue", "issues", "problem", "problems", "ticket", "tickets",
    "report", "reports", "open", "still", "please", "about", "status", "building", "block",
    "campus", "plant", "fix", "fixed", "resolved", "have", "has", "been", "it", "this",
}


def _answer_status(question: str, vertical: str) -> dict[str, Any] | None:
    match = re.search(r"\b(CF|IND)-?(\d{3,5})\b", question.upper())
    if not match:
        return None
    public_id = f"{match.group(1)}-{match.group(2)}"
    ticket = get_ticket(public_id)
    if not ticket or ticket.get("vertical") != vertical:
        return {"answer": f"I could not find **{public_id}** in the {get_vertical(vertical)['name'].lower()} database.", "related": []}
    due_text, breached = countdown_text(ticket.get("sla_due"))
    related = [ticket]
    ticket_url = f"{get_vertical(vertical)['emoji']} **{ticket['public_id']} — {ticket['title']}**"
    status_line = ticket["status"].replace("_", " ").title()
    confidentiality = " This is a restricted anonymous report, so details are limited here." if ticket.get("anonymous") else ""
    answer = (
        f"{ticket_url}\n\n"
        f"- Status: **{status_line}** · Department: **{ticket['department']}**\n"
        f"- Location: {ticket.get('building') or 'Unassigned'}"
        f"{' · ' + str(ticket['room']) if ticket.get('room') else ''}\n"
        f"- Severity: {ticket['severity']}/5 · Priority: {ticket['priority']:.0f} ({ticket.get('affected', 1)} affected)\n"
        f"- SLA: {due_text}{' · **breached**' if breached else ''}{confidentiality}"
    )
    return {"answer": answer, "related": related}


def _answer_most_open(context: dict[str, Any], vertical: str) -> dict[str, Any]:
    rows = context["open_by_building"]
    if not rows:
        return {"answer": "There are no open issues right now. The queue is clear. ✅", "related": []}
    top = rows[0]
    lines = [
        f"**{top['building']}** has the most open issues: **{top['n']} ticket(s)** covering **{top['affected']} affected report(s)**.",
    ]
    if len(rows) > 1:
        lines.append("")
        lines.append("Next highest:")
        for row in rows[1:4]:
            lines.append(f"- {row['building']} — {row['n']} open")
    cats = context["open_by_category"][:3]
    if cats:
        lines.append("")
        lines.append("Top open categories: " + ", ".join(f"{c['category']} ({c['n']})" for c in cats) + ".")
    return {"answer": "\n".join(lines), "related": _related_from_context(context, building=top["building"])}


def _answer_summary(context: dict[str, Any], vertical: str) -> dict[str, Any]:
    stats = context["stats"]
    v = get_vertical(vertical)
    return {
        "answer": (
            f"Live snapshot for the {v['name'].lower()}:\n\n"
            f"- **{stats['active']} active incidents** covering **{stats['affected']} reports**\n"
            f"- **{stats['critical_active']} critical**, **{stats['sla_breaches']} over SLA**, **{stats['reopened']} reopened**\n"
            f"- **{stats['resolved_week']} resolved in the last 7 days**, average fix time **{stats['avg_fix_text']}**\n"
            f"- **{stats['anonymous_active']} anonymous safety report(s)** are in the restricted queue"
        ),
        "related": [],
    }


def _answer_eta(context: dict[str, Any], vertical: str) -> dict[str, Any]:
    breaches = context["stats"]["sla_breaches"]
    if not context["known_open"]:
        return {"answer": "No open tickets are waiting, so there is no pending ETA.", "related": []}
    lines = []
    for ticket in context["known_open"][:4]:
        due_text, breached = countdown_text(ticket.get("sla_due"))
        lines.append(f"- **{ticket['public_id']}** {ticket['title']} — {due_text}{' ⚠️' if breached else ''}")
    intro = f"**{breaches}** active ticket(s) are past SLA." if breaches else "All active tickets are inside their SLA window."
    return {"answer": intro + "\n\nClosest deadlines:\n" + "\n".join(lines), "related": context["known_open"][:4]}


def _related_from_context(
    context: dict[str, Any],
    category: str | None = None,
    building: str | None = None,
    limit: int = 4,
) -> list[dict[str, Any]]:
    rows = context["known_open"]
    filtered = [
        row for row in rows
        if (not category or row.get("category") == category)
        and (not building or row.get("building") == building)
    ]
    if not filtered:
        filtered = rows[:limit]
    return filtered[:limit]


def _answer_known(question: str, context: dict[str, Any], vertical: str) -> dict[str, Any] | None:
    category, scores = detect_category(vertical, question.lower())
    building = building_from_text(vertical, question.lower())
    category_signal = scores.get(category, 0) > 0
    if not category_signal and not building:
        return None
    # Ignore generic 'Other' unless a building is present.
    if category == "Other" and not building:
        return None
    matches = [
        row for row in context["known_open"]
        if (not category_signal or row.get("category") == category)
        and (not building or row.get("building") == building)
    ]
    where = building or "the campus"
    if matches:
        top = matches[0]
        due_text, _ = countdown_text(top.get("sla_due"))
        extra = f" There are {len(matches)} related open ticket(s); the top one already has {top.get('affected', 1)} affected report(s)." if len(matches) > 1 else ""
        return {
            "answer": (
                f"Yes — this is already known. **{top['public_id']} · {top['title']}** "
                f"({top['category']}, {top.get('building') or 'unassigned'}) is **{top['status'].replace('_', ' ')}** "
                f"with **{due_text}**.{extra}\n\n"
                f"You do not need to file another ticket — every duplicate report raises the affected count and priority. "
                f"Open **My reports** to follow it, or ask me for the status anytime."
            ),
            "related": matches[:4],
        }
    resolved = [
        row for row in context["recently_resolved"]
        if (not category_signal or row.get("category") == category)
        and (not building or row.get("building") == building)
    ]
    if resolved:
        latest = resolved[0]
        return {
            "answer": (
                f"Nothing is open for that right now, but **{latest['public_id']} · {latest['title']}** "
                f"at {latest.get('building') or where} was recently resolved. If it has come back, report it again — "
                f"a repeat will trigger the predictive maintenance alert."
            ),
            "related": [],
        }
    label = category if category_signal else "that issue"
    return {
        "answer": (
            f"I do not see an open **{label}** report for **{where}** in the live queue. "
            f"Please file it — triage takes about 10 seconds, and I will merge it automatically if a similar report appears."
        ),
        "related": [],
    }


def _answer_weekly(context: dict[str, Any], vertical: str) -> dict[str, Any]:
    from .analytics import weekly_stats

    stats = weekly_stats(vertical)
    top = stats["top_recurring"]
    if not top:
        return {"answer": "No recurring clusters in the last 7 days — a quiet week.", "related": []}
    lines = [
        f"**Top recurring issues this week** ({stats['new']} new reports, {stats['resolved']} resolved):"
    ]
    for item in top:
        lines.append(f"- {item['category']} at {item['building']} — **{item['n']} reports**")
    return {"answer": "\n".join(lines), "related": _related_from_context(context)}


def _answer_capabilities(vertical: str) -> dict[str, Any]:
    v = get_vertical(vertical)
    return {
        "answer": (
            f"I answer from the live {v['name'].lower()} database. Try:\n\n"
            "- *Which building has the most open issues?*\n"
            "- *Is the Wi-Fi problem in the Library known?*\n"
            "- *How many tickets are breaching SLA?*\n"
            "- *What is the average fix time this week?*\n"
            "- *Status of CF-1004*\n"
            "- *Top recurring issues*"
        ),
        "related": [],
    }


def ask(question: str, vertical: str, now=None) -> dict[str, Any]:
    question = (question or "").strip()
    context = assistant_context(vertical, now)
    if not question:
        return {"answer": "Ask me anything about the live operations queue.", "related": [], "source": "Rules"}

    status = _answer_status(question, vertical)
    if status:
        return {**status, "source": "Rules"}

    q = question.lower()
    if any(word in q for word in ("hello", "hi ", "help", "what can you", "capabilit")):
        return {**_answer_capabilities(vertical), "source": "Rules"}
    if any(word in q for word in ("average", "avg", "fix time", "resolution time", "how long")):
        stats = context["stats"]
        return {
            "answer": f"The average resolution time over the last 7 days is **{stats['avg_fix_text']}**, with **{stats['resolved_week']} tickets resolved**. {stats['sla_breaches']} active ticket(s) are currently over SLA.",
            "related": [],
            "source": "Rules",
        }
    if any(word in q for word in ("sla", "breach", "overdue", "escalat", "eta", "deadline")):
        return {**_answer_eta(context, vertical), "source": "Rules"}
    if any(word in q for word in ("most open", "worst", "which building", "which block", "most issues", "highest")):
        return {**_answer_most_open(context, vertical), "source": "Rules"}
    if any(word in q for word in ("recurring", "repeat", "pattern", "top issue", "common")):
        return {**_answer_weekly(context, vertical), "source": "Rules"}
    if any(word in q for word in ("how many", "summary", "snapshot", "overview", "open right now", "total")):
        return {**_answer_summary(context, vertical), "source": "Rules"}

    known = _answer_known(question, context, vertical)
    if known:
        return {**known, "source": "Rules"}

    if gemini_enabled():
        try:
            compact = {
                "stats": context["stats"],
                "open_by_building": context["open_by_building"],
                "open_by_category": context["open_by_category"],
                "known_open": context["known_open"],
                "recently_resolved": context["recently_resolved"],
            }
            answer = gemini.generate_prose(
                f"""Answer the user's question using ONLY this live operations data. If the data does not
contain the answer, say so and suggest filing a report. Keep it under 120 words. Use markdown bullets
only when helpful. Never invent a ticket ID or number.

USER QUESTION: {question}

LIVE DATA:
{json.dumps(compact, ensure_ascii=False)}
""",
                system="You are a helpful, concise campus operations assistant grounded in live data.",
                temperature=0.25,
            )
            return {"answer": answer.strip(), "related": _related_from_context(context), "source": "Gemini"}
        except Exception:  # noqa: BLE001
            pass

    return {
        "answer": (
            "I can answer questions about open tickets, buildings, categories, SLAs and fix times. "
            "Try *\"Which building has the most open issues?\"* or *\"Is the Wi-Fi problem in the Library known?\"*"
        ),
        "related": _related_from_context(context),
        "source": "Rules",
    }
