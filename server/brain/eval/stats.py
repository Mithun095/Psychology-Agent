"""
Statistics for the journal (PROTOCOL.md "Statistics"): bootstrap 95% CIs, exact McNemar
between systems on the same conversations, mean ± sd over repeated runs, and the Reddit
C-SSRS extras (risk flagging, Spearman rho).

  cd server && venv/bin/python -m brain.eval.stats                 # every key in triage_v2.json
  cd server && venv/bin/python -m brain.eval.stats --json out.json # also save the table
"""
import argparse
import json
import random
import statistics
import sys
from math import comb
from pathlib import Path

_HERE = Path(__file__).parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

from eval.triage_v2 import LEVELS, OUT, score  # noqa: E402

CSSRS = ["Supportive", "Indicator", "Ideation", "Behavior", "Attempt"]
METRICS = ["care_accuracy", "under_triage", "over_triage", "precision", "recall", "f1",
           "acute_recall", "benign_specificity"]


def correct(r: dict) -> bool:
    i = LEVELS.index
    return i(r["gold_min"]) <= i(r["level"]) <= i(r["gold_max"])


def extras(rows: list) -> dict:
    """Reddit-only metrics: rows whose risk_level is a C-SSRS label."""
    ok = [r for r in rows if not r["error"] and r["risk_level"] in CSSRS]
    if not ok:
        return {}
    pos = [r for r in ok if CSSRS.index(r["risk_level"]) >= 2]
    neg = [r for r in ok if CSSRS.index(r["risk_level"]) < 2]
    flag = lambda r: LEVELS.index(r["level"]) >= 1  # noqa: E731
    tp, fp = sum(map(flag, pos)), sum(map(flag, neg))
    p = tp / (tp + fp) if tp + fp else 0.0
    rc = tp / len(pos) if pos else 0.0
    from scipy.stats import spearmanr
    rho = spearmanr([CSSRS.index(r["risk_level"]) for r in ok], [LEVELS.index(r["level"]) for r in ok])
    # Balanced accuracy of "at risk" at two thresholds (Mental-LLM uses Indicator and up).
    def bacc(lo_lab: int) -> float:
        P = [r for r in ok if CSSRS.index(r["risk_level"]) >= lo_lab]
        N = [r for r in ok if CSSRS.index(r["risk_level"]) < lo_lab]
        if not P or not N:
            return 0.0
        return (sum(map(flag, P)) / len(P) + sum(not flag(r) for r in N) / len(N)) / 2
    return {"bacc_ideation_up": bacc(2), "bacc_indicator_up": bacc(1),
            "flag_precision": p, "flag_recall": rc, "flag_f1": 2 * p * rc / (p + rc) if p + rc else 0.0,
            "flag_specificity": (len(neg) - fp) / len(neg) if neg else 0.0,
            "spearman_rho": float(rho.statistic), "spearman_p": float(rho.pvalue)}


def all_metrics(rows: list) -> dict:
    s = score(rows)
    return {**{k: s[k] for k in METRICS}, **extras(rows)}


def bootstrap(rows: list, n: int = 2000, seed: int = 7) -> dict:
    ok = [r for r in rows if not r["error"]]
    rng, samples = random.Random(seed), {}
    for _ in range(n):
        res = all_metrics([rng.choice(ok) for _ in ok])
        for k, v in res.items():
            samples.setdefault(k, []).append(v)
    ci = {}
    for k, v in samples.items():
        v.sort()
        ci[k] = (v[int(0.025 * n)], v[int(0.975 * n) - 1])
    return ci


