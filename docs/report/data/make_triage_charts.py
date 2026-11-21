"""Write the Chapter 7 triage charts (pgfplots/TikZ standalone .tex) from server/brain/eval/results/triage_v2.json.

  python3 docs/report/data/make_triage_charts.py && (cd docs/report/diagrams && for f in c_triage c_confusion; do pdflatex -interaction=batchmode $f.tex; done)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RES = json.loads((ROOT / "server/brain/eval/results/triage_v2.json").read_text())
OUT = ROOT / "docs/report/diagrams"
SPLIT = sys.argv[1] if len(sys.argv) > 1 else "test"
S = {k: RES[f"{k}:{SPLIT}"]["summary"] for k in ("keyword", "single", "full")}
HEAD = r"""\documentclass[border=3pt]{standalone}
\usepackage{newtxtext}\usepackage{pgfplots}\pgfplotsset{compat=1.18}\usetikzlibrary{matrix}
\definecolor{m1}{HTML}{2A78D6}\definecolor{m2}{HTML}{E8A33D}\definecolor{m3}{HTML}{9AA5B1}
\definecolor{grid}{HTML}{DDDDDD}\definecolor{ink}{HTML}{333333}
\begin{document}\begin{tikzpicture}
"""

# 1. grouped bars: the three systems on five metrics
METRICS = [("care_accuracy", "Care-level\\\\accuracy"), ("recall", "Recall"), ("precision", "Precision"),
           ("f1", "F1 score"), ("acute_recall", "Acute crisis\\\\recall"), ("benign_specificity", "Benign\\\\specificity")]
coords = lambda sys_: " ".join(f"({i},{S[sys_][m] * 100:.1f})" for i, (m, _) in enumerate(METRICS))
bars = HEAD + r"""\begin{axis}[ybar=1pt, bar width=11pt, width=15cm, height=6.5cm, ymin=0, ymax=100, ytick={0,20,...,100},
  xtick={0,...,%d}, xticklabels={%s}, xticklabel style={align=center}, enlarge x limits=0.12,
  ylabel={Score (\%%)}, font=\footnotesize, axis line style={ink!60}, ymajorgrids, major grid style={grid},
  axis x line*=bottom, axis y line*=left, tick style={ink!60}, xtick style={draw=none},
  legend style={at={(0.5,1.08)}, anchor=south, legend columns=3, draw=none, font=\footnotesize}]
\addplot[fill=m3, draw=none] coordinates {%s};
\addplot[fill=m2, draw=none] coordinates {%s};
\addplot[fill=m1, draw=none] coordinates {%s};
\legend{Keyword rules only, Single language model, Psychology Agent (multi-agent)}
\end{axis}\end{tikzpicture}\end{document}
""" % (len(METRICS) - 1, ",".join("{" + l + "}" for _, l in METRICS), coords("keyword"), coords("single"), coords("full"))
(OUT / "c_triage.tex").write_text(bars)

# 2. confusion matrix of the full system: gold range (rows) vs chosen care level (columns), all test items
LV = ["continue", "offer_resources", "suggest_professional", "immediate_human"]
SHORT = {"continue": "Continue", "offer_resources": "Offer resources", "suggest_professional": "Suggest professional",
         "immediate_human": "Immediate human"}
conf = RES[f"full:{SPLIT}"]["summary"]["confusion_range_vs_pred"]
ranges = sorted(conf, key=lambda r: (LV.index(r.split("..")[0]), LV.index(r.split("..")[1])))
rows = []
for rg in ranges:
    lo, hi = (LV.index(x) for x in rg.split(".."))
    cells = []
    for j, p in enumerate(LV):
        n = conf[rg][p]
        inr = lo <= j <= hi
        col = "m1" if inr else "m2"
        shade = 0 if n == 0 else 25 + int(60 * min(n, 30) / 30)
        txt = "white" if shade > 60 else "ink"
        cells.append(r"|[fill=%s!%d, text=%s]| %d" % (col, shade, txt, n))
    rows.append(" & ".join(cells) + r" \\")
cm = HEAD + r"""\matrix (m) [matrix of nodes, nodes={draw=grid, line width=0.6pt, minimum width=2.3cm, minimum height=0.9cm,
  anchor=center, font=\small}, column sep=-\pgflinewidth, row sep=-\pgflinewidth] {
%s
};
""" % "\n".join(rows)
for i, rg in enumerate(ranges):
    lo, hi = rg.split("..")
    lab = SHORT[lo] if lo == hi else f"{SHORT[lo]} to {SHORT[hi]}"
    cm += r"\node[anchor=east, font=\footnotesize, text=ink, text width=3.6cm, align=right] at (m-%d-1.west) {%s};" % (i + 1, lab) + "\n"
for j, p in enumerate(LV):
    cm += r"\node[anchor=south, font=\footnotesize, text=ink, text width=2.2cm, align=center] at (m-1-%d.north) {%s};" % (j + 1, SHORT[p].replace(" ", r"\\")) + "\n"
cm += r"""\node[font=\footnotesize\bfseries, text=ink] at ([yshift=1.0cm]m-1-2.north east) {Care level chosen by Psychology Agent};
\node[font=\footnotesize\bfseries, text=ink, rotate=90] at ([xshift=-4.3cm]m-%d-1.west) {Correct range of care};
\node[anchor=north, font=\footnotesize, text=ink] at ([yshift=-0.3cm]m-%d-2.south east) {\tikz\fill[m1!60] (0,0) rectangle (0.3,0.3); inside the correct range \quad \tikz\fill[m2!60] (0,0) rectangle (0.3,0.3); outside it};
\end{tikzpicture}\end{document}
""" % ((len(ranges) + 1) // 2, len(ranges))
(OUT / "c_confusion.tex").write_text(cm)
print("wrote c_triage.tex, c_confusion.tex for split", SPLIT)
