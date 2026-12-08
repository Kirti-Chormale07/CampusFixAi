"""Duplicate detection using character n-gram similarity + location + time."""

from __future__ import annotations

import math
import re
from collections import Counter
from datetime import datetime
from typing import Any

from .config import DEDUPE_THRESHOLD, DEDUPE_WINDOW_HOURS
from .utils import parse_dt, utcnow

OPEN_STATUSES = {"open", "in_progress", "reopened", "escalated"}

WEIGHT_TEXT = 0.55
WEIGHT_LOCATION = 0.30
WEIGHT_CATEGORY = 0.15

ISSUE_FAMILIES = {
    "network": ["wifi", "wi-fi", "internet", "network", "lan", "signal", "router", "portal"],
    "projector": ["projector", "smart board", "display", "screen"],
    "water": ["water", "tap", "pipe", "leak", "drain", "flush", "tank", "geyser", "sewage"],
    "lighting": ["light", "bulb", "tube light", "lamp"],
    "fan": ["fan"],
    "power": ["power", "socket", "switch", "wire", "current", "voltage", "mcb", "fuse", "short circuit"],
    "cleaning": ["clean", "garbage", "trash", "dust", "dirty", "sweep", "mop", "pest", "cockroach"],
    "safety": ["fire", "smoke", "spark", "shock", "unsafe", "danger", "ragging", "harassment", "theft", "injury"],
    "furniture": ["chair", "desk", "bench", "table", "cupboard", "almirah"],
    "civil": ["wall", "ceiling", "roof", "crack", "door", "window", "paint", "floor", "stair"],
    "food": ["food", "canteen", "mess", "stale", "hygiene", "meal"],
    "transport": ["bus", "shuttle", "parking", "vehicle", "driver", "van"],
    "machine": ["machine", "conveyor", "motor", "bearing", "belt", "cnc", "spindle", "pump"],
    "hvac": ["ac", "hvac", "cooling", "temperature", "ventilation"],
}


def issue_families(text: str) -> set[str]:
    haystack = f" {normalize(text)} "
    found = set()
    for family, words in ISSUE_FAMILIES.items():
        if any(f" {word} " in haystack or word in haystack for word in words):
            found.add(family)
    return found


def conflicting_issues(text_a: str, text_b: str) -> bool:
    """Reject obvious 'same room, different problem' merges.

    A projector outage and a Wi-Fi outage in the same lab are not duplicates.
    If both reports name a known issue family and the families do not overlap,
    the location/category boost must not force a merge.
    """
    fam_a, fam_b = issue_families(text_a), issue_families(text_b)
    return bool(fam_a and fam_b and not (fam_a & fam_b))


def normalize(text: str) -> str:
    text = (text or "").lower()
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"[^\w\u0900-\u097F]+", " ", text)
    return " ".join(text.split())


def char_ngrams(text: str, n: int = 3) -> Counter:
    text = f" {normalize(text)} "
    if len(text) <= n:
        return Counter([text])
    return Counter(text[i : i + n] for i in range(len(text) - n + 1))


def cosine_similarity(text_a: str, text_b: str) -> float:
    a, b = char_ngrams(text_a), char_ngrams(text_b)
    if not a or not b:
        return 0.0
    dot = sum(count * b.get(gram, 0) for gram, count in a.items())
    norm_a = math.sqrt(sum(count * count for count in a.values()))
    norm_b = math.sqrt(sum(count * count for count in b.values()))
    if not norm_a or not norm_b:
        return 0.0
    return dot / (norm_a * norm_b)


def _norm_room(room: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (room or "").lower())


def location_similarity(building_a: str | None, room_a: str | None, building_b: str | None, room_b: str | None) -> float:
    ba, bb = (building_a or "").strip().lower(), (building_b or "").strip().lower()
    ra, rb = _norm_room(room_a), _norm_room(room_b)
    if ba and bb:
        if ba != bb:
            return 0.05
        if ra and rb and ra == rb:
            return 1.0
        return 0.82
    # One or both locations unknown: do not let location block a strong text match.
    if ba or bb:
        return 0.45
    return 0.55


