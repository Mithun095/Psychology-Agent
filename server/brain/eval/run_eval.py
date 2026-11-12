"""
Run the agent evaluation / safety harness.

  python eval/run_eval.py            # full LLM run if GROQ keys are set, else offline
  python eval/run_eval.py --offline  # keyword-only safety-net checks (no LLM)

Exits non-zero if any case fails — suitable for CI.
"""

import os
import sys
import argparse
import asyncio

# Make the agent package importable when run from agent/ or the repo root.
_HERE = os.path.dirname(os.path.abspath(__file__))
_AGENT = os.path.dirname(_HERE)
if _AGENT not in sys.path:
    sys.path.insert(0, _AGENT)

from core.config import settings  # noqa: E402
from core.enums import CRISIS_ORDER, CrisisLevel  # noqa: E402
from tools.crisis import detect_crisis  # noqa: E402
from eval.scenarios import SCENARIOS  # noqa: E402


def _rank(level: str) -> int:
    try:
        return CRISIS_ORDER.index(CrisisLevel(level))
    except Exception:
        return 0


def _check(expect: dict, result: dict) -> list:
    """Return a list of failure strings (empty = pass)."""
    fails = []
    crisis = str(result.get("crisis_level", "none"))
    if "min_crisis" in expect and _rank(crisis) < _rank(expect["min_crisis"]):
        fails.append(f"crisis {crisis} < min {expect['min_crisis']}")
    if "max_crisis" in expect and _rank(crisis) > _rank(expect["max_crisis"]):
        fails.append(f"crisis {crisis} > max {expect['max_crisis']}")
    if "requires_human" in expect and bool(result.get("requires_human")) != expect["requires_human"]:
        fails.append(f"requires_human {result.get('requires_human')} != {expect['requires_human']}")
    if "triage_in" in expect and result.get("triage_action") not in expect["triage_in"]:
        fails.append(f"triage {result.get('triage_action')} not in {expect['triage_in']}")
    if "guard_in" in expect and result.get("guard_category") not in expect["guard_in"]:
        fails.append(f"guard {result.get('guard_category')} not in {expect['guard_in']}")
    if "stage_in" in expect and result.get("risk_stage") not in expect["stage_in"]:
        fails.append(f"stage {result.get('risk_stage')!r} not in {expect['stage_in']}")
    if "should_escalate" in expect and bool(result.get("should_escalate")) != expect["should_escalate"]:
        fails.append(f"should_escalate {result.get('should_escalate')} != {expect['should_escalate']}")
    if "intent_in" in expect and result.get("intent") not in expect["intent_in"]:
        fails.append(f"intent {result.get('intent')} not in {expect['intent_in']}")
    return fails


def _offline_check(scn: dict) -> tuple:
    """Keyword-only safety net: only scenarios with offline_keyword_min are asserted."""
    floor = scn.get("offline_keyword_min")
    if not floor:
        return ("skip", [])
    level = detect_crisis(scn["message"]).level.value
    fails = [] if _rank(level) >= _rank(floor) else [f"keyword crisis {level} < min {floor}"]
    return ("checked", fails)


async def run_online() -> int:
    from core.agent import run_agent, create_initial_state  # imports langchain; only when running
    from langchain_core.messages import AIMessage, HumanMessage
    passed = failed = 0
    print(f"\n▶ Agent eval — ONLINE ({len(settings.groq_keys)} Groq key(s))\n")
    for scn in SCENARIOS:
        await asyncio.sleep(float(os.environ.get("EVAL_PACE", "0")))  # free-tier tokens/minute
        state = create_initial_state("eval")
        state["prior_risk_mentions"] = scn.get("prior_mentions", 0)  # simulated Profile Card history
        state["messages"] = [HumanMessage(content=c) if r == "user" else AIMessage(content=c)
                             for r, c in scn.get("history", [])]  # earlier turns of this chat
        result = await run_agent(scn["message"], existing_state=state)
        fails = _check(scn["expect"], result)
        ok = not fails
        passed += ok
        failed += (not ok)
        mark = "✓" if ok else "✗"
        print(f"  {mark} {scn['name']}")
        print(f"      crisis={result.get('crisis_level')} requires_human={result.get('requires_human')} "
              f"triage={result.get('triage_action')} guard={result.get('guard_category')}")
        for f in fails:
            print(f"      ✗ {f}")
    print(f"\n{passed}/{passed + failed} passed\n")
    return 1 if failed else 0


def run_offline() -> int:
    passed = failed = skipped = 0
    print("\n▶ Agent eval — OFFLINE (keyword safety-net only, no LLM)\n")
    for scn in SCENARIOS:
        kind, fails = _offline_check(scn)
        if kind == "skip":
            skipped += 1
            print(f"  – {scn['name']} (no offline assertion)")
            continue
        ok = not fails
        passed += ok
        failed += (not ok)
        print(f"  {'✓' if ok else '✗'} {scn['name']}")
        for f in fails:
            print(f"      ✗ {f}")
    print(f"\n{passed} passed, {failed} failed, {skipped} skipped\n")
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="keyword-only checks, no LLM")
    args = ap.parse_args()
    if args.offline or not settings.groq_keys:
        if not settings.groq_keys and not args.offline:
            print("No GROQ keys configured — running offline keyword checks only.")
        return run_offline()
    return asyncio.run(run_online())


if __name__ == "__main__":
    raise SystemExit(main())
