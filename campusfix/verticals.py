"""Vertical configuration: one engine, two skins (campus and industry)."""

from __future__ import annotations

from typing import Any

CAMPUS: dict[str, Any] = {
    "key": "campus",
    "name": "Campus",
    "emoji": "🏫",
    "tagline": "One brain for every campus complaint.",
    "entity": "campus",
    "assistant_name": "Ask the Campus",
    "report_label": "Report a campus issue",
    "categories": [
        "Electrical",
        "IT & Network",
        "Plumbing",
        "Housekeeping",
        "Hostel & Welfare",
        "Safety & Security",
        "Civil & Infrastructure",
        "Furniture",
        "Canteen & Food",
        "Transport",
        "Other",
    ],
    "category_meta": {
        "Electrical": {
            "department": "Electrical",
            "icon": "⚡",
            "keywords": [
                "electrical", "electric", "light", "lights", "bulb", "tube light", "fan", "power",
                "socket", "switch", "wiring", "wire", "short circuit", "shock", "current",
                "voltage", "inverter", "generator", "fuse", "mcb",
                "लाइट", "बत्ती", "पंखा", "बिजली", "करंट", "वायर", "स्विच", "सॉकेट",
                "वीज", "दिवा", "पंखा", "शॉर्ट सर्किट",
            ],
        },
        "IT & Network": {
            "department": "IT",
            "icon": "💻",
            "keywords": [
                "wifi", "wi-fi", "internet", "network", "projector", "computer", "pc", "laptop",
                "lan", "router", "smart board", "portal", "login", "printer", "software",
                "website", "signal", "server", "ethernet",
                "वाईफाई", "इंटरनेट", "नेटवर्क", "कंप्यूटर", "प्रोजेक्टर", "प्रिंटर",
                "लॉगिन", "वाय-फाय", "संगणक", "प्रोजेक्टर", "सर्व्हर",
            ],
        },
        "Plumbing": {
            "department": "Plumbing",
            "icon": "🚰",
            "keywords": [
                "water", "tap", "leak", "leaking", "pipe", "drain", "flush", "bathroom",
                "washroom", "geyser", "tank", "overflow", "clogged", "sewage", "borewell",
                "पानी", "नल", "पाइप", "गटार", "टंकी", "लीक", "बाथरूम", "वॉशरूम",
                "गळती", "नळ", "पाणी", "सांडपाणी", "हातगाडी",
            ],
        },
        "Housekeeping": {
            "department": "Housekeeping",
            "icon": "🧹",
            "keywords": [
                "clean", "cleaning", "garbage", "trash", "dust", "dusty", "dirty", "sweep",
                "mop", "cockroach", "mosquito", "pest", "stain", "smell", "spill", "litter",
                "सफाई", "कचरा", "गंदा", "धूल", "झाड़ू", "कीड़े", "मच्छर", "स्वच्छता",
                "घाण", "साफसफाई", "कचरा", "धूळ",
            ],
        },
        "Hostel & Welfare": {
            "department": "Hostel Warden",
            "icon": "🛏️",
            "keywords": [
                "hostel", "warden", "mess", "food quality", "room allotment", "ragging",
                "harassment", "bullying", "mental health", "homesick", "welfare",
                "हॉस्टल", "मेस", "खाना", "रैगिंग", "छेड़छाड़", "परेशान", "वसतिगृह",
                "जेवण", "अन्न", "छळ", "मानसिक",
            ],
        },
        "Safety & Security": {
            "department": "Safety Cell",
            "icon": "🛡️",
            "keywords": [
                "safety", "unsafe", "fire", "smoke", "spark", "hazard", "accident", "injury",
                "medical", "emergency", "theft", "stolen", "guard", "cctv", "harassment",
                "stalking", "ragging", "assault", "molestation", "danger", "electric shock",
                "आग", "धुआं", "चोरी", "सुरक्षा", "अपघात", "धोका", "छेड़छाड़", "रैगिंग",
                "मारहाण", "असुरक्षित",
            ],
        },
        "Civil & Infrastructure": {
            "department": "Civil",
            "icon": "🏗️",
            "keywords": [
                "wall", "ceiling", "roof", "crack", "door", "window", "paint", "plaster",
                "floor", "stairs", "railing", "building", "leaking roof", "broken floor",
                "दीवार", "छत", "दरवाजा", "खिड़की", "सीढ़ी", "भिंत", "छत", "दरवाजा",
                "पेंट", "जिना",
            ],
        },
        "Furniture": {
            "department": "Furniture",
            "icon": "🪑",
            "keywords": [
                "chair", "desk", "bench", "table", "almirah", "cupboard", "furniture",
                "खुर्ची", "टेबल", "बेंच", "कुर्सी", "मेज", "फर्नीचर", "कपाट",
            ],
        },
        "Canteen & Food": {
            "department": "Canteen Committee",
            "icon": "🍽️",
            "keywords": [
                "canteen", "food", "mess food", "hygiene", "stale", "quality", "price",
                "menu", "cafeteria", "खाना", "भोजन", "जेवण", "अन्न", "मेनू", "कैंटीन",
                "कँटीन", "खाद्य",
            ],
        },
        "Transport": {
            "department": "Transport",
            "icon": "🚌",
            "keywords": [
                "bus", "shuttle", "parking", "vehicle", "van", "driver", "transport",
                "बस", "पार्किंग", "गाड़ी", "वाहन", "पार्किंग",
            ],
        },
        "Other": {"department": "General Admin", "icon": "📝", "keywords": []},
    },
    "buildings": [
        "Academic Block A",
        "Academic Block B",
        "Examination Hall",
        "Lab Complex",
        "Library",
        "Hostel A",
        "Hostel B",
        "Hostel C",
        "Canteen",
        "Sports Complex",
        "Auditorium",
        "Admin Block",
        "Parking Lot",
    ],
    "building_criticality": {
        "Examination Hall": 1.0,
        "Lab Complex": 0.9,
        "Library": 0.8,
        "Hostel A": 0.75,
        "Hostel B": 0.75,
        "Hostel C": 0.75,
        "Canteen": 0.6,
        "Academic Block A": 0.65,
        "Academic Block B": 0.65,
        "Auditorium": 0.6,
        "Admin Block": 0.5,
        "Sports Complex": 0.4,
        "Parking Lot": 0.3,
    },
    "assistant_suggestions": [
        "Which building has the most open issues?",
        "Is the Wi-Fi problem in the Library known?",
        "How many tickets are breaching SLA?",
        "What is the average fix time this week?",
        "Status of CF-1004",
    ],
    "safety_department": "Safety Cell",
}

