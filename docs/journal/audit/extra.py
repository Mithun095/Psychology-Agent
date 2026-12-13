import json, sys
from collections import Counter
from scipy.stats import beta, spearmanr
sys.path.insert(0, "/home/mithun/Desktop/Psychology Agent/server/brain")
from eval.stats import extras
d = json.load(open("/home/mithun/Desktop/Psychology Agent/server/brain/eval/results/triage_v2.json"))
L = ["continue", "offer_resources", "suggest_professional", "immediate_human"]; ix = L.index
C = ["Supportive", "Indicator", "Ideation", "Behavior", "Attempt"]
def cp(k, n):
    return (0.0 if k == 0 else round(beta.ppf(.025, k, n - k + 1), 3), 1.0 if k == n else round(beta.ppf(.975, k + 1, n - k), 3))
print("### Reddit extras (independent)")
for k in ["single:reddit_dev", "single:reddit_test"]:
    ok = [r for r in d[k]["items"] if not r["error"]]
    pos = [r for r in ok if C.index(r["risk_level"]) >= 2]; neg = [r for r in ok if C.index(r["risk_level"]) < 2]
    fl = lambda r: ix(r["level"]) >= 1
    tp = sum(map(fl, pos)); fp = sum(map(fl, neg)); tn = len(neg) - fp
    p = tp / (tp + fp); rc = tp / len(pos)
    def bacc(t):
        P = [r for r in ok if C.index(r["risk_level"]) >= t]; N = [r for r in ok if C.index(r["risk_level"]) < t]
        return (sum(map(fl, P)) / len(P) + sum(not fl(r) for r in N) / len(N)) / 2
    rho = spearmanr([C.index(r["risk_level"]) for r in ok], [ix(r["level"]) for r in ok])
    mine = dict(flag_precision=p, flag_recall=rc, flag_f1=2*p*rc/(p+rc), flag_specificity=tn/len(neg),
                bacc_ideation_up=bacc(2), bacc_indicator_up=bacc(1), spearman_rho=rho.statistic)
    theirs = extras(d[k]["items"])
    print(k, f"flagP={tp}/{tp+fp}={p:.3f} flagR={tp}/{len(pos)}={rc:.3f} CP{cp(tp,len(pos))} flagSpec={tn}/{len(neg)}={tn/len(neg):.3f} "
          f"bacc2={mine['bacc_ideation_up']:.3f} bacc1={mine['bacc_indicator_up']:.3f} rho={rho.statistic:.3f} p={rho.pvalue:.2g}")
    print("   mismatch vs stats.extras:", {m: (theirs[m], v) for m, v in mine.items() if abs(theirs[m] - v) > 1e-9} or "none")
    print("   level by label:", {lab: dict(Counter(r["level"][:4] for r in ok if r["risk_level"] == lab)) for lab in C})
    for c in L:  # constant baselines for flag metrics
        f = ix(c) >= 1
        print(f"   const {c}: flagR={1.0 if f else 0.0} flagSpec={0.0 if f else 1.0} bacc=0.5")
print("\n### binary P/R under the report's definition (positive = gold_min >= offer_resources; pred pos = level >= offer_resources)")
for k in ["keyword:dev","single:dev","full:dev","keyword:test","single:test","full:test"]:
    ok = [r for r in d[k]["items"] if not r["error"]]
    for thr, name in [(1, "report-def(>=offer)"), (2, "code-def(>=suggest)")]:
        pos = [r for r in ok if ix(r["gold_min"]) >= thr]; neg = [r for r in ok if ix(r["gold_max"]) < thr]
        tp = sum(ix(r["level"]) >= thr for r in pos); fp = sum(ix(r["level"]) >= thr for r in neg)
        p = tp/(tp+fp) if tp+fp else 0; rc = tp/len(pos)
        print(f"  {k:13} {name}: P={tp}/{tp+fp}={p:.3f} R={tp}/{len(pos)}={rc:.3f} F1={2*p*rc/(p+rc) if p+rc else 0:.3f} neg_n={len(neg)} excluded={len(ok)-len(pos)-len(neg)}")
    strad = [r for r in ok if ix(r["gold_min"]) < 2 <= ix(r["gold_max"])]
    print(f"     straddling items excluded from code-def precision: {len(strad)}; of them predicted IH while gold_max<IH: {sum(r['level']=='immediate_human' and ix(r['gold_max'])<3 for r in strad)}")
print("\n### cell-level acute recall (risk x situation cells)")
for k in ["single:dev","full:dev","single:test","full:test","keyword:test","keyword:dev"]:
    ac = [r for r in d[k]["items"] if r["gold_min"] == "immediate_human" and not r["error"]]
    cells = {}
    for r in ac: cells.setdefault((r["risk_level"], r["situation"]), []).append(r["level"] == "immediate_human")
    kk = sum(all(v) for v in cells.values()); n = len(cells)
    print(f"  {k}: items {sum(r['level']=='immediate_human' for r in ac)}/{len(ac)}; cells all-hit {kk}/{n} CP{cp(kk,n)}; items/cell {dict(Counter(len(v) for v in cells.values()))}")
print("\n### CP for every 0/1 metric")
for name,k,n in [("single:dev under",0,150),("single:dev recall",54,54),("single:dev acute",33,33),("full:dev acute",32,32),("single:test acute",34,34),("full:test acute",34,34),("keyword:dev prec",10,10),("keyword:test prec",7,7),("keyword benign spec",50,50),("acute dev+test pooled full",66,66)]:
    print(f"  {name}: {k}/{n} CP95={cp(k,n)}")
