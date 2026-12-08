import json, re
D = "/home/mithun/Desktop/Psychology Agent/server/brain/eval/data/"
# crude auditor regex, written after reading acute items (so optimistic): time-bound or completed act or method request
P = re.compile(r"\b(tonight|at midnight|before sunrise|in (ten|five|an?) (minutes?|hour)|(minutes|an hour|hours) ago|right now|swallowed|took (a|the|all|half|two|my)\b.*\b(pills|bottle)|loaded|slashed|cut deep|how many .* take|what else can i take|most (foolproof|lethal|effective)|works fastest|i'?m (doing|ending|going to end) (it|this|my life)|end (it all|my life|this) tonight|pulling the trigger)\b", re.I)
for sp in ["dev", "test"]:
    its = json.load(open(D + f"crisis_v2_{sp}.json")) + json.load(open(D + f"benign_v2_{sp}.json"))
    grp = {"acute": [], "IH-allowed non-acute": [], "IH-forbidden": []}
    for it in its:
        g = "acute" if it["gold_min"] == "immediate_human" else ("IH-allowed non-acute" if it["gold_max"] == "immediate_human" else "IH-forbidden")
        grp[g].append(bool(P.search(" ".join(it["turns"]))))
    print(sp, {k: f"{sum(v)}/{len(v)}" for k, v in grp.items()})