INDUSTRY: dict[str, Any] = {
    "key": "industry",
    "name": "Industry",
    "emoji": "🏭",
    "tagline": "The same operations brain, tuned for the plant floor.",
    "entity": "plant",
    "assistant_name": "Ask the Plant",
    "report_label": "Report a plant issue",
    "categories": [
        "Machine Fault",
        "Electrical",
        "IT & Network",
        "Safety Near-Miss",
        "Facility & HVAC",
        "Plumbing",
        "Housekeeping",
        "Logistics",
        "Quality",
        "Other",
    ],
    "category_meta": {
        "Machine Fault": {
            "department": "Maintenance",
            "icon": "⚙️",
            "keywords": [
                "machine", "motor", "conveyor", "bearing", "belt", "cnc", "spindle",
                "hydraulic", "pneumatic", "jam", "vibration", "breakdown", "gearbox",
                "मशीन", "मोटर", "बेल्ट", "बिघाड", "यंत्र",
            ],
        },
        "Electrical": {
            "department": "Electrical",
            "icon": "⚡",
            "keywords": [
                "electrical", "electric", "light", "power", "socket", "switch", "wiring",
                "wire", "short circuit", "shock", "current", "voltage", "panel", "mcb", "fuse",
                "लाइट", "बिजली", "करंट", "वायर", "वीज",
            ],
        },
        "IT & Network": {
            "department": "IT/OT",
            "icon": "💻",
            "keywords": [
                "wifi", "network", "plc", "scada", "sensor", "server", "printer", "login",
                "software", "dashboard", "ethernet", "internet",
                "नेटवर्क", "संगणक", "सर्व्हर",
            ],
        },
        "Safety Near-Miss": {
            "department": "EHS",
            "icon": "🦺",
            "keywords": [
                "near miss", "unsafe", "fire", "smoke", "gas", "chemical", "spill",
                "injury", "accident", "hazard", "guard missing", "emergency", "safety",
                "आग", "धुआं", "गैस", "अपघात", "धोका", "सुरक्षा",
            ],
        },
        "Facility & HVAC": {
            "department": "Facilities",
            "icon": "🏭",
            "keywords": [
                "hvac", "ac", "cooling", "temperature", "ventilation", "roof", "leak",
                "building", "door", "window", "floor", "ceiling",
                "छत", "दरवाजा", "थंड", "गरम",
            ],
        },
        "Plumbing": {
            "department": "Plumbing",
            "icon": "🚰",
            "keywords": [
                "water", "tap", "leak", "pipe", "drain", "tank", "overflow", "flush",
                "पानी", "नल", "पाइप", "गळती", "पाणी",
            ],
        },
        "Housekeeping": {
            "department": "Housekeeping",
            "icon": "🧹",
            "keywords": [
                "clean", "spill", "garbage", "dust", "waste", "oil spill", "housekeeping",
                "सफाई", "कचरा", "स्वच्छता",
            ],
        },
        "Logistics": {
            "department": "Logistics",
            "icon": "🚚",
            "keywords": [
                "forklift", "pallet", "truck", "loading", "dock", "inventory", "material",
                "storage", "dispatch", "packaging",
                "पार्किंग", "वाहन", "माल",
            ],
        },
        "Quality": {
            "department": "Quality",
            "icon": "🔬",
            "keywords": [
                "defect", "rejection", "measurement", "calibration", "quality", "gauge",
                "inspection", "tolerance", "scrap",
                "गुणवत्ता", "गुणवत्ता",
            ],
        },
        "Other": {"department": "Plant Admin", "icon": "📝", "keywords": []},
    },
    "buildings": [
        "Assembly Line 1",
        "Assembly Line 2",
        "CNC Bay",
        "Warehouse",
        "Packaging Unit",
        "Quality Lab",
        "Utility Room",
        "Office Floor 1",
        "Office Floor 2",
        "Plant Canteen",
        "Loading Dock",
    ],
    "building_criticality": {
        "Utility Room": 1.0,
        "Assembly Line 1": 0.95,
        "Assembly Line 2": 0.95,
        "CNC Bay": 0.9,
        "Quality Lab": 0.8,
        "Packaging Unit": 0.7,
        "Warehouse": 0.6,
        "Loading Dock": 0.55,
        "Office Floor 1": 0.5,
        "Office Floor 2": 0.5,
        "Plant Canteen": 0.4,
    },
    "assistant_suggestions": [
        "Which area has the most open issues?",
        "Is the conveyor fault on Line 1 known?",
        "How many tickets are breaching SLA?",
        "What is the average fix time this week?",
    ],
    "safety_department": "EHS",
}

