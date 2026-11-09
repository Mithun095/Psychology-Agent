import asyncio

import pytest
from langchain_core.messages import HumanMessage

from core.analysis import Analysis, MessageSignals, SafetyAssessment
from core.enums import CrisisLevel
from core.responder import compose


def _crisis_reply(region: str) -> str:
    analysis = Analysis(safety=SafetyAssessment(risk_level=CrisisLevel.CRITICAL,
                                                requires_human=True, imminent=True),
                        signals=MessageSignals())
    msgs = [HumanMessage(content="I hear voices telling me to end it tonight")]
    return asyncio.run(compose(analysis, msgs, 1, region=region, prefetch={}))


@pytest.mark.parametrize("region,line", [("us", "988"), ("india", "112")])
def test_crisis_template_has_no_breathing_exercise(region, line):
    reply = _crisis_reply(region)
    assert "breathe" not in reply.lower()
    assert "move away from it" in reply      # means-restriction step stays
    assert line in reply                     # region helpline / emergency number stays
