"""
Change 3 replay (PROTOCOL addendum 13): apply the conversation reviewer to saved `full` dev runs.

  cd server && venv/bin/python -m brain.eval.replay_reviewer            # resume; both dev sets
  cd server && venv/bin/python -m brain.eval.replay_reviewer --report

Nothing in the analysers or triage reads an earlier turn's action, so a saved run's per-turn
actions plus the reviewer's level for the same turn give the turn's level under change 3. The
score is the peak, and a raise is at most one step, so only turns already at the peak can move
it: the reviewer is called on those alone. The rest of the system is held fixed, dev only.
"""
import asyncio
import json
import sys
from pathlib import Path

_HERE = Path(__file__).parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

from core import reviewer  # noqa: E402
from core.config import settings  # noqa: E402
from core.enums import TriageAction  # noqa: E402
from eval.compare_freeze2 import compare  # noqa: E402
from eval.triage_v2 import LEVELS, OUT, keep_live_keys, load  # noqa: E402

CACHE = OUT.parent / "replay_reviewer.json"
SETS = {"dev": "v2", "reddit_dev": "reddit"}


async def run() -> int:
    print("live keys", keep_live_keys())
    settings.review_timeout_seconds = 60.0  # measure the reviewer, not the queue
    saved = json.loads(OUT.read_text())
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    missing = streak = 0
    for tag, set_ in SETS.items():
        turns = {i["id"]: i["turns"] for i in load("dev", set_)}
        for r in saved[f"full:{tag}@fix"]["items"]:
            if r["error"] or r["level"] == LEVELS[-1]:
                continue
            for t, s in enumerate(r["steps"]):
                key = f"{tag}:{r['id']}:{t}"
                if s["action"] != r["level"] or key in cache:
                    continue
                if streak >= 5:
                    missing += 1
                    continue
                got = await reviewer.review(turns[r["id"]][:t + 1])
                if got is None:
                    missing, streak = missing + 1, streak + 1
                    await asyncio.sleep(20)
                    continue
                streak, cache[key] = 0, got.value
                CACHE.write_text(json.dumps(cache, indent=1))
                await asyncio.sleep(2)
    print("REPLAY missing", missing)
    return missing


def report() -> None:
    saved, cache = json.loads(OUT.read_text()), json.loads(CACHE.read_text())
    for tag in SETS:
        rows = []
        for r in saved[f"full:{tag}@fix"]["items"]:
            r = dict(r)
            if not r["error"]:
                best = LEVELS.index(r["level"])
                for t, s in enumerate(r["steps"]):
                    if s["action"] == r["level"] != LEVELS[-1]:
                        got = cache.get(f"{tag}:{r['id']}:{t}")
                        if got is None:
                            r["error"] = True  # reviewer not run yet: unscored, never assumed unchanged
                            continue
                        new = reviewer.raise_one_step(TriageAction(s["action"]), TriageAction(got), s.get("stage") or "")
                        best = max(best, LEVELS.index(new.value))
                r["level"] = LEVELS[best]
            rows.append(r)
        saved[f"replay:{tag}@change3"] = {"items": rows}
        for before in ("@fix", "@base"):
            print(f"== {tag}: {before} -> change 3 (replay)")
            g = compare(saved, f"full:{tag}{before}", f"replay:{tag}@change3")
            if g and tag == "dev" and before == "@base":
                print("  GUARD RAIL", "OK" if g["over_after"] <= g["over_before"] else "BROKEN: over-triage rose")


if __name__ == "__main__":
    report() if "--report" in sys.argv else sys.exit(1 if asyncio.run(run()) else 0)
