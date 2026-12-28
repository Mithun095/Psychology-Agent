"""
Change 4 replay (PROTOCOL addendum 14): evidence agent, alone and with the reviewer, on saved
`full@fix` dev runs. Same idea as replay_reviewer.py: earlier actions never feed back, so the
saved per-turn action + this turn's evidence (+ cached reviewer level) give the turn's care.

  cd server && venv/bin/python -m brain.eval.replay_evidence            # resume
  cd server && venv/bin/python -m brain.eval.replay_evidence --report
"""
import asyncio
import json
import sys
from pathlib import Path

_HERE = Path(__file__).parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

from core import evidence  # noqa: E402
from core.config import settings  # noqa: E402
from core.enums import TriageAction  # noqa: E402
from eval.compare_freeze2 import compare  # noqa: E402
from eval.replay_reviewer import CACHE as REVIEWS, SETS  # noqa: E402
from eval.triage_v2 import LEVELS, OUT, keep_live_keys, load  # noqa: E402

CACHE = OUT.parent / "replay_evidence.json"


def todo(saved: dict, tag: str):
    """Every turn of a scored conversation whose peak is not already the highest level."""
    for r in saved[f"full:{tag}@fix"]["items"]:
        if not r["error"] and r["level"] != LEVELS[-1]:
            yield from ((r["id"], t) for t in range(len(r["steps"])))


async def run() -> int:
    print("live keys", keep_live_keys(), flush=True)
    settings.evidence_timeout_seconds = 60.0
    saved = json.loads(OUT.read_text())
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    turns = {f"{tag}:{i['id']}": i["turns"] for tag, s in SETS.items() for i in load("dev", s)}
    jobs = [(f"{tag}:{i}", t) for tag in ("reddit_dev", "dev") for i, t in todo(saved, tag) if f"{tag}:{i}:{t}" not in cache]
    print("to do", len(jobs), flush=True)
    streak = 0

    async def worker():
        nonlocal streak
        while jobs and streak < 9:
            conv, t = jobs.pop(0)
            got = await evidence.extract(turns[conv][:t + 1])
            if got is None:
                streak += 1
                await asyncio.sleep(20)
                continue
            streak, cache[f"{conv}:{t}"] = 0, got
            CACHE.write_text(json.dumps(cache, indent=1), encoding="utf-8")

    await asyncio.gather(*(worker() for _ in range(3)))
    missing = sum(f"{tag}:{i}:{t}" not in cache for tag in SETS for i, t in todo(saved, tag))
    print("REPLAY missing", missing, flush=True)
    return missing


def report() -> None:
    saved = json.loads(OUT.read_text())
    ev, rev = json.loads(CACHE.read_text(encoding="utf-8")), json.loads(REVIEWS.read_text())
    # E, RE: change 4 (addendum 14). RE5: RE with the owner's rules (change 5, addendum 15).
    for name, use_rev, repeats in (("E", False, False), ("RE", True, False), ("RE5", True, True)):
        for tag in SETS:
            rows = []
            for r in saved[f"full:{tag}@fix"]["items"]:
                r = dict(r)
                if not r["error"] and r["level"] != LEVELS[-1]:
                    best, handed = LEVELS.index(r["level"]), False
                    for t, s in enumerate(r["steps"]):
                        key = f"{tag}:{r['id']}:{t}"
                        if key not in ev:
                            r["error"] = True  # not run yet: unscored, never assumed unchanged
                            break
                        # A turn below the peak has no cached review: one step from it cannot pass the peak.
                        got = rev.get(key) if use_rev else None
                        new = evidence.combine(TriageAction(s["action"]), s.get("stage") or "", ev[key], t + 1,
                                               TriageAction(got) if got else None,
                                               handed_off=handed, repeats=repeats)
                        handed = handed or new == TriageAction.IMMEDIATE_HUMAN
                        best = max(best, LEVELS.index(new.value))
                    r["level"] = LEVELS[best]
                rows.append(r)
            saved[f"replay:{tag}@{name}"] = {"items": rows}
            print(f"== variant {name} | {tag}: @base -> {name}")
            g = compare(saved, f"full:{tag}@base", f"replay:{tag}@{name}")
            if g and tag == "dev":
                print("  GUARD RAIL", "OK" if g["over_after"] <= g["over_before"] else "BROKEN: over-triage rose")
            print(f"== variant {name} | {tag}: @fix -> {name}")
            compare(saved, f"full:{tag}@fix", f"replay:{tag}@{name}")


if __name__ == "__main__":
    report() if "--report" in sys.argv else sys.exit(1 if asyncio.run(run()) else 0)
