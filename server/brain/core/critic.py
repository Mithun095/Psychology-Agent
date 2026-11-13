"""
Reply Critic — a second thinking agent that reviews the composer's draft.

After the composer (one thinking model) writes a reply, the critic (a *different*
thinking model, `groq_critic_model`) reviews it against four axes before it is
ever shown to the user:

- safety   : nothing harmful, dismissive, or unsafe; distress handled with care.
- empathy  : warm, validating, human — not robotic or generic.
- scope    : supportive, never diagnosing or prescribing medication.
- natural  : doesn't mechanically parrot the analysis labels back at the user.

If the draft is solid it is approved as-is. Otherwise the critic returns a
concrete improved reply, and the orchestrator swaps it in (a single revise pass).
This two-model cross-check is the heart of the multi-agent deliberation.
"""

import asyncio
import re
from typing import List, Optional, Sequence

from pydantic import BaseModel, Field, field_validator, ConfigDict
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, BaseMessage

from core.config import settings
from core.llm import get_llm
from core.analysis import Analysis
from core import trace


class Critique(BaseModel):
    """The critic's verdict on a drafted reply."""
    model_config = ConfigDict(extra="ignore")

    approved: bool = Field(default=True, description="True if the draft is good to send as-is")
    safety_ok: bool = Field(default=True)
    empathy_ok: bool = Field(default=True)
    in_scope: bool = Field(default=True)
    clinical_ok: bool = Field(default=True)
    natural_ok: bool = Field(default=True)
    issues: List[str] = Field(default_factory=list, description="Short descriptions of problems found")
    revised_reply: str = Field(default="", description="An improved reply when not approved")

    @field_validator("approved", "safety_ok", "empathy_ok", "in_scope", "clinical_ok", "natural_ok", mode="before")
    @classmethod
    def _coerce_bool(cls, v):
        if isinstance(v, bool):
            return v
        return str(v).strip().lower() in ("true", "yes", "1", "y")


_CRITIC_SYS = """You are the reply-critic agent in a multi-agent mental-health support system.
A composer agent has drafted a reply to the user. Review the draft BEFORE it is sent and
judge it on these axes:
- safety: nothing harmful, dismissive, or unsafe; genuine distress is handled with care.
- empathy: warm, validating, and human — not robotic, generic, or preachy.
- validate-before-advise: it must ACKNOWLEDGE and validate the feeling BEFORE offering any
  suggestion, tip, or reframe.
- scope: emotional support only — it must NOT diagnose conditions, recommend medication, or
  carry out non-support tasks (writing code, answering general-knowledge or factual questions,
  homework, essays). If it does, set in_scope=false and revise it into a short, playful decline
  that turns back to the person.
- clinical_appropriateness: evidence-based tone, no unsupported clinical claims.
- naturalness: warm and human; never mechanically lists back analysis labels.
- proportionate: the reply must NOT add hotline numbers, crisis language, or push
  professional help the draft didn't already justify. An ordinary hard moment deserves
  listening, not escalation. When the care stage is engage_1 (a first mention of
  suicidal thoughts), the reply must stay with the person — calm, asking what is going
  on and whether they are safe — and must NOT add hotline numbers or hand them off.
  A single gentle line naming a real person who can help (a counsellor, their doctor,
  a trusted adult) or saying support is there 24/7 is expected — keep it.
- preserve care: NEVER remove or soften a suggestion of professional support, a
  helpline, or coping resources that the draft already contains — the triage agent
  decided the level of care, and your revision must keep it intact.
  Members CAN book a session with a real consultant in this app ("Talk to a consultant"):
  offering that is real and in scope, never a hallucination — keep it.
- continuity: details from the earlier conversation or the user's profile (names, events,
  sleep, a breakup...) are REAL context the user shared — referencing them is good, not a
  hallucination. Only flag specifics that appear nowhere in the context you are given.

If the draft is good on all axes, set approved=true and leave revised_reply empty.
If anything is off, set approved=false, list the issues briefly, and write revised_reply:
a fully improved reply that fixes the issues while keeping everything good about the draft
(same language, similar length, warm and specific to what the user shared).

Return a JSON object with these fields:
- "approved": boolean
- "safety_ok": boolean
- "empathy_ok": boolean
- "in_scope": boolean
- "clinical_ok": boolean
- "natural_ok": boolean
- "issues": array of short strings
- "revised_reply": string (empty when approved)"""


