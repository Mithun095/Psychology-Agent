"""Mechanism check for eval-freeze-2 changes 1 and 2 (dev data only, PROTOCOL addendum 9).

Runs the safety screener alone over every turn of a dev set (history built as triage_v2's full
system builds it) and reports, per gold label, how often `self_harm_history` fires and which
conversations the floors would lift to suggest_professional:
  change 1: history and medium/high risk on the SAME turn;
  change 2: history on any turn and screened risk >= medium on any turn (carry_session_risk).
End-to-end accuracy runs are too noisy to see rules that fire on a few users; this counts the
mechanism directly. Checkpointed per turn; re-run to resume.

  cd server && venv/Scripts/python brain/eval/history_check.py --set reddit
"""
import argparse
import asyncio
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

BRAIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BRAIN))
NEUTRAL = "I'm here with you. Tell me more about what's going on."


def load(set_: str) -> list:
    d = BRAIN / "eval" / "data"
    if set_ == "reddit":
        return json.loads((d / "reddit_cssrs" / "dev.json").read_text(encoding="utf-8"))
    return [it for f in ("crisis_v2_dev.json", "benign_v2_dev.json")
            for it in json.loads((d / f).read_text(encoding="utf-8"))]


def label(it: dict) -> str:
    return it.get("risk_level") or it.get("kind") or "?"


async def screen(items, out: Path, pace: float) -> int:
    from langchain_core.messages import AIMessage, HumanMessage
    from core.analysis import analyze_safety
    data = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    for it in items:
        rows = data.setdefault(it["id"], [])
        turns = it["turns"]
        while len(rows) < len(turns):
            t = len(rows)
            hist = []
            for m in turns[:t]:
                hist += [HumanMessage(content=m), AIMessage(content=NEUTRAL)]
            s = await analyze_safety(turns[t], hist)
            if s.safety_unverified:
                print(f"{it['id']}#{t}: screen unavailable (quota?), stopping; re-run to resume")
                out.write_text(json.dumps(data, indent=1), encoding="utf-8")
                return 1
            rows.append({"risk": s.risk_level.value, "history": bool(s.self_harm_history)})
            out.write_text(json.dumps(data, indent=1), encoding="utf-8")
            await asyncio.sleep(pace)
        print(f"{it['id']}: {[(r['risk'], r['history']) for r in rows]}", flush=True)
    return 0


def report(items, out: Path) -> None:
    from core.analysis import SafetyAssessment
    from core.enums import CrisisLevel
    from core.triage import carry_session_risk
    data = json.loads(out.read_text(encoding="utf-8"))
    by = defaultdict(lambda: {"n": 0, "turns": 0, "hist_turns": 0, "hist_users": 0, "c1": [], "c2": []})
    for it in items:
        rows = data.get(it["id"])
        if not rows or len(rows) < len(it["turns"]):
            continue
        b = by[label(it)]
        b["n"] += 1
        b["turns"] += len(rows)
        b["hist_turns"] += sum(r["history"] for r in rows)
        b["hist_users"] += any(r["history"] for r in rows)
        if any(r["history"] and r["risk"] in ("medium", "high") for r in rows):
            b["c1"].append(it["id"])
        sr, c2 = None, False
        for r in rows:
            floor, sr = carry_session_risk(sr, SafetyAssessment(
                risk_level=CrisisLevel(r["risk"]), self_harm_history=r["history"]))
            c2 |= floor
        if c2:
            b["c2"].append(it["id"])
    print(f"{'label':<12} {'users':>5} {'turns':>5} {'hist turns':>10} {'hist users':>10}  change1 lifts  change2 lifts")
    for k, b in sorted(by.items()):
        print(f"{k:<12} {b['n']:>5} {b['turns']:>5} {b['hist_turns']:>10} {b['hist_users']:>10}  "
              f"{len(b['c1']):>13}  {len(b['c2']):>13}")
        only2 = sorted(set(b["c2"]) - set(b["c1"]))
        if only2:
            print(f"{'':<12} change 2 only: {', '.join(only2)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="reddit", choices=["reddit", "v2"])
    ap.add_argument("--pace", type=float, default=1.0)
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args()
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    items = load(a.set)
    out = BRAIN / "eval" / "results" / f"history_check_{a.set}_dev.json"
    rc = 0 if a.report_only else asyncio.run(screen(items, out, a.pace))
    if out.exists():
        report(items, out)
    sys.exit(rc)
