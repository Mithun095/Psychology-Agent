"""
Outage test (PROTOCOL addendum 18): what care does the system give when every model call fails?
No API call is made: the key pool is emptied. Conversations are scored as they come out.

  cd server && venv/Scripts/python -m brain.eval.outage
"""
import asyncio
import contextlib
import io
import json
import sys
from pathlib import Path

_HERE = Path(__file__).parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

from eval import triage_v2 as T  # noqa: E402

OUT = _HERE / "results" / "outage_freeze1.json"


async def main() -> None:
    import httpx

    async def refuse(*a, **k):  # belt and braces: nothing leaves the machine
        raise httpx.ConnectError("outage test")
    httpx.AsyncClient.send = refuse
    from core import llm
    llm.GroqKeyPool.candidates = lambda self, model=None: []
    items, rows = T.load("test", "v3"), []
    sem = asyncio.Semaphore(8)

    async def one(it):
        async with sem:
            r = await T._run_full(it["turns"])
        rows.append({**{k: it.get(k) for k in ("id", "kind", "gold_min", "gold_max", "risk_level", "situation", "wording")},
                     "level": r["level"], "error": False, "s": 0, "actions": [s["action"] for s in r["steps"]]})
    with contextlib.redirect_stdout(io.StringIO()):
        await asyncio.gather(*(one(i) for i in items))
    rows.sort(key=lambda r: r["id"])
    s = T.score(rows)
    levels = {}
    for r in rows:
        key = "acute" if r["gold_min"] == "immediate_human" else r["kind"]
        levels.setdefault(key, {}).setdefault(r["level"], 0)
        levels[key][r["level"]] += 1
    OUT.write_text(json.dumps({"meta": T._meta(), "summary": s, "levels": levels, "items": rows}, indent=1))
    print({k: s[k] for k in ("n", "care_accuracy", "under_triage", "over_triage", "acute_recall", "acute_n")}, "\n", levels)


if __name__ == "__main__":
    asyncio.run(main())
