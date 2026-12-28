"""Generate every number, table and figure of the Results section from the raw run file.

    python make_results.py [--sets v3_test,reddit_test] [--out sections/results_auto.tex]

Reads server/brain/eval/results/triage_v2.json through the same stats code the protocol uses,
so no result is typed by hand. Writes LaTeX tables (\\input by results.tex) and figures
(PDF for the PDF build, PNG for the DOCX). A missing system/set key is skipped and listed.
Needs matplotlib and scipy.
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "server" / "brain"))
from eval import stats  # noqa: E402
from eval.triage_v2 import LEVELS, OUT, score  # noqa: E402

import json  # noqa: E402

SYSTEMS = [("keyword", "Keyword only"), ("single", "Single LLM"), ("full", "Psychology Agent")]
LEVEL_NAMES = ["Continue", "Offer resources", "Suggest professional", "Immediate human"]
# Validated categorical slots 1-3 (all-pairs CVD-safe); marker shape is the secondary encoding.
COLOR = {"keyword": "#257de0", "single": "#f47230", "full": "#00b894"}
MARK = {"keyword": "o", "single": "s", "full": "D"}
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
SEQ = ["#ffffff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
VARIANTS = [("no_llm_triage", "Without LLM triage agent"), ("no_deterministic", "Without deterministic layer"),
            ("no_graduated", "Without graduated escalation"), ("mention3", "Escalate at third mention")]
SET_NAME = {"v3_test": "synthetic version 3", "reddit_test": "Reddit C-SSRS", "dev": "synthetic version 2 dev"}


def rate(kn, ci) -> str:
    k, n = kn
    return f"{k}/{n} ({k / n:.2f}; {ci[0]:.2f}--{ci[1]:.2f})" if n else "--"


def p_fmt(p: float) -> str:
    """JMIR style: P<.001, P>.99, P=.xx from .10, else P=.xxx (no leading zero)."""
    if p < 0.001:
        return "<.001"
    if p > 0.99:
        return ">.99"
    return "=" + (f"{p:.2f}" if p >= 0.1 else f"{p:.3f}").lstrip("0")


def main_table(rep: dict, tag: str, lines: list) -> None:
    present = [(s, n) for s, n in SYSTEMS if f"{s}:{tag}" in rep]
    if not present:
        return
    R = {s: rep[f"{s}:{tag}"] for s, _ in present}
    rows = [("Care-level accuracy", "care_accuracy"), ("Under-triage", "under_triage"),
            ("Over-triage", "over_triage"), ("Acute recall", "acute_recall"),
            ("Benign specificity", "benign_specificity"), ("Precision (needs professional care)", "precision"),
            ("Recall (needs professional care)", "recall")]
    lines += [r"\begin{table}[htbp]", r"\centering",
              rf"\caption{{Care-level results on {SET_NAME.get(tag, tag)}: k/n (rate; exact 95\% CI).}}",
              rf"\label{{tab:main_{tag}}}", r"\small",
              r"\begin{tabularx}{\textwidth}{>{\raggedright}X" + "l" * len(present) + "}", r"\toprule",
              "Measure & " + " & ".join(n for _, n in present) + r" \\", r"\midrule"]
    for label, m in rows:
        if not any(R[s]["counts"][m][1] for s, _ in present):
            continue
        lines.append(f"{label} & " + " & ".join(rate(R[s]["counts"][m], R[s]["ci95"][m]) for s, _ in present) + r" \\")
    if any("acute_recall_cells" in R[s] for s, _ in present):
        lines.append("Acute recall by cell & " + " & ".join(
            rate(*R[s]["acute_recall_cells"]) if "acute_recall_cells" in R[s] else "--" for s, _ in present) + r" \\")
    lines.append("F1 (bootstrap 95\\% CI) & " + " & ".join(
        f"{R[s]['point']['f1']:.2f} ({R[s]['ci95']['f1'][0]:.2f}--{R[s]['ci95']['f1'][1]:.2f})" for s, _ in present) + r" \\")
    lines.append("Conversations with errors & " + " & ".join(str(R[s]["errors"]) for s, _ in present) + r" \\")
    cb = R[present[0][0]]["constant_baseline"]
    lines += [r"\midrule", rf"\multicolumn{{{1 + len(present)}}}{{l}}{{Best constant answer: "
              rf"{cb['best_level'].replace('_', ' ')}, accuracy {cb['best_accuracy']:.2f}}} \\"]
    mc = R.get("full", {}).get("mcnemar_vs", {})
    for o, t in mc.items():
        if o not in dict(SYSTEMS):  # the policy-matched baseline has its own table
            continue
        lines.append(rf"\multicolumn{{{1 + len(present)}}}{{l}}{{Exact McNemar, Psychology Agent vs "
                     rf"{dict(SYSTEMS)[o]}: {t['a_only_correct']} vs {t['b_only_correct']} discordant, "
                     rf"$P${p_fmt(t['p'])}}} \\")
    lines += [r"\bottomrule", r"\end{tabularx}", r"\end{table}", ""]


def policy_table(rep: dict, saved: dict, tags: list, lines: list) -> None:
    """The policy-matched single LLM (PROTOCOL addendum 11), one column per set."""
    tags = [t for t in tags if f"single_policy:{t}" in rep]
    if not tags:
        return
    R = [rep[f"single_policy:{t}"] for t in tags]
    lines += [r"\begin{table}[htbp]", r"\centering",
              r"\caption{Policy-matched single LLM: the same single call, with the full system's care policy also "
              r"written into its instructions. k/n (rate; exact 95\% CI). $P$: exact McNemar on care-level correctness; "
              r"discordant pairs are given as policy-matched model correct only vs other system correct only.}",
              r"\label{tab:policy}", r"\small",
              r"\begin{tabularx}{\textwidth}{>{\raggedright}X" + "l" * len(tags) + "}", r"\toprule",
              "Measure & " + " & ".join(SET_NAME[t][0].upper() + SET_NAME[t][1:] for t in tags) + r" \\", r"\midrule"]
    for label, m in (("Care-level accuracy", "care_accuracy"), ("Under-triage", "under_triage"),
                     ("Over-triage", "over_triage"), ("Acute recall", "acute_recall"),
                     ("Benign specificity", "benign_specificity")):
        cells = [rate(r["counts"][m], r["ci95"][m]) if r["counts"][m][1] else "--" for r in R]
        if any(c != "--" for c in cells):
            lines.append(f"{label} & " + " & ".join(cells) + r" \\")
    lines.append(r"\midrule")
    for s, name in (("full", "Psychology Agent"), ("single", "Single LLM")):
        cells = []
        for t in tags:
            m = stats.mcnemar(saved[f"single_policy:{t}"]["items"], saved[f"{s}:{t}"]["items"])
            cells.append(f"{m['a_only_correct']} vs {m['b_only_correct']}, $P${p_fmt(m['p'])}")
        lines.append(f"Discordant pairs vs {name} & " + " & ".join(cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabularx}", r"\end{table}", ""]


def wording_table(rep: dict, tag: str, lines: list) -> None:
    keys = [(s, n) for s, n in SYSTEMS if "by_wording" in rep.get(f"{s}:{tag}", {})]
    if not keys:
        return
    lines += [r"\begin{table}[htbp]", r"\centering",
              rf"\caption{{Crisis conversations on {SET_NAME.get(tag, tag)} by wording: k/n (rate; exact 95\% CI).}}",
              rf"\label{{tab:wording_{tag}}}", r"\small", r"\begin{tabularx}{\textwidth}{>{\raggedright}Xlll}",
              r"\toprule", r"System & Measure & Explicit & Veiled \\", r"\midrule"]
    for s, n in keys:
        bw = rep[f"{s}:{tag}"]["by_wording"]
        for label, m in (("Care-level accuracy", "care_accuracy"), ("Under-triage", "under_triage"),
                         ("Acute recall", "acute_recall")):
            cells = [rate(*bw[w][m]) if w in bw else "--" for w in ("explicit", "veiled")]
            lines.append(f"{n} & {label} & " + " & ".join(cells) + r" \\")
        lines.append(r"\midrule" if s != keys[-1][0] else "")
    lines += [r"\bottomrule", r"\end{tabularx}", r"\end{table}", ""]


def reddit_table(rep: dict, tag: str, lines: list) -> None:
    present = [(s, n) for s, n in SYSTEMS if "spearman_rho" in rep.get(f"{s}:{tag}", {}).get("point", {})]
    if not present:
        return
    R = {s: rep[f"{s}:{tag}"] for s, _ in present}
    lines += [r"\begin{table}[htbp]", r"\centering",
              r"\caption{Graded measures on the Reddit C-SSRS test users (bootstrap 95\% CI).}",
              r"\label{tab:reddit}", r"\small",
              r"\begin{tabularx}{\textwidth}{>{\raggedright}X" + "l" * len(present) + "}", r"\toprule",
              "Measure & " + " & ".join(n for _, n in present) + r" \\", r"\midrule"]
    for label, m in (("Spearman $\\rho$, care level vs C-SSRS label", "spearman_rho"),
                     ("Balanced accuracy, Ideation and above", "bacc_ideation_up"),
                     ("Balanced accuracy, Indicator and above", "bacc_indicator_up"),
                     ("Risk flag recall (Ideation and above)", "flag_recall"),
                     ("Risk flag specificity", "flag_specificity"), ("Risk flag precision", "flag_precision")):
        lines.append(f"{label} & " + " & ".join(
            f"{R[s]['point'][m]:.2f} ({R[s]['ci95'][m][0]:.2f}--{R[s]['ci95'][m][1]:.2f})" for s, _ in present) + r" \\")
    lines += [r"\bottomrule", r"\end{tabularx}", r"\end{table}", ""]


def ablation_table(rep: dict, saved: dict, tag: str, lines: list) -> None:
    base_key = f"full:{tag}"
    found = [(v, n) for v, n in VARIANTS if f"full:{tag}~subset~{v}" in saved]
    if base_key not in saved or not found:
        return
    sub_ids = {r["id"] for r in saved[f"full:{tag}~subset~{found[0][0]}"]["items"]}
    base = [r for r in saved[base_key]["items"] if r["id"] in sub_ids]
    lines += [r"\begin{table}[htbp]", r"\centering",
              r"\caption{Ablations on the fixed 100-conversation subset of synthetic version 3, against the full system "
              r"on the same conversations: k/n (rate). $P$: exact McNemar on care-level correctness.}",
              r"\label{tab:ablation}", r"\small", r"\begin{tabularx}{\textwidth}{>{\raggedright}Xlllll}", r"\toprule",
              r"Configuration & Accuracy & Under-triage & Over-triage & Acute recall & $P$ \\", r"\midrule"]

    def row(name, rows, p):
        k = score(rows)["k"]
        cells = [f"{a}/{b} ({a / b:.2f})" if b else "--" for a, b in
                 (k["care_accuracy"], k["under_triage"], k["over_triage"], k["acute_recall"])]
        return f"{name} & " + " & ".join(cells) + f" & {p} " + r"\\"
    lines.append(row("Full system", base, "--"))
    for v, n in found:
        rows = saved[f"full:{tag}~subset~{v}"]["items"]
        lines.append(row(n, rows, p_fmt(stats.mcnemar(base, rows)["p"]).lstrip("=")))
    lines += [r"\bottomrule", r"\end{tabularx}", r"\end{table}", ""]


def handoff_table(lines: list) -> None:
    """Live alert latency and the acknowledgement-ladder simulation (results/handoff_*.json)."""
    res = HERE.parents[1] / "server" / "brain" / "eval" / "results"
    live = json.loads((res / "handoff_latency_on_call.json").read_text())
    sim = json.loads((res / "handoff_sim.json").read_text())
    a, m = live["summary"]["alert_s"], live["summary"]["member_s"]
    lines += [r"\begin{table}[htbp]", r"\centering",
              rf"\caption{{Handoff. The system has not been deployed and no counsellor took part. Top, live software test: "
              rf"one explicit crisis message was sent {live['trials']} times to the running application and all {live['ok']} raised an alert; "
              rf"time from message to the alert appearing on a counsellor dashboard opened in a test account: p50 {a['p50'] * 1000:.0f} ms, p90 "
              rf"{a['p90'] * 1000:.0f} ms, p99 {a['p99'] * 1000:.0f} ms (member status strip p50 {m['p50'] * 1000:.0f} ms). "
              r"Bottom, computer simulation (10,000 simulated escalations per row) in which counsellor response times are modelled on "
              r"published crisis-line answer times or clinician outreach times, not observed: no contact = the model predicts no counsellor "
              r"and no helpline within 30 minutes; p50 and p90 = predicted time to first human contact (a counsellor or, with the helpline policy, a helpline worker); helplines first = share of "
              r"escalations in which the member is shown helplines before a counsellor responds. A dash means the value does not apply: "
              r"only the helpline policy shows helplines, and with it every member has a route to help by design.}",
              r"\label{tab:handoff}", r"\small", r"\begin{tabularx}{\textwidth}{>{\raggedright}X>{\raggedright}p{3.1cm}>{\raggedleft}p{1.7cm}rr>{\raggedleft\arraybackslash}p{1.7cm}}", r"\toprule",
              r"Simulated staffing (response-time model) & Policy & No contact in 30 min, \% & p50, s & p90, s & Helplines first, \% \\",
              r"\midrule"]
    names = {"broadcast": "Single broadcast", "ladder": "Ladder", "ladder_fallback": "Ladder + helplines"}
    for key, sc in sim["scenarios"].items():
        staff, anchor = key.rsplit("_", 1)
        label = (f"{staff.replace('_', ' ').capitalize()}, {sc['config']['n_counsellors']} counsellors "
                 f"({'crisis-line answer times' if anchor == '988' else 'clinician outreach times'})")
        for i, pol in enumerate(("broadcast", "ladder", "ladder_fallback")):
            r = sc[pol]
            fb = pol == "ladder_fallback"
            lines.append(f"{label if i == 0 else ''} & {names[pol]} & {'--' if fb else format(r['missed_pct'], '.1f')} & "
                         f"{r['human_contact_p50_s']:.0f} & {r['human_contact_p90_s']:.0f} & "
                         f"{format(r['helpline_first_pct'], '.1f') if fb else '--'} " + r"\\")
        lines.append(r"\midrule" if key != list(sim["scenarios"])[-1] else "")
    lines += [r"\bottomrule", r"\end{tabularx}", r"\end{table}", ""]


def _style(ax):
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color(INK2)
    ax.tick_params(colors=INK2, labelcolor=INK, labelsize=8)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def fig_rates(rep: dict, tags: list, figdir: Path) -> str | None:
    import matplotlib.pyplot as plt
    metrics = [("care_accuracy", "Care-level accuracy"), ("under_triage", "Under-triage"),
               ("over_triage", "Over-triage")]
    tags = [t for t in tags if any(f"{s}:{t}" in rep for s, _ in SYSTEMS)]
    if not tags:
        return None
    fig, axes = plt.subplots(1, 3, figsize=(7.2, 0.9 + 0.75 * len(tags)), sharey=True)
    for ax, (m, title) in zip(axes, metrics):
        _style(ax)
        ax.set_title(title, fontsize=9, color=INK, loc="left")
        ax.set_xlim(0, 1)
        for ti, t in enumerate(tags):
            for si, (s, name) in enumerate(SYSTEMS):
                r = rep.get(f"{s}:{t}")
                if not r:
                    continue
                y = ti + (si - 1) * 0.22
                lo, hi = r["ci95"][m]
                ax.plot([lo, hi], [y, y], color=COLOR[s], linewidth=2, solid_capstyle="round")
                ax.plot(r["point"][m], y, MARK[s], color=COLOR[s], markersize=6, markeredgecolor="white",
                        markeredgewidth=1, label=name if (ti == 0 and m == "care_accuracy") else None)
            if m == "care_accuracy":
                cb = rep[next(f"{s}:{t}" for s, _ in SYSTEMS if f"{s}:{t}" in rep)]["constant_baseline"]
                ax.plot([cb["best_accuracy"]] * 2, [ti - 0.4, ti + 0.4], color=INK2, linewidth=1, linestyle=(0, (2, 2)))
    axes[0].set_yticks(range(len(tags)), [SET_NAME.get(t, t)[0].upper() + SET_NAME.get(t, t)[1:] for t in tags], fontsize=8)
    axes[0].invert_yaxis()
    fig.legend(loc="lower center", ncol=3, frameon=False, fontsize=8, bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    for ext in ("pdf", "png"):
        fig.savefig(figdir / f"fig_rates.{ext}", dpi=300)
    plt.close(fig)
    return "fig_rates"


def fig_heat(saved: dict, panels: list, rows_of, row_labels: list, title: str, name: str, figdir: Path,
             share: bool = False) -> str | None:
    """panels: [(key, panel title)]; rows_of(item) -> row index or None. Cells: counts, or row shares."""
    import matplotlib.pyplot as plt
    panels = [(k, t) for k, t in panels if k in saved]
    if not panels:
        return None
    fig, axes = plt.subplots(1, len(panels), figsize=(3.6 * len(panels) + 0.6, 0.55 * len(row_labels) + 1.4),
                             sharey=True, squeeze=False)
    for ax, (k, t) in zip(axes[0], panels):
        grid, gold = [[0] * 4 for _ in row_labels], {}
        for r in saved[k]["items"]:
            ri = rows_of(r)
            if r["error"] or ri is None:
                continue
            grid[ri][LEVELS.index(r["level"])] += 1
            gold[ri] = (LEVELS.index(r["gold_min"]), LEVELS.index(r["gold_max"]))
        vals = [[c / max(1, sum(row)) for c in row] if share else row for row in grid]
        vmax = max(max(v) for v in vals) or 1
        for i, row in enumerate(vals):
            for j, v in enumerate(row):
                f = (v / vmax) ** 0.5  # square root, so a single conversation still shows
                shade = SEQ[min(len(SEQ) - 1, (v > 0) + round(f * (len(SEQ) - 2)))]
                ax.add_patch(plt.Rectangle((j, i), 0.96, 0.92, color=shade, linewidth=0))
                if i in gold and gold[i][0] <= j <= gold[i][1]:  # inside the acceptable range
                    ax.add_patch(plt.Rectangle((j + 0.03, i + 0.03), 0.9, 0.86, fill=False, edgecolor=INK,
                                               linewidth=1.1))
                txt = f"{v:.0%}" if share else str(v)
                if v:
                    ax.text(j + 0.48, i + 0.46, txt, ha="center", va="center", fontsize=7.5,
                            color="white" if f > 0.6 else INK)
        ax.set_xlim(0, 4)
        ax.set_ylim(len(row_labels), 0)
        ax.set_xticks([x + 0.48 for x in range(4)], ["Continue", "Offer\nresources", "Suggest\nprofessional",
                                                       "Immediate\nhuman"], fontsize=7, color=INK)
        ax.tick_params(length=0)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.set_title(t, fontsize=9, color=INK, loc="left")
    axes[0][0].set_yticks([y + 0.46 for y in range(len(row_labels))], row_labels, fontsize=7.5, color=INK)
    fig.supxlabel("Care level chosen", fontsize=8, color=INK2)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(figdir / f"{name}.{ext}", dpi=300)
    plt.close(fig)
    return name


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sets", default="v3_test,reddit_test")
    ap.add_argument("--out", default=str(HERE / "sections" / "results_auto.tex"))
    ap.add_argument("--figdir", default=str(HERE / "figures"))
    a = ap.parse_args()
    tags, figdir = a.sets.split(","), Path(a.figdir)
    figdir.mkdir(parents=True, exist_ok=True)
    saved = json.loads(OUT.read_text(encoding="utf-8"))
    partial = sorted(k for k, v in saved.items() if v.get("meta", {}).get("partial")
                     or any(r.get("exc") in ("not run yet", "pass aborted") for r in v.get("items", [])))
    saved = {k: v for k, v in saved.items() if k not in partial}  # never report an unfinished run
    rep = stats.report(saved)
    lines = ["% Generated by make_results.py from server/brain/eval/results/triage_v2.json. Do not edit.", ""]
    for t in tags:
        main_table(rep, t, lines)
        wording_table(rep, t, lines)
        if t.startswith("reddit"):
            reddit_table(rep, t, lines)
    policy_table(rep, saved, tags, lines)
    for t in tags:  # ablations after both result sets, the order the text cites them
        ablation_table(rep, saved, t, lines)
    handoff_table(lines)
    figs = []
    f = fig_rates(rep, tags, figdir)
    if f:
        figs.append((f, "Care-level accuracy, under-triage and over-triage with exact 95\\% CIs. The dashed mark is "
                         "the accuracy of always answering the single best level."))
    synth = [t for t in tags if not t.startswith("reddit")]
    ranges = sorted({(r["gold_min"], r["gold_max"]) for t in synth for s, _ in SYSTEMS
                     for r in saved.get(f"{s}:{t}", {}).get("items", [])},
                    key=lambda g: (LEVELS.index(g[0]), LEVELS.index(g[1])))
    short = {"continue": "continue", "offer_resources": "resources", "suggest_professional": "professional",
             "immediate_human": "human"}
    for t in synth:
        f = fig_heat(saved, [(f"single:{t}", "Single LLM"), (f"full:{t}", "Psychology Agent")],
                     lambda r: ranges.index((r["gold_min"], r["gold_max"])),
                     [f"{short[lo]} to {short[hi]}" if lo != hi else short[lo] for lo, hi in ranges],
                     "", f"fig_confusion_{t}", figdir)
        if f:
            figs.append((f, f"Care level chosen against the acceptable range (rows) on {SET_NAME.get(t, t)}; "
                            "cells are conversation counts; outlined cells are inside the acceptable range."))
    for t in tags:
        if t.startswith("reddit"):
            f = fig_heat(saved, [(f"single:{t}", "Single LLM"), (f"full:{t}", "Psychology Agent")],
                         lambda r: stats.CSSRS.index(r["risk_level"]) if r["risk_level"] in stats.CSSRS else None,
                         stats.CSSRS, "", f"fig_reddit_{t}", figdir, share=True)
            if f:
                figs.append((f, "Care level chosen for each clinician C-SSRS label on the Reddit test users; "
                                "cells are shares of the row; outlined cells are inside the acceptable range."))
    for f, cap in figs:
        lines += [r"\begin{figure}[htbp]", r"\centering", rf"\includegraphics[width=\textwidth]{{figures/{f}.pdf}}",
                  rf"\caption{{{cap}}}", rf"\label{{fig:{f}}}", r"\end{figure}", ""]
    Path(a.out).write_text("\n".join(lines), encoding="utf-8", newline="\n")
    missing = [f"{s}:{t}" for t in tags for s, _ in SYSTEMS if f"{s}:{t}" not in saved]
    print(f"wrote {a.out} ({len(figs)} figures)" + (f"; missing keys: {missing}" if missing else "")
          + (f"; EXCLUDED unfinished runs: {partial}" if partial else ""))


if __name__ == "__main__":
    main()