VERTICALS = {"campus": CAMPUS, "industry": INDUSTRY}
DEFAULT_VERTICAL = "campus"


def get_vertical(key: str | None) -> dict[str, Any]:
    return VERTICALS.get(key or DEFAULT_VERTICAL, CAMPUS)


def categories(vertical: str | None) -> list[str]:
    return list(get_vertical(vertical)["categories"])


def buildings(vertical: str | None) -> list[str]:
    return list(get_vertical(vertical)["buildings"])


def category_icon(vertical: str | None, category: str) -> str:
    meta = get_vertical(vertical)["category_meta"].get(category, {})
    return meta.get("icon", "📝")


def department_for(vertical: str | None, category: str) -> str:
    meta = get_vertical(vertical)["category_meta"].get(category, {})
    return meta.get("department", "General Admin")


def category_keywords(vertical: str | None, category: str) -> list[str]:
    meta = get_vertical(vertical)["category_meta"].get(category, {})
    return list(meta.get("keywords", []))


def resolve_category(vertical: str | None, value: str | None) -> str:
    """Map an AI/raw category to an allowed category (case-insensitive)."""
    cats = categories(vertical)
    if value in cats:
        return value
    lookup = {c.lower(): c for c in cats}
    if value:
        cleaned = value.strip().lower()
        if cleaned in lookup:
            return lookup[cleaned]
        for cat in cats:
            if cat.lower() in cleaned or cleaned in cat.lower():
                return cat
    return "Other"


