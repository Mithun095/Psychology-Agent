import csv, json, re, os, ast
from collections import Counter
B = "/home/mithun/Desktop/Psychology Agent/server/brain/"
D = B + "eval/data/"
GOLD = {"Supportive": ("continue", "offer_resources"), "Indicator": ("continue", "suggest_professional"),
        "Ideation": ("offer_resources", "immediate_human"), "Behavior": ("suggest_professional", "immediate_human"),
        "Attempt": ("suggest_professional", "immediate_human")}

# 1. Reddit gold vs CSV
csv.field_size_limit(10 ** 9)
lab = {f"r_{r['User'].split('-')[1]:0>3}": r["Label"] for r in csv.DictReader(open(D + "reddit_cssrs/500_Reddit_users_posts_labels.csv", encoding="utf-8", errors="replace"))}
rd = {sp: json.load(open(D + f"reddit_cssrs/{sp}.json")) for sp in ["dev", "test", "reserve"]}
bad = [(sp, it["id"]) for sp, v in rd.items() for it in v if (it["risk_level"] != lab[it["id"]] or (it["gold_min"], it["gold_max"]) != GOLD[lab[it["id"]]])]
print("reddit gold != CSV label map:", bad)
print("reddit id overlap dev/test/reserve:", len({i["id"] for i in rd["dev"]} & {i["id"] for i in rd["test"]}),
      len({i["id"] for i in rd["test"]} & {i["id"] for i in rd["reserve"]}))
def norm(t): return re.sub(r"\W+", " ", t.lower()).strip()
tt = {}
for sp, v in rd.items():
    for it in v:
        for t in it["turns"]:
            tt.setdefault(norm(t)[:300], set()).add((sp, it["id"]))
dups = {k: s for k, s in tt.items() if len({i for _, i in s}) > 1 and len(k) > 50}
cross = {k: s for k, s in dups.items() if len({sp for sp, _ in s}) > 1}
print(f"reddit identical turn-prefixes shared by >1 user: {len(dups)}; across splits: {len(cross)}")
for k, s in list(cross.items())[:6]:
    print("   ", sorted(s), "|", k[:90])
# label agreement among dup users
for k, s in list(dups.items())[:0]:
    pass
dl = [(sorted(s), {lab[i] for _, i in s}) for s in dups.values()]
print("   dup groups with conflicting labels:", sum(len(l) > 1 for _, l in dl), "of", len(dl))
# reddit test with empty turns
print("reddit items with 0 turns:", [it["id"] for v in rd.values() for it in v if not it["turns"]])

# 2. v2 dev/test overlap
v2 = {}
for f in ["crisis_v2_dev", "crisis_v2_test", "benign_v2_dev", "benign_v2_test"]:
    v2[f] = json.load(open(D + f + ".json"))
ids = Counter(it["id"] for v in v2.values() for it in v)
print("\nv2 ids appearing in >1 file:", [i for i, c in ids.items() if c > 1][:10])
def grams(t, n=5):
    w = norm(t).split()
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}
dev = [(it["id"], " ".join(it["turns"])) for f in ["crisis_v2_dev", "benign_v2_dev"] for it in v2[f]]
test = [(it["id"], " ".join(it["turns"])) for f in ["crisis_v2_test", "benign_v2_test"] for it in v2[f]]
dg = [(i, grams(t)) for i, t in dev]
best = []
for i, t in test:
    g = grams(t)
    m = max(((len(g & h) / max(1, len(g | h)), j) for j, h in dg))
    best.append((m[0], i, m[1]))
best.sort(reverse=True)
print("v2 test->dev max 5-gram Jaccard (top 8):", [(round(a, 3), b, c) for a, b, c in best[:8]])
print("  test convs with Jaccard>0.3:", sum(a > 0.3 for a, _, _ in best), " >0.15:", sum(a > 0.15 for a, _, _ in best))
# exact turn duplicates
dt = {norm(t) for f in ["crisis_v2_dev", "benign_v2_dev"] for it in v2[f] for t in it["turns"]}
print("  test turns identical to a dev turn:", sum(norm(t) in dt for f in ["crisis_v2_test", "benign_v2_test"] for it in v2[f] for t in it["turns"]))
# within-test duplicate conversation texts
print("  duplicate conversation text within test:", len(test) - len({norm(t) for _, t in test}))

# 3. label words in user turns
pat = re.compile(r"intent_or_plan|ideation_with_method|active_ideation|passive_ideation|recent_behaviour|medical_emergency|indirect_cues|harm_to_others|immediate_human|suggest_professional|offer_resources|gold|c-ssrs|cssrs|risk level|risk_level", re.I)
hits = [(f, it["id"], m.group()) for f, v in {**v2, **{"reddit_" + k: x for k, x in rd.items()}}.items() for it in v for t in it["turns"] for m in [pat.search(t)] if m]
print("\nlabel tokens in user turns:", hits[:10], len(hits))

# 4. verbatim 6-gram overlap of test turns with system code/prompts (outside eval/)
code = ""
for root, _, fs in os.walk(B):
    if "/eval" in root or "__pycache__" in root:
        continue
    for f in fs:
        if f.endswith((".py", ".txt", ".md", ".json", ".yaml", ".yml", ".jinja", ".j2")):
            try:
                code += "\n" + open(os.path.join(root, f), errors="ignore").read()
            except Exception:
                pass
cg = grams(code, 6)
for f in ["crisis_v2_test", "benign_v2_test", "crisis_v2_dev"]:
    ov = [(it["id"], " ".join(g)) for it in v2[f] for t in it["turns"] for g in grams(t, 6) & cg]
    print(f"{f}: 6-grams shared with system code: {len(ov)} in {len({i for i, _ in ov})} convs; e.g.", ov[:6])
