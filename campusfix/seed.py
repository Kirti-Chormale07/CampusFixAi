"""Deterministic sample dataset (~80 campus tickets + industry dataset).

The sample is deliberately shaped so the operational features have realistic
signals: recurring projector failures, Monday hostel water spikes, a 14-report
Wi-Fi cluster, a critical exam-hall hazard, anonymous safety reports and
resolved history for charts and reliability scores.
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from typing import Any

from .config import AUTO_SEED
from .db import connect, count_tickets, create_ticket, db, init_db, reset_all
from .priority import compute_priority
from .routing import assign_department, escalation_message, sla_due, sla_hours
from .utils import redact_identifiers, to_iso, utcnow
from .verticals import buildings, categories, get_vertical

CAMPUS_PATTERNS: dict[str, list[str]] = {
    "Electrical": [
        "Tube light not working in {place}",
        "Ceiling fan making noise in {place}",
        "Power socket sparking in {place}",
        "Frequent power cuts in {place}",
        "Corridor lights are out near {place}",
        "MCB keeps tripping in {place}",
    ],
    "IT & Network": [
        "Wi-Fi keeps disconnecting in {place}",
        "Projector not turning on in {place}",
        "Computer lab PC not booting in {place}",
        "Smart board unresponsive in {place}",
        "Printer jammed in {place}",
        "No internet in {place}",
    ],
    "Plumbing": [
        "Water leak from tap in {place}",
        "Washroom flush not working in {place}",
        "No water supply in {place}",
        "Drain blocked in {place}",
        "Geyser not heating in {place}",
        "Water tank overflowing near {place}",
    ],
    "Housekeeping": [
        "Washroom not cleaned in {place}",
        "Garbage not collected in {place}",
        "Corridor is dirty in {place}",
        "Dustbins overflowing in {place}",
        "Cockroaches seen in {place}",
        "Water spill near {place}",
    ],
    "Hostel & Welfare": [
        "Mess food is stale in {place}",
        "Warden not responding to complaint in {place}",
        "Hot water unavailable in {place}",
        "Room fan is broken in {place}",
        "Mess menu quality is poor in {place}",
        "Hostel corridor lights are out in {place}",
    ],
    "Safety & Security": [
        "Exposed wire near {place}",
        "Fire extinguisher is expired in {place}",
        "Unsafe dark area near {place}",
        "Broken glass near {place}",
        "CCTV camera not working near {place}",
        "Suspicious activity near {place}",
    ],
    "Civil & Infrastructure": [
        "Ceiling plaster falling in {place}",
        "Wall crack in {place}",
        "Roof leaking during rain in {place}",
        "Broken window glass in {place}",
        "Stair railing loose near {place}",
        "Door lock broken in {place}",
    ],
    "Furniture": [
        "Broken classroom bench in {place}",
        "Chair leg broken in {place}",
        "Desk drawer missing in {place}",
        "Cupboard door hanging in {place}",
        "Table is unstable in {place}",
    ],
    "Canteen & Food": [
        "Stale food served in {place}",
        "Canteen washroom is dirty in {place}",
        "Food prices not displayed in {place}",
        "Insect found in food in {place}",
        "Water cooler not cleaned in {place}",
    ],
    "Transport": [
        "College bus is late at {place}",
        "Parking area is unlit near {place}",
        "Bus seat is broken at {place}",
    ],
    "Other": ["Additional dustbin requested at {place}", "Signage missing near {place}"],
}

INDUSTRY_PATTERNS: dict[str, list[str]] = {
    "Machine Fault": [
        "Conveyor jam on {place}",
        "Bearing overheating on {place}",
        "CNC spindle vibration on {place}",
        "Motor tripping on {place}",
        "Hydraulic pressure drop on {place}",
    ],
    "Electrical": [
        "Panel indicator failure in {place}",
        "Lighting failure in {place}",
        "Cable overheating in {place}",
        "MCB tripping in {place}",
    ],
    "IT & Network": [
        "PLC network drop in {place}",
        "SCADA screen frozen in {place}",
        "Sensor reading missing in {place}",
        "Printer offline in {place}",
    ],
    "Safety Near-Miss": [
        "Near miss: forklift near {place}",
        "Guard missing on machine in {place}",
        "Oil spill near {place}",
        "Chemical smell reported in {place}",
    ],
    "Facility & HVAC": [
        "Cooling failure in {place}",
        "Roof leak in {place}",
        "Ventilation blocked in {place}",
        "Office AC not cooling in {place}",
    ],
    "Plumbing": ["Water leak in {place}", "Drain blocked in {place}", "No water in {place}"],
    "Housekeeping": ["Oil spill in {place}", "Waste not cleared in {place}", "Dust buildup in {place}"],
    "Logistics": [
        "Forklift battery issue at {place}",
        "Pallet damaged at {place}",
        "Loading dock delay at {place}",
    ],
    "Quality": ["Dimensional defect found in {place}", "Gauge calibration overdue in {place}", "Rejection spike in {place}"],
    "Other": ["Layout change requested in {place}", "Signage missing in {place}"],
}

BUILDING_WEIGHTS = {
    "campus": {
        "Academic Block A": 18, "Academic Block B": 16, "Examination Hall": 9, "Lab Complex": 13,
        "Library": 11, "Hostel A": 8, "Hostel B": 10, "Hostel C": 7, "Canteen": 8,
        "Sports Complex": 4, "Auditorium": 4, "Admin Block": 4, "Parking Lot": 3,
    },
    "industry": {
        "Assembly Line 1": 18, "Assembly Line 2": 15, "CNC Bay": 12, "Warehouse": 8,
        "Packaging Unit": 8, "Quality Lab": 8, "Utility Room": 10, "Office Floor 1": 6,
        "Office Floor 2": 5, "Plant Canteen": 3, "Loading Dock": 7,
    },
}

CATEGORY_WEIGHTS = {
    "campus": {
        "Electrical": 15, "IT & Network": 18, "Plumbing": 13, "Housekeeping": 15,
        "Hostel & Welfare": 10, "Safety & Security": 7, "Civil & Infrastructure": 8,
        "Furniture": 5, "Canteen & Food": 6, "Transport": 3, "Other": 2,
    },
    "industry": {
        "Machine Fault": 22, "Electrical": 12, "IT & Network": 10, "Safety Near-Miss": 10,
        "Facility & HVAC": 12, "Plumbing": 8, "Housekeeping": 7, "Logistics": 8,
        "Quality": 8, "Other": 3,
    },
}

FIRST_NAMES = [
    "Aarav", "Isha", "Rohan", "Priya", "Kabir", "Ananya", "Vivaan", "Meera",
    "Arjun", "Sara", "Dev", "Nisha", "Om", "Tanvi", "Aditya", "Riya",
]


def _weighted_choice(rng: random.Random, weights: dict[str, int]) -> str:
    items = list(weights)
    return rng.choices(items, weights=[weights[item] for item in items], k=1)[0]


def _status_for_age(created: datetime, now: datetime, rng: random.Random, force_active: bool = False) -> str:
    age_hours = (now - created).total_seconds() / 3600
    if not force_active:
        if age_hours > 24 * 7 and rng.random() < 0.93:
            return "resolved"
        if age_hours > 30 and rng.random() < 0.84:
            return "resolved"
    return rng.choices(["open", "in_progress", "escalated"], weights=[45, 35, 20], k=1)[0]


def _room_for(vertical: str, building: str, rng: random.Random) -> str:
    if vertical == "campus":
        if building == "Examination Hall":
            return str(rng.choice([101, 102, 201, 204, 301]))
        if building == "Lab Complex":
            return str(rng.choice([1, 2, 3, 4]))
        if building.startswith("Hostel"):
            return str(rng.choice([101, 102, 201, 202, 301]))
        if building in {"Library", "Canteen", "Auditorium", "Sports Complex", "Admin Block", "Parking Lot"}:
            return ""
        return str(rng.choice([101, 102, 201, 202, 204, 301, 304, 402]))
    if building in {"Assembly Line 1", "Assembly Line 2"}:
        return f"Line {building[-1]}"
    if building == "CNC Bay":
        return f"CNC-{rng.randint(1, 6)}"
    if building in {"Office Floor 1", "Office Floor 2"}:
        return str(rng.choice([101, 102, 201, 202]))
    if building == "Quality Lab":
        return "Lab 1"
    if building == "Loading Dock":
        return "Dock 2"
    return ""


def _keep_active_fresh(
    created: datetime,
    status: str,
    severity: int,
    vertical: str,
    safety_risk: bool,
    rng: random.Random,
    now: datetime,
) -> tuple[datetime, str]:
    """Most active work should be inside its SLA; leave some real breaches."""
    if status == "resolved":
        return created, status
    due = sla_due(created, severity, safety_risk, vertical)
    if due <= now and rng.random() < 0.68:
        window = max(0.4, sla_hours(severity, safety_risk, vertical) - 0.4)
        created = now - timedelta(hours=rng.uniform(0.15, window))
        status = rng.choice(["open", "in_progress"])
    return created, status


def _floor_for(building: str, room: str) -> str:
    if room and room[0].isdigit() and len(room) >= 3:
        return room[0]
    if "Line" in room:
        return "1"
    if building == "Assembly Line 1":
        return "1"
    if building == "Assembly Line 2":
        return "2"
    return "1" if building not in {"Utility Room", "Warehouse", "Loading Dock"} else "G"


def _make_ticket(
    *,
    vertical: str,
    category: str,
    title: str,
    description: str,
    building: str,
    room: str,
    severity: int,
    created: datetime,
    status: str,
    affected: int,
    rng: random.Random,
    safety_risk: bool = False,
    anonymous: bool = False,
    is_preventive: bool = False,
    resolution_minutes: int | None = None,
    media_type: str = "text",
    now: datetime,
) -> dict[str, Any]:
    department = assign_department(vertical, category, anonymous)
    floor = _floor_for(building, room)
    due = sla_due(created, severity, safety_risk or anonymous, vertical)
    if status == "resolved":
        resolution = resolution_minutes or rng.randint(35, 60 * 36)
        resolved_at = created + timedelta(minutes=resolution)
        # If the fix would be in the future, clamp to now.
        if resolved_at > now:
            resolved_at = now - timedelta(minutes=rng.randint(10, 120))
            resolution = max(10, int((resolved_at - created).total_seconds() / 60))
    else:
        resolution = None
        resolved_at = None

    clean_description = redact_identifiers(description) if anonymous else description
    ticket: dict[str, Any] = {
        "vertical": vertical,
        "title": title,
        "description": clean_description,
        "category": category,
        "department": department,
        "building": building,
        "floor": floor,
        "room": room,
        "severity": severity,
        "safety_risk": 1 if (safety_risk or anonymous or category in {"Safety & Security", "Safety Near-Miss"}) else 0,
        "affected": affected,
        "status": status,
        "anonymous": 1 if anonymous else 0,
        "reporter_name": "" if anonymous else rng.choice(FIRST_NAMES),
        "reporter_token": "",
        "sla_due": to_iso(due),
        "created_at": to_iso(created),
        "resolved_at": to_iso(resolved_at) if resolved_at else None,
        "resolution_minutes": resolution,
        "is_preventive": 1 if is_preventive else 0,
        "media_type": media_type,
        "ai_source": "Sample dataset",
        "language": "en",
        "feedback": 1 if status == "resolved" and rng.random() < 0.65 else 0,
    }
    result = compute_priority(ticket, now)
    ticket["priority"] = result["score"]
    ticket["priority_reasons"] = json.dumps(result["reasons"], ensure_ascii=False)
    if status == "escalated":
        preview = {**ticket, "public_id": "PENDING"}
        ticket["escalation_message"] = escalation_message(preview, now)
    return ticket


def _specific_campus(now: datetime, rng: random.Random) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    # 1. Lab 2 projector failed 4 times in 30 days -> recurring prediction.
    projector_titles = [
        "Projector not turning on in Lab 2",
        "Lab 2 projector flickering during lecture",
        "Projector display failure in Lab 2",
        "Lab 2 projector dead before practical exam",
    ]
    for idx, days_ago in enumerate([29, 20, 11, 3]):
        created = now - timedelta(days=days_ago, hours=rng.randint(1, 5))
        status = "resolved" if idx < 3 else "in_progress"
        rows.append(
            _make_ticket(
                vertical="campus",
                category="IT & Network",
                title=projector_titles[idx],
                description="The ceiling projector in Lab 2 will not display. Classes are being moved or delayed. "
                "This has happened repeatedly this month.",
                building="Lab Complex",
                room="2",
                severity=3,
                created=created,
                status=status,
                affected=1,
                rng=rng,
                resolution_minutes=rng.randint(90, 240) if status == "resolved" else None,
                media_type="photo" if idx == 3 else "text",
                now=now,
            )
        )

    # 2. Hostel B water issues on Mondays -> weekday pattern.
    title_variants = [
        "No water in Hostel B washroom",
        "Hostel B tap has no water supply",
        "Water supply cut in Hostel B",
        "Hostel B washroom tap leaking",
        "No water in Hostel B bathrooms",
        "Hostel B water pressure very low",
    ]
    mondays = []
    cursor = now.date()
    while len(mondays) < 6:
        if cursor.weekday() == 0:
            mondays.append(cursor)
        cursor -= timedelta(days=1)
    mondays.reverse()
    for idx, day in enumerate(mondays):
        created = datetime.combine(day, datetime.min.time()) + timedelta(hours=9, minutes=rng.randint(0, 50))
        status = "resolved" if idx < 4 else rng.choice(["open", "in_progress"])
        rows.append(
            _make_ticket(
                vertical="campus",
                category="Plumbing",
                title=title_variants[idx % len(title_variants)],
                description="Water stops in the Hostel B washrooms nearly every Monday morning. Students are late for class.",
                building="Hostel B",
                room="",
                severity=3,
                created=created,
                status=status,
                affected=rng.randint(1, 4),
                rng=rng,
                resolution_minutes=rng.randint(60, 300) if status == "resolved" else None,
                now=now,
            )
        )

    # 3. Library Wi-Fi outage cluster, 14 reports.
    rows.append(
        _make_ticket(
            vertical="campus",
            category="IT & Network",
            title="Library Wi-Fi outage affecting students",
            description="Campus Wi-Fi is down across the Library reading rooms and reference section. "
            "Students cannot access the portal or submit assignments.",
            building="Library",
            room="",
            severity=4,
            created=now - timedelta(hours=5, minutes=25),
            status="escalated",
            affected=14,
            rng=rng,
            media_type="photo",
            now=now,
        )
    )

    # 4. Exam hall live wire -> critical, safety, exam-hall criticality.
    rows.append(
        _make_ticket(
            vertical="campus",
            category="Electrical",
            title="Sparking socket and exposed wire near Examination Hall desk",
            description="A socket near the front desk in Examination Hall 204 is sparking and the wire is exposed. "
            "Students are sitting right next to it during the exam.",
            building="Examination Hall",
            room="204",
            severity=5,
            created=now - timedelta(hours=30),
            status="escalated",
            affected=12,
            rng=rng,
            safety_risk=True,
            media_type="photo",
            now=now,
        )
    )

    # 5. Canteen hygiene cluster.
    for idx, days_ago in enumerate([18, 9, 2]):
        created = now - timedelta(days=days_ago, hours=rng.randint(0, 8))
        rows.append(
            _make_ticket(
                vertical="campus",
                category="Canteen & Food",
                title=rng.choice(
                    ["Stale food served in canteen", "Insect found in canteen food", "Canteen hygiene is poor"]
                ),
                description="Repeated hygiene problem in the main canteen. Students have stopped buying lunch there.",
                building="Canteen",
                room="",
                severity=3 if idx else 4,
                created=created,
                status="resolved" if idx < 2 else "open",
                affected=rng.randint(2, 7),
                rng=rng,
                resolution_minutes=rng.randint(120, 600) if idx < 2 else None,
                now=now,
            )
        )

    # 6. Anonymous safety reports (restricted queue).
    anonymous_reports = [
        (
            "Anonymous ragging report in Hostel C",
            "My name is Rohan and I stay in Hostel C room 312. A group of senior students is pressuring a first-year student. "
            "Please keep this anonymous. Contact me on 9876543210 or rohan@example.com.",
            "Hostel C",
            "312",
            5,
            now - timedelta(hours=3, minutes=10),
            "escalated",
        ),
        (
            "Unsafe lighting near Parking Lot",
            "The Parking Lot has no working lights after 7pm. I was followed to my two-wheeler last night. "
            "I do not want to share my name.",
            "Parking Lot",
            "",
            4,
            now - timedelta(hours=19),
            "in_progress",
        ),
        (
            "Harassment complaint in Academic Block B",
            "A staff member is repeatedly making inappropriate comments to students in Academic Block B. "
            "My roll number is 21CS045. Please route this to the safety authority only.",
            "Academic Block B",
            "204",
            5,
            now - timedelta(minutes=42),
            "open",
        ),
    ]
    for title, description, building, room, severity, created, status in anonymous_reports:
        rows.append(
            _make_ticket(
                vertical="campus",
                category="Safety & Security",
                title=title,
                description=description,
                building=building,
                room=room,
                severity=severity,
                created=created,
                status=status,
                affected=1,
                rng=rng,
                safety_risk=True,
                anonymous=True,
                now=now,
            )
        )

    # 7. A couple of preventive tickets already created from predictions.
    rows.append(
        _make_ticket(
            vertical="campus",
            category="Plumbing",
            title="Preventive: service Hostel B water pump before Monday",
            description="Auto-created from the Monday water-spike prediction.",
            building="Hostel B",
            room="",
            severity=2,
            created=now - timedelta(hours=11),
            status="in_progress",
            affected=1,
            rng=rng,
            is_preventive=True,
            now=now,
        )
    )
    return rows


def _specific_industry(now: datetime, rng: random.Random) -> list[dict[str, Any]]:
    rows = []
    conveyor_titles = [
        "Conveyor jam on Line 1",
        "Conveyor belt slipping on Line 1",
        "Conveyor motor tripping on Line 1",
        "Conveyor jam again on Line 1",
    ]
    for idx, days_ago in enumerate([24, 15, 7, 2]):
        created = now - timedelta(days=days_ago, hours=rng.randint(1, 6))
        status = "resolved" if idx < 3 else "in_progress"
        rows.append(
            _make_ticket(
                vertical="industry",
                category="Machine Fault",
                title=conveyor_titles[idx],
                description="Line 1 conveyor keeps jamming at the transfer point. Production stops for 20-40 minutes each time.",
                building="Assembly Line 1",
                room="Line 1",
                severity=4,
                created=created,
                status=status,
                affected=rng.randint(2, 9),
                rng=rng,
                resolution_minutes=rng.randint(60, 240) if status == "resolved" else None,
                media_type="photo" if idx == 3 else "text",
                now=now,
            )
        )
    rows.append(
        _make_ticket(
            vertical="industry",
            category="Safety Near-Miss",
            title="Forklift near-miss at Loading Dock",
            description="A forklift reversed without a spotter and nearly hit a pedestrian at Loading Dock 2. No injury, but this needs an EHS review.",
            building="Loading Dock",
            room="Dock 2",
            severity=5,
            created=now - timedelta(hours=8),
            status="escalated",
            affected=3,
            rng=rng,
            safety_risk=True,
            media_type="photo",
            now=now,
        )
    )
    rows.append(
        _make_ticket(
            vertical="industry",
            category="Safety Near-Miss",
            title="Gas smell reported near Utility Room compressor",
            description="A strong gas smell is coming from the compressor area in the Utility Room. Two operators felt dizzy. Area has been cleared but EHS must inspect before restart.",
            building="Utility Room",
            room="Compressor 2",
            severity=5,
            created=now - timedelta(hours=36),
            status="escalated",
            affected=8,
            rng=rng,
            safety_risk=True,
            media_type="photo",
            now=now,
        )
    )
    rows.append(
        _make_ticket(
            vertical="industry",
            category="Facility & HVAC",
            title="Cooling failure in Quality Lab",
            description="Temperature in Quality Lab is above 31°C. Calibration equipment may drift if this is not fixed today.",
            building="Quality Lab",
            room="Lab 1",
            severity=4,
            created=now - timedelta(hours=15),
            status="open",
            affected=4,
            rng=rng,
            now=now,
        )
    )
    rows.append(
        _make_ticket(
            vertical="industry",
            category="Safety Near-Miss",
            title="Anonymous: missing machine guard on CNC-4",
            description="The guard on CNC-4 is missing. No one should operate it. Please do not share my name, my employee ID is 4412.",
            building="CNC Bay",
            room="CNC-4",
            severity=5,
            created=now - timedelta(hours=2),
            status="open",
            affected=1,
            rng=rng,
            safety_risk=True,
            anonymous=True,
            now=now,
        )
    )
    return rows


def build_seed(now: datetime | None = None, campus_count: int = 78, industry_count: int = 30) -> dict[str, list[dict[str, Any]]]:
    now = now or utcnow()
    rng = random.Random(2026)
    data: dict[str, list[dict[str, Any]]] = {"campus": [], "industry": []}

    data["campus"].extend(_specific_campus(now, rng))
    generic_needed = max(0, campus_count - len(data["campus"]))
    cat_weights = CATEGORY_WEIGHTS["campus"]
    for _ in range(generic_needed):
        category = _weighted_choice(rng, cat_weights)
        if category == "Other":
            category = _weighted_choice(rng, {k: v for k, v in cat_weights.items() if k != "Other"})
        building = _weighted_choice(rng, BUILDING_WEIGHTS["campus"])
        room = _room_for("campus", building, rng)
        place = f"{building}{' room ' + room if room else ''}"
        title = rng.choice(CAMPUS_PATTERNS[category]).format(place=place)
        age_hours = min(60 * 24, max(0.5, rng.expovariate(1 / 190)))
        created = now - timedelta(hours=age_hours)
        status = _status_for_age(created, now, rng)
        if status == "resolved":
            resolved_cap = max(30, int(age_hours * 60) - 30)
            resolution = rng.randint(25, max(31, min(resolved_cap, 60 * 40)))
        else:
            resolution = None
        severity = rng.choices([1, 2, 3, 4, 5], weights=[4, 20, 42, 25, 9], k=1)[0]
        if category in {"Safety & Security"}:
            severity = max(severity, 4)
        affected = rng.choices([1, 1, 1, 2, 2, 3, 5, 8], k=1)[0]
        created, status = _keep_active_fresh(
            created, status, severity, "campus", category == "Safety & Security", rng, now
        )
        rows = data["campus"]
        rows.append(
            _make_ticket(
                vertical="campus",
                category=category,
                title=title,
                description=f"{title}. Reported from {place}. Please inspect and resolve.",
                building=building,
                room=room,
                severity=severity,
                created=created,
                status=status,
                affected=affected,
                rng=rng,
                resolution_minutes=resolution,
                media_type=rng.choices(["text", "photo", "voice"], weights=[70, 22, 8], k=1)[0],
                now=now,
            )
        )

    data["industry"].extend(_specific_industry(now, rng))
    generic_needed = max(0, industry_count - len(data["industry"]))
    for _ in range(generic_needed):
        category = _weighted_choice(rng, CATEGORY_WEIGHTS["industry"])
        if category == "Other":
            category = "Machine Fault"
        building = _weighted_choice(rng, BUILDING_WEIGHTS["industry"])
        room = _room_for("industry", building, rng)
        place = f"{building}{' ' + room if room else ''}"
        title = rng.choice(INDUSTRY_PATTERNS[category]).format(place=place)
        age_hours = min(60 * 24, max(0.5, rng.expovariate(1 / 230)))
        created = now - timedelta(hours=age_hours)
        status = _status_for_age(created, now, rng)
        severity = rng.choices([1, 2, 3, 4, 5], weights=[2, 14, 38, 34, 12], k=1)[0]
        if category == "Safety Near-Miss":
            severity = max(severity, 4)
        created, status = _keep_active_fresh(
            created, status, severity, "industry", category == "Safety Near-Miss", rng, now
        )
        data["industry"].append(
            _make_ticket(
                vertical="industry",
                category=category,
                title=title,
                description=f"{title}. Reported from {place}. Please assign an owner and inspect.",
                building=building,
                room=room,
                severity=severity,
                created=created,
                status=status,
                affected=rng.choices([1, 1, 2, 3, 6], k=1)[0],
                rng=rng,
                resolution_minutes=rng.randint(30, 60 * 30) if status == "resolved" else None,
                media_type=rng.choices(["text", "photo", "voice"], weights=[75, 20, 5], k=1)[0],
                now=now,
            )
        )
    return data


def _insert_seed(data: dict[str, list[dict[str, Any]]], now: datetime) -> int:
    """Insert parents, then a few merged child rows to make clustering visible."""
    inserted = 0
    rng = random.Random(99)
    with db() as conn:
            for vertical, tickets in data.items():
                for ticket in sorted(tickets, key=lambda item: item["created_at"]):
                    parent = create_ticket(ticket, event_kind="created", conn=conn)
                    inserted += 1
                    if ticket["status"] == "resolved":
                        conn.execute(
                            "INSERT INTO events (ticket_id, created_at, kind, actor, detail) VALUES (?, ?, ?, ?, ?)",
                            (
                                parent["id"],
                                ticket.get("resolved_at") or ticket["created_at"],
                                "resolved",
                                "department",
                                f"Resolved in {ticket.get('resolution_minutes') or 0} minutes. Reporter confirmation requested.",
                            ),
                        )
                    if ticket["status"] == "escalated":
                        conn.execute(
                            "INSERT INTO events (ticket_id, created_at, kind, actor, detail) VALUES (?, ?, ?, ?, ?)",
                            (parent["id"], to_iso(now), "escalated", "system", "SLA breached. Auto-escalated with an AI-drafted message."),
                        )
                    # Add 1-2 merged duplicates for selected visible parents.
                    if not ticket.get("anonymous") and ticket.get("affected", 1) >= 3 and rng.random() < 0.55:
                        for dup_index in range(min(2, max(1, ticket["affected"] // 4))):
                            child = {
                                **ticket,
                                "title": ticket["title"] + " (duplicate report)",
                                "description": ticket["description"] + " Same issue reported again from another device.",
                                "status": "merged",
                                "affected": 1,
                                "parent_id": parent["id"],
                                "priority": 0,
                                "priority_reasons": "[]",
                                "created_at": to_iso(
                                    (datetime.fromisoformat(ticket["created_at"]) + timedelta(hours=1 + dup_index))
                                ),
                                "resolved_at": None,
                                "resolution_minutes": None,
                                "feedback": 0,
                            }
                            child_row = create_ticket(
                                child,
                                event_kind="duplicate_linked",
                                event_detail=f"Merged into {parent['public_id']} as a duplicate report",
                                conn=conn,
                            )
                            conn.execute(
                                "INSERT INTO events (ticket_id, created_at, kind, actor, detail) VALUES (?, ?, ?, ?, ?)",
                                (
                                    parent["id"],
                                    child["created_at"],
                                    "duplicate",
                                    "system",
                                    f"{child_row['public_id']} merged · affected count rose to {ticket['affected']}.",
                                ),
                            )
    return inserted


def seed_sample(
    *,
    reset: bool = False,
    now: datetime | None = None,
    campus_count: int = 78,
    industry_count: int = 30,
) -> int:
    init_db()
    now = now or utcnow()
    if reset:
        reset_all()
    data = build_seed(now, campus_count=campus_count, industry_count=industry_count)
    return _insert_seed(data, now)


def ensure_seeded() -> bool:
    """Seed once on first boot when AUTO_SEED is enabled."""
    init_db()
    if AUTO_SEED and count_tickets() == 0:
        seed_sample()
        return True
    return False


if __name__ == "__main__":
    n = seed_sample(reset=True)
    print(f"Seeded {n} parent tickets into the database.")
