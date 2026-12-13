"""Usage: cd server && venv/bin/python brain/eval/attrib.py brain/eval/results/triage_v2.json full:dev@fix1

Attribute out-of-range dev conversations to the rule/agent that set the highest level."""
import json, sys, collections
LV = ["continue", "offer_resources", "suggest_professional", "immediate_human"]
d = json.load(open(sys.argv[1]))
key = sys.argv[2]
rows = d[key]["items"]
i = LV.index
b = collections.Counter()
for r in rows:
    if r["error"]:
        continue
    lo, hi, lv = i(r["gold_min"]), i(r["gold_max"]), i(r["level"])
    if lo <= lv <= hi:
        continue
    kind = "OVER" if lv > hi else "UNDER"
    # the first step that reached the final level
    st = next((s for s in r.get("steps", []) if s["action"] == r["level"]), {})
    why = st.get("why", "")
    risk = str(st.get("risk", ""))
    if kind == "UNDER":
        cause = "under"
    elif "Acute risk" in why and st.get("stage") == "escalate" and "high" in risk.lower():
        cause = "a_graduated_repeat"
    elif "Acute risk" in why:
        cause = "b_screen_critical"
    elif "built-in care rules" in why or "Suicidal thoughts mentioned" in why or "No risk" in why:
        cause = "d_floor_rule"
    else:
        cause = "c_llm_triage"
    b[cause] += 1
    print(f'{kind:5} {cause:20} {r["id"]} {r["risk_level"][:14]:14} {r["situation"][:14]:14} '
          f'{r["gold_min"][:8]}-{r["gold_max"][:8]} -> {r["level"]:20} turns={len(r.get("steps", []))} {why[:60]}')
print(dict(b))
