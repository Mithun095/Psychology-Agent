"""Profile Card: the narrative (LLM) refresh runs per batch of turns, not per turn,
while the cheap deterministic fields still update every turn; chats list with titles."""
from datetime import datetime, timedelta

import pytest

from app.services import profile as prof
from app.services import chat as chat_svc

pytestmark = pytest.mark.anyio


def _result(mood="sad"):
    return {"mood": mood, "crisis_level": "none",
            "analysis": {"signals": {"mood": mood, "summary": "tired", "clinical_categories": ["stress"]}}}


@pytest.fixture
def calls(monkeypatch):
    seen = []

    async def fake_refresh(summary, key_facts, exchanges, facts=None):
        seen.append(len(exchanges))
        return {"rolling_summary": f"summary after {len(exchanges)}", "key_facts": key_facts, "facts": facts or []}

    monkeypatch.setattr(prof, "refresh_profile_narrative", fake_refresh)
    return seen


def test_refresh_due_rules():
    now = datetime(2026, 1, 1, 12, 0)
    fresh = {"rolling_summary": "x", "narrative_updated_at": now}
    turn = [{}]
    assert prof._card_refresh_due({}, turn, now)                          # first card
    assert not prof._card_refresh_due(fresh, turn, now)                   # 1 waiting, recent
    assert not prof._card_refresh_due(fresh, turn * 4, now)               # under the batch size
    assert prof._card_refresh_due(fresh, turn * prof.CARD_REFRESH_TURNS, now)
    later = now + timedelta(seconds=prof.CARD_REFRESH_SECONDS)
    assert prof._card_refresh_due(fresh, turn * 2, later)                 # time-based, 2+ waiting
    assert not prof._card_refresh_due(fresh, turn, later)                 # time alone isn't enough
    assert not prof._card_refresh_due(fresh, [], later)


async def test_batches_llm_calls_but_updates_mood_every_turn(db, calls):
    uid = "u-batch"
    await prof.update_profile_after_turn(uid, "hi, rough week", "I'm here", _result())
    assert calls == [1]  # first card is written straight away
    for i in range(4):
        card = await prof.update_profile_after_turn(uid, f"msg {i}", "reply", _result())
    assert calls == [1]  # 4 queued: no LLM call yet
    assert len(card["mood_trend"]) == 5 and card["turn_count"] == 5  # deterministic: every turn
    card = await prof.update_profile_after_turn(uid, "msg 5", "reply", _result())
    assert calls == [1, 5] and card["rolling_summary"] == "summary after 5"
    pending = await db["card_pending"].find_one({"user_id": uid})
    assert pending["turns"] == []
    # The raw queue never lands on the (shareable) card document.
    assert "turns" not in card and "pending" not in str(card.keys())


async def test_flush_folds_queued_turns(db, calls):
    uid = "u-flush"
    await prof.update_profile_after_turn(uid, "first", "r", _result())
    await prof.update_profile_after_turn(uid, "second", "r", _result())
    assert calls == [1]
    await prof.flush_card(uid)
    assert calls == [1, 1]
    await prof.flush_card(uid)  # nothing queued: no call
    assert calls == [1, 1]


async def test_chat_list_titles_and_skips_empty(db):
    s1 = await chat_svc.create_session("u-chats")
    await chat_svc.create_session("u-chats")  # stays empty
    await chat_svc.save_message(s1.session_id, "user", "  I can't   sleep before exams and it is getting worse every week  ")
    await chat_svc.save_message(s1.session_id, "agent", "That sounds exhausting.")
    chats = await chat_svc.get_user_sessions("u-chats", 10, non_empty=True)
    assert [c["session_id"] for c in chats] == [s1.session_id]
    assert chats[0]["title"].startswith("I can't sleep before exams") and len(chats[0]["title"]) <= 61
    assert chats[0]["last_preview"] == "That sounds exhausting."
    assert len(await chat_svc.get_user_sessions("u-chats", 10)) == 2