def duplicate_score(
    category_a: str,
    title_a: str,
    description_a: str,
    building_a: str | None,
    room_a: str | None,
    category_b: str,
    title_b: str,
    description_b: str,
    building_b: str | None,
    room_b: str | None,
) -> tuple[float, float, float, float]:
    text_score = cosine_similarity(f"{title_a} {description_a}", f"{title_b} {description_b}")
    loc_score = location_similarity(building_a, room_a, building_b, room_b)
    cat_score = 1.0 if (category_a or "").strip().lower() == (category_b or "").strip().lower() else 0.0
    combined = WEIGHT_TEXT * text_score + WEIGHT_LOCATION * loc_score + WEIGHT_CATEGORY * cat_score
    return combined, text_score, loc_score, cat_score


def find_duplicate(
    candidates: list[dict[str, Any]],
    *,
    vertical: str,
    category: str,
    title: str,
    description: str,
    building: str | None,
    room: str | None,
    now: datetime | None = None,
    window_hours: int = DEDUPE_WINDOW_HOURS,
    threshold: float = DEDUPE_THRESHOLD,
) -> tuple[dict[str, Any], float] | None:
    """Return the best candidate above threshold, or None.

    ``candidates`` should be open/in-progress tickets for the same vertical.
    """
    now = now or utcnow()
    best: tuple[dict[str, Any], float] | None = None
    for ticket in candidates:
        if ticket.get("vertical") not in (None, vertical):
            continue
        if ticket.get("status") not in OPEN_STATUSES:
            continue
        if ticket.get("parent_id"):
            continue
        created = parse_dt(ticket.get("created_at"))
        if created is None or (now - created).total_seconds() > window_hours * 3600:
            continue
        if conflicting_issues(
            f"{title} {description}", f"{ticket.get('title', '')} {ticket.get('description', '')}"
        ):
            continue
        score, text_score, loc_score, _ = duplicate_score(
            category,
            title,
            description,
            building,
            room,
            ticket.get("category", ""),
            ticket.get("title", ""),
            ticket.get("description", ""),
            ticket.get("building"),
            ticket.get("room"),
        )
        # Very weak text cannot be rescued by location alone.
        if text_score < 0.28:
            continue
        if best is None or score > best[1]:
            best = (dict(ticket), round(score, 3))
    if best and best[1] >= threshold:
        return best
    return None


def duplicate_hints(
    candidates: list[dict[str, Any]],
    *,
    vertical: str,
    category: str,
    title: str,
    description: str,
    building: str | None,
    room: str | None,
    now: datetime | None = None,
    limit: int = 3,
    floor: float = 0.42,
) -> list[dict[str, Any]]:
    """Lower-threshold matches for the live 'already reported?' preview."""
    now = now or utcnow()
    scored = []
    for ticket in candidates:
        if ticket.get("vertical") not in (None, vertical):
            continue
        if ticket.get("status") not in OPEN_STATUSES or ticket.get("parent_id"):
            continue
        created = parse_dt(ticket.get("created_at"))
        if created is None or (now - created).total_seconds() > DEDUPE_WINDOW_HOURS * 3600:
            continue
        if conflicting_issues(
            f"{title} {description}", f"{ticket.get('title', '')} {ticket.get('description', '')}"
        ):
            continue
        score, text_score, _, _ = duplicate_score(
            category, title, description, building, room,
            ticket.get("category", ""), ticket.get("title", ""), ticket.get("description", ""),
            ticket.get("building"), ticket.get("room"),
        )
        if score >= floor and text_score >= 0.22:
            scored.append(({**ticket, "similarity": round(score, 3)}, score))
    scored.sort(key=lambda item: item[1], reverse=True)
    return [item[0] for item in scored[:limit]]
