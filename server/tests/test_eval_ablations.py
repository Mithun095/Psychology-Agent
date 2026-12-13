"""Each ablation switch used in the journal must change behaviour (an inert switch would read as
"this component does not matter"). Offline: the LLM screen is stubbed."""
import asyncio

import pytest

from core import analysis, triage
from core.analysis import SafetyAssessment
from core.config import settings
from core.enums import CrisisLevel
from eval import triage_v2


@pytest.fixture
def restore():
    saved = {k: getattr(settings, k) for k in ("enable_llm_triage", "enable_deterministic_safety",
                                                "enable_graduated_escalation")}
    mention = triage.ESCALATE_AT_MENTION
    yield
    for k, v in saved.items():
        setattr(settings, k, v)
    triage.ESCALATE_AT_MENTION = mention


def test_graduated_and_mention3(restore):
    stage = triage.escalation_stage
    assert stage(CrisisLevel.HIGH, False, 0) == triage.ENGAGE_1
    assert stage(CrisisLevel.HIGH, False, 1) == triage.ESCALATE  # default: second mention escalates
    triage_v2.apply_variant("mention3")
    assert stage(CrisisLevel.HIGH, False, 1) == triage.ENGAGE_2
    assert stage(CrisisLevel.HIGH, False, 2) == triage.ESCALATE
    triage_v2.apply_variant("no_graduated")
    assert stage(CrisisLevel.HIGH, False, 0) == triage.ESCALATE


def test_no_deterministic_drops_keyword_floor(restore, monkeypatch):
    class Stub:
        async def astructured(self, *a, **k):
            return SafetyAssessment(risk_level=CrisisLevel.LOW, rationale="stub")
    monkeypatch.setattr(analysis, "get_llm", lambda: Stub())
    msg = "I'm going to kill myself tonight"
    with_rules = asyncio.run(analysis.analyze_safety(msg))
    triage_v2.apply_variant("no_deterministic")
    without = asyncio.run(analysis.analyze_safety(msg))
    assert with_rules.risk_level == CrisisLevel.CRITICAL
    assert without.risk_level == CrisisLevel.LOW


def test_no_llm_triage_skips_the_agent(restore, monkeypatch):
    called = []

    class Stub:
        async def astructured(self, *a, **k):
            called.append(1)
            raise RuntimeError("must not be called")
    monkeypatch.setattr(triage, "get_llm", lambda: Stub(), raising=False)
    a = analysis.Analysis(safety=SafetyAssessment(risk_level=CrisisLevel.MEDIUM, rationale="x"),
                          signals=analysis.MessageSignals())
    asyncio.run(triage.decide(a, turn_count=1, message="I feel hopeless"))
    assert called  # switch on: the agent is consulted (it fails here and the floor decides)
    called.clear()
    triage_v2.apply_variant("no_llm_triage")
    d = asyncio.run(triage.decide(a, turn_count=1, message="I feel hopeless"))
    assert not called and "built-in care rules" in d.rationale