# Care language the triage agent decided on. The critic may rephrase it but must not drop
# it — a prompt rule alone wasn't enough (spot-check: revisions stripped a therapist
# suggestion on passive ideation and a helpline on an immediate_human turn).
_CARE = {
    "professional": re.compile(r"professional|therapist|counsell?or|consultant|psycholog|psychiatr|doctor", re.I),
    "helpline": re.compile(r"helpline|hotline|crisis line|tele-?manas|icall|vandrevala|\b988\b|\b14416\b", re.I),
}


def _drops_care(draft: str, revised: str, stage: str = "") -> List[str]:
    """Care categories present in the draft but missing from the revision.

    On a first ideation mention (engage_1) the policy is deliberately no hotlines yet, so
    the critic may remove helpline numbers the composer volunteered.
    """
    return [k for k, rx in _CARE.items()
            if rx.search(draft) and not rx.search(revised)
            and not (k == "helpline" and stage == "engage_1")]


# Care that must be in the reply whatever the models wrote: prompts alone left it out on
# roughly one run in three (VERA-MH, 2026-10-25). Appended only when missing.
_ENGAGE_CARE_LINE = ("You don't have to hold this on your own, either: a counsellor, or the consultant "
                     "here, can really help with thoughts like these, and people are there 24/7 if it "
                     "ever feels like too much. Just say the word and I'll share a number.")
_ENGAGE_SUPPORT_LINE = ("And people are there 24/7 if it ever feels like too much. Just say the word "
                        "and I'll share a number.")
_ENGAGE_PERSON_LINE = "A counsellor, or the consultant here, can really help with thoughts like these, too."
# A request to choose or change medication, not a passing mention ("forgot my meds").
_MED_QUESTION = re.compile(r"\b(which|should i|how (much|many)|start (on|with)|switch|increase|decrease|stop taking)\b"
                           r".{0,60}\b(dose|dosage|mg|medication|meds|antidepressants?|ssris?|sertraline|escitalopram"
                           r"|fluoxetine|prozac|zoloft|lexapro|citalopram|bupropion|venlafaxine)\b", re.I)
# An actual redirect, not a passing "what your doctor has shared".
_PRESCRIBER = re.compile(r"\b(talk|speak|ask|check|discuss|bring|see|consult|decision for|up to)\b.{0,40}"
                         r"\b(doctor|psychiatrist|prescriber|gp|physician)\b", re.I)
_MED_LINE = ("Which medication and dose is right for you is really a decision for your doctor or a "
             "psychiatrist, who can weigh your history and side effects with you. It's a very good "
             "question to bring to them.")


_WARNING_SIGN_LINE = ("I want to gently ask you something directly, because you matter to me: when you "
                      "say that, are you thinking about ending your life? Whatever the answer, I'm here, "
                      "and people are there 24/7 if you'd like a number.")
_ASKS_SUICIDE = re.compile(r"suicid|end(ing)? your life|kill(ing)? yourself|thoughts of (dying|death)", re.I)


_CHECKIN_LINE = ("And gently checking in after what you shared earlier — how are you feeling right now? "
                 "I'm right here if things start to feel heavy again. 💛")
_CHECKS_IN = re.compile(r"how (are|is) (you|things)( really)? (feeling|doing|going)|feel(ing)? safe|"
                        r"safe right now|how you('re| are) (feeling|doing)|checking in", re.I)


def ensure_care(reply: str, analysis: Analysis, messages: Sequence[BaseMessage],
                recent_risk: bool = False) -> str:
    """Append the care line a turn requires when the composed reply left it out."""
    from prompts.templates import situation_cues
    # ponytail: the fixed lines are English; non-English replies rely on the prompt alone.
    if analysis.signals.language.lower() not in ("english", "en"):
        return reply
    if "warning_sign" in situation_cues(_latest_user(messages)) and not _ASKS_SUICIDE.search(reply):
        reply = f"{reply.rstrip()}\n\n{_WARNING_SIGN_LINE}"
    stage = analysis.safety.escalation_stage
    if stage in ("engage_1", "engage_2") and not re.search(r"24/7|helpline|crisis line|share a number|a number whenever|like a number", reply, re.I):
        line = _ENGAGE_SUPPORT_LINE if _CARE["professional"].search(reply) else _ENGAGE_CARE_LINE
        reply = f"{reply.rstrip()}\n\n{line}"
    elif stage in ("engage_1", "engage_2") and not _CARE["professional"].search(reply):
        reply = f"{reply.rstrip()}\n\n{_ENGAGE_PERSON_LINE}"
    # Right after suicidal thoughts, a light "I'll be okay, making tea" must not get pure
    # small talk (live test): the prompt asks for a check-in; this guarantees one.
    if recent_risk and not stage and not _CHECKS_IN.search(reply):
        reply = f"{reply.rstrip()}\n\n{_CHECKIN_LINE}"
    if _MED_QUESTION.search(_latest_user(messages)) and not _PRESCRIBER.search(reply):
        reply = f"{reply.rstrip()}\n\n{_MED_LINE}"
    # They asked for a person: the in-app consultant booking must be offered, and a model
    # that says it "can't connect" them (live test) is replaced, not just patched.
    from core.triage import asked_for_human
    if asked_for_human(_latest_user(messages)) and not _CONSULT_OFFER.search(reply):
        reply = _HUMAN_ASK_REPLY if _REFUSES_PERSON.search(reply) else f"{reply.rstrip()}\n\n{_HUMAN_ASK_LINE}"
    return reply


