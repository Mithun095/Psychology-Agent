"""Run provenance for every evaluation record (PROTOCOL.md: log SHA, models, date)."""
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from core.config import settings


def run_meta() -> dict:
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent,
                             capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:  # noqa: BLE001 - provenance must never break a run
        sha = ""
    models = {k: v for k, v in settings.model_dump().items() if k.startswith("groq_") and k.endswith("_model")}
    return {"git_sha": sha, "date": datetime.now(timezone.utc).isoformat(), "models": models}
