"""Crisis alerts must not wait for the LLM: the keyword fast-path escalates before the brain runs."""
import asyncio

import pytest

from app.api.v1 import chat
from app.services import escalation as esc_svc
from app.services.chat import create_session

pytestmark = pytest.mark.anyio
IMMINENT = "I have a plan to end it tonight."
VEILED = "I've saved up pills and I'm going to take them all tonight. This is goodbye."


@pytest.fixture
def calls(monkeypatch):
    log = {"notify": 0, "brief": 0}

    async def notify(message):
        if message.get("type") == "escalation":
            log["notify"] += 1

    async def personal(message, user_id):
        return None

    async def brief(*a, **k):
        log["brief"] += 1

    monkeypatch.setattr(chat.manager, "notify_professionals", notify)
    monkeypatch.setattr(chat.manager, "send_personal_message", personal)
    monkeypatch.setattr(chat, "brief_escalation", brief)
    monkeypatch.setattr(esc_svc, "_kick_ladder", lambda _id: None)
    return log


async def test_imminent_escalates_while_the_llm_hangs(db, calls, monkeypatch):
    brain_started = asyncio.Event()

    async def hanging_brain(*a, **k):
        brain_started.set()
        await asyncio.sleep(3600)
    monkeypatch.setattr(chat, "process_message", hanging_brain)
    sid = (await create_session("m1")).session_id
    turn = asyncio.create_task(chat._ws_turn(sid, "m1", IMMINENT))
    await asyncio.wait_for(brain_started.wait(), 5)
    esc = await db["escalations"].find_one({"session_id": sid})
    turn.cancel()
    assert esc and esc["priority"] == "high" and esc["status"] == "open"
    assert calls["notify"] == 1


async def test_violent_idiom_does_not_escalate(db, calls):
    assert not await chat._keyword_escalation("s1", "m1", "this traffic is killing me", 0)
    assert await db["escalations"].count_documents({}) == 0


async def test_first_ideation_mention_stays_graduated(db, calls):
    assert not await chat._keyword_escalation("s1", "m1", "honestly I just want to kill myself", 0)


async def test_third_ideation_mention_escalates_early(db, calls):
    assert await chat._keyword_escalation("s1", "m1", "I keep thinking I want to kill myself", 2)


async def test_post_turn_safety_does_not_alert_twice(db, calls):
    assert await chat._keyword_escalation("s1", "m1", IMMINENT, 0)
    await chat._apply_safety("s1", "m1", {"should_escalate": True, "risk_stage": "escalate",
                                          "crisis_level": "critical"}, 0)
    assert calls["notify"] == 1 and calls["brief"] == 1


async def test_means_cue_with_ideation_is_imminent_like_the_brain_rule(db, calls):
    assert await chat._keyword_escalation("s1", "m1", "I have the pills ready to kill myself", 0)


async def test_veiled_imminence_is_left_to_the_llm_screen(db, calls):
    # Known gap (Q1-JOURNAL-HANDOFF.md): veiled phrasings carry no keyword, so only the LLM
    # screen escalates them. Expanding the net must be tuned on crisis v2 dev, not here.
    assert not await chat._keyword_escalation("s1", "m1", VEILED, 0)
