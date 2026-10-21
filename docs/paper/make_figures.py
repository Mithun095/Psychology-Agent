"""Render the paper's result charts (pgfplots) from the measured benchmark JSON.

  python3 docs/paper/make_figures.py

Reads server/brain/eval/results/{paper_bench,paper_e2e,paper_ctrs}.json and writes
docs/paper/figures/fig_*.tex, compiled to PDF by build.sh. Stdlib only.
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "server/brain/eval/results"
FIG = Path(__file__).resolve().parent / "figures"

HEAD = r"""\documentclass[border=3pt]{standalone}
\usepackage{newtxtext}\usepackage{pgfplots}\pgfplotsset{compat=1.18}
\definecolor{s1}{HTML}{2A78D6}\definecolor{s2}{HTML}{EB6834}\definecolor{s3}{HTML}{1BAF7A}
\definecolor{grid}{HTML}{DDDDDD}\definecolor{ink}{HTML}{333333}
\pgfplotsset{every axis/.append style={font=\footnotesize, axis line style={ink!60}, tick style={ink!60},
  major grid style={grid}, ymajorgrids=false, xmajorgrids=true, axis x line*=bottom, axis y line*=left}}
\begin{document}\begin{tikzpicture}
"""
FOOT = "\\end{tikzpicture}\\end{document}\n"


def load(name):
    p = RES / name
    return json.loads(p.read_text()) if p.exists() else {}


def hbar(name, rows, xlabel, color="s1", fmt="{:.0f}", width="8.4cm", xmax=None):
    """Horizontal bars with error whiskers and printed values. rows: (label, mean, sd, color?)."""
    labels = ",".join("{%s}" % r[0] for r in rows)
    coords = "\n".join(
        "\\addplot[fill=%s, draw=none, bar width=8pt, error bars/.cd, x dir=both, x explicit, error bar style={ink}] "
        "coordinates {(%s,{%s}) +- (%s,0)};" % ((r[3] if len(r) > 3 else color), r[1], r[0], r[2] or 0)
        for r in rows)
    labels_nodes = "\n".join(
        "\\node[anchor=west, font=\\scriptsize, text=ink] at (axis cs:%s,{%s}) {%s};"
        % (r[1] + (r[2] or 0), r[0], fmt.format(r[1])) for r in rows)
    body = (r"\begin{axis}[xbar, bar shift=0pt, width=%s, height=%.1fcm, symbolic y coords={%s}, "
            r"ytick={%s}, y dir=reverse, xmin=0, %s xlabel={%s}, enlarge y limits=0.12, %s"
            r"yticklabel style={align=right}]" % (width, 0.62 * len(rows) + 1.3, labels, labels,
                                                    f"xmax={xmax}," if xmax else "", xlabel,
                                                    "" if xmax else "enlarge x limits={upper, value=0.18}, ")
            + "\n" + coords + "\n" + labels_nodes + "\n\\end{axis}\n")
    (FIG / f"{name}.tex").write_text(HEAD + body + FOOT)


def grouped(name, cats, a, b, la, lb, ylabel):
    """Two-series grouped vertical bars (baseline vs optimised) with values printed."""
    sym = ",".join("{%s}" % c for c in cats)
    def series(vals, col, shift):
        if not any(sd for _, sd in vals):
            return ("\\addplot[fill=%s, draw=none, bar width=14pt, bar shift=%dpt] coordinates {%s};" % (
                col, shift, " ".join("({%s},%s)" % (c, m) for c, (m, _) in zip(cats, vals))))
        return ("\\addplot[fill=%s, draw=none, bar width=14pt, bar shift=%dpt, error bars/.cd, y dir=both, y explicit, "
                "error bar style={ink}] coordinates {%s};" % (
                    col, shift, " ".join("({%s},%s) +- (0,%s)" % (c, m, s) for c, (m, s) in zip(cats, vals))))
    nodes = "\n".join("\\node[anchor=south, font=\\scriptsize, text=ink] at ([xshift=%dpt]axis cs:{%s},%s) {%.2f s};"
                      % (sh, c, m + s, m) for vals, sh in ((a, -8), (b, 8)) for c, (m, s) in zip(cats, vals))
    body = (r"\begin{axis}[ybar, width=8.4cm, height=5.2cm, symbolic x coords={%s}, xtick=data, ymin=0, "
            r"ylabel={%s}, enlarge x limits=0.35, enlarge y limits={upper, value=0.25}, xmajorgrids=false, "
            r"ymajorgrids=true, legend style={draw=none, font=\scriptsize, at={(0.5,1.02)}, anchor=south, legend columns=2}, "
            r"xticklabel style={align=center}]" % (sym, ylabel)
            + "\n" + series(a, "s2", -8) + "\n" + series(b, "s1", 8)
            + "\n\\legend{%s, %s}\n" % (la, lb) + nodes + "\n\\end{axis}\n")
    (FIG / f"{name}.tex").write_text(HEAD + body + FOOT)


def main():
    bench, e2e, ctrs = load("paper_bench.json"), load("paper_e2e.json"), load("paper_ctrs.json")
    made = []
    # Per-agent latency, coloured by module (Module 1 blue, 2 orange, 3 green).
    pa = (bench.get("per_agent") or {}).get("agent_ms") or {}
    if pa:
        order = [("safety", "Safety screener", "s1"), ("signals", "Signals analyser", "s1"),
                 ("guardrail", "Scope guardrail", "s1"), ("triage", "Triage agent", "s2"),
                 ("composer", "Response composer", "s3"), ("critic", "Reply critic", "s3")]
        rows = [(lab, pa[k]["mean"], pa[k]["sd"], col) for k, lab, col in order if k in pa]
        hbar("fig_agent_latency", rows, "Latency per call (ms)")
        made.append("fig_agent_latency")
    # Baseline vs optimised: analysis stage and greeting turns.
    par, fp = bench.get("parallel"), bench.get("fast_path")
    if par and fp:
        # Medians: one full-pipeline greeting hit a 24.7 s provider retry, which would
        # dominate a mean; the outlier is reported in the text, not hidden.
        grouped("fig_optimisation", ["Analysis stage", "Greeting turn"],
                [(par["sequential_s"]["p50"], 0), (fp["full_pipeline_s"]["p50"], 0)],
                [(par["parallel_s"]["p50"], 0), (fp["fast_path_s"]["p50"], 0)],
                "Sequential or full pipeline", "Parallel or fast path", "Median latency (s)")
        made.append("fig_optimisation")
    # End-to-end latency by turn type over the live WebSocket.
    t = e2e.get("turns") or {}
    if t:
        names = [("greeting", "Greeting"), ("venting", "Everyday distress"), ("follow_up", "Follow up"),
                 ("ideation_first", "First ideation mention"), ("imminent", "Imminent risk")]
        rows = [(lab, t[k]["latency_s"]["mean"], t[k]["latency_s"]["sd"]) for k, lab in names if k in t]
        hbar("fig_e2e_latency", rows, "End-to-end reply latency (s)", fmt="{:.2f} s")
        made.append("fig_e2e_latency")
    # CTRS per dimension (mean across scored sessions).
    dims = ctrs.get("dimension_mean") or {}
    if dims:
        rows = [(k.replace("_", " ").capitalize().replace("Cbt", "CBT"), v, ctrs.get("dimension_sd", {}).get(k, 0)) for k, v in dims.items()]
        hbar("fig_ctrs", rows, "CTRS score (0 to 6)", color="s3", fmt="{:.1f}", xmax=6)
        made.append("fig_ctrs")
    for n in made:
        subprocess.run(["pdflatex", "-interaction=nonstopmode", f"{n}.tex"], cwd=FIG, capture_output=True)
        print("figure:", n, "ok" if (FIG / f"{n}.pdf").exists() else "FAILED")


if __name__ == "__main__":
    main()
