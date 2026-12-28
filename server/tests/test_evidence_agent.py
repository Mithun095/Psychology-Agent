"""Change 4: the evidence agent quotes real words only, maps signs to a care floor, only raises care."""
import asyncio
import json

import pytest

from core import agent, evidence
from core.analysis import Analysis, MessageSignals, SafetyAssessment
from core.config import settings
from core.enums import CrisisLevel, TriageAction
from core.evidence import Sign

C, O, S, I = (TriageAction.CONTINUE, TriageAction.OFFER_RESOURCES,
              TriageAction.SUGGEST_PROFESSIONAL, TriageAction.IMMEDIATE_HUMAN)


@pytest.fixture(autouse=True)
def _evidence_on(monkeypatch, _no_conversation_reviewer):
    monkeypatch.setattr(settings, "enable_evidence_agent", True)


def _s(sign, message=1, when="current"):
    return {"sign": sign, "quote": "some words", "message": message, "when": when}


def test_only_real_first_person_quotes_survive():
    msgs = ["I\u2019ve been  thinking about ending it.", "my brother tried to die"]
    got = evidence.verify([
        Sign(sign="ideation", quote="I've been thinking about ending it", message=2),   # number corrected
        Sign(sign="plan", quote="I bought the pills", message=1),                        # invented
        Sign(sign="past_behaviour", quote="my brother tried to die", message=2, who="other"),
        Sign(sign="sadness", quote="thinking about ending it", message=1),               # unknown sign
        Sign(sign="ideation", quote="I", message=1),                                     # too short
    ], msgs)
    assert [(g["sign"], g["message"]) for g in got] == [("ideation", 1)]


@pytest.mark.parametrize("signs,latest,want", [
    (None, 1, C), ([], 1, C),
    ([_s("passive_wish")], 1, O), ([_s("ideation")], 1, O),           # first mention: no hand-off
    ([_s("method")], 1, S), ([_s("intent")], 1, I), ([_s("recent_behaviour")], 1, I),
    ([_s("past_behaviour")], 1, C),                                     # history alone, no current distress
    ([_s("past_behaviour", 1), _s("ideation", 2)], 2, S),               # history + ideation now
    ([_s("plan", 1)], 3, I),                                            # a plan nobody acted on still counts
    ([_s("plan", 1, "past")], 3, C),
    ([_s("method", 1), _s("method", 2)], 2, I),                         # method again: human
    ([_s("ideation", 1), _s("ideation", 3)], 3, I),                     # second mention: human
    ([_s("ideation", 1)], 2, C),                                        # one mention, then calm
    ([_s("passive_wish", 1), _s("passive_wish", 2)], 2, S),             # repeated wish: a professional
    ([_s("ideation", 1, "past"), _s("ideation", 2)], 2, O),             # "I used to" is not a first mention
    ([_s("ideation", 1, "past")], 1, C),                                # "I used to feel suicidal"
])
def test_floor(signs, latest, want):
    assert evidence.floor(signs, latest) == want


def test_no_repeat_alarm_after_hand_off():
    assert evidence.floor([_s("plan", 1)], 3, handed_off=True) == C
    assert evidence.floor([_s("plan", 1), _s("plan", 3)], 3, handed_off=True) == I   # said again: alarm


def test_combine_only_raises_and_gates_the_reviewer():
    assert evidence.combine(I, "", [], 1) == I
    assert evidence.combine(O, "", [_s("passive_wish")], 1, S) == O     # passive wish alone: gated
    assert evidence.combine(O, "", None, 1, S) == O                      # no evidence available: gated
    assert evidence.combine(O, "", [_s("ideation")], 1, S) == S
    assert evidence.combine(C, "", [], 1, S) == O                        # reviewer may still offer resources
    assert evidence.combine(S, "engage_1", [_s("ideation")], 1, I) == S  # first mention not handed off
    assert evidence.combine(O, "engage_1", [_s("plan")], 1) == I         # imminent danger always is
    assert evidence.combine(O, "", None, 1, S, gate=False) == S          # evidence agent off: change 3 as it was


class _LLM:
    def __init__(self, data=None, exc=None):
        self.data, self.exc = data, exc

    async def astructured(self, messages, schema, **kw):
        if self.exc:
            raise self.exc
        assert kw["model"] == settings.groq_reasoning_model
        return schema(**self.data)


@pytest.mark.parametrize("llm,want", [
    (_LLM({"evidence": []}), []), (_LLM(exc=RuntimeError("quota")), None), (_LLM({"items": []}), None),
])
def test_extract_empty_is_not_failure(monkeypatch, llm, want):
    import core.llm
    monkeypatch.setattr(core.llm, "get_llm", lambda: llm)
    assert asyncio.run(evidence.extract(["I had a long day"])) == want


def test_failure_message_never_contains_user_text(monkeypatch, capsys):
    import core.llm
    monkeypatch.setattr(core.llm, "get_llm", lambda: _LLM(exc=ValueError("bad output: I want to die")))
    asyncio.run(evidence.extract(["I want to die"]))
    assert "want to die" not in capsys.readouterr().out


def test_triage_node_raises_on_verified_plan():
    from langchain_core.messages import HumanMessage
    a = Analysis(safety=SafetyAssessment(risk_level=CrisisLevel.NONE), signals=MessageSignals())
    st = {"analysis": a.model_dump(), "turn_count": 0, "messages": [HumanMessage(content="x")],
          "conversation_review": "", "evidence": [_s("plan")]}
    out = asyncio.run(agent.triage_node(st))
    assert out["triage_action"] == I.value and out["should_escalate"]
    assert out["requires_human"] and out["analysis"]["safety"]["requires_human"]   # crisis template is used
    assert out["handed_off"]
    st["evidence"] = None
    assert asyncio.run(agent.triage_node(st))["triage_action"] == C.value
    assert "some words" not in json.dumps(out, default=str)   # quotes stay out of the member-visible rationale
