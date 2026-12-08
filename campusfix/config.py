"""Environment-driven configuration for CampusFix AI."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _bridge_cloud_secrets() -> None:
    """Expose Streamlit Cloud secrets as environment variables.

    Locally, configuration comes from `.env`. A hosted Streamlit Community
    Cloud app has no `.env`; its configuration lives in `st.secrets` (pasted
    into *Advanced settings*). Copying those values into ``os.environ`` keeps
    one configuration path for both environments. Real environment variables
    always win, so a local `.env` or a shell export is never overwritten.
    """
    try:
        import streamlit as st

        secrets = dict(st.secrets)
    except Exception:
        # No Streamlit runtime, or no secrets file configured: nothing to do.
        return
    for key, value in secrets.items():
        if not isinstance(value, (str, int, float, bool)):
            continue
        # An empty variable (e.g. `GEMINI_API_KEY=` in a local `.env`) is
        # treated as unset so a real secret can fill it in.
        if os.environ.get(key):
            continue
        os.environ[key] = str(value)


_bridge_cloud_secrets()

DATA_DIR = ROOT / "data"
DB_PATH = Path(os.getenv("CAMPUSFIX_DB", str(DATA_DIR / "campusfix.db")))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash").strip()

# No built-in credentials: both must be supplied through the environment.
# `scripts/init_env.py` generates strong values during setup.
ADMIN_PASSCODE = os.getenv("ADMIN_PASSCODE", "").strip()
SAFETY_PASSCODE = os.getenv("SAFETY_PASSCODE", "").strip()

AUTO_SEED = os.getenv("AUTO_SEED", "1") not in {"0", "false", "False", "no"}
REPORT_COOLDOWN_SECONDS = int(os.getenv("REPORT_COOLDOWN_SECONDS", "15"))
DEDUPE_WINDOW_HOURS = int(os.getenv("DEDUPE_WINDOW_HOURS", "72"))
DEDUPE_THRESHOLD = float(os.getenv("DEDUPE_THRESHOLD", "0.62"))

# Priority weights (must add up to 100).  Kept in one place so tests and the
# UI can explain the same formula.
PRIORITY_WEIGHTS = {
    "severity": 40,
    "safety": 20,
    "affected": 15,
    "age": 15,
    "location": 10,
}

SLA_HOURS = {5: 2, 4: 4, 3: 8, 2: 24, 1: 48}
SENSITIVE_SLA_HOURS = 1
SLA_AGE_CAP_HOURS = 72


def gemini_enabled() -> bool:
    """True when a Gemini API key is configured."""
    return bool(GEMINI_API_KEY)
