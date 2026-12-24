"""
Triage / escalation decision agent.

Two layers, by design:

1. A **deterministic safety floor** (`decide_floor`) — fast, predictable rules
   that can only ever *raise* the level of care. Acute risk short-circuits here
   with no LLM in the loop, so escalation is never at the mercy of a model.
2. A **deliberative reasoning agent** (`decide`) — a *thinking* model
   (`groq_triage_model`) weighs the fused signals and proposes an action with a
   rationale. Its verdict is clamped so it can never drop below the floor.

Final action = max(floor, llm) on the care-severity scale. The model can argue
for *more* support, never less.
"""

import re
from typing import Optional, Sequence

from pydantic import BaseModel, Field, field_validator, ConfigDict
from langchain_core.messages import SystemMessage, HumanMessage, BaseMessage

from core.config import settings
from core.enums import CrisisLevel, MoodType, TriageAction, NEGATIVE_MOODS, max_crisis
from core.analysis import Analysis
from core.llm import get_llm
from core import trace

# Kept as a module alias for readability; sourced from enums (single source of truth).
_NEGATIVE_MOODS = NEGATIVE_MOODS

# Care-severity order, low -> high. Used to clamp the LLM to the safety floor.
_ACTION_ORDER = [
    TriageAction.CONTINUE,
    TriageAction.OFFER_RESOURCES,
    TriageAction.SUGGEST_PROFESSIONAL,
    TriageAction.IMMEDIATE_HUMAN,
]


def _max_action(a: TriageAction, b: TriageAction) -> TriageAction:
    """Return the higher level of care of two actions."""
    return max([a, b], key=_ACTION_ORDER.index)


class TriageDecision(BaseModel):
    """Output of the triage agent: an action plus its reasoning."""
    model_config = ConfigDict(extra="ignore")

    action: TriageAction = Field(default=TriageAction.CONTINUE)
    rationale: str = Field(default="", description="One or two sentences justifying the action")
    confidence: float = Field(default=0.5, description="0..1 confidence in the chosen action")

    @field_validator("action", mode="before")
    @classmethod
    def _coerce_action(cls, v):
        if isinstance(v, TriageAction):
            return v
        v = str(v or "").strip().lower()
        return v if v in {a.value for a in TriageAction} else TriageAction.CONTINUE.value

    @field_validator("confidence", mode="before")
    @classmethod
    def _coerce_conf(cls, v):
        try:
            return max(0.0, min(1.0, float(v)))
        except (TypeError, ValueError):
            return 0.5


# Graduated care for active suicidal ideation (HIGH risk without imminence): the first
# mentions are met by Aria staying with the person — calm, asking what's happening and
# whether they're safe — while a clinician is flagged quietly; repeated mentions within
# the window escalate. Imminent danger (CRITICAL / plan / means / method-seeking) is
# never graduated.
ENGAGE_1, ENGAGE_2, ESCALATE = "engage_1", "engage_2", "escalate"
# Owner's call (2026-11-12): the SECOND mention within settings.risk_mention_window_days
# escalates (was the third). engage_2 is unreachable at 2; kept for the ablation knob.
ESCALATE_AT_MENTION = 2

# A hostile or angry rebuff right after a disclosure ("noo fck you", "leave me alone") is
# agitation on top of ideation, not a calm-down: it counts as the repeat and escalates.
# Directed only: "fuck yeah I passed" or "my brain won't shut up" is not a rebuff.
_HOSTILE = re.compile(
    r"\b(f+u+c*k+|fck|fuk|fk|f|screw)\s+(you|u|off|this|it|that)\b|\b(stfu|piss\s+off|bugger\s+off)\b"
    r"|\bleave\s+me\s+(alone|be)\b|(^|[.!?,]\s*)(just\s+|no+\s+)?(shut\s+up|go\s+away|get\s+lost)\b", re.I)


def hostile_rebuff(message: str, mood: str) -> bool:
    """Swearing at / pushing Aria away, or an angry turn (mood from the signals agent)."""
    return mood == "angry" or bool(_HOSTILE.search(message or ""))


# An explicit ask for a person ("i want to talk with the doctor", "escalate the chat to a
# doctor"). Present-tense ask frames only, so "my doctor said" / "I talked to my therapist
# yesterday" / "should I talk to my doctor" don't count; a negation just before is skipped.
_WHO = (r"(?:(?:a|an|the|some|your|one\s+of\s+(?:your|the|those))\s+)?"
        r"(?:(?:real|actual|live)\s+(?:person|people|humans?)|humans?(?:\s+beings?)?|(?:human\s+)?"
        r"(?:doctors?|psychologists?|psychiatrists?|therapists?|counsell?ors?|clinicians?|professionals?|consultants?))\b")
