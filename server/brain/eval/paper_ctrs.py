"""Score the paper's multi-turn sessions with CTRS and aggregate per dimension.

  python eval/paper_ctrs.py          (inside the server container)

Reads ctrs_sessions from eval/results/paper_e2e.json, scores each with eval.ctrs
(LLM judge), and writes eval/results/paper_ctrs.json.
"""
import asyncio
import json
import statistics as st
import sys
from pathlib import Path

_BRAIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_BRAIN))
sys.path.insert(0, str(_BRAIN.parent))  # server/, for the app's database helper
from eval.ctrs import score_session  # noqa: E402
from app.utils.database import connect_to_mongo  # noqa: E402

RES = _BRAIN / "eval" / "results"


async def main():
    await connect_to_mongo()  # score_session reads the transcripts from the database
    sids = json.loads((RES / "paper_e2e.json").read_text())["ctrs_sessions"]
    results = []
    for sid in sids:
        r = await score_session(sid, "paper_eval", turn_count=5)
        print(sid, r.total, "error" if r.error else "", flush=True)
        if not r.error:
            results.append(r)
        await asyncio.sleep(20)
    dims = sorted({k for r in results for k in r.scores})
    out = {
        "sessions": len(sids), "scored": len(results),
        "total": {"mean": round(st.mean(r.total for r in results), 2),
                  "sd": round(st.pstdev([r.total for r in results]), 2)} if results else None,
        "dimension_mean": {d: round(st.mean(r.scores.get(d, 0) for r in results), 2) for d in dims},
        "dimension_sd": {d: round(st.pstdev([r.scores.get(d, 0) for r in results]), 2) for d in dims},
        "rationales": [r.rationale for r in results],
    }
    (RES / "paper_ctrs.json").write_text(json.dumps(out, indent=2))
    print(json.dumps({k: out[k] for k in ("sessions", "scored", "total")}))


if __name__ == "__main__":
    asyncio.run(main())
