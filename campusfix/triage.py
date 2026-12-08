"""Multimodal triage: Gemini when available, deterministic rules otherwise."""

from __future__ import annotations

import re
from typing import Any

from . import gemini
from .config import gemini_enabled
from .utils import detect_language, sanitize_text, truncate
from .verticals import (
    building_from_text,
    buildings,
    categories,
    category_keywords,
    get_vertical,
    resolve_category,
    safety_category,
)

SAFETY_WORDS = [
    "fire", "smoke", "spark", "sparking", "shock", "live wire", "short circuit",
    "short-circuit", "gas leak", "collapse", "collapsing", "injury", "injured",
    "bleeding", "unconscious", "emergency", "unsafe", "danger", "hazard",
    "ragging", "harassment", "molestation", "stalking", "assault", "abuse",
    "bullying", "threat", "weapon", "theft", "stolen",
    "आग", "धुआं", "करंट", "अपघात", "छेड़छाड़", "रैगिंग", "मारहाण", "असुरक्षित",
    "धोका", "गळती", "छळ", "धमकी", "चोरी",
]

SENSITIVE_WORDS = [
    "ragging", "harassment", "molestation", "stalking", "assault", "abuse",
    "bullying", "threat", "blackmail", "sexual", "touch", "छेड़छाड़", "रैगिंग",
    "छळ", "मारहाण", "धमकी", "अघोरी", "लैंगिक",
]

CRITICAL_WORDS = [
    "fire", "smoke", "spark", "sparking", "shock", "live wire", "short circuit",
    "gas leak", "collapse", "injury", "injured", "bleeding", "unconscious",
    "emergency", "ragging", "harassment", "molestation", "stalking", "assault",
    "आग", "धुआं", "करंट", "अपघात", "छेड़छाड़", "रैगिंग", "मारहाण", "धोका",
]

HIGH_WORDS = [
    "no water", "water leak", "leaking", "overflow", "overflowing", "power cut",
    "power outage", "outage", "whole", "entire", "all students", "all floors",
    "lift stuck", "stuck", "blocked", "broken glass", "fallen", "wet floor",
    "server down", "many", "multiple", "flood", "flooding", "sewage",
    "पानी नहीं", "गळती", "पूरा", "सारे", "संपूर्ण", "पाणी नाही", "बंद",
]

MEDIUM_WORDS = [
    "not working", "broken", "down", "fail", "failed", "error", "issue", "problem",
    "dirty", "clogged", "leak", "damaged", "crack", "no signal", "slow",
    "काम नहीं", "टूट", "खराब", "बंद", "गंदा", "गंदे", "चालत नाही", "तुटले",
]

LOW_WORDS = [
    "paint", "squeak", "cosmetic", "minor", "small", "slightly", "slow",
    "request", "suggestion", "रंग", "छोटा", "सुझाव",
]

CATEGORY_DEFAULT_SEVERITY = {
    "Electrical": 3,
    "IT & Network": 3,
    "Plumbing": 3,
    "Housekeeping": 2,
    "Hostel & Welfare": 3,
    "Safety & Security": 5,
    "Civil & Infrastructure": 3,
    "Furniture": 2,
    "Canteen & Food": 3,
    "Transport": 2,
    "Other": 2,
    "Machine Fault": 4,
    "Safety Near-Miss": 5,
    "Facility & HVAC": 3,
    "Logistics": 2,
    "Quality": 3,
}

POLITE_PREFIXES = [
    "hello", "hi", "sir", "madam", "please", "kindly", "there is", "there's",
    "i want to report", "i would like to report", "report:", "issue:",
    "कृपया", "नमस्ते", "सर", "मैडम", "मला सांगायचं आहे", "मैं रिपोर्ट करना चाहता हूँ",
]


def _keyword_hit(text: str, keyword: str) -> bool:
    kw = keyword.lower().strip()
    if not kw:
        return False
    if re.fullmatch(r"[a-z0-9 .&+-]+", kw):
        return re.search(rf"(?<![a-z]){re.escape(kw)}(?:s|es)?(?![a-z])", text) is not None
    return kw in text


def _hits(text: str, words: list[str]) -> list[str]:
    return [word for word in words if _keyword_hit(text, word)]