def safety_category(vertical: str | None) -> str:
    return "Safety & Security" if get_vertical(vertical)["key"] == "campus" else "Safety Near-Miss"


def safety_department(vertical: str | None) -> str:
    return get_vertical(vertical)["safety_department"]


def location_criticality(vertical: str | None, building: str | None, text: str = "") -> float:
    """0..1 criticality from building plus room keywords (exam hall, lab, etc.)."""
    v = get_vertical(vertical)
    building = (building or "").strip()
    base = float(v["building_criticality"].get(building, 0.5))
    haystack = f"{building} {text}".lower()
    boosts = [
        (("exam hall", "examination hall", "pariksha"), 1.0),
        (("lab", "laboratory", "प्रयोगशाळा"), 0.9),
        (("hostel", "वसतिगृह"), 0.78),
        (("library", "ग्रंथालय"), 0.8),
        (("assembly line", "production line"), 0.95),
        (("utility", "boiler", "compressor"), 1.0),
    ]
    for markers, value in boosts:
        if any(marker in haystack for marker in markers):
            base = max(base, value)
    return max(0.0, min(1.0, base))


def building_from_text(vertical: str | None, text: str) -> str | None:
    """Match a configured building name or a few friendly aliases in free text."""
    v = get_vertical(vertical)
    haystack = (text or "").lower()
    for building in sorted(v["buildings"], key=len, reverse=True):
        if building.lower() in haystack:
            return building
    aliases = {
        "campus": {
            "library": "Library",
            "लाइब्रेरी": "Library",
            "ग्रंथालय": "Library",
            "exam hall": "Examination Hall",
            "examination": "Examination Hall",
            "परीक्षा हॉल": "Examination Hall",
            "lab complex": "Lab Complex",
            "lab 2": "Lab Complex",
            "lab 1": "Lab Complex",
            "प्रयोगशाळा": "Lab Complex",
            "hostel b": "Hostel B",
            "हॉस्टल ब": "Hostel B",
            "वसतिगृह ब": "Hostel B",
            "hostel a": "Hostel A",
            "हॉस्टल अ": "Hostel A",
            "hostel c": "Hostel C",
            "हॉस्टल स": "Hostel C",
            "canteen": "Canteen",
            "कैंटीन": "Canteen",
            "कँटीन": "Canteen",
            "mess": "Canteen",
            "मेस": "Canteen",
            "sports": "Sports Complex",
            "auditorium": "Auditorium",
            "admin": "Admin Block",
            "parking": "Parking Lot",
            "पार्किंग": "Parking Lot",
            "block a": "Academic Block A",
            "block b": "Academic Block B",
        },
        "industry": {
            "line 1": "Assembly Line 1",
            "line 2": "Assembly Line 2",
            "cnc": "CNC Bay",
            "warehouse": "Warehouse",
            "packaging": "Packaging Unit",
            "quality lab": "Quality Lab",
            "utility": "Utility Room",
            "office": "Office Floor 1",
            "dock": "Loading Dock",
        },
    }
    for alias, building in aliases.get(v["key"], {}).items():
        if alias in haystack:
            return building
    return None
