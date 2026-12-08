"""CampusFix AI — Streamlit application.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import html
import hmac
import json
import time
import uuid
from collections import Counter
from datetime import datetime
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from campusfix import analytics, assistant, db, seed
from campusfix import gemini, triage as triage_mod
from campusfix.config import (
    ADMIN_PASSCODE,
    GEMINI_MODEL,
    REPORT_COOLDOWN_SECONDS,
    SAFETY_PASSCODE,
    gemini_enabled,
)
from campusfix.dedupe import duplicate_hints, find_duplicate
from campusfix.priority import compute_priority
from campusfix.routing import (
    STATUS_ORDER,
    assign_department,
    closure_message,
    escalation_message,
    reopen_message,
    sla_due,
    status_label,
)
from campusfix.utils import (
    LANGUAGE_LABELS,
    countdown_text,
    detect_language,
    humanize_duration,
    minutes_since,
    parse_dt,
    redact_identifiers,
    sanitize_text,
    to_iso,
    truncate,
    utcnow,
)
from campusfix.verticals import (
    buildings,
    categories,
    category_icon,
    get_vertical,
    safety_category,
)

st.set_page_config(
    page_title="CampusFix AI",
    page_icon="🛠️",
    layout="wide",
    initial_sidebar_state="expanded",
)

ACTIVE_STATUSES = ["open", "in_progress", "reopened", "escalated"]
NAV_OPTIONS = [
    "📝 Report an issue",
    "🎟️ My reports",
    "📊 Admin dashboard",
    "💬 Ask the assistant",
    "ℹ️ About",
]
PLOTLY_CONFIG = {"displayModeBar": False, "responsive": True}
COLORS = ["#14b8a6", "#38bdf8", "#f59e0b", "#f43f5e", "#a78bfa", "#84cc16"]

APP_CSS = """
<style>
.block-container { padding-top: 1.1rem; padding-bottom: 3rem; max-width: 1320px; }
[data-testid="stAppViewContainer"] { background: radial-gradient(circle at 12% -8%, #0f2b3a 0%, #0b1220 42%, #0b1220 100%); }
[data-testid="stSidebar"] { background: #0a101d; border-right: 1px solid #1c2a40; }
.cfx-hero {
  border: 1px solid #21405a;
  border-radius: 22px;
  padding: 26px 30px;
  margin-bottom: 18px;
  background: linear-gradient(120deg, rgba(20,184,166,.16), rgba(56,189,248,.08) 42%, rgba(167,139,250,.10));
  box-shadow: 0 18px 60px rgba(0,0,0,.28);
}
.cfx-kicker { color: #5eead4; text-transform: uppercase; letter-spacing: .14em; font-size: .72rem; font-weight: 700; }
.cfx-hero h1 { font-size: 2.45rem; line-height: 1.05; margin: .35rem 0 .45rem 0; }
.cfx-hero p { color: #a9bad3; font-size: 1.02rem; max-width: 760px; margin-bottom: .2rem; }
.cfx-hero .cfx-points { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
.cfx-pill { border: 1px solid #2b4a66; background: rgba(9,20,34,.55); color: #d8e8fb; padding: 5px 10px; border-radius: 999px; font-size: .76rem; }
[data-testid="stMetric"] { background: #101c2e; border: 1px solid #20324b; border-radius: 14px; padding: 12px 14px; }
[data-testid="stMetricLabel"] { color: #93a9c6; }
[data-testid="stMetricValue"] { color: #ecf7ff; }
.stButton button { border-radius: 10px; }
div[data-testid="stVerticalBlockBorderWrapper"] { background: rgba(14,24,40,.55); }
.cfx-note { border-left: 3px solid #14b8a6; padding: 9px 14px; background: rgba(20,184,166,.07); border-radius: 6px; color: #bcd2e8; font-size: .9rem; }
.cfx-source { color: #93c5fd; font-size: .78rem; }
code { color: #7dd3fc; }
</style>
"""


# ---------------------------------------------------------------------------
# Bootstrap and helpers
# ---------------------------------------------------------------------------


@st.cache_resource(show_spinner=False)
def bootstrap() -> bool:
    db.init_db()
    return seed.ensure_seeded()


def init_state() -> None:
    defaults: dict[str, Any] = {
        "vertical": "campus",
        "nav": NAV_OPTIONS[0],
        "reporter_token": str(uuid.uuid4()),
        "admin_ok": False,
        "safety_ok": False,
        "last_report": None,
        "last_report_ts": 0.0,
        "chat_history": [],
        "weekly_cache": {},
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def goto_report() -> None:
    st.session_state.nav = "📝 Report an issue"


def goto_my_reports() -> None:
    st.session_state.nav = "🎟️ My reports"


def fmt_dt(value: str | datetime | None) -> str:
    dt = parse_dt(value)
    if not dt:
        return "—"
    return dt.strftime("%d %b, %H:%M") + " UTC"


def short_age(value: str | datetime | None) -> str:
    return humanize_duration(minutes_since(value))


def location_text(ticket: dict[str, Any]) -> str:
    parts = [ticket.get("building") or "Unassigned"]
    if ticket.get("floor"):
        parts.append(f"floor {ticket['floor']}")
    if ticket.get("room"):
        parts.append(f"room {ticket['room']}")
    return " · ".join(parts)


def band_icon(score: float) -> str:
    if score >= 85:
        return "🔴"
    if score >= 70:
        return "🟠"
    if score >= 45:
        return "🟡"
    return "🟢"


def status_emoji(status: str) -> str:
    return {
        "open": "🟡",
        "in_progress": "🔵",
        "escalated": "🔴",
        "resolved": "🟢",
        "reopened": "🟠",
        "merged": "🔗",
    }.get(status, "⚪")


def secure_equals(candidate: str, expected: str) -> bool:
    """Constant-time passcode comparison. Empty configuration is never valid."""
    if not candidate or not expected:
        return False
    return hmac.compare_digest(candidate, expected)


def render_priority(ticket: dict[str, Any], *, expanded: bool = True) -> dict[str, Any]:
    result = compute_priority(ticket)
    st.markdown(
        f"### {band_icon(result['score'])} Priority {result['score']:.0f}/100 · {result['band']}"
    )
    st.progress(min(1.0, max(0.0, result["score"] / 100)))
    st.caption(result["summary"])
    with st.expander("Why this priority? (transparent breakdown)", expanded=expanded):
        reasons = pd.DataFrame(result["reasons"])[["factor", "points", "max", "why"]]
        reasons.columns = ["Factor", "Points", "Max", "Explanation"]
        st.dataframe(
            reasons,
            hide_index=True,
            width="stretch",
            column_config={
                "Points": st.column_config.NumberColumn(format="%.1f"),
                "Max": st.column_config.NumberColumn(format="%.0f"),
            },
        )
        st.caption(
            "Formula: severity × 40 + safety × 20 + people affected × 15 + time unresolved × 15 "
            "+ location criticality × 10. Affected uses a log scale; age caps at 72 hours."
        )
    return result


def render_source(source: str) -> None:
    if "Gemini" in source:
        st.caption(f"✨ AI source: **{source}** · `{GEMINI_MODEL}`")
    elif "fallback" in source or "Rules" in source:
        st.caption(f"🧠 AI source: **{source}** (deterministic rule fallback)")


def render_events(ticket_id: int) -> None:
    events = db.get_events(ticket_id)
    if not events:
        st.caption("No timeline events yet.")
        return
    for event in events:
        st.markdown(
            f"`{fmt_dt(event['created_at'])}` **{event['kind'].replace('_', ' ').title()}** — {event['detail']}"
        )


def related_ticket_lines(related: list[dict[str, Any]]) -> None:
    if not related:
        return
    with st.expander(f"Related live tickets ({len(related)})"):
        for ticket in related:
            sla_text, _ = countdown_text(ticket.get("sla_due"))
            st.markdown(
                f"**{ticket.get('public_id', '')} · {ticket.get('title', '')}**  \n"
                f"{ticket.get('category', '')} · {ticket.get('building') or 'unassigned'} · "
                f"{status_label(ticket.get('status', 'open'))} · {sla_text}"
            )


def ticket_dataframe(tickets: list[dict[str, Any]]) -> pd.DataFrame:
    rows = []
    for ticket in tickets:
        result = compute_priority(ticket)
        sla_text, breached = countdown_text(ticket.get("sla_due"))
        rows.append(
            {
                "Priority": result["score"],
                "ID": ticket["public_id"],
                "Issue": ticket["title"],
                "Category": f"{category_icon(ticket['vertical'], ticket['category'])} {ticket['category']}",
                "Location": location_text(ticket),
                "Department": ticket["department"],
                "Status": status_label(ticket["status"]),
                "SLA": ("⚠️ " if breached else "") + sla_text,
                "Affected": ticket["affected"],
                "Age": short_age(ticket["created_at"]),
            }
        )
    return pd.DataFrame(rows)


def change_status(
    ticket: dict[str, Any],
    status: str,
    detail: str,
    *,
    actor: str = "admin",
    **extra: Any,
) -> None:
    fields: dict[str, Any] = {"status": status, **extra}
    db.update_ticket(ticket["id"], **fields)
    db.add_event(ticket["id"], status, detail, actor=actor)


def chart_layout(fig: go.Figure, height: int = 360) -> go.Figure:
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": "#c6d6ea", "size": 12},
        height=height,
        margin={"l": 10, "r": 10, "t": 35, "b": 10},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
    )
    return fig


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------


def render_sidebar() -> str:
    vertical = st.session_state.vertical
    v = get_vertical(vertical)
    with st.sidebar:
        st.markdown(
            "<div style='padding:6px 2px 2px'><span class='cfx-kicker'>Campus &amp; Facility Operations</span>"
            "<h2 style='margin:.15rem 0 0'>🛠️ CampusFix AI</h2>"
            "<div style='color:#8fa6c3;font-size:.82rem'>Self-routing operations brain</div></div>",
            unsafe_allow_html=True,
        )
        st.divider()
        deployment = st.radio(
            "Deployment",
            ["🏫 Campus", "🏭 Industry"],
            index=0 if vertical == "campus" else 1,
            horizontal=True,
            key="deployment",
        )
        new_vertical = "campus" if "Campus" in deployment else "industry"
        if new_vertical != st.session_state.vertical:
            st.session_state.vertical = new_vertical
            vertical = new_vertical
            v = get_vertical(vertical)
        st.radio("Navigate", NAV_OPTIONS, key="nav", label_visibility="collapsed")
        st.divider()
        stats = analytics.dashboard_stats(vertical)
        c1, c2 = st.columns(2)
        c1.metric("Active", stats["active"])
        c2.metric("Critical", stats["critical_active"])
        c1.metric("Over SLA", stats["sla_breaches"])
        c2.metric("Avg fix", stats["avg_fix_text"].replace(" ", ""))
        st.caption(f"**{v['name']}** · {stats['affected']} affected reports linked")
        if gemini_enabled():
            st.caption("🟢 Gemini multimodal triage active")
        else:
            st.caption("🟡 Rule-based triage active · add `GEMINI_API_KEY` for vision/voice")
        st.divider()
        st.caption("Report in 10 seconds. AI triages, de-duplicates, prioritises and routes.")
    return st.session_state.vertical


# ---------------------------------------------------------------------------
# Report page
# ---------------------------------------------------------------------------


def render_report_result(result: dict[str, Any], vertical: str) -> None:
    ticket = result["ticket"]
    triage = result.get("triage", {})
    merged = result.get("kind") == "merged"
    if merged:
        st.warning(
            f"🔗 **Merged with existing incident {ticket['public_id']}** — "
            f"this is now **{ticket['affected']} affected reports** in one cluster. "
            f"Your report ID is `{result['child']['public_id']}` (linked, no duplicate ticket)."
        )
    else:
        st.success(f"✅ **Report received · {ticket['public_id']}** — triaged, scored and routed automatically.")
    st.markdown(f"### {ticket['public_id']} · {ticket['title']}")
    st.caption(
        f"{category_icon(vertical, ticket['category'])} {ticket['category']} · "
        f"{location_text(ticket)} · {status_label(ticket['status'])}"
    )
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Severity", f"{ticket['severity']}/5")
    m2.metric("Affected", ticket["affected"])
    m3.metric("Department", ticket["department"])
    m4.metric("Language", LANGUAGE_LABELS.get(ticket.get("language", "en"), "English").split(" (")[0])
    due_text, breached = countdown_text(ticket.get("sla_due"))
    st.info(
        f"⏱️ **SLA:** {due_text} · due {fmt_dt(ticket.get('sla_due'))}"
        + (" · **escalation required**" if breached else "")
    )
    render_source(triage.get("source", ticket.get("ai_source", "Rules")))
    if ticket.get("anonymous"):
        st.markdown(
            "<div class='cfx-note'>🔒 Anonymous safety report: reporter identity was not stored. "
            "It skipped the public queue and went to the restricted safety authority. "
            "Identifying details were redacted from the description.</div>",
            unsafe_allow_html=True,
        )
        st.caption(f"De-identified description: {ticket['description']}")
    render_priority(ticket, expanded=True)
    with st.expander("Structured triage output"):
        st.json(
            {
                "report_id": ticket["public_id"],
                "title": ticket["title"],
                "category": ticket["category"],
                "department": ticket["department"],
                "severity": ticket["severity"],
                "safety_risk": bool(ticket["safety_risk"]),
                "sensitive": bool(ticket.get("anonymous")) or triage.get("sensitive", False),
                "location": {
                    "building": ticket["building"],
                    "floor": ticket["floor"],
                    "room": ticket["room"],
                },
                "language": ticket["language"],
                "source": triage.get("source", ticket.get("ai_source")),
                "ai_error": triage.get("ai_error", ""),
            }
        )
    if merged:
        with st.expander("Duplicate merge details"):
            st.write(
                f"Similarity **{result.get('similarity', 0):.0%}** · child report "
                f"{result['child']['public_id']} kept for audit, parent {ticket['public_id']} updated."
            )
            st.write(f"Parent priority is now **{compute_priority(ticket)['score']:.0f}** because all reports count.")
    c1, c2 = st.columns([1, 1])
    c1.button("🎟️ View my reports", on_click=goto_my_reports, width="stretch")
    c2.caption("Reports are stored in SQLite. Anonymous reports never appear in the public board.")


def page_report(vertical: str) -> None:
    v = get_vertical(vertical)
    st.markdown(
        f"""
        <div class="cfx-hero">
          <div class="cfx-kicker">{ 'Campus' if vertical == 'campus' else 'Industry' } operations · multimodal intake</div>
          <h1>Report it in 10 seconds.<br/>Let the AI do the routing.</h1>
          <p>Photo, voice or text in English, Hindi or Marathi. CampusFix extracts the category, location,
          severity and a clean title — then merges duplicates, scores priority and starts the SLA clock.</p>
          <div class="cfx-points">
            <span class="cfx-pill">📷 Vision</span><span class="cfx-pill">🎙️ Voice</span>
            <span class="cfx-pill">🌐 EN / हिन्दी / मराठी</span><span class="cfx-pill">🔗 Duplicate merge</span>
            <span class="cfx-pill">⚡ Explainable priority</span><span class="cfx-pill">🚨 Anonymous safety mode</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.session_state.last_report:
        with st.container(border=True):
            render_report_result(st.session_state.last_report, vertical)
            if st.button("Dismiss result", key="dismiss_result"):
                st.session_state.last_report = None
                st.rerun()
        st.divider()

    left, right = st.columns([1.55, 1], gap="large")
    with left:
        st.subheader(v["report_label"])
        description = st.text_area(
            "What is wrong?",
            key="report_text",
            height=130,
            placeholder=(
                "e.g. The projector in Lab 2 is not turning on and the practical exam starts in an hour."
                if vertical == "campus"
                else "e.g. Conveyor on Line 1 keeps jamming at the transfer point; production stopped."
            ),
        )
        media_left, media_right = st.columns(2)
        with media_left:
            image_file = st.file_uploader(
                "📷 Add a photo (optional, Gemini reads it)",
                type=["jpg", "jpeg", "png", "webp"],
                key=f"report_image_{vertical}",
            )
        with media_right:
            audio_file = st.audio_input(
                "🎙️ Or speak your report (optional)",
                key=f"report_audio_{vertical}",
            )
        if image_file:
            st.image(image_file, caption="Photo attached for multimodal triage", width=260)

        with st.container(border=True):
            c1, c2 = st.columns(2)
            with c1:
                building_options = ["Auto-detect from text"] + buildings(vertical)
                building_choice = st.selectbox(
                    "Building / area",
                    building_options,
                    key=f"report_building_{vertical}",
                )
                room = st.text_input(
                    "Room / lab / line",
                    key=f"report_room_{vertical}",
                    placeholder="e.g. 304 or Lab 2",
                )
            with c2:
                language_choice = st.selectbox(
                    "Language",
                    ["Auto-detect", "English", "Hindi", "Marathi"],
                    key=f"report_language_{vertical}",
                )
                affected = st.number_input(
                    "How many people are affected?",
                    min_value=1,
                    max_value=500,
                    value=1,
                    step=1,
                    key=f"report_affected_{vertical}",
                )
            anonymous = st.checkbox(
                "🔒 Submit as an anonymous safety report",
                key=f"report_anonymous_{vertical}",
                help="For ragging, harassment, threats or unsafe-area reports. Skips the public queue, "
                "routes to the restricted safety authority and strips identifying details.",
            )
            reporter_name = st.text_input(
                "Your name (optional, used only for follow-up)",
                key=f"report_name_{vertical}",
                disabled=anonymous,
            )
            if anonymous:
                st.warning(
                    "Anonymous mode is on: no name, contact or reporter token is stored. "
                    "The report will not be merged into a public ticket."
                )

        cooldown_left = max(
            0.0, REPORT_COOLDOWN_SECONDS - (time.time() - float(st.session_state.last_report_ts or 0))
        )
        submit = st.button(
            "🚀 Report in 10 seconds",
            type="primary",
            width="stretch",
            disabled=cooldown_left > 0,
        )
        if cooldown_left > 0:
            st.caption(f"Anti-spam cooldown: {cooldown_left:.0f}s remaining.")
        st.caption(
            "Photos and voice are sent to Gemini only when `GEMINI_API_KEY` is configured. "
            "Otherwise the deterministic rule engine still triages text."
        )

        if submit:
            if not description.strip() and not image_file and not audio_file:
                st.error("Add a short description, a photo, or a voice note.")
            elif not description.strip() and not gemini_enabled():
                st.error(
                    "Without a Gemini key I cannot read media alone. Add one line of text "
                    "(the rule-based fallback will triage it) or set `GEMINI_API_KEY` in `.env`."
                )
            else:
                try:
                    with st.spinner("Triaging, checking duplicates and scoring priority…"):
                        text = sanitize_text(description, 1500)
                        image_tuple = None
                        if image_file:
                            image_tuple = (image_file.getvalue(), image_file.type or "image/jpeg")
                        audio_tuple = None
                        if audio_file:
                            audio_tuple = (audio_file.getvalue(), getattr(audio_file, "type", "audio/wav"))
                        language_map = {
                            "Auto-detect": "auto",
                            "English": "en",
                            "Hindi": "hi",
                            "Marathi": "mr",
                        }
                        building_hint = (
                            None if building_choice == "Auto-detect from text" else building_choice
                        )
                        triage = triage_mod.triage(
                            vertical,
                            text,
                            image=image_tuple,
                            audio=audio_tuple,
                            language_hint=language_map[language_choice],
                            building_hint=building_hint,
                        )
                        now = utcnow()
                        category = triage["category"]
                        severity = int(triage["severity"])
                        safe_flag = bool(triage["safety_risk"])
                        dept = assign_department(vertical, category, anonymous)
                        if anonymous:
                            category = safety_category(vertical)
                            dept = assign_department(vertical, category, True)
                            severity = max(severity, 4)
                            safe_flag = True
                            triage["title"] = redact_identifiers(triage["title"])
                            triage["clean_description"] = redact_identifiers(
                                triage["clean_description"] or text
                            )
                        if building_hint:
                            triage["building"] = building_hint
                        if room.strip():
                            triage["room"] = sanitize_text(room, 20)
                        affected_final = max(
                            int(affected), int(triage.get("affected_hint", 1) or 1)
                        )
                        media_type = (
                            "photo+voice" if image_file and audio_file
                            else "photo" if image_file
                            else "voice" if audio_file
                            else "text"
                        )
                        ticket_data: dict[str, Any] = {
                            "vertical": vertical,
                            "title": sanitize_text(triage["title"], 120),
                            "description": sanitize_text(triage["clean_description"] or text, 1800),
                            "category": category,
                            "department": dept,
                            "building": triage.get("building") or "General Area",
                            "floor": triage.get("floor") or "",
                            "room": triage.get("room") or "",
                            "severity": severity,
                            "safety_risk": 1 if safe_flag else 0,
                            "affected": affected_final,
                            "status": "open",
                            "anonymous": 1 if anonymous else 0,
                            "reporter_name": "" if anonymous else sanitize_text(reporter_name, 60),
                            "reporter_token": "" if anonymous else st.session_state.reporter_token,
                            "sla_due": to_iso(sla_due(now, severity, safe_flag, vertical)),
                            "created_at": to_iso(now),
                            "media_type": media_type,
                            "ai_source": triage.get("source", "Rules"),
                            "language": triage.get("language", detect_language(text)),
                        }
                        priority = compute_priority({**ticket_data, "created_at": to_iso(now)}, now)
                        ticket_data["priority"] = priority["score"]
                        ticket_data["priority_reasons"] = json.dumps(
                            priority["reasons"], ensure_ascii=False
                        )

                        if anonymous:
                            ticket = db.create_ticket(
                                ticket_data,
                                event_kind="anonymous_created",
                                event_detail="Anonymous safety report routed to the restricted authority. "
                                "Reporter identity not stored; details redacted.",
                            )
                            st.session_state.last_report = {
                                "kind": "created",
                                "ticket": ticket,
                                "triage": triage,
                            }
                        else:
                            candidates = db.list_tickets(
                                vertical,
                                statuses=ACTIVE_STATUSES,
                                include_anonymous=False,
                                limit=400,
                            )
                            duplicate = find_duplicate(
                                candidates,
                                vertical=vertical,
                                category=category,
                                title=ticket_data["title"],
                                description=ticket_data["description"],
                                building=ticket_data["building"],
                                room=ticket_data["room"],
                                now=now,
                            )
                            if duplicate:
                                parent, similarity = duplicate
                                updated, child = db.merge_report(
                                    parent,
                                    {**ticket_data, "similarity": similarity},
                                    added_affected=affected_final,
                                )
                                st.session_state.last_report = {
                                    "kind": "merged",
                                    "ticket": updated,
                                    "child": child,
                                    "triage": triage,
                                    "similarity": similarity,
                                }
                            else:
                                ticket = db.create_ticket(
                                    ticket_data,
                                    event_detail=f"Reported via {media_type} · triaged by {triage.get('source')}",
                                )
                                st.session_state.last_report = {
                                    "kind": "created",
                                    "ticket": ticket,
                                    "triage": triage,
                                }
                        st.session_state.last_report_ts = time.time()
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Could not save the report: {exc}")
                    with st.expander("Error details"):
                        st.exception(exc)

    with right:
        st.subheader("📡 Live duplicate radar")
        if anonymous:
            st.caption(
                "Anonymous mode skips duplicate matching by design: safety reports are never merged "
                "into a public incident or shown back to other reporters."
            )
        elif len((st.session_state.report_text or "").strip()) < 8:
            st.caption("Start typing to see whether someone has already reported the same issue.")
        else:
            preview_text = st.session_state.report_text
            preview_category, _ = triage_mod.detect_category(vertical, preview_text.lower())
            preview_building = (
                None if building_choice == "Auto-detect from text" else building_choice
            ) or triage_mod.building_from_text(vertical, preview_text)
            hints = duplicate_hints(
                db.list_tickets(vertical, statuses=ACTIVE_STATUSES, include_anonymous=False, limit=400),
                vertical=vertical,
                category=preview_category,
                title=preview_text,
                description=preview_text,
                building=preview_building,
                room=room,
            )
            if hints:
                st.warning("This may already be reported. Submitting now will merge it and raise the count.")
                for hint in hints:
                    sla_text, _ = countdown_text(hint.get("sla_due"))
                    with st.container(border=True):
                        st.markdown(f"**{hint['public_id']} · {hint['title']}**")
                        st.caption(
                            f"{int(hint.get('similarity', 0) * 100)}% match · "
                            f"{hint['affected']} affected · {sla_text}"
                        )
            else:
                st.success("No open duplicate found. This will become a new incident.")

        st.divider()
        st.subheader("🧠 How triage works")
        st.markdown(
            "1. **Extract** category, location, severity and a clean title from text / photo / voice.\n"
            "2. **Cluster** it with similar reports in the same building inside a 72-hour window.\n"
            "3. **Score** severity, safety, affected people, age and location criticality.\n"
            "4. **Route** to the right department and start the SLA timer.\n"
            "5. **Fallback** to rules if the AI API is unavailable, so intake never stops."
        )
        if gemini_enabled():
            st.caption(f"✨ Gemini `{GEMINI_MODEL}` is configured for vision + voice + text.")
        else:
            st.caption(
                "🧠 No API key detected: rule-based triage is active. The same JSON contract is used, "
                "so adding a key upgrades quality without changing the app."
            )


# ---------------------------------------------------------------------------
# My reports / closing the loop
# ---------------------------------------------------------------------------


def page_my_reports(vertical: str) -> None:
    v = get_vertical(vertical)
    st.title("🎟️ My reports")
    st.caption(
        "Closing the loop: when a department marks your report resolved, confirm it or reopen it. "
        "A reopen restarts the SLA and lowers that department's reliability score."
    )
    tickets = db.reporter_tickets(st.session_state.reporter_token, vertical)
    if not tickets:
        st.info(
            "You have no reports in this browser session yet. Submit one and it will appear here with a "
            "one-tap 'was it really fixed?' check."
        )
        st.button("📝 Report your first issue", on_click=goto_report, type="primary")
        return

    tickets.sort(key=lambda t: (t["status"] == "resolved", -float(t.get("priority", 0))))
    for ticket in tickets:
        result = compute_priority(ticket)
        due_text, breached = countdown_text(ticket.get("sla_due"))
        with st.container(border=True):
            head, badge = st.columns([3, 1])
            head.markdown(f"### {status_emoji(ticket['status'])} {ticket['public_id']} · {ticket['title']}")
            head.caption(f"{location_text(ticket)} · {ticket['department']} · opened {short_age(ticket['created_at'])} ago")
            badge.metric("Priority", f"{result['score']:.0f}")
            c1, c2, c3 = st.columns(3)
            c1.metric("Status", status_label(ticket["status"]))
            c2.metric("SLA", due_text)
            c3.metric("Affected", ticket["affected"])
            with st.expander("Priority explanation"):
                render_priority(ticket, expanded=False)
            with st.expander("Timeline & updates"):
                if ticket["status"] == "resolved":
                    st.success(closure_message(ticket))
                else:
                    st.caption("The department will mark it resolved when the fix is done.")
                render_events(ticket["id"])

            if ticket["status"] == "resolved":
                if ticket.get("feedback") == 1:
                    st.success("Thanks — you confirmed this fix. That is now part of the department's reliability score.")
                else:
                    st.markdown("**Was it really fixed?**")
                    c1, c2 = st.columns(2)
                    if c1.button("✅ Yes, it's fixed", key=f"fixed_{ticket['id']}", width="stretch"):
                        db.update_ticket(
                            ticket["id"],
                            feedback=1,
                            feedback_at=to_iso(utcnow()),
                        )
                        db.add_event(
                            ticket["id"],
                            "feedback_confirmed",
                            "Reporter confirmed the fix. Department reliability score improved.",
                            actor="reporter",
                        )
                        st.rerun()
                    if c2.button("❌ No, reopen it", key=f"reopen_{ticket['id']}", width="stretch"):
                        now = utcnow()
                        db.update_ticket(
                            ticket["id"],
                            status="reopened",
                            resolved_at=None,
                            resolution_minutes=None,
                            feedback=-1,
                            feedback_at=to_iso(now),
                            reopen_count=int(ticket.get("reopen_count", 0)) + 1,
                            sla_due=to_iso(
                                sla_due(now, ticket["severity"], bool(ticket["safety_risk"]), vertical)
                            ),
                        )
                        db.add_event(
                            ticket["id"],
                            "reopened",
                            reopen_message(ticket),
                            actor="reporter",
                        )
                        st.rerun()
            elif ticket["status"] == "escalated":
                st.error(
                    "This ticket breached its SLA and was auto-escalated. The department must publish a root cause and ETA."
                )
            else:
                st.caption("We will ask you to confirm the fix once the department closes this ticket.")
    st.button("📝 Report another issue", on_click=goto_report)


# ---------------------------------------------------------------------------
# Admin dashboard
# ---------------------------------------------------------------------------


def admin_gate() -> bool:
    if st.session_state.admin_ok:
        return True
    st.title("🔐 Admin command centre")
    st.caption("Restricted operations view. Sign in with the administrator passcode.")
    if not ADMIN_PASSCODE:
        st.error(
            "Admin access is not configured. Set `ADMIN_PASSCODE` in `.env` and restart the app."
        )
        return False
    pwd = st.text_input("Admin passcode", type="password", key="admin_pwd")
    if st.button("Sign in", type="primary"):
        if secure_equals(pwd, ADMIN_PASSCODE):
            st.session_state.admin_ok = True
            st.rerun()
        else:
            st.error("Incorrect passcode.")
    st.caption("Credentials are configured in `.env`; they are never displayed in the app.")
    return False


def admin_header(vertical: str, stats: dict[str, Any]) -> None:
    v = get_vertical(vertical)
    st.title(f"📊 {v['name']} command centre")
    st.caption(
        f"Live board · heatmap · SLA control · predictive maintenance · weekly AI brief · "
        f"restricted safety queue. Updated {fmt_dt(utcnow())}."
    )
    cols = st.columns(6)
    cols[0].metric("Active incidents", stats["active"], f"{stats['affected']} reports linked")
    cols[1].metric("Critical", stats["critical_active"], "priority ≥ 85")
    cols[2].metric("Over SLA", stats["sla_breaches"], "auto-escalated" if stats["sla_breaches"] else "healthy")
    cols[3].metric("Resolved 7d", stats["resolved_week"])
    cols[4].metric("Avg fix time", stats["avg_fix_text"])
    cols[5].metric("Reopened", stats["reopened"], "reliability risk")


def render_admin_ticket_detail(ticket: dict[str, Any], vertical: str) -> None:
    result = render_priority(ticket, expanded=True)
    st.markdown(f"**{ticket['public_id']} · {ticket['title']}**")
    st.caption(
        f"{category_icon(vertical, ticket['category'])} {ticket['category']} · {location_text(ticket)} · "
        f"{ticket['department']} · reported {fmt_dt(ticket['created_at'])} · {short_age(ticket['created_at'])} ago"
    )
    due_text, breached = countdown_text(ticket.get("sla_due"))
    if breached and ticket["status"] not in {"resolved", "merged"}:
        st.error(f"⚠️ SLA breached — {due_text}. Due {fmt_dt(ticket.get('sla_due'))}.")
    else:
        st.info(f"⏱️ SLA: {due_text} · due {fmt_dt(ticket.get('sla_due'))}")
    st.write(ticket["description"] or "No description.")
    st.caption(
        f"Affected: **{ticket['affected']}** · Safety: **{'yes' if ticket['safety_risk'] else 'no'}** · "
        f"AI: **{ticket.get('ai_source', 'unknown')}** · Media: **{ticket.get('media_type', 'text')}**"
    )
    if ticket.get("escalation_message"):
        with st.expander("AI escalation draft", expanded=ticket["status"] == "escalated"):
            st.code(ticket["escalation_message"], language="text")
            if st.button("✨ Re-draft with AI", key=f"draft_{ticket['id']}"):
                if gemini_enabled():
                    try:
                        text = gemini.generate_prose(
                            f"Write a concise escalation message for this overdue operations ticket. "
                            f"Include the impact, the SLA breach and the action required. Do not invent facts.\n\n"
                            f"{json.dumps({k: ticket[k] for k in ('public_id','title','description','department','building','room','severity','affected','sla_due')}, indent=2)}",
                            temperature=0.3,
                        )
                        st.session_state[f"draft_text_{ticket['id']}"] = text
                    except Exception as exc:  # noqa: BLE001
                        st.error(f"AI draft failed: {exc}")
                else:
                    st.info("Add GEMINI_API_KEY to use AI drafting; the template above is the fallback.")
            if st.session_state.get(f"draft_text_{ticket['id']}"):
                st.success(st.session_state[f"draft_text_{ticket['id']}"])

    actions = st.columns(4)
    if ticket["status"] in {"open", "reopened"} and actions[0].button(
        "▶️ Start work", key=f"start_{ticket['id']}", width="stretch"
    ):
        change_status(ticket, "in_progress", "Department accepted the ticket and started work.")
        st.rerun()
    if ticket["status"] not in {"resolved", "merged"} and actions[1].button(
        "✅ Mark resolved", key=f"resolve_{ticket['id']}", width="stretch"
    ):
        now = utcnow()
        minutes = max(1, int(minutes_since(ticket["created_at"], now)))
        change_status(
            ticket,
            "resolved",
            f"Marked resolved by admin after {humanize_duration(minutes)}. Reporter confirmation requested.",
            resolved_at=to_iso(now),
            resolution_minutes=minutes,
            feedback=0,
        )
        st.rerun()
    if ticket["status"] not in {"resolved", "merged"} and actions[2].button(
        "🚨 Escalate now", key=f"escalate_{ticket['id']}", width="stretch"
    ):
        message = escalation_message(ticket, utcnow())
        change_status(
            ticket,
            "escalated",
            f"Manually escalated. Draft: {message[:200]}…",
            escalation_message=message,
        )
        st.rerun()
    if ticket["status"] == "resolved" and actions[3].button(
        "↩️ Reopen", key=f"admin_reopen_{ticket['id']}", width="stretch"
    ):
        now = utcnow()
        db.update_ticket(
            ticket["id"],
            status="reopened",
            resolved_at=None,
            resolution_minutes=None,
            reopen_count=int(ticket.get("reopen_count", 0)) + 1,
            sla_due=to_iso(sla_due(now, ticket["severity"], bool(ticket["safety_risk"]), vertical)),
        )
        db.add_event(ticket["id"], "reopened", "Reopened by admin after a quality review.", actor="admin")
        st.rerun()

    with st.expander("Full timeline", expanded=False):
        render_events(ticket["id"])


def tab_live_board(vertical: str) -> None:
    st.subheader("Live ticket board")
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([1.1, 1, 1, 1.2])
        status_filter = c1.multiselect(
            "Status",
            [s for s in STATUS_ORDER if s != "merged"],
            default=ACTIVE_STATUSES,
            format_func=status_label,
        )
        category_filter = c2.selectbox("Category", ["All"] + categories(vertical))
        building_filter = c3.selectbox("Building", ["All"] + buildings(vertical))
        search = c4.text_input("Search title / ID / description", placeholder="e.g. projector")
        department_filter = st.selectbox(
            "Department",
            ["All"] + sorted({assign_department(vertical, c) for c in categories(vertical)}),
            key="admin_dept_filter",
        )
    tickets = db.list_tickets(
        vertical,
        statuses=status_filter or None,
        category=category_filter,
        building=building_filter,
        department=department_filter,
        search=search or None,
        limit=500,
    )
    st.caption(f"{len(tickets)} ticket(s) match. Sorted by explainable priority.")
    if not tickets:
        st.info("No tickets match these filters.")
        return
    df = ticket_dataframe(tickets)
    st.dataframe(
        df,
        hide_index=True,
        width="stretch",
        height=400,
        column_config={
            "Priority": st.column_config.ProgressColumn(
                "Priority", min_value=0, max_value=100, format="%.0f"
            ),
            "Issue": st.column_config.TextColumn(width="large"),
        },
    )
    options = {t["public_id"]: t for t in tickets}
    selected = st.selectbox(
        "Open a ticket to inspect / act",
        list(options),
        format_func=lambda pid: f"{pid} · {truncate(options[pid]['title'], 70)}",
    )
    if selected:
        with st.container(border=True):
            render_admin_ticket_detail(options[selected], vertical)


def tab_heatmap(vertical: str) -> None:
    st.subheader("Campus heatmap & resolution analytics")
    rows = analytics.heatmap_data(vertical)
    if not rows:
        st.info("No active tickets to map.")
        return
    buildings_list = list(buildings(vertical))
    for row in rows:
        if row["building"] not in buildings_list:
            buildings_list.append(row["building"])
    floor_values = sorted(
        {str(row["floor"]) for row in rows},
        key=lambda x: (0 if x == "G" else 1 if x == "—" else 2, int(x) if x.isdigit() else 99, x),
    )
    matrix, text = [], []
    lookup = {(row["building"], str(row["floor"])): row for row in rows}
    for building in buildings_list:
        zrow, trow = [], []
        for floor in floor_values:
            item = lookup.get((building, floor))
            zrow.append(item["n"] if item else 0)
            trow.append(
                f"{item['n']} tickets · {item['affected']} affected" if item else ""
            )
        matrix.append(zrow)
        text.append(trow)
    fig = go.Figure(
        go.Heatmap(
            z=matrix,
            x=floor_values,
            y=buildings_list,
            text=text,
            texttemplate="%{z}",
            hovertemplate="<b>%{y}</b> · floor %{x}<br>%{text}<extra></extra>",
            colorscale=[[0, "#0c1728"], [0.25, "#0f4c5c"], [0.55, "#0f766e"], [0.8, "#f59e0b"], [1, "#f43f5e"]],
            showscale=False,
            xgap=3,
            ygap=3,
        )
    )
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=470,
        margin={"l": 10, "r": 10, "t": 20, "b": 10},
        xaxis_title="Floor",
    )
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    st.caption(
        "Cell value = open incidents by building and floor. Anonymous safety reports are excluded "
        "from the public heatmap; they live in the restricted tab."
    )

    st.divider()
    left, right = st.columns(2)
    with left:
        st.subheader("Open issues by category")
        cats = analytics.category_breakdown(vertical)
        if cats:
            df = pd.DataFrame(cats)
            fig = px.bar(
                df,
                x="n",
                y="category",
                orientation="h",
                color="n",
                color_continuous_scale=["#14b8a6", "#38bdf8", "#f59e0b"],
                labels={"n": "Open tickets", "category": ""},
            )
            fig.update_layout(coloraxis_showscale=False)
            st.plotly_chart(chart_layout(fig, 340), width="stretch", config=PLOTLY_CONFIG)
    with right:
        st.subheader("Created vs resolved · last 14 days")
        trend = analytics.trend_data(vertical, 14)
        df = pd.DataFrame(trend)
        if not df.empty:
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=df["date"], y=df["created"], name="Created", mode="lines+markers", line={"color": "#f59e0b", "width": 3}))
            fig.add_trace(go.Scatter(x=df["date"], y=df["resolved"], name="Resolved", mode="lines+markers", line={"color": "#14b8a6", "width": 3}))
            st.plotly_chart(chart_layout(fig, 340), width="stretch", config=PLOTLY_CONFIG)

    st.subheader("Average resolution time by department")
    perf = analytics.department_performance(vertical)
    if perf:
        df = pd.DataFrame(perf)
        df["avg_hours"] = (df["avg_minutes"] / 60).round(1)
        fig = px.bar(
            df.sort_values("avg_hours", ascending=False),
            x="department",
            y="avg_hours",
            color="reliability",
            color_continuous_scale=["#f43f5e", "#f59e0b", "#14b8a6"],
            labels={"avg_hours": "Average fix (hours)", "department": ""},
            text="avg_hours",
        )
        fig.update_traces(texttemplate="%{text}h", textposition="outside")
        st.plotly_chart(chart_layout(fig, 350), width="stretch", config=PLOTLY_CONFIG)


def tab_predictions(vertical: str) -> None:
    st.subheader("🔮 Predictive maintenance")
    st.caption(
        "Patterns mined from historical tickets: repeat failures by room, weekday spikes and rising volume. "
        "Each alert can become a preventive ticket in one click."
    )
    alerts = analytics.predictive_alerts(vertical)
    if not alerts:
        st.info("No strong failure pattern yet. File a few more reports to train the predictor.")
        return
    for index, alert in enumerate(alerts):
        icon = {"recurring": "♻️", "weekday": "📅", "spike": "📈"}.get(alert["kind"], "🔮")
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            c1.markdown(f"### {icon} {alert['title']}")
            c1.caption(
                f"{alert['category']} · {alert['building']}"
                f"{' · ' + alert['room'] if alert.get('room') else ''} · "
                f"{alert['count']} historical reports · confidence {alert['confidence']:.0%}"
            )
            c2.metric("Confidence", f"{alert['confidence']:.0%}")
            st.write(alert["detail"])
            st.markdown(f"**Recommended action:** {alert['recommendation']}")
            if st.button(
                "🛠️ Create preventive ticket",
                key=f"preventive_{vertical}_{index}",
                type="primary",
            ):
                now = utcnow()
                category = alert["category"]
                data = {
                    "vertical": vertical,
                    "title": sanitize_text(f"Preventive: {alert['title']}", 120),
                    "description": f"{alert['detail']} Recommended action: {alert['recommendation']}",
                    "category": category,
                    "department": assign_department(vertical, category),
                    "building": alert["building"],
                    "floor": "",
                    "room": alert.get("room") or "",
                    "severity": 2,
                    "safety_risk": 0,
                    "affected": 1,
                    "status": "open",
                    "anonymous": 0,
                    "reporter_name": "Prediction engine",
                    "reporter_token": "",
                    "sla_due": to_iso(sla_due(now, 2, False, vertical)),
                    "created_at": to_iso(now),
                    "is_preventive": 1,
                    "media_type": "system",
                    "ai_source": "Prediction engine",
                    "language": "en",
                }
                prio = compute_priority(data, now)
                data["priority"] = prio["score"]
                data["priority_reasons"] = json.dumps(prio["reasons"], ensure_ascii=False)
                ticket = db.create_ticket(
                    data,
                    event_kind="preventive_created",
                    event_detail=f"Created from prediction: {alert['title']}",
                )
                st.toast(f"Preventive ticket {ticket['public_id']} created.")
                st.rerun()
    with st.expander("How the prediction engine works"):
        st.markdown(
            "- **Repeat failure:** group reports by category + building + room over 60 days. "
            "Three or more reports, with an average interval, predicts the next failure window.\n"
            "- **Weekday spike:** if at least 45% of a group's reports fall on one weekday (minimum 5 reports), "
            "it schedules a preventive check before that day.\n"
            "- **Rising volume:** compares the last 7 days with the previous 7 and flags accelerating categories.\n"
            "- No black box: every alert shows the count and the reasoning."
        )


def tab_weekly(vertical: str) -> None:
    st.subheader("📝 Weekly AI report for the principal / plant manager")
    stats = analytics.weekly_stats(vertical)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("New this week", stats["new"])
    c2.metric("Resolved", stats["resolved"])
    c3.metric("Avg fix", humanize_duration(stats["avg_fix_minutes"]) if stats["avg_fix_minutes"] else "—")
    c4.metric("SLA breaches", stats["breaches"])

    cache_key = f"weekly_{vertical}"
    cached = st.session_state.weekly_cache.get(cache_key)
    c1, c2 = st.columns([1, 1])
    if c1.button("✨ Generate weekly report", type="primary", width="stretch") or not cached:
        with st.spinner("Writing the operations brief from live data…"):
            markdown, source = analytics.weekly_report(vertical)
            st.session_state.weekly_cache[cache_key] = {
                "markdown": markdown,
                "source": source,
                "generated_at": to_iso(utcnow()),
            }
            cached = st.session_state.weekly_cache[cache_key]
    if c2.button("♻️ Regenerate", width="stretch"):
        st.session_state.weekly_cache.pop(cache_key, None)
        st.rerun()
    if cached:
        st.caption(
            f"Generated {fmt_dt(cached['generated_at'])} · source: **{cached['source']}** · "
            "all numbers are read directly from SQLite."
        )
        st.markdown(cached["markdown"])
        st.download_button(
            "⬇️ Download brief (.md)",
            data=cached["markdown"],
            file_name=f"campusfix-weekly-{vertical}-{utcnow().date().isoformat()}.md",
            mime="text/markdown",
        )
    with st.expander("Raw data behind the report"):
        st.json(stats)
    st.caption(
        "With `GEMINI_API_KEY`, Gemini writes the narrative. Without it, a deterministic template still "
        "produces a complete, number-accurate brief."
    )


def tab_safety(vertical: str) -> None:
    st.subheader("🔒 Restricted safety queue")
    st.caption(
        "Anonymous reports from the public queue. Reporter identity is not stored; descriptions are "
        "de-identified by regex before insertion. Visible only after a second passcode."
    )
    if not SAFETY_PASSCODE:
        st.error(
            "The restricted safety view is not configured. Set `SAFETY_PASSCODE` in `.env` and restart."
        )
        return
    if not st.session_state.safety_ok:
        pwd = st.text_input("Safety authority passcode", type="password", key="safety_pwd")
        if st.button("Unlock restricted queue"):
            if secure_equals(pwd, SAFETY_PASSCODE):
                st.session_state.safety_ok = True
                st.rerun()
            else:
                st.error("Incorrect safety passcode.")
        st.caption("Credentials are configured in `.env`; they are never displayed in the app.")
        return
    tickets = db.list_anonymous(vertical)
    if not tickets:
        st.info("No anonymous safety reports in this vertical.")
        return
    st.warning(
        f"{len(tickets)} anonymous report(s). Handle with care: do not attempt to identify the reporter. "
        "These tickets never appear in the public board, heatmap or weekly public counts."
    )
    for ticket in tickets:
        due_text, breached = countdown_text(ticket.get("sla_due"))
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            c1.markdown(f"### {status_emoji(ticket['status'])} {ticket['public_id']} · {ticket['title']}")
            c1.caption(
                f"{location_text(ticket)} · {ticket['department']} · {ticket['severity']}/5 severity · "
                f"opened {short_age(ticket['created_at'])} ago"
            )
            c2.metric("Priority", f"{ticket['priority']:.0f}")
            st.write(ticket["description"])
            if breached and ticket["status"] not in {"resolved"}:
                st.error(f"SLA breached — {due_text}.")
            else:
                st.info(f"SLA: {due_text}.")
            st.caption("Reporter: identity not collected · details best-effort redacted at intake.")
            c1, c2, c3 = st.columns(3)
            if ticket["status"] == "open" and c1.button(
                "👁️ Acknowledge", key=f"ack_{ticket['id']}", width="stretch"
            ):
                change_status(
                    ticket,
                    "in_progress",
                    "Acknowledged by the restricted safety authority.",
                    actor="safety_cell",
                )
                st.rerun()
            if ticket["status"] not in {"resolved", "merged"} and c2.button(
                "✅ Mark handled", key=f"safe_resolve_{ticket['id']}", width="stretch"
            ):
                now = utcnow()
                change_status(
                    ticket,
                    "resolved",
                    "Case handled by the restricted safety authority. No identifying details stored.",
                    actor="safety_cell",
                    resolved_at=to_iso(now),
                    resolution_minutes=max(1, int(minutes_since(ticket["created_at"], now))),
                )
                st.rerun()
            with st.expander("Restricted timeline"):
                render_events(ticket["id"])
    st.caption(
        "Responsible-implementation note: redaction is best-effort. The app intentionally does not collect "
        "name, email or phone in anonymous mode, and never exposes the reporter token."
    )


def tab_departments(vertical: str) -> None:
    st.subheader("Department reliability scoreboard")
    st.caption(
        "Reliability starts at 100 and falls with reopens and unresolved backlog. It is intentionally simple "
        "and explainable: `100 − 70×(reopens/total) − 20×(unresolved/total)`."
    )
    perf = analytics.department_performance(vertical)
    if not perf:
        st.info("No department history yet.")
        return
    df = pd.DataFrame(perf)
    df["avg_fix"] = df["avg_minutes"].apply(lambda m: humanize_duration(m) if m else "—")
    show = df[["department", "total", "resolved", "reopened", "avg_fix", "reliability"]].copy()
    show.columns = ["Department", "Tickets", "Resolved", "Reopened", "Avg fix", "Reliability"]
    st.dataframe(
        show,
        hide_index=True,
        width="stretch",
        column_config={
            "Reliability": st.column_config.ProgressColumn(
                "Reliability", min_value=0, max_value=100, format="%.0f"
            )
        },
    )
    fig = px.bar(
        df.sort_values("reliability"),
        x="reliability",
        y="department",
        orientation="h",
        color="reliability",
        color_continuous_scale=["#f43f5e", "#f59e0b", "#14b8a6"],
        labels={"reliability": "Reliability score", "department": ""},
        text="reliability",
    )
    fig.update_traces(texttemplate="%{text:.0f}", textposition="outside")
    fig.update_layout(coloraxis_showscale=False, xaxis_range=[0, 105])
    st.plotly_chart(chart_layout(fig, 380), width="stretch", config=PLOTLY_CONFIG)


def tab_settings(vertical: str) -> None:
    st.subheader("System controls")
    total = db.count_tickets()
    c1, c2, c3 = st.columns(3)
    c1.metric("Tickets in database", total)
    c2.metric("Campus tickets", len(db.all_tickets("campus")))
    c3.metric("Industry tickets", len(db.all_tickets("industry")))
    st.caption(f"SQLite database path: `{db.DB_PATH}`")
    st.divider()
    c1, c2 = st.columns(2)
    if c1.button("🔄 Re-run SLA scan now", width="stretch"):
        escalated = analytics.scan_sla(vertical)
        st.toast(f"{len(escalated)} ticket(s) escalated.")
        st.rerun()
    if c2.button("🧮 Refresh all priority scores", width="stretch"):
        count = analytics.refresh_priorities(vertical)
        st.toast(f"Recomputed {count} active ticket(s).")
        st.rerun()
    st.divider()
    st.markdown("### Reset sample dataset")
    st.caption(
        "Rebuilds the included sample dataset (~78 campus + ~30 industry tickets) with the "
        "recurring-fault, Monday-spike, duplicate-cluster and anonymous-safety scenarios."
    )
    confirm = st.checkbox("I understand this deletes current tickets and rebuilds the sample dataset.")
    if st.button("♻️ Reset & reseed sample data", disabled=not confirm, type="primary"):
        with st.spinner("Rebuilding sample dataset…"):
            seed.seed_sample(reset=True)
            st.session_state.weekly_cache = {}
            st.session_state.last_report = None
            st.session_state.chat_history = []
            st.toast("Sample dataset rebuilt.")
        st.rerun()


def page_admin(vertical: str) -> None:
    if not admin_gate():
        return
    escalated = analytics.scan_sla(vertical)
    analytics.refresh_priorities(vertical)
    if escalated:
        st.toast(f"🚨 {len(escalated)} ticket(s) auto-escalated after SLA breach.")
    stats = analytics.dashboard_stats(vertical)
    admin_header(vertical, stats)
    tabs = st.tabs(
        [
            "🎯 Live board",
            "🗺️ Heatmap & charts",
            "🔮 Predictions",
            "📝 Weekly report",
            "🔒 Restricted safety",
            "🏅 Departments",
            "⚙️ Settings",
        ]
    )
    with tabs[0]:
        tab_live_board(vertical)
    with tabs[1]:
        tab_heatmap(vertical)
    with tabs[2]:
        tab_predictions(vertical)
    with tabs[3]:
        tab_weekly(vertical)
    with tabs[4]:
        tab_safety(vertical)
    with tabs[5]:
        tab_departments(vertical)
    with tabs[6]:
        tab_settings(vertical)


# ---------------------------------------------------------------------------
# Ask the assistant
# ---------------------------------------------------------------------------


def handle_question(question: str, vertical: str) -> None:
    question = sanitize_text(question, 400)
    if not question:
        return
    st.session_state.chat_history.append({"role": "user", "content": question})
    with st.spinner("Checking the live ticket database…"):
        answer = assistant.ask(question, vertical)
    st.session_state.chat_history.append(
        {
            "role": "assistant",
            "content": answer.get("answer", ""),
            "related": answer.get("related", []),
            "source": answer.get("source", "Rules"),
        }
    )


def clear_chat() -> None:
    st.session_state.chat_history = []


def page_assistant(vertical: str) -> None:
    v = get_vertical(vertical)
    st.title(f"💬 {v['assistant_name']}")
    st.caption(
        "Answers come from the live ticket database: open issues, known duplicates, ETAs, SLAs and fix times. "
        "With a Gemini key, the assistant can answer freer questions using the same grounded snapshot."
    )
    stats = analytics.dashboard_stats(vertical)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Active incidents", stats["active"])
    c2.metric("Over SLA", stats["sla_breaches"])
    c3.metric("Resolved 7d", stats["resolved_week"])
    c4.metric("Avg fix", stats["avg_fix_text"])

    suggestions = v["assistant_suggestions"]
    st.markdown("**Try asking**")
    cols = st.columns(min(3, len(suggestions)))
    for index, suggestion in enumerate(suggestions[:6]):
        if cols[index % len(cols)].button(
            suggestion, key=f"suggest_{vertical}_{index}", width="stretch"
        ):
            handle_question(suggestion, vertical)
            st.rerun()

    if st.session_state.chat_history:
        st.divider()
    for message in st.session_state.chat_history:
        with st.chat_message(message["role"], avatar="🧑" if message["role"] == "user" else "🛠️"):
            st.markdown(message["content"])
            if message["role"] == "assistant":
                if message.get("source"):
                    st.caption(f"Source: {message['source']} · grounded in live SQLite data")
                related_ticket_lines(message.get("related", []))
    prompt = st.chat_input("Ask about open issues, SLAs, duplicates, ETAs…")
    if prompt:
        handle_question(prompt, vertical)
        st.rerun()
    if st.session_state.chat_history:
        st.button("Clear conversation", on_click=clear_chat)


# ---------------------------------------------------------------------------
# About
# ---------------------------------------------------------------------------


def page_about(vertical: str) -> None:
    st.title("ℹ️ Platform overview")
    st.markdown(
        """
        <div class="cfx-hero">
          <div class="cfx-kicker">Campus &amp; Facility Operations · Operations Intelligence</div>
          <h1>One self-routing operations brain.</h1>
          <p>People report a problem in 10 seconds — photo, voice or text. CampusFix AI triages it,
          merges duplicates, explains its priority, routes it with an SLA, predicts what breaks next
          and closes the loop with the reporter. The same engine serves a campus or a factory floor.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2, c3 = st.columns(3)
    c1.markdown(
        "### 🧠 Intelligence\n"
        "- Multimodal Gemini triage\n- Deterministic rule fallback\n- Duplicate clustering\n"
        "- Explainable priority formula\n- Predictive maintenance\n- Grounded Q&A"
    )
    c2.markdown(
        "### ⚙️ Operations\n"
        "- Auto-routing by category\n- SLA countdown + auto-escalation\n- AI escalation drafts\n"
        "- Live ticket board\n- Heatmap by building/floor\n- Department reliability"
    )
    c3.markdown(
        "### 🛡️ Governance\n"
        "- Anonymous safety queue\n- Identifier redaction\n- Two-pass restricted access\n"
        "- Input sanitising\n- Constant-time passcodes\n- Environment-only API keys"
    )
    st.divider()
    left, right = st.columns([1.1, 1])
    with left:
        st.subheader("Workflow")
        st.code(
            "Report (text / photo / voice)\n"
            "        ↓\n"
            "Gemini triage  ──fail──►  Rule-based triage\n"
            "        ↓\n"
            "Duplicate cluster? ──yes──► merge + affected count\n"
            "        ↓ no\n"
            "Priority score (severity, safety, affected, age, location)\n"
            "        ↓\n"
            "Department routing + SLA clock\n"
            "        ↓\n"
            "Dashboard / heatmap / predictions / weekly brief\n"
            "        ↓\n"
            "Reporter confirms fix ──no──► reopen + reliability drop",
            language="text",
        )
        st.subheader("Priority formula")
        st.code(
            "score = 40 × severity_norm\n"
            "      + 20 × safety_flag\n"
            "      + 15 × log_scale(people_affected)\n"
            "      + 15 × min(1, age_hours / 72)\n"
            "      + 10 × location_criticality",
            language="text",
        )
        st.caption(
            "Every ticket shows the factor-by-factor breakdown, so administrators can audit the score."
        )
        st.subheader("Technology")
        st.markdown(
            "- **Application:** Streamlit + custom CSS\n"
            "- **AI:** Gemini REST API (vision, voice, text, JSON mode)\n"
            "- **Fallback:** deterministic multilingual keyword + rules engine\n"
            "- **Database:** SQLite (WAL) — portable to Postgres/Supabase\n"
            "- **Charts:** Plotly\n"
            "- **Tests:** pytest\n"
            "- **Deployment:** local Windows service or Streamlit Community Cloud"
        )
    with right:
        st.subheader("Typical operating loop")
        st.markdown(
            "1. **Report** an issue with a photo, voice note or text.\n"
            "2. **Duplicate radar** links it to an existing incident when appropriate.\n"
            "3. **Live board** shows the priority explanation and SLA owner.\n"
            "4. **Heatmap & charts** expose where the backlog is concentrated.\n"
            "5. **Predictions** convert repeat failures into preventive work.\n"
            "6. **Weekly report** produces an executive brief from live data.\n"
            "7. **Restricted safety** handles anonymous reports separately.\n"
            "8. **My reports** closes the loop and records whether the fix held."
        )
        st.subheader("Access & security")
        st.markdown(
            "- Admin and safety passcodes are configured in `.env`, compared in constant time and "
            "never rendered in the UI.\n"
            "- API keys stay in environment variables; `.env` is excluded from version control.\n"
            "- Anonymous reports store no name, contact or reporter token and are excluded from the "
            "public board, heatmap and predictions.\n"
            "- All SQL writes are parameterised; user input is normalised and length-capped."
        )
        st.subheader("Data & assumptions")
        st.markdown(
            "- The included sample dataset is synthetic and relative to the install date.\n"
            "- The AI is optional; the fallback keeps the service operational without an API key.\n"
            "- Anonymous redaction is best-effort regex, not a legal anonymity guarantee.\n"
            "- Dedupe uses text + location + 72h window; embeddings can be swapped in later.\n"
            "- SLA hours: severity 5 → 2h, 4 → 4h, 3 → 8h, 2 → 24h, 1 → 48h; safety → 1h.\n"
            "- SQLite is stored in `data/campusfix.db`; back it up before major changes."
        )
        st.subheader("Run & maintain")
        st.code(
            "setup.bat        # first-time install (venv + deps + .env)\n"
            "start.bat        # start the service and open the browser\n"
            ".venv\\Scripts\\pytest -q\n"
            "python scripts\\seed_sample.py --reset",
            language="bash",
        )
        if not gemini_enabled():
            st.info(
                "This installation is running the rule-based triage engine. Add `GEMINI_API_KEY` "
                "to `.env` and restart to enable vision, voice and AI-written narratives."
            )


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------


def main() -> None:
    bootstrap()
    init_state()
    st.markdown(APP_CSS, unsafe_allow_html=True)
    vertical = render_sidebar()
    nav = st.session_state.nav
    if nav == NAV_OPTIONS[0]:
        page_report(vertical)
    elif nav == NAV_OPTIONS[1]:
        page_my_reports(vertical)
    elif nav == NAV_OPTIONS[2]:
        page_admin(vertical)
    elif nav == NAV_OPTIONS[3]:
        page_assistant(vertical)
    else:
        page_about(vertical)


if __name__ == "__main__":
    main()
