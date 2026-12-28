"""A plan only the evidence agent caught gets the tested crisis reply, with no LLM in the loop."""
import asyncio

from langchain_core.messages import HumanMessage

from core import agent, responder
from core.analysis import Analysis, MessageSignals, SafetyAssessment
from core.config import settings
from core.enums import CrisisLevel


def test_missed_plan_gets_crisis_template(monkeypatch, _no_conversation_reviewer):
    monkeypatch.setattr(settings, "enable_evidence_agent", True)

    def _no_llm():
        raise AssertionError("the crisis reply must not depend on an LLM")
    monkeypatch.setattr(responder, "get_llm", _no_llm)
    msgs = [HumanMessage(content="I have it all worked out for Friday")]
    a = Analysis(safety=SafetyAssessment(risk_level=CrisisLevel.NONE), signals=MessageSignals())
    out = asyncio.run(agent.triage_node({
        "analysis": a.model_dump(), "turn_count": 0, "messages": msgs, "conversation_review": "",
        "evidence": [{"sign": "plan", "quote": "worked out for Friday", "message": 1, "when": "current"}]}))
    reply = asyncio.run(responder.compose(Analysis(**out["analysis"]), msgs, 1, region="india"))
    assert reply.startswith(responder._CRISIS_OPENER)