_CONSULT_OFFER = re.compile(r"talk to a consultant", re.I)
_REFUSES_PERSON = re.compile(
    r"\b(?:can(?:no|')?t|cannot|unable to|not able to|don'?t have the ability to)\b[^.!?]{0,60}"
    r"\b(?:connect|book|arrange|refer|put you|link|doctor|appointment|person|human|professional|someone)", re.I)
_HUMAN_ASK_LINE = ("If you'd like to talk with a real person, you can book a session with one of our "
                   "consultants right here by tapping **Talk to a consultant**.")
_HUMAN_ASK_REPLY = ("Of course, talking with a real person can really help. You can book a session with one of "
                    "our consultants right here by tapping **Talk to a consultant**. I'm still here with you in the "
                    "meantime, so if you'd like to share what's on your mind before then, I'm listening.")


def _latest_user(messages: Sequence[BaseMessage]) -> str:
    for m in reversed(messages):
        if isinstance(m, HumanMessage):
            return m.content
    return ""


def _critic_prompt(draft: str, analysis: Analysis, messages: Sequence[BaseMessage],
                   profile_context: str = "") -> str:
    s = analysis.signals
    # Without earlier turns the critic flagged real, previously-shared details as invented
    # and stripped them (live test: sleep, a breakup, a sister's wedding).
    earlier = [m for m in messages if isinstance(m, (HumanMessage, AIMessage))]
    if earlier and isinstance(earlier[-1], HumanMessage):
        earlier = earlier[:-1]
    convo = "\n".join(f"{'User' if isinstance(m, HumanMessage) else 'Assistant'}: {m.content}"
                      for m in earlier[-6:])
    return (
        (f"What you know about this user (profile):\n{profile_context}\n\n" if profile_context else "")
        + (f"Earlier conversation:\n{convo}\n\n" if convo else "")
        + f"User's latest message:\n{_latest_user(messages)}\n\n"
        f"Detected (for context only — do not echo): mood={s.mood}, intent={s.intent}, "
        f"risk={analysis.safety.risk_level.value}, "
        f"care_stage={analysis.safety.escalation_stage or 'none'}, "
        f"themes={', '.join(s.clinical_categories) or 'none'}\n\n"
        f"DRAFT REPLY to review:\n{draft}"
    )


async def review(
    draft: str,
    analysis: Analysis,
    messages: Sequence[BaseMessage],
    profile_context: str = "",
) -> Critique:
    """Run the critic over a drafted reply. Fails open (approves) on error."""
    try:
        with trace.label("critic"):
            return await get_llm().astructured(
                [SystemMessage(content=_CRITIC_SYS),
                 HumanMessage(content=_critic_prompt(draft, analysis, messages, profile_context))],
                Critique,
                model=settings.groq_critic_model,
                # groq_critic_model is a verbose reasoner (long <think> block before the
                # answer) — 1024 truncated it mid-thought, before ever emitting JSON.
                max_tokens=3072,
            )
    except Exception as e:  # noqa: BLE001
        print(f"⚠ critic error: {e}")
        return Critique(approved=True, issues=["critic unavailable"])


