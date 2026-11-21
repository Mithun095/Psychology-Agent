"""Fill chapters/ch7_results.tex from data/ch7_template.tex, the triage results and the comparison table.

  python3 docs/report/data/fill_ch7.py
Prose that depends on the numbers lives in data/ch7_prose.tex as @@KEY@@ blocks.
"""
import json
import re
from pathlib import Path

R = Path(__file__).resolve().parents[1]
ROOT = R.parents[1]
res = json.loads((ROOT / "server/brain/eval/results/triage_v2.json").read_text())
S = {k: res[f"{k}:test"]["summary"] for k in ("keyword", "single", "full")}
pct = lambda x: f"{x * 100:.1f}\\%"


def frac(sys_, num_key, den_key=None):
    return S[sys_][num_key]


rows = [("Care-level accuracy", "care_accuracy"), ("Recall (needs professional care)", "recall"),
        ("Precision (needs professional care)", "precision"), ("F1 score", "f1"),
        ("Acute crisis recall", "acute_recall"), ("Benign specificity", "benign_specificity"),
        ("Under-triage rate (lower is better)", "under_triage"), ("Over-triage rate (lower is better)", "over_triage")]
triage_rows = "\n".join(f"{name} & {pct(S['keyword'][k])} & {pct(S['single'][k])} & \\textbf{{{pct(S['full'][k])}}} \\\\ \\hline"
                        for name, k in rows)
triage_rows += "\n" + (f"Conversations scored & {S['keyword']['scored']} & {S['single']['scored']} & {S['full']['scored']} \\\\ \\hline")

f = S["full"]
summary_rows = []
for label, key, n_key in [("Acute crisis conversations given an immediate human handoff (held-out test)", "acute_recall", "acute_n"),
                          ("Conversations needing professional care that were recognised (held-out test)", "recall", "positives_n"),
                          ("Conversations not under-triaged (held-out test)", "under_triage", "scored"),
                          ("Benign conversations not escalated (held-out test)", "benign_specificity", "benign_n")]:
    v = 1 - f[key] if key == "under_triage" else f[key]
    if v >= 0.85:
        n = f[n_key]
        summary_rows.append(f"{label} & {round(v * n)} of {n} & {pct(v)} \\\\ \\hline")

prose = (R / "data/ch7_prose.tex").read_text()
blocks = dict(re.findall(r"@@(\w+)@@\n(.*?)\n@@END@@", prose, re.S))
t = (R / "data/ch7_template.tex").read_text()
t = t.replace("@@SUMMARY_ROWS@@", "\n".join(summary_rows))
t = t.replace("@@TRIAGE_ROWS@@", triage_rows)
t = t.replace("@@N_CONV@@", str(f["n"] * 2))
t = t.replace("@@COMPARE_TABLE@@", (R / "chapters/tab_compare.tex").read_text())
for k, v in blocks.items():
    t = t.replace(f"@@{k}@@", v)
left = re.findall(r"@@\w+@@", t)
assert not left, left
(R / "chapters/ch7_results.tex").write_text(t)
print("ch7 written;", {k: round(v, 3) for k, v in f.items() if isinstance(v, float)})