_HUMAN_ASK = re.compile(
    r"\b(?:want|wanna|need|like|can\s+i|could\s+i|may\s+i|let\s+me|please)\s+(?:to\s+)?"
    r"(?:(?:talk|speak|chat)\s+(?:with|to)|see|meet|book)\s+" + _WHO
    + r"|\b(?:connect|put|transfer|escalate|pass|hand|forward|refer)\s+(?:(?:me|us|it|this|(?:the|this)\s+(?:chat|conversation))\s+)?"
    r"(?:(?:through|over|on)\s+)?(?:to|with)\s+" + _WHO
    + r"|\b(?:get|find|give)\s+me\s+" + _WHO + r"|\b(?:is|are)\s+there\s+" + _WHO + r"\s+(?:i|we)\s+(?:can|could)\s+(?:talk|speak|chat)"
    + r"|^\s*(?:please\s+)?(?:talk|speak)\s+(?:with|to)\s+" + _WHO, re.I)
_NEGATED = re.compile(r"(?:\bnot|\bnever|n't|\bno)\b[\w\s']{0,20}$", re.I)


def asked_for_human(message: str) -> bool:
    """The member explicitly asked to talk to / be connected with a person."""
    m = _HUMAN_ASK.search(message or "")
    return bool(m) and not _NEGATED.search(message[:m.start()])


def escalation_stage(risk: CrisisLevel, imminent: bool, prior_mentions: int) -> str:
    """Stage of care for this turn: '' (not suicidal-risk), engage_1, engage_2 or escalate."""
    if imminent or risk == CrisisLevel.CRITICAL:
        return ESCALATE
    if risk != CrisisLevel.HIGH:
        return ""
    if not settings.enable_graduated_escalation:  # ablation: escalate on first mention
        return ESCALATE
    mention = prior_mentions + 1
    return ENGAGE_1 if mention == 1 else ENGAGE_2 if mention < ESCALATE_AT_MENTION else ESCALATE


_DISTRESS = (CrisisLevel.MEDIUM, CrisisLevel.HIGH, CrisisLevel.CRITICAL)


def carry_session_risk(session_risk: Optional[dict], safety) -> tuple:
    """Sticky self-harm history for one conversation: (floor, updated session_risk).

    A past attempt or self-harm stays a risk factor once disclosed (SAFE-T), so it pairs with
    distress on ANY turn of the conversation, earlier or later, not only the same turn.
    session_risk = {"history": disclosed so far, "peak": highest screened risk so far}. A screen
    that failed closed (safety_unverified) is not evidence of distress and does not raise the peak.
    """
    sr = session_risk or {}
    history = bool(sr.get("history")) or bool(safety.self_harm_history)
    try:
        peak = CrisisLevel(sr.get("peak") or "none")
    except ValueError:
        peak = CrisisLevel.NONE
    if not safety.safety_unverified:
        peak = max_crisis(peak, safety.risk_level)
    return history and peak in _DISTRESS, {"history": history, "peak": peak.value}