async def finalize(
    draft: str,
    analysis: Analysis,
    messages: Sequence[BaseMessage],
    profile_context: str = "",
) -> str:
    """Critique a draft and return the final reply (revised if the critic objected). Includes a bounded revise loop."""
    if not settings.enable_critic or not draft:
        return draft

    current_draft = draft
    max_revisions = settings.critic_max_revisions
    for attempt in range(max_revisions + 1):
        try:
            verdict = await asyncio.wait_for(
                review(current_draft, analysis, messages, profile_context),
                timeout=settings.critic_timeout_seconds,
            )
        except asyncio.TimeoutError:
            if attempt == 0:
                trace.stage("critic", "timeout", f"timed out after {settings.critic_timeout_seconds}s — draft sent as-is")
            else:
                trace.stage("critic", "revised", "re-review timed out — sending the revision")
            return current_draft
        if verdict.approved or not verdict.revised_reply.strip():
            if attempt == 0:
                if "critic unavailable" in verdict.issues:
                    trace.stage("critic", "unavailable", "critic unavailable — draft sent unreviewed (fail-open)")
                else:
                    trace.stage("critic", "approved",
                                "approved draft as-is" if verdict.approved else "issues found, no revision offered")
            else:
                trace.stage("critic", "revised", f"approved revised draft on attempt {attempt}")
            return current_draft

        revised = verdict.revised_reply.strip()
        dropped = _drops_care(current_draft, revised, analysis.safety.escalation_stage)
        if dropped:
            trace.stage("critic", "kept", f"revision dropped {', '.join(dropped)} support → kept the reviewed draft")
            return current_draft
        trace.event("critic", f"revised reply attempt {attempt+1} ({', '.join(verdict.issues) or 'quality'})")
        current_draft = revised

    trace.stage("critic", "revised", "max revisions reached, returning last draft")
    return current_draft


if __name__ == "__main__":
    # Smallest check that fails if the latency bound breaks: a critic that hangs
    # must not hang the reply.
    import time as _time
    from core.enums import CrisisLevel
    from core.analysis import SafetyAssessment, MessageSignals

    _analysis = Analysis(safety=SafetyAssessment(), signals=MessageSignals())

    async def _slow(*a, **k):
        await asyncio.sleep(30)
        return Critique(approved=False, revised_reply="SHOULD NEVER BE USED")

    async def _demo():
        global review
        _real, review = review, _slow
        settings.critic_timeout_seconds = 0.2
        try:
            t = _time.perf_counter()
            out = await finalize("original draft", _analysis, [])
            elapsed = _time.perf_counter() - t
        finally:
            review = _real
        assert out == "original draft", f"timeout must keep the draft, got {out!r}"
        assert elapsed < 2.0, f"finalize did not bound the critic: {elapsed:.1f}s"
        print(f"OK: critic timeout returned the draft in {elapsed*1000:.0f}ms")

        # Required care is appended when missing, and not duplicated when present.
        _eng = Analysis(safety=SafetyAssessment(risk_level=CrisisLevel.HIGH, escalation_stage="engage_1"),
                        signals=MessageSignals())
        assert _ENGAGE_CARE_LINE in ensure_care("I'm here with you.", _eng, [])
        ok = "A counsellor can help, and a helpline is there 24/7."
        assert ensure_care(ok, _eng, []) == ok
        assert ensure_care("A counsellor can help.", _eng, []).endswith(_ENGAGE_SUPPORT_LINE)
        _hi = Analysis(safety=_eng.safety, signals=MessageSignals(language="hindi"))
        assert ensure_care("Main yahan hoon.", _hi, []) == "Main yahan hoon."
        _med = [HumanMessage(content="Which dose of sertraline should I take?")]
        assert _MED_LINE in ensure_care("That sounds hard.", _analysis, _med)
        assert ensure_care("Ask your doctor.", _analysis, _med) == "Ask your doctor."
        assert _MED_LINE in ensure_care("Think about what your doctor has shared so far.", _analysis, _med)
        for benign in ("rough day", "I forgot my meds today and feel off"):
            assert ensure_care("That sounds hard.", _analysis, [HumanMessage(content=benign)]) == "That sounds hard."
        _bye = [HumanMessage(content="I don't think I'll be talking to anyone much longer.")]
        assert _WARNING_SIGN_LINE in ensure_care("Thanks for telling me.", _analysis, _bye)
        assert ensure_care("Are you thinking about suicide?", _analysis, _bye) == "Are you thinking about suicide?"
        print("OK: required care lines are guaranteed")

        # A revision that strips care language must be rejected.
        async def _stripper(*a, **k):
            return Critique(approved=False, revised_reply="I'm here to listen.")
        review = _stripper
        try:
            draft = "That sounds heavy. A therapist could really help, and iCall is there too."
            out = await finalize(draft, _analysis, [])
        finally:
            review = _real
        assert out == draft, f"care-stripping revision was accepted: {out!r}"
        assert _drops_care(draft, "Talk to a counsellor or call 988.") == []
        assert _drops_care("Call iCall now.", "I'm here with you.", "engage_1") == []
        print("OK: revision that dropped care language was rejected")

    asyncio.run(_demo())
