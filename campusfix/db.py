"""SQLite persistence layer."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable

from .config import DB_PATH, SLA_HOURS
from .utils import to_iso, utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    public_id TEXT UNIQUE,
    vertical TEXT NOT NULL DEFAULT 'campus',
    title TEXT NOT NULL,
    description TEXT,
    category TEXT NOT NULL,
    department TEXT NOT NULL,
    building TEXT,
    floor TEXT,
    room TEXT,
    severity INTEGER NOT NULL DEFAULT 3,
    safety_risk INTEGER NOT NULL DEFAULT 0,
    affected INTEGER NOT NULL DEFAULT 1,
    priority REAL NOT NULL DEFAULT 0,
    priority_reasons TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    anonymous INTEGER NOT NULL DEFAULT 0,
    reporter_name TEXT,
    reporter_token TEXT,
    sla_due TEXT,
    escalation_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    resolved_at TEXT,
    resolution_minutes INTEGER,
    reopen_count INTEGER NOT NULL DEFAULT 0,
    parent_id INTEGER,
    is_preventive INTEGER NOT NULL DEFAULT 0,
    media_type TEXT,
    ai_source TEXT,
    language TEXT DEFAULT 'en',
    feedback INTEGER NOT NULL DEFAULT 0,
    feedback_at TEXT,
    FOREIGN KEY(parent_id) REFERENCES tickets(id)
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    actor TEXT DEFAULT 'system',
    detail TEXT,
    FOREIGN KEY(ticket_id) REFERENCES tickets(id)
);

CREATE INDEX IF NOT EXISTS idx_tickets_vertical_status ON tickets(vertical, status);
CREATE INDEX IF NOT EXISTS idx_tickets_created ON tickets(created_at);
CREATE INDEX IF NOT EXISTS idx_tickets_building ON tickets(building);
CREATE INDEX IF NOT EXISTS idx_tickets_token ON tickets(reporter_token);
CREATE INDEX IF NOT EXISTS idx_events_ticket ON events(ticket_id, created_at);
"""


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    db_path = Path(path or DB_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def db(path: str | Path | None = None):
    conn = connect(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(path: str | Path | None = None) -> None:
    with db(path) as conn:
        conn.executescript(SCHEMA)


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    data = dict(row)
    if data.get("priority_reasons"):
        try:
            data["priority_reasons_parsed"] = json.loads(data["priority_reasons"])
        except (json.JSONDecodeError, TypeError):
            data["priority_reasons_parsed"] = []
    else:
        data["priority_reasons_parsed"] = []
    return data


def _public_prefix(vertical: str) -> str:
    return "CF" if vertical == "campus" else "IND"


def get_ticket(identifier: int | str, path: str | Path | None = None) -> dict[str, Any] | None:
    with db(path) as conn:
        if isinstance(identifier, int) or str(identifier).isdigit():
            row = conn.execute("SELECT * FROM tickets WHERE id = ?", (int(identifier),)).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM tickets WHERE public_id = ?", (str(identifier).upper(),)
            ).fetchone()
        return row_to_dict(row)


def create_ticket(
    data: dict[str, Any],
    *,
    event_kind: str = "created",
    event_detail: str | None = None,
    path: str | Path | None = None,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    now = to_iso(data.get("created_at") or utcnow())
    fields = {
        "vertical": data.get("vertical", "campus"),
        "title": data.get("title", "Untitled issue"),
        "description": data.get("description", ""),
        "category": data.get("category", "Other"),
        "department": data.get("department", "General Admin"),
        "building": data.get("building", ""),
        "floor": data.get("floor", ""),
        "room": data.get("room", ""),
        "severity": int(data.get("severity", 3) or 3),
        "safety_risk": 1 if data.get("safety_risk") else 0,
        "affected": max(1, int(data.get("affected", 1) or 1)),
        "priority": float(data.get("priority", 0) or 0),
        "priority_reasons": data.get("priority_reasons") or "[]",
        "status": data.get("status", "open"),
        "anonymous": 1 if data.get("anonymous") else 0,
        "reporter_name": data.get("reporter_name") or "",
        "reporter_token": data.get("reporter_token") or "",
        "sla_due": to_iso(data["sla_due"]) if data.get("sla_due") else None,
        "escalation_message": data.get("escalation_message") or "",
        "created_at": now,
        "updated_at": now,
        "resolved_at": to_iso(data["resolved_at"]) if data.get("resolved_at") else None,
        "resolution_minutes": data.get("resolution_minutes"),
        "reopen_count": int(data.get("reopen_count", 0) or 0),
        "parent_id": data.get("parent_id"),
        "is_preventive": 1 if data.get("is_preventive") else 0,
        "media_type": data.get("media_type", "text"),
        "ai_source": data.get("ai_source", "Rules"),
        "language": data.get("language", "en"),
        "feedback": int(data.get("feedback", 0) or 0),
        "feedback_at": to_iso(data["feedback_at"]) if data.get("feedback_at") else None,
    }
    columns = ", ".join(fields.keys())
    placeholders = ", ".join("?" for _ in fields)
    own_conn = conn is None
    conn = conn or connect(path)
    try:
        cur = conn.execute(f"INSERT INTO tickets ({columns}) VALUES ({placeholders})", tuple(fields.values()))
        ticket_id = int(cur.lastrowid)
        public_id = f"{_public_prefix(fields['vertical'])}-{1000 + ticket_id}"
        conn.execute("UPDATE tickets SET public_id = ? WHERE id = ?", (public_id, ticket_id))
        conn.execute(
            "INSERT INTO events (ticket_id, created_at, kind, actor, detail) VALUES (?, ?, ?, ?, ?)",
            (ticket_id, now, event_kind, "system", event_detail or f"Ticket {public_id} created"),
        )
        if own_conn:
            conn.commit()
        row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        return row_to_dict(row) or {}
    finally:
        if own_conn:
            conn.close()


def update_ticket(
    ticket_id: int,
    *,
    path: str | Path | None = None,
    conn: sqlite3.Connection | None = None,
    **fields: Any,
) -> dict[str, Any] | None:
    if not fields:
        return get_ticket(ticket_id, path)
    fields["updated_at"] = to_iso(utcnow())
    for key in ("sla_due", "resolved_at", "feedback_at"):
        if fields.get(key):
            fields[key] = to_iso(fields[key])
    assignments = ", ".join(f"{key} = ?" for key in fields)
    values = tuple(fields.values()) + (ticket_id,)
    own_conn = conn is None
    conn = conn or connect(path)
    try:
        conn.execute(f"UPDATE tickets SET {assignments} WHERE id = ?", values)
        if own_conn:
            conn.commit()
        row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        return row_to_dict(row)
    finally:
        if own_conn:
            conn.close()


def add_event(
    ticket_id: int,
    kind: str,
    detail: str,
    *,
    actor: str = "system",
    path: str | Path | None = None,
    conn: sqlite3.Connection | None = None,
) -> None:
    own_conn = conn is None
    conn = conn or connect(path)
    try:
        conn.execute(
            "INSERT INTO events (ticket_id, created_at, kind, actor, detail) VALUES (?, ?, ?, ?, ?)",
            (ticket_id, to_iso(utcnow()), kind, actor, detail),
        )
        if own_conn:
            conn.commit()
    finally:
        if own_conn:
            conn.close()


def get_events(ticket_id: int, path: str | Path | None = None) -> list[dict[str, Any]]:
    with db(path) as conn:
        rows = conn.execute(
            "SELECT * FROM events WHERE ticket_id = ? ORDER BY created_at ASC, id ASC",
            (ticket_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def list_tickets(
    vertical: str,
    *,
    statuses: Iterable[str] | None = None,
    category: str | None = None,
    building: str | None = None,
    department: str | None = None,
    search: str | None = None,
    include_anonymous: bool = False,
    include_merged: bool = False,
    limit: int = 500,
    path: str | Path | None = None,
) -> list[dict[str, Any]]:
    clauses = ["vertical = ?"]
    params: list[Any] = [vertical]
    if statuses:
        statuses = list(statuses)
        clauses.append(f"status IN ({', '.join('?' for _ in statuses)})")
        params.extend(statuses)
    if not include_merged:
        clauses.append("status != 'merged'")
    if not include_anonymous:
        clauses.append("anonymous = 0")
    if category and category != "All":
        clauses.append("category = ?")
        params.append(category)
    if building and building != "All":
        clauses.append("building = ?")
        params.append(building)
    if department and department != "All":
        clauses.append("department = ?")
        params.append(department)
    if search:
        clauses.append("(title LIKE ? OR description LIKE ? OR public_id LIKE ?)")
        needle = f"%{search.strip()}%"
        params.extend([needle, needle, needle])
    params.append(limit)
    sql = f"SELECT * FROM tickets WHERE {' AND '.join(clauses)} ORDER BY priority DESC, created_at DESC LIMIT ?"
    with db(path) as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()
        return [row_to_dict(row) for row in rows if row is not None]


def reporter_tickets(
    token: str,
    vertical: str,
    *,
    path: str | Path | None = None,
) -> list[dict[str, Any]]:
    if not token:
        return []
    with db(path) as conn:
        rows = conn.execute(
            "SELECT * FROM tickets WHERE reporter_token = ? AND vertical = ? AND anonymous = 0 "
            "ORDER BY created_at DESC",
            (token, vertical),
        ).fetchall()
        return [row_to_dict(row) for row in rows if row is not None]


def list_anonymous(vertical: str, *, path: str | Path | None = None) -> list[dict[str, Any]]:
    with db(path) as conn:
        rows = conn.execute(
            "SELECT * FROM tickets WHERE vertical = ? AND anonymous = 1 ORDER BY priority DESC, created_at DESC",
            (vertical,),
        ).fetchall()
        return [row_to_dict(row) for row in rows if row is not None]


def all_tickets(vertical: str, *, path: str | Path | None = None) -> list[dict[str, Any]]:
    with db(path) as conn:
        rows = conn.execute(
            "SELECT * FROM tickets WHERE vertical = ? ORDER BY created_at ASC", (vertical,)
        ).fetchall()
        return [row_to_dict(row) for row in rows if row is not None]


def merge_report(
    parent: dict[str, Any],
    child_data: dict[str, Any],
    *,
    added_affected: int = 1,
    path: str | Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Create a merged child ticket and increment the parent's affected count."""
    with db(path) as conn:
        child_data = {
            **child_data,
            "status": "merged",
            "parent_id": parent["id"],
            "priority": 0,
            "priority_reasons": "[]",
        }
        child = create_ticket(
            child_data,
            event_kind="duplicate_linked",
            event_detail=f"Merged into {parent.get('public_id')} as a duplicate report",
            conn=conn,
        )
        new_affected = int(parent.get("affected", 1) or 1) + max(1, added_affected)
        conn.execute(
            "UPDATE tickets SET affected = ?, updated_at = ? WHERE id = ?",
            (new_affected, to_iso(utcnow()), parent["id"]),
        )
        add_event(
            parent["id"],
            "duplicate",
            f"{child['public_id']} merged · {new_affected} affected report(s) now linked. "
            f"Similarity {child_data.get('similarity', 0):.0%}.",
            conn=conn,
        )
        updated = row_to_dict(
            conn.execute("SELECT * FROM tickets WHERE id = ?", (parent["id"],)).fetchone()
        ) or parent
        return updated, child


def count_tickets(path: str | Path | None = None) -> int:
    with db(path) as conn:
        row = conn.execute("SELECT COUNT(*) AS n FROM tickets").fetchone()
        return int(row["n"] if row else 0)


def reset_vertical(vertical: str, *, path: str | Path | None = None) -> None:
    with db(path) as conn:
        conn.execute("DELETE FROM events WHERE ticket_id IN (SELECT id FROM tickets WHERE vertical = ?)", (vertical,))
        conn.execute("DELETE FROM tickets WHERE vertical = ?", (vertical,))


def reset_all(path: str | Path | None = None) -> None:
    with db(path) as conn:
        conn.execute("DELETE FROM events")
        conn.execute("DELETE FROM tickets")
        conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('tickets', 'events')")