def detect_category(vertical: str, text: str) -> tuple[str, dict[str, int]]:
    scores: dict[str, int] = {}
    for category in categories(vertical):
        score = 0
        for keyword in category_keywords(vertical, category):
            if _keyword_hit(text, keyword):
                score += 2 if " " in keyword else 1
        scores[category] = score
    best = max(scores, key=lambda cat: (scores[cat], -categories(vertical).index(cat)))
    if scores[best] == 0:
        best = "Other"
    return best, scores


def detect_sensitive(text: str) -> bool:
    return bool(_hits(text, SENSITIVE_WORDS))


def detect_safety_risk(text: str, category: str, vertical: str) -> bool:
    if category == safety_category(vertical):
        return True
    return bool(_hits(text, SAFETY_WORDS))


def detect_severity(text: str, category: str) -> int:
    if _hits(text, CRITICAL_WORDS):
        return 5
    if _hits(text, HIGH_WORDS):
        return 4
    if _hits(text, LOW_WORDS) and not _hits(text, MEDIUM_WORDS):
        return 2
    if _hits(text, MEDIUM_WORDS):
        return 3
    return CATEGORY_DEFAULT_SEVERITY.get(category, 3)


def extract_room(text: str) -> str:
    match = re.search(
        r"\b(?:room|rm|lab|laboratory|office|cabin|bay|line)\s*(?:no\.?\s*|number\s*)?[-:#]?\s*([A-Za-z]?\d{1,4}[A-Za-z]?)\b",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        return match.group(1).upper()
    match = re.search(r"\b([A-Za-z]?\d{1,4}[A-Za-z]?)\s*(?:no\.?\s*)?(?:room|lab)\b", text, flags=re.IGNORECASE)
    return match.group(1).upper() if match else ""


def extract_floor(text: str) -> str:
    match = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s*floor\b", text, flags=re.IGNORECASE)
    if match:
        return match.group(1)
    match = re.search(r"\bfloor\s*(?:no\.?\s*)?[-:#]?\s*(\d{1,2})\b", text, flags=re.IGNORECASE)
    return match.group(1) if match else ""


def extract_affected_hint(text: str) -> int:
    match = re.search(
        r"\b(\d{1,3})\s*(?:students?|people|persons?|reports?|staff|workers?|लोग|विद्यार्थी|मुले|कर्मचारी)\b",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        return max(1, min(500, int(match.group(1))))
    return 1


def clean_title(text: str, category: str, building: str, room: str) -> str:
    first = re.split(r"[\n.!?।]", text.strip())[0] if text.strip() else ""
    title = " ".join(first.split())
    low = title.lower()
    for prefix in POLITE_PREFIXES:
        if low.startswith(prefix):
            title = title[len(prefix) :].lstrip(" :,-")
            low = title.lower()
            break
    title = title.strip(" .,-:;")
    if not title:
        title = f"{category} issue"
    title = title[0].upper() + title[1:]
    if len(title) > 95:
        title = truncate(title, 95)
    return sanitize_text(title, 120)


def rule_based_triage(
    vertical: str,
    text: str,
    *,
    language_hint: str = "auto",
    building_hint: str | None = None,
    image_provided: bool = False,
    audio_provided: bool = False,
) -> dict[str, Any]:
    text = sanitize_text(text, 1500)
    haystack = text.lower()
    category, _scores = detect_category(vertical, text)
    sensitive = detect_sensitive(text)
    if sensitive:
        category = safety_category(vertical)
    safety_risk = detect_safety_risk(text, category, vertical)
    severity = detect_severity(text, category)
    if sensitive:
        severity = max(severity, 4)

    if building_hint and building_hint not in {"Auto-detect", "Auto-detect from text"}:
        building = building_hint
    else:
        building = building_from_text(vertical, text) or "General Area"

    room = extract_room(text)
    floor = extract_floor(text)
    language = detect_language(text) if language_hint in {"auto", "", None} else language_hint

    if text:
        title = clean_title(text, category, building, room)
        description = text
    elif image_provided:
        title = "Photo report — needs manual triage"
        description = "A photo was attached without a text description. Review the image and add details."
    elif audio_provided:
        title = "Voice report — needs manual triage"
        description = "A voice note was attached without a transcript. Add a short text description."
    else:
        title = "Untitled report"
        description = ""

    return {
        "title": title,
        "category": category,
        "severity": int(severity),
        "safety_risk": bool(safety_risk),
        "sensitive": bool(sensitive),
        "building": building,
        "floor": floor,
        "room": room,
        "language": language,
        "clean_description": description,
        "affected_hint": extract_affected_hint(text),
        "source": "Rules",
        "ai_error": "",
    }


def _gemini_prompt(vertical: str, text: str, language_hint: str, building_hint: str | None) -> str:
    v = get_vertical(vertical)
    return f"""You are CampusFix AI, the triage brain for a {v['name'].lower()} operations system.
Read the report and any attached photo/audio. Audio may be English, Hindi or Marathi; transcribe it
inside clean_description and translate the meaning into concise English where helpful.

Return ONLY a JSON object with these keys:
{{
  "title": "short clean title, max 80 chars, no names or phone numbers",
  "category": "one of: {', '.join(categories(vertical))}",
  "severity": 1-5,
  "safety_risk": true/false,
  "sensitive": true/false,
  "building": "one of: {', '.join(buildings(vertical))}, or General Area if unclear",
  "floor": "floor number/text or empty",
  "room": "room/lab/line identifier or empty",
  "language": "en | hi | mr",
  "clean_description": "neutral, de-identified summary of the problem",
  "affected_hint": 1
}}

Rules:
- severity 5 = immediate danger / fire / shock / harassment / injury; 4 = major outage or safety concern;
  3 = functional problem; 2 = minor; 1 = cosmetic.
- sensitive=true for ragging, harassment, stalking, assault, threats or anything that should go to the
  restricted safety authority. Never include the reporter's name, roll number, phone or email in the output.
- Use the user's selected building when given: {building_hint or 'Auto-detect'}.
- Language hint: {language_hint or 'auto'}.
- Do not invent a building or room that is not supported by the text or the photo.

Report text:
{text or '(no typed text; use the attached media)'}
"""


def triage(
    vertical: str,
    text: str,
    *,
    image: tuple[bytes, str] | None = None,
    audio: tuple[bytes, str] | None = None,
    language_hint: str = "auto",
    building_hint: str | None = None,
) -> dict[str, Any]:
    """Run Gemini triage, falling back to rules on any failure."""
    text = sanitize_text(text, 1500)
    if gemini_enabled():
        try:
            data = gemini.generate_json(
                _gemini_prompt(vertical, text, language_hint, building_hint),
                image=image,
                audio=audio,
                system=(
                    "You are a precise operations triage model. Return strict JSON only. "
                    "Protect privacy and never repeat identifying details."
                ),
            )
            category = resolve_category(vertical, data.get("category"))
            sensitive = bool(data.get("sensitive"))
            if sensitive:
                category = safety_category(vertical)
            severity = int(data.get("severity", 3) or 3)
            severity = max(1, min(5, severity))
            if sensitive:
                severity = max(severity, 4)
            building = str(data.get("building") or "").strip()
            if building_hint and building_hint not in {"Auto-detect", "Auto-detect from text"}:
                building = building_hint
            elif building not in buildings(vertical):
                building = building_from_text(vertical, text) or (building if building else "General Area")
            title = sanitize_text(str(data.get("title") or ""), 120) or clean_title(
                text, category, building, str(data.get("room") or "")
            )
            description = sanitize_text(str(data.get("clean_description") or text), 1500) or text
            language = str(data.get("language") or "auto")
            if language not in {"en", "hi", "mr"}:
                language = detect_language(text)
            return {
                "title": title,
                "category": category,
                "severity": severity,
                "safety_risk": bool(data.get("safety_risk")) or sensitive,
                "sensitive": sensitive,
                "building": building or "General Area",
                "floor": sanitize_text(str(data.get("floor") or ""), 20),
                "room": sanitize_text(str(data.get("room") or ""), 20) or extract_room(text),
                "language": language,
                "clean_description": description,
                "affected_hint": int(data.get("affected_hint", 1) or 1),
                "source": "Gemini",
                "ai_error": "",
            }
        except Exception as exc:  # noqa: BLE001 - intake must never fail
            fallback = rule_based_triage(
                vertical,
                text,
                language_hint=language_hint,
                building_hint=building_hint,
                image_provided=bool(image),
                audio_provided=bool(audio),
            )
            fallback["source"] = "Rules (AI fallback)"
            fallback["ai_error"] = str(exc)[:240]
            return fallback

    return rule_based_triage(
        vertical,
        text,
        language_hint=language_hint,
        building_hint=building_hint,
        image_provided=bool(image),
        audio_provided=bool(audio),
    )