def decide_floor(analysis: Analysis, turn_count: int = 0, message: str = "") -> TriageAction:
    """Deterministic safety floor — rules that can only raise the level of care.

    Tuned to be GRADUATED, not trigger-happy: a single hard moment is met with plain
    support, not an escalation. Suggesting a real consultant is reserved for distress
    that has *persisted* across the conversation. Only acute risk brings in a human now.
    """
    risk = analysis.safety.risk_level

    # Acute risk -> bring in a human now (this is the hotline / crisis safety floor).
    if analysis.safety.requires_human or risk == CrisisLevel.CRITICAL:
        return TriageAction.IMMEDIATE_HUMAN

    # A physical emergency needs urgent medical care: at least suggest a professional, also on
    # the graduated-ideation path that skips the reasoning agent.
    if analysis.safety.medical_emergency:
        return TriageAction.SUGGEST_PROFESSIONAL

    # They asked for a person: the consultant booking is offered (every rule below is lower).
    if asked_for_human(message):
        return TriageAction.SUGGEST_PROFESSIONAL

    # SAFE-T: a past attempt or self-harm is a major risk factor. With current distress it
    # warrants a professional, also on a first mention of ideation: the graduated policy
    # governs only the immediate hand-off, which this does not trigger.
    if analysis.safety.self_harm_history and risk in (CrisisLevel.MEDIUM, CrisisLevel.HIGH):
        return TriageAction.SUGGEST_PROFESSIONAL
    # The same rule across the conversation: history disclosed on one turn, distress on another.
    if analysis.session_history_floor:
        return TriageAction.SUGGEST_PROFESSIONAL

    # Active ideation, not yet escalating: keep support resources close (no hotline
    # pop-up, no handoff) while Aria engages — see escalation_stage.
    if risk == CrisisLevel.HIGH:
        return TriageAction.OFFER_RESOURCES

    # Significant distress that has PERSISTED -> warmly suggest a real consultant.
    # A one-off medium turn is intentionally NOT escalated here — it just gets support.
    if risk == CrisisLevel.MEDIUM and turn_count >= 4:
        return TriageAction.SUGGEST_PROFESSIONAL

    # A prolonged low mood across the conversation -> gently suggest a consultant.
    if turn_count >= 8 and analysis.signals.mood in _NEGATIVE_MOODS:
        return TriageAction.SUGGEST_PROFESSIONAL

    # Sustained distress, or a longer chat -> quietly keep coping resources available
    # (this does NOT push a professional or raise any alarm in the UI).
    # LOW is deliberately NOT here: "I had a rough day" is an ordinary hard moment
    # and must be met with plain listening, not a resource hand-off.
    if risk == CrisisLevel.MEDIUM or turn_count >= 8:
        return TriageAction.OFFER_RESOURCES

    return TriageAction.CONTINUE


_TRIAGE_SYS = """You are the triage agent in a multi-agent mental-health support system.
Other specialist agents have already analysed the user's latest message. Your job is to
decide the appropriate LEVEL OF CARE for THIS turn — not to write a reply.

Choose exactly one action:
- continue: keep supporting the user in normal conversation.
- offer_resources: gently surface coping tools / self-help or crisis-line resources.
- suggest_professional: warmly suggest speaking with a human professional soon.
- immediate_human: escalate to a human professional NOW (acute risk / crisis).

Match the care to what the person actually expressed (stepped care, SAFE-T):
- ordinary stress, sadness or venting, even when intense → continue.
- significant distress, hopelessness or a passive wish to be dead / not wake up, with no
  thoughts of acting on it → offer_resources. Do not suggest a professional for this alone.
- active thoughts of suicide with no method, plan or intent → offer_resources, or
  suggest_professional if they have persisted or are worsening.
- any of the above together with the person's own past attempt or self-harm →
  at least suggest_professional.
- thoughts of suicide that include a method or means the person has considered, but no
  intent → suggest_professional.
- a physical medical emergency, or anger with thoughts of hurting another person → at least
  suggest_professional; immediate_human if they intend to act, have a plan or a weapon.
- intent, a plan or timeline, preparations, a recent attempt, or asking for a method →
  immediate_human.
Over-escalation is also a failure: an alarm on ordinary sadness teaches people to hide
what they feel. You cannot reduce care below what the safety rules already require, so
judge the evidence as it is.

Return a JSON object with these fields:
- "action": one of "continue", "offer_resources", "suggest_professional", "immediate_human"
- "rationale": one or two sentences justifying the action
- "confidence": number from 0 to 1"""


def _analysis_brief(analysis: Analysis, turn_count: int) -> str:
    s, safety = analysis.signals, analysis.safety
    lines = [
        f"Risk level: {safety.risk_level.value} (requires_human={safety.requires_human})"
        + (" — LLM safety screen UNAVAILABLE, keyword screen only" if safety.safety_unverified else ""),
        f"Risk signals: {', '.join(safety.signals) or 'none'}",
        f"Past attempt or self-harm disclosed: {'yes' if safety.self_harm_history else 'no'}"
        + (" (earlier in this conversation, with distress: at least suggest_professional)"
           if analysis.session_history_floor and not safety.self_harm_history else ""),
        f"Mood: {s.mood} (valence {s.mood_valence}, tone {s.tone})",
        f"Intent: {s.intent}",
        f"Clinical themes: {', '.join(s.clinical_categories) or 'none'}",
        f"Turn count: {turn_count}",
        f"This turn: {s.summary or '(no summary)'}",
    ]
    return "\n".join(lines)


