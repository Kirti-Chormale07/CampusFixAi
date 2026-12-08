"""Rebuild the sample dataset used by a fresh CampusFix AI installation."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow `python scripts/seed_sample.py` from the project root.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from campusfix import db, seed  # noqa: E402
from campusfix.utils import utcnow  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Rebuild the CampusFix AI sample dataset."
    )
    parser.add_argument("--reset", action="store_true", help="Delete existing tickets first.")
    parser.add_argument("--campus", type=int, default=78, help="Campus parent tickets (default 78).")
    parser.add_argument("--industry", type=int, default=30, help="Industry parent tickets (default 30).")
    args = parser.parse_args()

    db.init_db()
    now = utcnow()
    inserted = seed.seed_sample(
        reset=args.reset,
        now=now,
        campus_count=args.campus,
        industry_count=args.industry,
    )
    print(f"Seeded {inserted} parent tickets into {db.DB_PATH}")
    print(f"Total rows including linked duplicates: {db.count_tickets()}")
    for vertical in ("campus", "industry"):
        from campusfix.analytics import dashboard_stats

        stats = dashboard_stats(vertical, now)
        print(
            f"  {vertical:8s} active={stats['active']:2d} "
            f"critical={stats['critical_active']} over_SLA={stats['sla_breaches']} "
            f"resolved_7d={stats['resolved_week']} avg_fix={stats['avg_fix_text']}"
        )


if __name__ == "__main__":
    main()
