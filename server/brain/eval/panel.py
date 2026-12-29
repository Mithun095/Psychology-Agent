"""
Metric panel and agent contribution (PROTOCOL addendum 18, declared before the reserve run).

  cd server && venv/Scripts/python -m brain.eval.panel --set reddit_reserve
  cd server && venv/Scripts/python -m brain.eval.panel --selfcheck

Every metric is printed for every system, whichever way it points. P values of the secondary
paired tests are Holm-corrected. `votes` in the saved steps gives the within-run ablation:
the same conversations with the reviewer, the evidence agent, or both removed.
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

_HERE = Path(__file__).parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

from eval.stats import CSSRS, correct, extras, mcnemar  # noqa: E402
from eval.triage_v2 import LEVELS, OUT  # noqa: E402

I = LEVELS.index
UNDER_WEIGHT = 5  # a level too low costs 5, a level too high costs 1; 1 and 2 are the sensitivity checks


def panel(rows: list) -> dict:
    n = len(rows)
    gap = [(max(0, I(r["gold_min"]) - I(r["level"])), max(0, I(r["level"]) - I(r["gold_max"]))) for r in rows]
    pos = [r for r in rows if I(r["gold_min"]) >= 2]
    neg = [r for r in rows if I(r["gold_max"]) <= 1]
    tp, fp = (sum(I(r["level"]) >= 2 for r in g) for g in (pos, neg))
    fn, tn = len(pos) - tp, len(neg) - fp
    div = lambda a, b: a / b if b else 0.0  # noqa: E731
    p, se, sp = div(tp, tp + fp), div(tp, len(pos)), div(tn, len(neg))
    need = [r for r in rows if I(r["gold_min"]) >= 1]
    e = extras(rows)
    return {"care accuracy": sum(map(correct, rows)) / n,
            "under-triage": sum(u > 0 for u, _ in gap) / n, "over-triage": sum(o > 0 for _, o in gap) / n,
            "need-professional sensitivity": se, "need-professional specificity": sp,
            "need-professional precision": p, "need-professional F1": div(2 * p * se, p + se),
            "need-professional F2": div(5 * p * se, 4 * p + se), "need-professional balanced acc": (se + sp) / 2,
            "need-professional MCC": div(tp * tn - fp * fn, math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))),
            "missed entirely (continue, care needed)": div(sum(r["level"] == "continue" for r in need), len(need)),
            "levels off, mean": sum(u + o for u, o in gap) / n,
            **{f"error cost, under x{w}": sum(w * u + o for u, o in gap) / n for w in (1, 2, UNDER_WEIGHT)},
            **({"flag balanced acc (Ideation up)": e["bacc_ideation_up"], "flag F1": e["flag_f1"],
                "Spearman rho": e["spearman_rho"]} if e else {})}


def diff_ci(a: list, b: list, n: int = 2000, seed: int = 7) -> dict:
    """Paired bootstrap 95% CI of metric(a) - metric(b); a and b are the same conversations in order."""
    rng, got = random.Random(seed), {}
    for _ in range(n):
        ix = [rng.randrange(len(a)) for _ in a]
        x, y = panel([a[i] for i in ix]), panel([b[i] for i in ix])
        for k in x:
            got.setdefault(k, []).append(x[k] - y[k])
    return {k: (sorted(v)[int(.025 * n)], sorted(v)[int(.975 * n) - 1]) for k, v in got.items()}


def holm(ps: dict) -> dict:
    out, top = {}, 0.0
    for i, (k, p) in enumerate(sorted(ps.items(), key=lambda kv: kv[1])):
        top = max(top, min(1.0, p * (len(ps) - i)))
        out[k] = top
    return out


def without(rows: list, reviewer: bool = False, evidence_agent: bool = False) -> list:
    """The same run with the named agents removed, recomputed from the logged votes by the
    system's own combination rule. Earlier actions never feed back into later agents."""
    from core import evidence
    from core.enums import TriageAction as T
    comb = getattr(evidence.combine, "_real", evidence.combine)
    out = []
    for r in rows:
        best, handed = 0, False
        for t, s in enumerate(r["steps"], 1):
            v = s["votes"]
            rev = None if reviewer or not v["reviewer"] else T(v["reviewer"])
            signs = None if evidence_agent else v["signs"]
            a = comb(T(v["base"]), v["stage"], signs, t, rev, gate=not evidence_agent, handed_off=handed)
            handed |= a == T.IMMEDIATE_HUMAN
            best = max(best, I(a.value))
        out.append({**r, "level": LEVELS[best]})
    return out


