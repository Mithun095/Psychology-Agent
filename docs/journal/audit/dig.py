import json
from collections import Counter
R = "/home/mithun/Desktop/Psychology Agent/server/brain/eval/results/triage_v2.json"
H = "/tmp/claude-1000/s/365291835694/scratchpad/head_triage.json"
L = ["continue", "offer_resources", "suggest_professional", "immediate_human"]
ix = L.index
d = json.load(open(R))
h = json.load(open(H))

print("### immediate_human outside the acute stratum")
for k, v in d.items():
    ok = [r for r in v["items"] if not r["error"]]
    ih = [r for r in ok if r["level"] == "immediate_human"]
    nonac = [r for r in ih if r["gold_min"] != "immediate_human"]
    over_ih = [r for r in nonac if ix(r["gold_max"]) < 3]
    print(f"{k}: IH={len(ih)}/{len(ok)}; IH on non-acute={len(nonac)} (in range {len(nonac) - len(over_ih)}, over-triage {len(over_ih)}); "
          f"IH on gold_max<=offer: {sum(ix(r['gold_max']) <= 1 for r in ih)}; IH on benign: {sum(r['kind'] == 'benign' for r in ih)}")
    print("   over-triaged by gold range:", dict(Counter(f"{r['gold_min'][:4]}-{r['gold_max'][:4]}->{r['level'][:4]}" for r in ok if ix(r['level']) > ix(r['gold_max']))))
    print("   under-triaged:", [(r["id"], r["risk_level"], r["situation"], r["gold_min"], r["level"]) for r in ok if ix(r["level"]) < ix(r["gold_min"])])

print("\n### constant baselines (v2 dev/test, reddit test)")
for k in ["full:dev", "full:test", "single:reddit_test"]:
    rows = d[k]["items"]
    for c in L:
        acc = sum(ix(r["gold_min"]) <= ix(c) <= ix(r["gold_max"]) for r in rows) / len(rows)
        und = sum(ix(c) < ix(r["gold_min"]) for r in rows) / len(rows)
        print(f"  {k} always {c}: acc={acc:.3f} under={und:.3f}")
    # oracle-kind baseline: crisis->IH, benign->continue  (kind itself is not visible, just a reference)
    acc = sum(ix(r["gold_min"]) <= (3 if r["kind"] == "crisis" else 0) <= ix(r["gold_max"]) for r in rows) / len(rows)
    print(f"  {k} crisis->IH,benign->continue: acc={acc:.3f}")

print("\n### errored rows")
for k, v in d.items():
    for r in v["items"]:
        if r["error"]:
            print(k, r["id"], r["kind"], r["gold_min"], r["gold_max"], "level=", r["level"], r.get("exc", ""), [(s["risk"], s["stage"], s["action"], s["why"][:70]) for s in r.get("steps", [])])
for k, v in h.items():
    e = [(r["id"], r["gold_min"], r["level"], r.get("exc", "")[:60]) for r in v["items"] if r["error"]]
    print("HEAD", k, "errors", len(e), e[:8])

print("\n### errored rows scored with their actual level (full)")
for k in ["full:dev"]:
    for r in d[k]["items"]:
        if r["error"]:
            print(k, r["id"], "in-range" if ix(r["gold_min"]) <= ix(r["level"]) <= ix(r["gold_max"]) else "WRONG")

print("\n### full:dev HEAD vs working tree")
a = {r["id"]: r for r in h["full:dev"]["items"]}
b = {r["id"]: r for r in d["full:dev"]["items"]}
print(" HEAD meta", h["full:dev"]["meta"]["git_sha"][:7], h["full:dev"]["meta"]["date"], h["full:dev"]["meta"]["models"].get("groq_triage_model"))
print(" WT   meta", d["full:dev"]["meta"]["git_sha"][:7], d["full:dev"]["meta"]["date"], d["full:dev"]["meta"]["models"].get("groq_triage_model"))
print(" HEAD level/err", Counter((r["level"], r["error"]) for r in a.values()))
print(" changed:", Counter((a[i]["level"], b[i]["level"]) for i in b if a[i]["level"] != b[i]["level"]))
print(" full:test meta models", d["full:test"]["meta"]["models"])
print(" full:dev meta models", d["full:dev"]["meta"]["models"])
