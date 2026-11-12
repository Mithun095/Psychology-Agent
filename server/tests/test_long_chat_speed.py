"""Long chats keep everything (older messages folded into a summary) and a slow
guardrail can no longer hold up a reply."""
import asyncio
import time

import pytest

from app.services import chat as chat_svc
import app.services.brain as brain_svc

pytestmark = pytest.mark.anyio


async def test_older_messages_fold_into_summary_in_batches(db, monkeypatch):
    seen = []

    async def fake_summary(previous, messages):
        seen.append([m["content"] for m in messages])
        return (previous + " | " if previous else "") + f"{len(messages)} older"

    monkeypatch.setattr(brain_svc, "summarize_chat", fake_summary)
    s = await chat_svc.create_session("u-long")
    sid = s.session_id

    async def say(n):
        for i in range(n):
            await chat_svc.save_message(sid, "user" if i % 2 == 0 else "agent", f"m{say.k}")
            say.k += 1
    say.k = 0

    await say(chat_svc.CONTEXT_RECENT + chat_svc.SUMMARY_BATCH - 1)
    await chat_svc.fold_older_messages(sid)
    assert seen == []  # not a full batch outside the window yet

    await say(1)
    await chat_svc.fold_older_messages(sid)
    assert seen == [[f"m{i}" for i in range(chat_svc.SUMMARY_BATCH)]]  # oldest first, exactly one batch
    doc = await db["sessions"].find_one({"session_id": sid})
    assert doc["summary_upto"] == chat_svc.SUMMARY_BATCH and doc["context_summary"] == "8 older"

    await chat_svc.fold_older_messages(sid)
    assert len(seen) == 1  # nothing new to fold

    await say(chat_svc.SUMMARY_BATCH)
    await chat_svc.fold_older_messages(sid)
    assert seen[-1][0] == f"m{chat_svc.SUMMARY_BATCH}"  # continues where it stopped
    doc = await db["sessions"].find_one({"session_id": sid})
    assert doc["context_summary"] == "8 older | 8 older"


def test_composer_gets_the_earlier_summary(monkeypatch):
    from core import responder
    from core.analysis import Analysis, SafetyAssessment, MessageSignals
    from langchain_core.messages import HumanMessage
    seen = {}

    class _Cap:
        async def ainvoke(self, msgs, **k):
            seen["system"] = "\n".join(str(m.content) for m in msgs)
            return type("R", (), {"content": "ok"})()

    monkeypatch.setattr(responder, "get_llm", lambda: _Cap())
    asyncio.run(responder.compose(Analysis(safety=SafetyAssessment(), signals=MessageSignals()), [HumanMessage(content="hi again")], 30,
                                  session_summary="They said their sister Riya helps on evening walks.",
                                  prefetch={}))
    assert "Earlier in this conversation" in seen["system"] and "Riya" in seen["system"]


def test_slow_guardrail_does_not_hold_the_reply(monkeypatch):
    from core import agent, guardrails
    from core.analysis import Analysis, SafetyAssessment, MessageSignals
    from core.config import settings

    async def fast_analyze(message, history):
        await asyncio.sleep(0.05)
        return Analysis(safety=SafetyAssessment(), signals=MessageSignals())

    async def slow_guard(message, history=None):
        await asyncio.sleep(5)
        raise AssertionError("should have been cut off")

    monkeypatch.setattr(agent, "analyze", fast_analyze)
    monkeypatch.setattr(guardrails, "screen", slow_guard)
    monkeypatch.setattr(settings, "guard_grace_seconds", 0.2)
    state = agent.create_initial_state("s-guard")
    state["messages"] = [__import__("langchain_core.messages", fromlist=["HumanMessage"]).HumanMessage(content="hello there friend")]
    t = time.time()
    out = asyncio.run(agent.analyze_node(state))
    assert time.time() - t < 1.5
    # Fail-open: the turn goes through (category ok, no redirect; the safety screen still
    # applied) but it isn't "screened clean", so no fast path / streaming before review.
    assert out["guard_category"] == "ok" and out["guard_allowed"] is False
