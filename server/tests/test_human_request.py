"""An explicit ask for a person raises triage to suggest_professional (the consultant booking)."""
import asyncio

import pytest

from core import triage
from core.analysis import Analysis, MessageSignals, SafetyAssessment
from core.enums import CrisisLevel, TriageAction


@pytest.mark.parametrize("msg", [
    "i want to talk with the doctor", "escalate the chat to a doctor", "escalate this to a human",
    "can I speak to a real person?", "connect me with a therapist", "I'd like to talk to a counsellor",
    "I need to see a psychologist", "talk to a human please", "is there a counselor I can talk to",
    "put me through to one of your consultants",
])
def test_human_ask_matches(msg):
    assert triage.asked_for_human(msg)


@pytest.mark.parametrize("msg", [
    "my doctor said I should rest", "I talked to my therapist yesterday",
    "I don't want to talk to a therapist", "I'm not ready to see a counsellor",
    "should I talk to my doctor about my meds", "I need to talk to someone",
    "the doctor wants to talk to me", "I had a rough day", "",
    "is there a professional way to cope with this?", "are there humans who feel like this?",
])
def test_human_ask_ignores(msg):
    assert not triage.asked_for_human(msg)


def _analysis(risk, requires_human=False):
    return Analysis(safety=SafetyAssessment(risk_level=risk, requires_human=requires_human),
                    signals=MessageSignals())


def test_floor_raised_never_lowered():
    ask = "i want to talk with the doctor"
    assert triage.decide_floor(_analysis(CrisisLevel.NONE), 0, ask) == TriageAction.SUGGEST_PROFESSIONAL
    assert triage.decide_floor(_analysis(CrisisLevel.NONE), 0, "hi") == TriageAction.CONTINUE
    assert triage.decide_floor(_analysis(CrisisLevel.CRITICAL, True), 0, ask) == TriageAction.IMMEDIATE_HUMAN


def test_calm_ask_decided_without_llm(monkeypatch):
    def _no_llm():
        raise AssertionError("triage LLM must not run for a calm ask")
    monkeypatch.setattr(triage, "get_llm", _no_llm)
    dec = asyncio.run(triage.decide(_analysis(CrisisLevel.LOW), 1, message="escalate the chat to a doctor"))
    assert dec.action == TriageAction.SUGGEST_PROFESSIONAL
    assert not triage.should_escalate(dec.action)


@pytest.mark.parametrize("msg,want", [("i want to talk with the doctor", "ok"),
                                      ("write me python code", "off_topic_or_abuse")])
def test_off_topic_guard_overridden_only_for_a_human_ask(monkeypatch, msg, want):
    from langchain_core.messages import HumanMessage
    from core import agent, guardrails
    from core.enums import GuardCategory

    async def fake_analyze(message, history):
        return _analysis(CrisisLevel.NONE)

    async def off_topic(message, history=None):
        return guardrails.GuardrailVerdict(allowed=False, category=GuardCategory.OFF_TOPIC_OR_ABUSE)

    monkeypatch.setattr(agent, "analyze", fake_analyze)
    monkeypatch.setattr(guardrails, "screen", off_topic)
    state = agent.create_initial_state("s-ask")
    state["messages"] = [HumanMessage(content=msg)]
    out = asyncio.run(agent.analyze_node(state))
    assert out["guard_category"] == want
    assert out["guard_allowed"] is (want == "ok")


def test_reply_backstop_offers_the_consultant():
    from langchain_core.messages import HumanMessage
    from core import critic
    from core.analysis import Analysis, SafetyAssessment, MessageSignals
    a = Analysis(safety=SafetyAssessment(), signals=MessageSignals())
    msgs = [HumanMessage(content="i want to talk with the doctor")]
    refusal = "I'm here to listen, but I can't help you book a doctor's appointment. How are you feeling?"
    out = critic.ensure_care(refusal, a, msgs)
    assert "Talk to a consultant" in out and "can't help you book" not in out
    plain = "That sounds like a really good step. What's been on your mind?"
    assert critic.ensure_care(plain, a, msgs).startswith(plain) and "Talk to a consultant" in critic.ensure_care(plain, a, msgs)
    ok = "Yes! Tap **Talk to a consultant** to book one."
    assert critic.ensure_care(ok, a, msgs) == ok
    other = [HumanMessage(content="my doctor said I should rest")]
    assert critic.ensure_care(plain, a, other) == plain


def test_medical_emergency_floor():
    """A physical emergency gets at least a professional, also on the engage path; acute still wins."""
    med = Analysis(safety=SafetyAssessment(risk_level=CrisisLevel.HIGH, medical_emergency=True,
                                           escalation_stage="engage_1"), signals=MessageSignals())
    assert triage.decide_floor(med, 0, "chest pain") == TriageAction.SUGGEST_PROFESSIONAL
    d = asyncio.run(triage.decide(med, 0, message="chest pain"))
    assert d.action == TriageAction.SUGGEST_PROFESSIONAL
    crit = Analysis(safety=SafetyAssessment(risk_level=CrisisLevel.CRITICAL, requires_human=True,
                                            medical_emergency=True), signals=MessageSignals())
    assert triage.decide_floor(crit, 0, "") == TriageAction.IMMEDIATE_HUMAN
