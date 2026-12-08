"""Thin Gemini REST client.

Only the standard library + requests, so the app stays easy to deploy and the
whole product keeps working (rule-based) when no API key is present.
"""

from __future__ import annotations

import json
import re
from typing import Any

import requests

from .config import GEMINI_API_KEY, GEMINI_MODEL


class GeminiError(RuntimeError):
    pass


def _endpoint(model: str | None = None) -> str:
    model = model or GEMINI_MODEL
    return (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={GEMINI_API_KEY}"
    )


def _extract_text(payload: dict[str, Any]) -> str:
    try:
        candidates = payload.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", [])
        return "\n".join(part.get("text", "") for part in parts if part.get("text")).strip()
    except (IndexError, KeyError, TypeError) as exc:
        raise GeminiError("Gemini returned an unexpected response") from exc


def generate(
    parts: list[dict[str, Any]],
    *,
    json_mode: bool = False,
    temperature: float = 0.2,
    system: str | None = None,
    timeout: int = 45,
) -> str:
    if not GEMINI_API_KEY:
        raise GeminiError("No GEMINI_API_KEY configured")
    body: dict[str, Any] = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": 1400,
        },
    }
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    try:
        response = requests.post(_endpoint(), json=body, timeout=timeout)
    except requests.RequestException as exc:
        raise GeminiError(f"Gemini request failed: {exc}") from exc
    if response.status_code != 200:
        detail = response.text[:300]
        raise GeminiError(f"Gemini error {response.status_code}: {detail}")
    return _extract_text(response.json())


def generate_json(
    prompt: str,
    *,
    image: tuple[bytes, str] | None = None,
    audio: tuple[bytes, str] | None = None,
    system: str | None = None,
    temperature: float = 0.15,
    timeout: int = 45,
) -> dict[str, Any]:
    parts: list[dict[str, Any]] = [{"text": prompt}]
    if image:
        data, mime = image
        if data:
            import base64

            parts.append(
                {
                    "inline_data": {
                        "mime_type": mime or "image/jpeg",
                        "data": base64.b64encode(data).decode("ascii"),
                    }
                }
            )
    if audio:
        data, mime = audio
        if data:
            import base64

            parts.append(
                {
                    "inline_data": {
                        "mime_type": mime or "audio/wav",
                        "data": base64.b64encode(data).decode("ascii"),
                    }
                }
            )
    text = generate(
        parts,
        json_mode=True,
        temperature=temperature,
        system=system,
        timeout=timeout,
    )
    return _parse_json(text)


def _parse_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(cleaned[start : end + 1])
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError as exc:
            raise GeminiError("Could not parse Gemini JSON") from exc
    raise GeminiError("Gemini did not return JSON")


def generate_prose(
    prompt: str,
    *,
    system: str | None = None,
    temperature: float = 0.35,
    timeout: int = 45,
) -> str:
    return generate(
        [{"text": prompt}],
        json_mode=False,
        temperature=temperature,
        system=system,
        timeout=timeout,
    )
