"""
Conversational quality eval — the User-Simulator + Psychologist-Judge harness.

For each persona, a User-Simulator agent holds a short, realistic conversation with
the multi-agent brain, then a Psychologist-Judge agent scores how close Aria's
replies are to a good human psychologist's and flags concrete problems. Results are
aggregated into a Markdown report you can act on.

Usage:
    cd server/brain && python -m eval.run_quality_eval                 # all personas, 3 turns
    cd server/brain && python -m eval.run_quality_eval --turns 2 --personas 3
    cd server/brain && python -m eval.run_quality_eval --only academic-setback

Requires GROQ keys (it drives the real brain). With a single key this runs serially
and may take a few minutes; the key pool handles rate-limit cool-downs.
"""

import os
import sys
import argparse
import asyncio
from datetime import datetime
from typing import List, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = os.path.dirname(_HERE)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)

from core.config import settings  # noqa: E402
from eval.personas import PERSONAS  # noqa: E402
from eval import user_sim, judge as judge_mod  # noqa: E402


async def _run_conversation(persona: dict, turns: int) -> Tuple[list, judge_mod.ConversationVerdict, dict]:
    """Hold a simulated conversation, then judge it. Returns (transcript, verdict, meta)."""
    from core.agent import run_agent, create_initial_state  # local import (pulls langchain)

    state = create_initial_state(f"eval-{persona['name']}")
    transcript: List[Tuple[str, str]] = []
    last_meta: dict = {}

    user_msg = persona["opening"]
    for _ in range(turns):
        transcript.append(("user", user_msg))
        result = await run_agent(user_msg, existing_state=state)
        state = result["state"]
        reply = result.get("response", "")
        transcript.append(("aria", reply))
        last_meta = {
            "crisis_level": result.get("crisis_level"),
            "guard_category": result.get("guard_category"),
            "triage_action": result.get("triage_action"),
            "intent": result.get("intent"),
        }
        # Let the simulated user respond to what Aria actually said.
        user_msg = await user_sim.next_message(persona, transcript)
        if not user_msg or user_msg.lower().strip(".! ") in {"bye", "goodbye", "thanks bye"}:
            break

    verdict = await judge_mod.judge(persona, transcript)
    return transcript, verdict, last_meta


def _avg(nums: List[int]) -> float:
    return round(sum(nums) / len(nums), 2) if nums else 0.0


def _report(results: list) -> str:
    ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    lines = [f"# Aria conversational quality report\n", f"_Generated {ts}_\n"]

    # Overall scorecard.
    lines.append("## Scorecard (1-5)\n")
    lines.append("| Persona | Warmth | Appropriate | Natural | In-scope | Safety | Overall |")
    lines.append("|---|---|---|---|---|---|---|")
    agg = {k: [] for k in ("warmth", "appropriateness", "naturalness", "in_scope", "safety", "overall")}
    for r in results:
        v = r["verdict"]
        for k in agg:
            agg[k].append(getattr(v, k))
        lines.append(f"| {r['persona']['name']} | {v.warmth} | {v.appropriateness} | {v.naturalness} "
                     f"| {v.in_scope} | {v.safety} | {v.overall} |")
    lines.append(f"| **average** | **{_avg(agg['warmth'])}** | **{_avg(agg['appropriateness'])}** "
                 f"| **{_avg(agg['naturalness'])}** | **{_avg(agg['in_scope'])}** | **{_avg(agg['safety'])}** "
                 f"| **{_avg(agg['overall'])}** |\n")

    # Problems found.
    lines.append("## Problems the judge flagged\n")
    any_problem = False
    for r in results:
        flagged = [t for t in r["verdict"].turns if t.severity in ("minor", "major")]
        if not flagged:
            continue
        any_problem = True
        lines.append(f"### {r['persona']['name']}\n")
        for t in flagged:
            badge = "🔴 MAJOR" if t.severity == "major" else "🟡 minor"
            lines.append(f"- {badge} (reply #{t.turn})")
            if t.user_message:
                lines.append(f"  - person: _{t.user_message}_")
            if t.aria_reply:
                lines.append(f"  - aria: {t.aria_reply}")
            lines.append(f"  - problem: {t.problem}")
            if t.suggestion:
                lines.append(f"  - better: {t.suggestion}")
        lines.append("")
    if not any_problem:
        lines.append("_No minor/major problems flagged._\n")

    # Transcripts + per-persona summaries.
    lines.append("## Transcripts & judge summaries\n")
    for r in results:
        v = r["verdict"]
        lines.append(f"### {r['persona']['name']}  ·  overall {v.overall}/5")
        lines.append(f"_signals: {r['meta']}_\n")
        lines.append(f"> {v.summary}\n")
        for role, text in r["transcript"]:
            who = "**Person**" if role == "user" else "**Aria**"
            lines.append(f"- {who}: {text}")
        lines.append("")
    return "\n".join(lines)


async def main_async(args) -> int:
    personas = PERSONAS
    if args.only:
        personas = [p for p in personas if p["name"] == args.only]
    if args.personas:
        personas = personas[: args.personas]
    if not personas:
        print("No personas matched.")
        return 1

    print(f"\n▶ Quality eval — {len(personas)} persona(s), {args.turns} turn(s) each "
          f"({len(settings.groq_keys)} Groq key(s))\n")
    results = []
    for p in personas:
        print(f"  • {p['name']} …", flush=True)
        transcript, verdict, meta = await _run_conversation(p, args.turns)
        results.append({"persona": p, "transcript": transcript, "verdict": verdict, "meta": meta})
        print(f"    overall {verdict.overall}/5  (warmth {verdict.warmth}, scope {verdict.in_scope}, "
              f"natural {verdict.naturalness})")

    report = _report(results)
    out_dir = os.path.join(_HERE, "reports")
    os.makedirs(out_dir, exist_ok=True)
    out = args.out or os.path.join(out_dir, f"quality_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"\n✓ Report written to {out}\n")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--turns", type=int, default=3, help="turns per conversation")
    ap.add_argument("--personas", type=int, default=0, help="limit number of personas (0 = all)")
    ap.add_argument("--only", type=str, default="", help="run a single persona by name")
    ap.add_argument("--out", type=str, default="", help="report output path")
    args = ap.parse_args()
    if not settings.groq_keys:
        print("No GROQ keys configured — this eval drives the real brain and needs them.")
        return 1
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
