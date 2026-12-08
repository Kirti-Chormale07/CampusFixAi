"""Small shared helpers: time, sanitising and text formatting."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

ISO_FMT = "%Y-%m-%dT%H:%M:%S"


def utcnow() -> datetime:
    """Naive UTC timestamp, used consistently across the app and SQLite."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_iso(value: datetime | str | None = None) -> str:
    if value is None:
        value = utcnow()
    if isinstance(value, str):
        return value
    return value.replace(microsecond=0).isoformat(timespec="seconds")


def parse_dt(value: str | datetime | None) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def minutes_since(value: str | datetime | None, now: datetime | None = None) -> float:
    dt = parse_dt(value)
    if dt is None:
        return 0.0
    now = now or utcnow()
    return max(0.0, (now - dt).total_seconds() / 60.0)


def humanize_duration(minutes: float) -> str:
    minutes = max(0, int(round(minutes)))
    if minutes < 1:
        return "under a minute"
    if minutes < 60:
        return f"{minutes} min"
    hours, mins = divmod(minutes, 60)
    if hours < 24:
        return f"{hours}h {mins}m" if mins else f"{hours}h"
    days, hours = divmod(hours, 24)
    return f"{days}d {hours}h" if hours else f"{days}d"


def countdown_text(due: str | datetime | None, now: datetime | None = None) -> tuple[str, bool]:
    """Return (human countdown, breached)."""
    dt = parse_dt(due)
    if dt is None:
        return ("no SLA", False)
    now = now or utcnow()
    delta = (dt - now).total_seconds() / 60.0
    if delta >= 0:
        return (f"{humanize_duration(delta)} left", False)
    return (f"{humanize_duration(-delta)} over SLA", True)


def sanitize_text(text: str | None, max_len: int = 2000) -> str:
    """Remove control chars, normalize whitespace, cap length."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    text = "".join(ch for ch in text if ch == "\n" or ch == "\t" or unicodedata.category(ch)[0] != "C")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:max_len]


def truncate(text: str, limit: int = 90) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def detect_language(text: str) -> str:
    """Cheap script-based detection for English / Hindi / Marathi."""
    if not text:
        return "en"
    devanagari = len(re.findall(r"[\u0900-\u097F]", text))
    letters = len(re.findall(r"[A-Za-z\u0900-\u097F]", text)) or 1
    if devanagari / letters < 0.15:
        return "en"
    marathi_markers = ("आहे", "नाही", "कृपया", "पाणी", "खोली", "मला", "आम्हाला", "गळती", "कचरा", "दिवा")
    hindi_markers = ("है", "नहीं", "कृपया", "पानी", "कमरा", "मुझे", "हमें", "टूट", "गंदा", "बत्ती")
    text_l = text.lower()
    mr = sum(1 for m in marathi_markers if m in text_l)
    hi = sum(1 for m in hindi_markers if m in text_l)
    if mr > hi:
        return "mr"
    if hi > 0:
        return "hi"
    return "hi"


LANGUAGE_LABELS = {"en": "English", "hi": "हिन्दी (Hindi)", "mr": "मराठी (Marathi)"}


def redact_identifiers(text: str) -> str:
    """Best-effort redaction for anonymous safety reports.

    This is intentionally conservative, but no regex can catch every name.
    The UI also refuses to store reporter details for anonymous reports.
    """
    if not text:
        return ""
    out = text
    out = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email redacted]", out)
    out = re.sub(r"(?:\+?91[\s-]?)?\b[6-9]\d{9}\b", "[phone redacted]", out)
    out = re.sub(r"\b(?:\+?\d[\d\s-]{8,}\d)\b", "[number redacted]", out)
    out = re.sub(r"@[A-Za-z0-9_.]{2,}", "[handle redacted]", out)
    out = re.sub(
        r"(?i)\b(?:my\s+name\s+is|i\s+am|this\s+is)\s+[A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)?",
        "my name is [redacted]",
        out,
    )
    out = re.sub(
        r"(?i)\b(?:my\s+)?(?:roll|reg(?:istration)?|enrol(?:lment)?|employee|staff|student|id)"
        r"\s*(?:no\.?|number|id)?\s*(?:is|:|-)?\s*(?-i:[A-Z0-9]{4,})\b",
        "[ID redacted]",
        out,
    )
    out = re.sub(r"https?://\S+", "[link removed]", out)
    return out


def safe_sentence(text: str, limit: int = 160) -> str:
    text = " ".join((text or "").split())
    return truncate(text, limit)
