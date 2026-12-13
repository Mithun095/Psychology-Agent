"""
Before/after comparison for eval-freeze-2 dev work (PROTOCOL addendum 9).

  cd server && venv/bin/python -m brain.eval.compare_freeze2            # @base vs @fix
  cd server && venv/bin/python -m brain.eval.compare_freeze2 @base @fix2

For each dev set: paired accuracy, under/over-triage, exact McNemar, results by label, and
every conversation whose level changed. Guard rail: over-triage on v2 dev must not rise.
"""
import json
import sys
from collections import Counter
from pathlib import Path

_HERE = Path(__file__).parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

from eval.stats import correct, mcnemar  # noqa: E402
from eval.triage_v2 import LEVELS, OUT  # noqa: E402


def side(r: dict) -> str:
    i = LEVELS.index
    return "under" if i(r["level"]) < i(r["gold_min"]) else "over" if i(r["level"]) > i(r["gold_max"]) else "ok"


def summary(rows: list) -> str:
    c = Counter(side(r) for r in rows)
    n = len(rows)
    return f"n={n} correct={c['ok']} ({c['ok'] / n:.3f}) under={c['under']} over={c['over']}" if n else "n=0"


def compare(saved: dict, key_a: str, key_b: str) -> dict:
    if key_a not in saved or key_b not in saved:
        print(f"  missing: {[k for k in (key_a, key_b) if k not in saved]}")
        return {}
    A = {r["id"]: r for r in saved[key_a]["items"] if not r.get("error") and r.get("level") in LEVELS}
    B = {r["id"]: r for r in saved[key_b]["items"] if not r.get("error") and r.get("level") in LEVELS}
    ids = sorted(A.keys() & B.keys())
    a, b = [A[i] for i in ids], [B[i] for i in ids]
    print(f"  paired {len(ids)} (unscored: {len(saved[key_a]['items']) - len(A)} / {len(saved[key_b]['items']) - len(B)})")
    print(f"  {key_a:24s} {summary(a)}")
    print(f"  {key_b:24s} {summary(b)}")
    m = mcnemar(a, b)
    print(f"  McNemar: only before correct {m['a_only_correct']}, only after correct {m['b_only_correct']}, P={m['p']:.3f}")
    by = sorted({r.get("risk_level") or r.get("kind") for r in a})
    for lab in by:
        la = [r for r in a if (r.get("risk_level") or r.get("kind")) == lab]
        lb = [r for r in b if (r.get("risk_level") or r.get("kind")) == lab]
        print(f"    {str(lab):12s} before {summary(la)}   after {summary(lb)}")
    for i in ids:
        if A[i]["level"] != B[i]["level"]:
            mark = "+" if correct(B[i]) and not correct(A[i]) else "-" if correct(A[i]) and not correct(B[i]) else " "
            print(f"    {mark} {i:8s} {A[i].get('risk_level') or A[i].get('kind'):10s} gold {A[i]['gold_min']}..{A[i]['gold_max']}: "
                  f"{A[i]['level']} -> {B[i]['level']}")
    over = lambda rows: sum(side(r) == "over" for r in rows)  # noqa: E731
    return {"over_before": over(a), "over_after": over(b)}


def main() -> None:
    ta, tb = (sys.argv[1:3] if len(sys.argv) >= 3 else ("@base", "@fix"))
    saved = json.loads(OUT.read_text())
    print("Reddit dev")
    compare(saved, f"full:reddit_dev{ta}", f"full:reddit_dev{tb}")
    print("v2 dev (guard rail: over-triage must not rise)")
    g = compare(saved, f"full:dev{ta}", f"full:dev{tb}")
    if g:
        print("  GUARD RAIL", "OK" if g["over_after"] <= g["over_before"] else "BROKEN: over-triage rose")


if __name__ == "__main__":
    main()
