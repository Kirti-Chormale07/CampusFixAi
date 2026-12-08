"""Create or refresh the local .env file with strong access credentials."""

from __future__ import annotations

import argparse
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
EXAMPLE_PATH = ROOT / ".env.example"

PASSCODE_KEYS = ("ADMIN_PASSCODE", "SAFETY_PASSCODE")


def generate_passcode(length: int = 24) -> str:
    return secrets.token_urlsafe(length)[:length]


def read_values(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def apply_passcodes(text: str, admin: str, safety: str) -> str:
    replacements = {"ADMIN_PASSCODE": admin, "SAFETY_PASSCODE": safety}
    seen: set[str] = set()
    lines: list[str] = []
    for line in text.splitlines():
        key = line.split("=", 1)[0].strip() if "=" in line else ""
        if key in replacements:
            lines.append(f"{key}={replacements[key]}")
            seen.add(key)
        else:
            lines.append(line)
    for key in PASSCODE_KEYS:
        if key not in seen:
            lines.append(f"{key}={replacements[key]}")
    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the local CampusFix AI .env file.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Rotate both passcodes, even when they are already set.",
    )
    args = parser.parse_args()

    exists = ENV_PATH.exists()
    template = ENV_PATH.read_text(encoding="utf-8") if exists else EXAMPLE_PATH.read_text(encoding="utf-8")
    current = read_values(template)

    admin = current.get("ADMIN_PASSCODE", "")
    safety = current.get("SAFETY_PASSCODE", "")

    if exists and not args.force and admin and safety:
        print(f"{ENV_PATH} already exists and both passcodes are set; nothing to do.")
        print("Use --force to rotate them.")
        return

    if args.force or not admin:
        admin = generate_passcode()
    if args.force or not safety:
        safety = generate_passcode()

    ENV_PATH.write_text(apply_passcodes(template, admin, safety), encoding="utf-8")
    print(f"Wrote {ENV_PATH}")
    print(f"  Admin passcode:  {admin}")
    print(f"  Safety passcode: {safety}")
    print("Store these somewhere safe. They are not shown inside the app.")


if __name__ == "__main__":
    main()