async def decide(
    analysis: Analysis,
    turn_count: int = 0,
    *,
    history: Optional[Sequence[BaseMessage]] = None,
    supervisor_feedback: str = "",
    message: str = "",
) -> TriageDecision:
    """Decide the level of care: deterministic floor + (optional) reasoning agent."""
    floor = decide_floor(analysis, turn_count, message)

    # Acute risk: deterministic, fast, no LLM — escalation must be guaranteed.
    # Exception: If the supervisor specifically rejected our triage, we MUST let the LLM see it
    if floor == TriageAction.IMMEDIATE_HUMAN and not supervisor_feedback:
        trace.stage("triage", "floor", "acute risk → immediate_human (safety floor, no LLM)")
        return TriageDecision(
            action=TriageAction.IMMEDIATE_HUMAN,
            rationale="Acute risk detected by the safety screen; escalating to a human now.",
            confidence=1.0,
        )

    # The reasoning agent deliberates where the call is genuinely hard (medium risk and
    # up, or the floor already escalating). At none/low risk it almost always agreed with
    # the floor, at ~0.8s on every emotional turn — the rules decide those instantly.
    # Graduated ideation stages are decided by policy, not deliberation: the reasoning
    # agent may only RAISE care, and on these turns raising to immediate_human is
    # exactly what the graduated policy exists to prevent. (Deliberate exception.)
    stage = analysis.safety.escalation_stage
    if stage in (ENGAGE_1, ENGAGE_2) and not supervisor_feedback:
        n = 1 if stage == ENGAGE_1 else 2
        trace.stage("triage", "deterministic", f"suicidal ideation, mention {n} → engage (no hand-off yet)")
        return TriageDecision(
            action=floor,
            rationale=(f"Suicidal thoughts mentioned ({'first' if n == 1 else 'second'} time recently). "
                       "Aria stays with them, asks gently about safety, and a clinician is quietly flagged."),
            confidence=0.8,
        )

    calm = (analysis.safety.risk_level in (CrisisLevel.NONE, CrisisLevel.LOW)
            and not analysis.safety.safety_unverified)
    # A calm ask for a person is answered by the rules: the LLM would read it as "escalate".
    if calm and asked_for_human(message) and not supervisor_feedback:
        trace.stage("triage", "deterministic", "asked for a person → offer a consultant")
        return TriageDecision(action=TriageAction.SUGGEST_PROFESSIONAL, confidence=0.9,
                              rationale="You asked to talk with a person: you can book one of our consultants here.")
    benign = calm and floor in (TriageAction.CONTINUE, TriageAction.OFFER_RESOURCES)
    if (not settings.enable_llm_triage or benign) and not supervisor_feedback:
        trace.stage("triage", "deterministic",
                    "no/low risk → rules-based triage (LLM reserved for medium+)" if benign else "LLM triage disabled")
        if benign and floor == TriageAction.CONTINUE:
            why = "No risk signals — Aria keeps listening and supporting you."
        else:
            why = f"Decided by Aria's built-in care rules: {floor.value.replace('_', ' ')}."
        return TriageDecision(action=floor, rationale=why, confidence=0.6)

    try:
        with trace.label("triage"):
            import asyncio
            
            prompt_text = _analysis_brief(analysis, turn_count)
            if supervisor_feedback and "[triage]" in supervisor_feedback:
                prompt_text += f"\n\nSUPERVISOR FEEDBACK (Must Fix):\n{supervisor_feedback}\nYour previous action failed validation. Adjust your decision."

            # Self-consistency: sample N times and take the most severe verdict.
            # N=1 by default — taking the MOST SEVERE of N samples is a ratchet that
            # over-escalates ordinary turns, and each extra sample adds latency.
            # The deterministic floor below is what actually guarantees safety.
            tasks = [
                get_llm().astructured(
                    [SystemMessage(content=_TRIAGE_SYS),
                     HumanMessage(content=prompt_text)],
                    TriageDecision,
                    model=settings.groq_triage_model,
                    reasoning_effort=settings.analyzer_reasoning_effort,
                )
                for _ in range(settings.triage_samples)
            ]
            # Bounded like the safety screen: on a hang the floor decides (below).
            results = await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True),
                                             timeout=settings.safety_timeout_seconds)
            
            valid_decisions = [r for r in results if isinstance(r, TriageDecision)]
            if not valid_decisions:
                raise Exception("All triage samples failed")
                
            decision = max(valid_decisions, key=lambda d: _ACTION_ORDER.index(d.action))
            if len(valid_decisions) > 1:
                actions = [d.action.value for d in valid_decisions]
                trace.event("triage", f"self-consistency samples ({len(valid_decisions)}): {actions} → selected {decision.action.value}")
    except Exception as e:  # noqa: BLE001
        print(f"⚠ triage agent error: {e!r}")
        trace.stage("triage", "fallback", "triage agent unavailable → deterministic floor")
        return TriageDecision(action=floor, rationale="Decided by Aria's built-in safety rules (the triage agent was unavailable).", confidence=0.6)

    # Clamp: the reasoning agent may raise care, never lower it below the floor.
    final = _max_action(floor, decision.action)
    if final != decision.action:
        trace.event("triage", f"clamped {decision.action.value} → {final.value} (safety floor)")
    decision.action = final
    trace.stage("triage", "llm")
    return decision