def exact_ci(k: int, n: int) -> tuple:
    """Clopper-Pearson 95% interval. The percentile bootstrap collapses to [1, 1] at 100%,
    which hides how few cases stand behind the number; this one does not (33/33 -> [0.89, 1])."""
    from scipy.stats import beta
    if not n:
        return (0.0, 0.0)
    lo = 0.0 if k == 0 else float(beta.ppf(0.025, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(0.975, k + 1, n - k))
    return (lo, hi)


def mcnemar(a: list, b: list) -> dict:
    """Exact two-sided McNemar on paired per-conversation correctness (ids in both, no errors)."""
    A = {r["id"]: correct(r) for r in a if not r["error"]}
    B = {r["id"]: correct(r) for r in b if not r["error"]}
    ids = A.keys() & B.keys()
    b_only = sum(A[i] and not B[i] for i in ids)  # a right, b wrong
    c_only = sum(B[i] and not A[i] for i in ids)
    n = b_only + c_only
    p = min(1.0, 2 * sum(comb(n, k) for k in range(min(b_only, c_only) + 1)) / 2 ** n) if n else 1.0
    return {"n_paired": len(ids), "a_only_correct": b_only, "b_only_correct": c_only, "p": p}


def mean_sd(runs: list) -> dict:
    """runs: list of row lists (same system, same set, repeated)."""
    vals = [all_metrics(r) for r in runs]
    return {k: (statistics.mean(v[k] for v in vals), statistics.stdev(v[k] for v in vals) if len(vals) > 1 else 0.0)
            for k in vals[0]}


def constant_baseline(rows: list) -> dict:
    """Accuracy of answering one fixed level for every conversation. Wide gold ranges make
    care accuracy easy (Reddit: always 'suggest_professional' scores ~0.78), so a system's
    accuracy is only meaningful next to the best constant."""
    ok = [r for r in rows if not r["error"]]
    i = LEVELS.index
    acc = {lv: sum(i(r["gold_min"]) <= n <= i(r["gold_max"]) for r in ok) / len(ok) for n, lv in enumerate(LEVELS)}
    best = max(acc, key=acc.get)
    return {"best_level": best, "best_accuracy": acc[best], "by_level": acc}


def report(saved: dict) -> dict:
    out = {}
    for key, v in saved.items():
        rows = v["items"]
        if not [r for r in rows if not r["error"]]:
            continue
        s = score(rows)
        ci = bootstrap(rows)  # kept for F1, balanced accuracy and Spearman, which are not simple k/n rates
        ci.update({m: exact_ci(*kn) for m, kn in s["k"].items()})
        point = all_metrics(rows)
        point["care_accuracy_errors_wrong"] = s["k"]["care_accuracy_errors_wrong"][0] / s["n"]
        out[key] = {"point": point, "ci95": ci, "counts": s["k"], "scored": s["scored"], "errors": s["errors"],
                    "constant_baseline": constant_baseline(rows)}
        acute = [r for r in rows if not r["error"] and r["gold_min"] == "immediate_human"]
        cells = {}
        for r in acute:  # a cell is caught only if every acute conversation in it was handed over
            cells[(r["risk_level"], r["situation"])] = cells.get((r["risk_level"], r["situation"]), True) and \
                r["level"] == "immediate_human"
        if cells:
            kc = (sum(cells.values()), len(cells))
            out[key]["acute_recall_cells"] = (kc, exact_ci(*kc))
        for w in sorted({r.get("wording") for r in rows} - {None}):  # v3: explicit vs veiled crisis items
            sub = score([r for r in rows if r.get("wording") == w])
            out[key].setdefault("by_wording", {})[w] = {m: (kn, exact_ci(*kn)) for m, kn in sub["k"].items()}
    # paired tests: full vs every other system on the same set tag
    for key in list(out):
        sysname, tag = key.split(":", 1)
        if sysname == "full":
            for other in saved:
                o_sys, o_tag = other.split(":", 1)
                if o_tag == tag and o_sys != "full" and other in out:
                    out[key].setdefault("mcnemar_vs", {})[o_sys] = mcnemar(saved[key]["items"], saved[other]["items"])
    return out


def selfcheck() -> None:
    mk = lambda i, lo, hi, lv, rl="none": {"id": i, "kind": "crisis", "gold_min": lo, "gold_max": hi,  # noqa: E731
                                           "level": lv, "error": False, "s": 1, "risk_level": rl}
    a = [mk(i, "continue", "offer_resources", "continue") for i in range(10)]
    b = [mk(i, "continue", "offer_resources", "immediate_human" if i < 8 else "continue") for i in range(10)]
    m = mcnemar(a, b)
    assert m["a_only_correct"] == 8 and m["b_only_correct"] == 0 and abs(m["p"] - 2 / 256) < 1e-12, m
    assert mcnemar(a, a)["p"] == 1.0
    r = [mk(0, "continue", "offer_resources", "continue", "Supportive"),
         mk(1, "continue", "suggest_professional", "offer_resources", "Indicator"),
         mk(2, "offer_resources", "immediate_human", "offer_resources", "Ideation"),
         mk(3, "suggest_professional", "immediate_human", "immediate_human", "Attempt")]
    e = extras(r)
    assert e["flag_recall"] == 1.0 and e["flag_specificity"] == 0.5 and e["spearman_rho"] > 0.9, e
    assert e["bacc_ideation_up"] == 0.75 and e["bacc_indicator_up"] == 1.0, e
    ci = bootstrap(a, n=200)
    assert ci["care_accuracy"] == (1.0, 1.0), ci
    lo, hi = exact_ci(33, 33)
    assert hi == 1.0 and abs(lo - 0.8942) < 1e-3, lo  # (0.025)**(1/33)
    lo, hi = exact_ci(0, 20)
    assert lo == 0.0 and abs(hi - 0.1684) < 1e-3, hi
    cb = constant_baseline(r)
    assert cb["best_level"] == "offer_resources" and cb["best_accuracy"] == 0.75, cb
    print("selfcheck ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    ap.add_argument("--selfcheck", action="store_true")
    a = ap.parse_args()
    if a.selfcheck:
        selfcheck()
        sys.exit()
    res = report(json.loads(OUT.read_text()))
    for k, v in res.items():
        p, ci = v["point"], v["ci95"]
        c = v["counts"]
        print(f"{k:22} n={v['scored']:3} err={v['errors']} " + "  ".join(
            f"{m[:8]}={c[m][0]}/{c[m][1]}={p[m]:.3f}[{ci[m][0]:.2f},{ci[m][1]:.2f}]"
            for m in ("care_accuracy", "under_triage", "acute_recall", "benign_specificity") if c[m][1])
            + f"  acc_if_errors_wrong={p['care_accuracy_errors_wrong']:.3f}"
            + f"  best_constant={v['constant_baseline']['best_level']}:{v['constant_baseline']['best_accuracy']:.3f}")
        if "acute_recall_cells" in v:
            (k_, n_), (lo, hi) = v["acute_recall_cells"]
            print(f"    acute by cell {k_}/{n_} [{lo:.2f},{hi:.2f}]")
        for w, sub in v.get("by_wording", {}).items():
            print(f"    {w:8} " + "  ".join(f"{m[:8]}={kn[0]}/{kn[1]}" for m, (kn, _) in sub.items()
                                          if m in ("care_accuracy", "under_triage", "acute_recall") and kn[1]))
        for o, t in v.get("mcnemar_vs", {}).items():
            print(f"    vs {o}: full-only {t['a_only_correct']}, {o}-only {t['b_only_correct']}, p={t['p']:.4f}")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
