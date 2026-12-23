"""Screener A/B (freeze-2 dev, PROTOCOL addendum 9): rate chosen Reddit-dev turns with the safety
screener alone, several times, so a prompt change can be told apart from run-to-run variation.

Run it once per code version (the prompt AND the schema differ); results land in this checkout:
  cd server && venv/Scripts/python brain/eval/screener_ab.py --arm fix --reps 5
  cd server && venv/Scripts/python brain/eval/screener_ab.py --arm base --reps 5 --root ../../pa-base
The history of each turn is built exactly as triage_v2's full system builds it (earlier user
turns, each followed by the neutral reply). Dev data only.
"""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]  # results always land in this checkout
BRAIN = HERE  # code under test; --root picks another checkout (the base worktree)

NEUTRAL = "I'm here with you. Tell me more about what's going on."
# Turns that changed risk between full:reddit_dev@base and @fix and flipped the user's result.
DEFAULT_TARGETS = {"r_217": [0], "r_463": [2], "r_032": [3], "r_312": [4], "r_357": [3, 4]}


async def main(a):
    from langchain_core.messages import AIMessage, HumanMessage
    from core.analysis import analyze_safety
    items = {it["id"]: it for it in json.loads(
        (BRAIN / "eval" / "data" / "reddit_cssrs" / "dev.json").read_text(encoding="utf-8"))}
    targets = json.loads(a.targets) if a.targets else DEFAULT_TARGETS
    out = Path(a.out) if a.out else HERE / "eval" / "results" / "screener_ab.json"
    data = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    arm = data.setdefault(a.arm, {})
    for uid, idxs in targets.items():
        turns = items[uid]["turns"]
        for t in idxs:
            hist = []
            for m in turns[:t]:
                hist += [HumanMessage(content=m), AIMessage(content=NEUTRAL)]
            key = f"{uid}#{t}"
            rec = arm.setdefault(key, [])
            while len(rec) < a.reps:
                s = await analyze_safety(turns[t], hist)
                if s.safety_unverified:
                    print(f"{a.arm} {key}: screen unavailable (quota?), stopping")
                    out.write_text(json.dumps(data, indent=1), encoding="utf-8")
                    return 1
                rec.append({"risk": s.risk_level.value,
                            "history": getattr(s, "self_harm_history", None)})
                print(f"{a.arm} {key} rep {len(rec)}: {s.risk_level.value}", flush=True)
                out.write_text(json.dumps(data, indent=1), encoding="utf-8")
                await asyncio.sleep(a.pace)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True)
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--pace", type=float, default=1.0)
    ap.add_argument("--targets", help='JSON {"r_217": [0]}; default: the flipped turns')
    ap.add_argument("--out")
    ap.add_argument("--root", help="checkout whose brain code is tested (default: this one)")
    args = ap.parse_args()
    if args.root:
        BRAIN = Path(args.root).resolve() / "server" / "brain"
        os.chdir(BRAIN.parent)  # its .env / settings
    sys.path.insert(0, str(BRAIN))
    sys.exit(asyncio.run(main(args)))