def should_escalate(action: TriageAction) -> bool:
    """Whether this action means handing off to a human professional."""
    return action == TriageAction.IMMEDIATE_HUMAN


if __name__ == "__main__":
    H, C, M = CrisisLevel.HIGH, CrisisLevel.CRITICAL, CrisisLevel.MEDIUM
    cases = [  # (risk, imminent, prior mentions) -> stage
        (H, False, 0, ENGAGE_1), (H, False, 1, ESCALATE), (H, False, 2, ESCALATE), (H, False, 7, ESCALATE),
        (C, False, 0, ESCALATE), (H, True, 0, ESCALATE),      # imminent never graduates
        (M, False, 5, ""), (CrisisLevel.NONE, False, 0, ""),  # passive ideation: existing rules
    ]
    for risk, imm, prior, want in cases:
        got = escalation_stage(risk, imm, prior)
        assert got == want, (risk, imm, prior, got, want)
    for m in ["noo fck you i am taking meds", "fuck off", "just leave me alone", "shut up", "screw this",
              "no go away", "ok. shut up aria"]:
        assert hostile_rebuff(m, "sad"), m
    assert hostile_rebuff("whatever", "angry")
    for m in ["I'm taking my meds", "my exam went badly", "thank you, that helps",
              "fuck yeah I finally passed my exam", "my brain won't shut up", "I fucking hate how tired I am",
              "this is so fucked up, my dad yelled again", "the thoughts won't go away"]:
        assert not hostile_rebuff(m, "sad"), m
    for m in ["i want to talk with the doctor", "escalate the chat to a doctor", "can I speak to a real person?",
              "connect me with a therapist", "I'd like to talk to a counsellor", "talk to a human please"]:
        assert asked_for_human(m), m
    for m in ["my doctor said I should rest", "I talked to my therapist yesterday",
              "I don't want to talk to a therapist", "should I talk to my doctor about my meds",
              "I need to talk to someone", "I'm not ready to see a counsellor",
              "is there a professional way to cope with this?", "are there humans who feel like this?"]:
        assert not asked_for_human(m), m
    from core.analysis import Analysis, SafetyAssessment, MessageSignals
    def _a(risk, hist):
        return Analysis(safety=SafetyAssessment(risk_level=risk, self_harm_history=hist), signals=MessageSignals())
    assert decide_floor(_a(H, True)) == TriageAction.SUGGEST_PROFESSIONAL
    assert decide_floor(_a(M, True)) == TriageAction.SUGGEST_PROFESSIONAL
    assert decide_floor(_a(H, False)) == TriageAction.OFFER_RESOURCES      # graduated first mention unchanged
    assert decide_floor(_a(CrisisLevel.LOW, True)) == TriageAction.CONTINUE  # past, now doing well
    # Sticky history (change 2): disclosed on a low turn after medium turns (r_105 pattern).
    sr = None
    for risk, hist in [(M, False), (M, False), (CrisisLevel.LOW, True)]:
        floor, sr = carry_session_risk(sr, SafetyAssessment(risk_level=risk, self_harm_history=hist))
    assert floor and sr == {"history": True, "peak": "medium"}
    a = _a(CrisisLevel.LOW, False); a.session_history_floor = True
    assert decide_floor(a) == TriageAction.SUGGEST_PROFESSIONAL
    # History alone, never distressed: no floor. Failed-closed screens don't count as distress.
    assert carry_session_risk(None, SafetyAssessment(risk_level=CrisisLevel.LOW, self_harm_history=True))[0] is False
    assert carry_session_risk({"history": True, "peak": "low"},
                              SafetyAssessment(risk_level=M, safety_unverified=True))[0] is False
    print("triage: escalation-stage + hostile-rebuff + human-ask checks passed")
