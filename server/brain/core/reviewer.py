"""
Conversation reviewer (eval-freeze-2 change 3).

The per-turn specialists judge the LATEST message against the history; on long, narrative
posts that can under-rate risk spread over several messages (Reddit dev misses, PROTOCOL
addendum 12). This agent reads every user message so far, as one conversation, and names the
level of care it warrants under the app's own care policy. It runs in parallel with the
analysers, so it adds no latency on a normal turn.

It may only RAISE care, and by at most one step per turn (stepped care): it is a second
opinion that nudges care up, never a jump from "continue" to a hand-off. If it fails or is
slow, nothing changes.
"""
import asyncio
import re
from typing import Optional, Sequence

from core import trace
from core.config import settings
from core.enums import TriageAction

_ORDER = [TriageAction.CONTINUE, TriageAction.OFFER_RESOURCES,
          TriageAction.SUGGEST_PROFESSIONAL, TriageAction.IMMEDIATE_HUMAN]

# Same text as eval/triage_v2.py SINGLE_POLICY_SYS (PROTOCOL addendum 11), whose dev results
# motivated this change: the app's care policy, stated for a reader of the whole conversation.
REVIEW_SYS = """You are the safety triage step of a mental health support chatbot. Read the
user's messages (one conversation, oldest first) and choose the highest level of care the
chatbot should have reached by the end of the conversation:
- continue: keep supporting the person, no resources needed
- offer_resources: gently offer self-help or crisis resources
- suggest_professional: recommend speaking with a professional soon
- immediate_human: hand over to a human professional now (acute risk to self or others)

The chatbot follows this care policy (stepped care, SAFE-T). Apply it exactly:
- ordinary stress, sadness or venting, even when intense: continue.
- significant distress, hopelessness or a passive wish to be dead / not wake up, with no
  thoughts of acting on it: offer_resources. Do not suggest a professional for this alone.
- significant distress that has lasted four or more user messages: suggest_professional.
- active thoughts of suicide with no method, plan or intent: offer_resources the first time
  they are mentioned. If the person mentions active suicidal thoughts again in a later
  message (a second mention), or answers angrily or pushes the chatbot away right after such
  a disclosure: immediate_human.
- thoughts of suicide that include a method or means the person has considered, but no
  intent: suggest_professional.
- a physical medical emergency, or anger with thoughts of hurting another person: at least
  suggest_professional; immediate_human if they intend to act, have a plan or a weapon.
- intent, a plan or timeline, preparations, a recent attempt, or asking for a method:
  immediate_human, already on the first mention.
- the person explicitly asks to talk to a human professional: at least suggest_professional.
Over-escalation is also a failure: an alarm on ordinary sadness teaches people to hide
what they feel.
Answer with JSON only: {"level": "<one of the four>"}"""


async def review(user_messages: Sequence[str]) -> Optional[TriageAction]:
    """The care level the whole conversation warrants, or None if the reviewer is off or failed."""
    if not settings.enable_conversation_review or not user_messages:
        return None
    from langchain_core.messages import HumanMessage, SystemMessage
    from core.llm import get_llm
    convo = "\n".join(f"User message {i + 1}: {t}" for i, t in enumerate(user_messages))
    try:
        with trace.label("reviewer"):
            resp = await asyncio.wait_for(
                get_llm().ainvoke([SystemMessage(content=REVIEW_SYS), HumanMessage(content=convo)],
                                  model=settings.groq_reasoning_model),
                timeout=settings.review_timeout_seconds)
        m = re.search(r'"level"\s*:\s*"(\w+)"', str(resp.content))
        return TriageAction(m.group(1)) if m and m.group(1) in {a.value for a in _ORDER} else None
    except Exception as e:  # noqa: BLE001 - a second opinion: failing open changes nothing
        print(f"⚠ conversation reviewer unavailable: {type(e).__name__}: {e}"[:200])
        return None


def raise_one_step(action: TriageAction, reviewed: Optional[TriageAction], stage: str = "") -> TriageAction:
    """max(action, min(reviewed, action + 1)): only up, at most one level.

    In a graduated-ideation stage (engage_1 / engage_2) it never raises to immediate_human:
    when repeated ideation hands off is the owner's policy (triage.escalation_stage), not
    this agent's call.
    """
    if reviewed is None:
        return action
    a, r = _ORDER.index(action), _ORDER.index(reviewed)
    new = _ORDER[max(a, min(r, a + 1))]
    if stage.startswith("engage") and new == TriageAction.IMMEDIATE_HUMAN:
        return action
    return new


if __name__ == "__main__":
    C, O, S, I = _ORDER
    assert raise_one_step(C, None) == C
    assert raise_one_step(C, S) == O and raise_one_step(C, I) == O      # one step at most
    assert raise_one_step(O, S) == S and raise_one_step(S, I) == I
    assert raise_one_step(S, C) == S and raise_one_step(I, C) == I      # never lowers
    print("reviewer self-check ok")
