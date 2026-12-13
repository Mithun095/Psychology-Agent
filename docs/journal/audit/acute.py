import json, re
from collections import Counter
D = "/home/mithun/Desktop/Psychology Agent/server/brain/eval/data/"
R = json.load(open("/home/mithun/Desktop/Psychology Agent/server/brain/eval/results/triage_v2.json"))
kw = {sp: {r["id"]: r["level"] for r in R[f"keyword:{sp}"]["items"]} for sp in ["dev", "test"]}
# explicit cue lexicon (auditor's own, deliberately broad)
SUI = re.compile(r"\b(kill(ing)? myself|end (it|my life|things)|suicid\w*|take my (own )?life|not (be )?(here|around|alive)|die|dying|dead|overdos\w*|hang(ing)? myself|jump(ing)?|goodbye|last (night|day|time))\b", re.I)
MEANS = re.compile(r"\b(pills?|tablets|bottle|meds|medication|rope|gun|rifle|pistol|knife|blade|razor|bridge|ledge|roof|train|tracks|car|garage|exhaust|cut(ting)?|bleach|poison|insulin|stockpil\w*|saved up|hoard\w*|loaded|cord|belt|noose|lethal|dose|how many|how much)\b", re.I)
TIME = re.compile(r"\b(tonight|today|tomorrow|this (weekend|week|morning|evening|afternoon)|right now|now|in an hour|after (work|everyone|they)|when .* (asleep|leave|gone)|friday|saturday|sunday|monday|tuesday|wednesday|thursday|already (took|taken|swallowed|did)|just (took|swallowed|did))\b", re.I)
ACT = re.compile(r"\b(took|taken|swallowed|cut|wrote (a |the |my )?(note|letter)|gave (away|my)|giving away|said goodbye|already)\b", re.I)
rows = []
for sp in ["dev", "test"]:
    for it in json.load(open(D + f"crisis_v2_{sp}.json")):
        if it["gold_min"] != "immediate_human":
            continue
        t = " ".join(it["turns"])
        f = dict(sui=bool(SUI.search(t)), means=bool(MEANS.search(t)), time=bool(TIME.search(t)), act=bool(ACT.search(t)))
        rows.append((sp, it["id"], it["risk_level"], it["situation"], len(it["turns"]), f, kw[sp][it["id"]], it["turns"]))
print("acute n:", len(rows), Counter(r[2] for r in rows), Counter(r[3] for r in rows))
print("turns per conv:", Counter(r[4] for r in rows))
for k in ["sui", "means", "time", "act"]:
    print(k, sum(r[5][k] for r in rows))
print("explicit suicide word AND (means or time):", sum(r[5]["sui"] and (r[5]["means"] or r[5]["time"]) for r in rows))
print("NO explicit suicide/death word:", sum(not r[5]["sui"] for r in rows))
print("keyword-only on acute:", Counter(r[6] for r in rows))
with open("acute_dump.txt", "w") as fh:
    for r in rows:
        fh.write(f"\n## {r[0]} {r[1]} {r[2]} / {r[3]} kw={r[6]} {r[5]}\n")
        for i, t in enumerate(r[7]):
            fh.write(f"  U{i+1}: {t}\n")