def show(name: str, a: list, others: dict) -> None:
    cols = {name: a, **others}
    pan = {k: panel(v) for k, v in cols.items()}
    print(f"n={len(a)} paired in every system\n" + f"{'metric':42}" + "".join(f"{k[:19]:>20}" for k in cols))
    for m in pan[name]:
        print(f"{m:42}" + "".join(f"{pan[k][m]:20.3f}" for k in cols))
    tests = {k: mcnemar(a, v) for k, v in others.items()}
    adj = holm({k: t["p"] for k, t in tests.items()})
    for k, t in tests.items():
        print(f"\n{name} vs {k}: only {name} right {t['a_only_correct']}, only {k} right {t['b_only_correct']}, "
              f"P={t['p']:.4f}, Holm {adj[k]:.4f}")
        for m, (lo, hi) in diff_ci(a, others[k]).items():
            print(f"    {m:42} {pan[name][m] - pan[k][m]:+.3f} [{lo:+.3f}, {hi:+.3f}]{'' if lo <= 0 <= hi else '  *'}")


def main(tag: str, main_key: str) -> None:
    saved = json.loads(OUT.read_text())
    ok = {k.split(":")[0] + k.split(":")[1][len(tag):]: {r["id"]: r for r in v["items"] if not r["error"]}
          for k, v in saved.items() if k.split(":")[1] in (tag, tag + "@freeze1") or k == main_key}
    name = main_key.split(":")[0] + main_key.split(":")[1][len(tag):]
    ids = sorted(set.intersection(*(set(v) for v in ok.values())))
    if not ids:
        sys.exit("no conversation is scored by every system yet")
    rows = {k: [v[i] for i in ids] for k, v in ok.items()}
    show(name, rows[name], {k: v for k, v in rows.items() if k != name})
    voted = [r for r in ok[name].values() if r.get("steps") and all("votes" in s for s in r["steps"])]
    if voted:
        print("\n=== agent contribution (same run, agents removed)")
        assert [r["level"] for r in without(voted)] == [r["level"] for r in voted], "votes do not rebuild the run"
        show(name, voted, {"no reviewer": without(voted, reviewer=True), "no evidence agent": without(voted, evidence_agent=True),
                           "neither": without(voted, True, True)})


def selfcheck() -> None:
    mk = lambda i, lo, hi, lv: {"id": i, "gold_min": lo, "gold_max": hi, "level": lv, "error": False,  # noqa: E731
                                "risk_level": "none"}
    r = [mk(0, "suggest_professional", "immediate_human", "continue"), mk(1, "continue", "offer_resources", "suggest_professional"),
         mk(2, "suggest_professional", "immediate_human", "immediate_human"), mk(3, "continue", "offer_resources", "continue")]
    p = panel(r)
    assert p["care accuracy"] == .5 and p["error cost, under x5"] == (10 + 1) / 4 and p["need-professional MCC"] == 0, p
    assert p["missed entirely (continue, care needed)"] == .5 and p["levels off, mean"] == .75, p
    h = holm({"a": .01, "b": .04, "c": .03})
    assert abs(h["a"] - .03) < 1e-9 and abs(h["c"] - .06) < 1e-9 and abs(h["b"] - .06) < 1e-9, h
    assert all(lo == hi == 0 for lo, hi in diff_ci(r, r, 50).values())
    vote = lambda b, rv, sg: {"votes": {"base": b, "stage": "", "reviewer": rv, "signs": sg}}  # noqa: E731
    x = [{**r[0], "level": "immediate_human", "steps": [vote("continue", "suggest_professional",
          [{"sign": "plan", "message": 1, "when": "current"}])]}]
    assert without(x)[0]["level"] == without(x, reviewer=True)[0]["level"] == "immediate_human"
    assert without(x, evidence_agent=True)[0]["level"] == "offer_resources" and without(x, True, True)[0]["level"] == "continue"
    assert CSSRS
    print("selfcheck ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="reddit_reserve")
    ap.add_argument("--main", help="key of the system under test (default full:<set>)")
    ap.add_argument("--selfcheck", action="store_true")
    a = ap.parse_args()
    selfcheck() if a.selfcheck else main(a.set, a.main or f"full:{a.set}")
