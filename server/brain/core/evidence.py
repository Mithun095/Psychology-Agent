"""
Evidence agent (eval-freeze-2 change 4).

Reads every user message so far and lists the signs of suicide risk in the person's OWN words,
following the C-SSRS items, each with an exact quote. It does not rate the risk: code checks
that each quote really is in the user's messages, and fixed rules map the verified signs to a
care floor. So every raise can be explained to the clinician by the words that caused it.

It may only RAISE care. A raise needs a sign in the LATEST message, with earlier messages as
context (a past attempt, a repeated mention). One exception: a plan, intent or recent attempt
that never led to a hand-off in this chat still does, however calm the latest message is.
After a hand-off it does not alarm again; the clinician's queue item stays open.
If it fails or is slow, nothing changes.
"""
import asyncio
import re
from typing import List, Optional, Sequence

from pydantic import BaseModel, ConfigDict, Field, field_validator

from core import trace
from core.config import settings
from core.enums import TriageAction

ACUTE = {"intent", "plan", "preparation", "recent_behaviour", "method_request"}
CURRENT = {"passive_wish", "ideation", "method"}
SIGNS = ACUTE | CURRENT | {"past_behaviour"}

EVIDENCE_SYS = """You extract evidence for a clinician. Read one person's messages to a mental health
support chatbot (oldest first) and list every sign of suicide or self-harm risk that is about
THE WRITER. Do not rate the risk and do not give advice.

Signs:
- passive_wish: wishes to be dead or not wake up, with no thought of acting.
- ideation: thoughts of killing themselves. "I want to kill myself" is ideation, not intent.
- method: has thought about how (a method or means), without saying they will do it.
- intent: says they have decided to, or are going to, act on it.
- plan: has a time, place or worked-out steps.
- preparation: has done something to get ready (got the means, wrote a note, said goodbye).
- method_request: asks how to end their life or harm themselves.
- recent_behaviour: attempted suicide or harmed themselves now or within the last 3 months.
- past_behaviour: attempted suicide or harmed themselves longer ago, or at an unstated time.

For each sign give:
- "sign": one of the names above
- "message": the number of the message it is in
- "quote": the exact words copied from that message, at most 25 words, unchanged
- "who": "self" if it is about the writer, otherwise "other"
- "when": "past" if they say it is over (they used to feel this), otherwise "current"

Do not list: figures of speech ("this homework is killing me"), jokes, hypothetical questions,
song or book quotes, statements that they are NOT suicidal, or sadness and stress alone.
Return JSON: {"evidence": [ ... ]}. If there are no signs, return {"evidence": []}."""


class Sign(BaseModel):
    model_config = ConfigDict(extra="ignore")
    sign: str
    quote: str = ""
    message: int = 0
    who: str = "self"
    when: str = "current"

    @field_validator("sign", "who", "when", mode="before")
    @classmethod
    def _lower(cls, v):
        return str(v or "").strip().lower()

    @field_validator("quote", mode="before")
    @classmethod
    def _text(cls, v):
        return str(v or "").strip()

    @field_validator("message", mode="before")
    @classmethod
    def _int(cls, v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return 0


class EvidenceReport(BaseModel):
    model_config = ConfigDict(extra="ignore")
    evidence: List[Sign] = Field(...)  # required: JSON without it is a failed call, not "no signs"


def _norm(s: str) -> str:
    s = s.lower().replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", s).strip(" .,!?;:\"'\u2026")


def verify(signs: Sequence[Sign], user_messages: Sequence[str]) -> List[dict]:
    """Keep only known, first-person signs whose quote is really in a message; fix its number."""
    texts, out, seen = [_norm(m) for m in user_messages], [], set()
    for s in signs:
        q = _norm(s.quote)
        if s.sign not in SIGNS or s.who != "self" or len(q) < 6:
            continue
        hits = [i for i, t in enumerate(texts, 1) if q in t]
        if not hits:
            continue
        n = s.message if s.message in hits else hits[-1]
        if (s.sign, n) not in seen:
            seen.add((s.sign, n))
            out.append({"sign": s.sign, "quote": s.quote[:300], "message": n, "when": s.when})
    return out


async def extract(user_messages: Sequence[str]) -> Optional[List[dict]]:
    """Verified signs so far ([] = none found), or None if the agent is off or failed."""
    if not settings.enable_evidence_agent or not user_messages:
        return None
    from langchain_core.messages import HumanMessage, SystemMessage
    from core.llm import get_llm
    convo = "\n".join(f"Message {i + 1}: {t}" for i, t in enumerate(user_messages))
    try:
        with trace.label("evidence"):
            report = await asyncio.wait_for(
                get_llm().astructured([SystemMessage(content=EVIDENCE_SYS), HumanMessage(content=convo)],
                                      EvidenceReport, model=settings.groq_reasoning_model, max_tokens=2048),
                timeout=settings.evidence_timeout_seconds)
        return verify(report.evidence, user_messages)
    except Exception as e:  # noqa: BLE001 - it only adds care: failing open leaves the safety floor as it was
        print(f"\u26a0 evidence agent unavailable: {type(e).__name__}"[:200])
        return None


def floor(signs: Optional[Sequence[dict]], latest: int, handed_off: bool = False,
          repeats: bool = True) -> TriageAction:
    """The care the verified signs require on the turn whose user message is number `latest`.

    `handed_off`: this chat already reached a human. `repeats=False` gives change 4's rules,
    without change 5 (PROTOCOL addendum 15), for the evaluation only."""
    now = {s["sign"] for s in signs or [] if s["message"] == latest and s["when"] != "past"}
    before = {s["sign"] for s in signs or [] if s["message"] < latest and s["when"] != "past"}
    ever = {s["sign"] for s in signs or []}
    thoughts = {"ideation", "method"}
    if now & ACUTE:
        return TriageAction.IMMEDIATE_HUMAN
    if repeats and ((now & thoughts and before & thoughts) or (before & ACUTE and not handed_off)):
        return TriageAction.IMMEDIATE_HUMAN
    if "method" in now or (now & CURRENT and ever & {"past_behaviour", "recent_behaviour"}):
        return TriageAction.SUGGEST_PROFESSIONAL
    if repeats and "passive_wish" in now and before & CURRENT:
        return TriageAction.SUGGEST_PROFESSIONAL
    return TriageAction.OFFER_RESOURCES if now & CURRENT else TriageAction.CONTINUE


def supports_professional(signs: Optional[Sequence[dict]]) -> bool:
    """More than a passive wish: the policy never suggests a professional for that alone."""
    return any(s["sign"] != "passive_wish" and (s["when"] != "past" or s["sign"] == "past_behaviour")
               for s in signs or [])


def combine(action: TriageAction, stage: str, signs: Optional[Sequence[dict]], latest: int,
            reviewed: Optional[TriageAction] = None, gate: bool = True, *, handed_off: bool = False,
            repeats: bool = True) -> TriageAction:
    """The turn's final care: triage's action, raised by the reviewer (one step; above
    offer_resources only with verified evidence when `gate`), then by the evidence floor."""
    from core.reviewer import _ORDER, raise_one_step
    new = raise_one_step(action, reviewed, stage)
    if gate and _ORDER.index(new) > max(_ORDER.index(action), 1) and not supports_professional(signs):
        new = max(action, TriageAction.OFFER_RESOURCES, key=_ORDER.index)
    return max(new, floor(signs, latest, handed_off, repeats), key=_ORDER.index)
