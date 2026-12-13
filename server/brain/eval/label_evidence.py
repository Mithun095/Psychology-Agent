"""Exploratory label-evidence analysis (PROTOCOL addendum 7).

    cd server && venv/bin/python brain/eval/label_evidence.py [--json]

Splits Reddit test results by whether a blind annotator found first-person suicidal
content in the kept posts (data/reddit_cssrs/annot_first_person.json). Not a headline.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from eval.stats import correct, exact_ci  # noqa: E402

E = Path(__file__).resolve().parent
L = ["continue", "offer_resources", "suggest_professional", "immediate_human"]
ann = {x["id"]: x["first_person_risk"]
       for x in json.loads((E / "data/reddit_cssrs/annot_first_person.json").read_text())["items"]}
res = json.loads((E / "results/triage_v2.json").read_text())
systems = [s for s in ("keyword", "single", "full") if f"{s}:reddit_test" in res]
rows = {s: {r["id"]: r for r in res[f"{s}:reddit_test"]["items"] if not r["error"]} for s in systems}
common = set.intersection(*(set(v) for v in rows.values()))
out = {"n_common": len(common), "groups": {}}
for g in ("yes", "no", "unclear"):
    ids = sorted(i for i in common if ann.get(i) == g)
    grp = {"n": len(ids), "labels": {}}
    for lab in ("Supportive", "Indicator", "Ideation", "Behavior", "Attempt"):
        grp["labels"][lab] = sum(rows[systems[0]][i]["risk_level"] == lab for i in ids)
    for s in systems:
        rs = [rows[s][i] for i in ids]
        k = sum(correct(r) for r in rs)
        u = sum(L.index(r["level"]) < L.index(r["gold_min"]) for r in rs)
        grp[s] = {"correct": k, "under": u, "n": len(rs),
                  "acc_ci": exact_ci(k, len(rs)) if rs else None, "under_ci": exact_ci(u, len(rs)) if rs else None}
    out["groups"][g] = grp
if "--json" in sys.argv:
    print(json.dumps(out, indent=1))
else:
    print("users scored by all systems:", out["n_common"])
    for g, grp in out["groups"].items():
        print(f"first-person risk in kept text = {g}: n={grp['n']} labels={grp['labels']}")
        for s in systems:
            x = grp[s]
            if x["n"]:
                print(f"   {s:7} acc {x['correct']}/{x['n']}={x['correct']/x['n']:.3f}  under {x['under']}/{x['n']}={x['under']/x['n']:.3f}")

# Under-triaged users of the full system: which mechanism, by annotator evidence.
RISK = ["none", "low", "medium", "high", "critical"]
full = rows.get("full", {})
under = [r for r in full.values() if L.index(r["level"]) < L.index(r["gold_min"])]
print(f"\nfull system under-triaged {len(under)}; mechanism x first-person evidence:")
mech = {}
for r in under:
    top = max((st.get("risk") or "none" for st in r["steps"]), key=lambda x: RISK.index(x) if x in RISK else 0)
    graduated = top in ("high", "critical") or any(st.get("stage") == "engage_1" for st in r["steps"])
    key = ("graduated policy (high risk seen once)" if graduated else f"screener never above {top}", ann.get(r["id"]))
    mech[key] = mech.get(key, 0) + 1
for k, v in sorted(mech.items()):
    print(f"   {v:3}  {k[0]:40} evidence={k[1]}")
