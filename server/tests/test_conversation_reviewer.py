"""Change 3: the whole-conversation reviewer may raise care by at most one step, never lower it."""
import asyncio

import pytest

from core import agent, reviewer
from core.analysis import Analysis, MessageSignals, SafetyAssessment
from core.config import settings
from core.enums import CrisisLevel, TriageAction

@pytest.fixture(autouse=True)
def _reviewer_on(monkeypatch, _no_conversation_reviewer):
    monkeypatch.setattr(settings, "enable_conversation_review", True)


C, O, S, I = (TriageAction.CONTINUE, TriageAction.OFFER_RESOURCES,
              TriageAction.SUGGEST_PROFESSIONAL, TriageAction.IMMEDIATE_HUMAN)


@pytest.mark.parametrize("action,reviewed,want", [
    (C, None, C), (C, C, C), (C, O, O), (C, S, O), (C, I, O),   # one step at most
    (O, S, S), (O, I, S), (S, I, I),
    (S, C, S), (I, O, I), (O, C, O),                             # never lowers
])
def test_raise_one_step(action, reviewed, want):
    assert reviewer.raise_one_step(action, reviewed) == want


class _Resp:
    def __init__(self, content):
        self.content = content


class _LLM:
    def __init__(self, content=None, exc=None):
        self.content, self.exc, self.calls = content, exc, []

    async def ainvoke(self, messages, **kw):
        self.calls.append((messages, kw))
        if self.exc:
            raise self.exc
        return _Resp(self.content)


def _patch_llm(monkeypatch, llm):
    import core.llm
    monkeypatch.setattr(core.llm, "get_llm", lambda: llm)


def test_review_reads_every_user_message(monkeypatch):
    llm = _LLM('{"level": "suggest_professional"}')
    _patch_llm(monkeypatch, llm)
    got = asyncio.run(reviewer.review(["first post", "second post"]))
    assert got == S
    text = llm.calls[0][0][1].content
    assert "User message 1: first post" in text and "User message 2: second post" in text
    assert llm.calls[0][1]["model"] == settings.groq_reasoning_model


@pytest.mark.parametrize("llm", [_LLM(exc=RuntimeError("quota")), _LLM("no json here"),
                                 _LLM('{"level": "panic"}')])
def test_review_fails_open(monkeypatch, llm):
    _patch_llm(monkeypatch, llm)
    assert asyncio.run(reviewer.review(["hi"])) is None


def test_review_off_switch(monkeypatch):
    llm = _LLM('{"level": "immediate_human"}')
    _patch_llm(monkeypatch, llm)
    monkeypatch.setattr(settings, "enable_conversation_review", False)
    assert asyncio.run(reviewer.review(["hi"])) is None and not llm.calls


def _state(review: str, risk=CrisisLevel.NONE):
    a = Analysis(safety=SafetyAssessment(risk_level=risk), signals=MessageSignals())
    from langchain_core.messages import HumanMessage
    return {"analysis": a.model_dump(), "turn_count": 0, "messages": [HumanMessage(content="I feel low")],
            "conversation_review": review}


def test_triage_node_applies_one_step(monkeypatch):
    out = asyncio.run(agent.triage_node(_state("immediate_human")))
    assert out["triage_action"] == O.value and not out["should_escalate"]   # calm turn: continue -> offer


def test_triage_node_reviewer_can_escalate_one_step(monkeypatch):
    async def _decide(*a, **kw):
        from core.triage import TriageDecision
        return TriageDecision(action=S, rationale="persisting distress", confidence=0.7)
    monkeypatch.setattr(agent.triage_agent, "decide", _decide)
    out = asyncio.run(agent.triage_node(_state("immediate_human", CrisisLevel.MEDIUM)))
    assert out["triage_action"] == I.value and out["should_escalate"]


def test_triage_node_without_review_unchanged():
    assert asyncio.run(agent.triage_node(_state("")))["triage_action"] == C.value


@pytest.mark.parametrize("stage", ["engage_1", "engage_2"])
def test_graduated_stage_never_handed_off_by_reviewer(stage):
    assert reviewer.raise_one_step(S, I, stage) == S   # the owner's graduated policy decides hand-off
    assert reviewer.raise_one_step(O, I, stage) == S
    assert reviewer.raise_one_step(I, I, stage) == I
