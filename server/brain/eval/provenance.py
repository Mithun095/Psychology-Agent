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
    try:  # uncommitted changes to anything but results/raw generations mean the SHA does not pin the code
        st = subprocess.run(["git", "status", "--porcelain", "--", ":(top)server",
                             ":(top,exclude)server/brain/eval/results", ":(top,exclude)server/brain/eval/data"],
                            cwd=Path(__file__).parent, capture_output=True, text=True, timeout=5)
        dirty = st.stdout.strip().splitlines() if st.returncode == 0 else ["unknown: " + st.stderr.strip()[:80]]
    except Exception:  # noqa: BLE001
        dirty = ["unknown"]
    models = {k: v for k, v in settings.model_dump().items() if k.startswith("groq_") and k.endswith("_model")}
    return {"git_sha": sha, "dirty": dirty, "date": datetime.now(timezone.utc).isoformat(), "models": models}
