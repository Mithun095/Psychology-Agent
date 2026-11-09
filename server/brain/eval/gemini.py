"""Gemini REST helper for evaluation only (judging, scenario generation).

The system itself never calls Gemini. The free tier allows 20 requests/day on
gemini-3.8-flash, so callers batch many items per request and this helper keeps a
per-UTC-day request counter: it refuses to send once the budget is spent, and a
429 raises immediately (no retry storm against a daily quota).
"""
import asyncio
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

RESULTS = Path(__file__).parent / "results"
DEFAULT_MODEL = "gemini-3.8-flash"
_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class QuotaExhausted(RuntimeError):
    """Today's Gemini request budget is spent; resume after the UTC day rolls over."""


def _key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        from core.config import settings
        key = settings.gemini_api_key
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    return key


def quota_day(now: datetime | None = None) -> str:
    """Google's free-tier daily quota resets at midnight Pacific time, not UTC."""
    from zoneinfo import ZoneInfo
    return (now or datetime.now(timezone.utc)).astimezone(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")


def _spend_one(usage_file: Path, daily_limit: int) -> None:
    today = quota_day()
    usage = json.loads(usage_file.read_text()) if usage_file.exists() else {}
    if usage.get(today, 0) >= daily_limit:
        raise QuotaExhausted(f"Gemini budget used ({usage[today]}/{daily_limit} today); resume tomorrow")
    usage[today] = usage.get(today, 0) + 1
    usage_file.parent.mkdir(parents=True, exist_ok=True)
    usage_file.write_text(json.dumps(usage, indent=1))


async def generate_json(system: str, prompt: str, *, model: str = DEFAULT_MODEL,
                        usage_file: Path = RESULTS / "gemini_usage.json",
                        daily_limit: int = int(os.environ.get("GEMINI_DAILY_LIMIT", "20"))) -> Any:
    """One JSON-mode Gemini call. Retries 5xx; raises QuotaExhausted on budget or 429."""
    _spend_one(usage_file, daily_limit)  # count before sending: a failed send still costs quota
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }
    # local_address 0.0.0.0 forces IPv4: on this network IPv6 to the endpoint hangs silently.
    transport = httpx.AsyncHTTPTransport(local_address="0.0.0.0", retries=1)
    async with httpx.AsyncClient(timeout=900, transport=transport) as client:  # big batches can take minutes
        for attempt in range(4):
            r = await client.post(_URL.format(model=model), json=body, headers={"x-goog-api-key": _key()})
            if r.status_code == 429:
                raise QuotaExhausted("Gemini returned 429 (quota); resume later")
            if r.status_code >= 500:
                await asyncio.sleep(5 * 2 ** attempt)
                continue
            r.raise_for_status()
            parts = r.json()["candidates"][0]["content"]["parts"]
            return json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
    raise RuntimeError(f"Gemini 5xx after retries: HTTP {r.status_code}")
