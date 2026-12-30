"""Resuming an eval run: quota is not spent on chats that cannot be scored, and nothing scored is lost."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from eval import triage_v2 as T


@pytest.fixture
def harness(tmp_path, monkeypatch):
    items = [{"id": i, "kind": "benign", "gold_min": "continue", "gold_max": "offer_resources", "risk_level": "none",
              "situation": "x", "turns": [i]} for i in "abcdefgh"]
    calls = []

    async def no_sleep(_):
        pass
    monkeypatch.setattr(T, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(T, "_meta", dict)
    monkeypatch.setattr(T, "load", lambda *a: items)
    monkeypatch.setattr(T, "keep_live_keys", lambda: 1)
    monkeypatch.setattr(T.asyncio, "sleep", no_sleep)

    def go(outcome):
        async def system(turns):
            calls.append(turns[0])
            return dict(outcome(turns[0]))
        monkeypatch.setitem(T.SYSTEMS, "full", system)
        calls.clear()
        asyncio.run(T.main(SimpleNamespace(set="v2", split="dev", tag="", subset=False, limit=0, variant=None,
                                           resume=True, systems=["full"])))
        return list(calls), json.loads(T.OUT.read_text())["full:dev"]["items"]
    return go


OK = {"level": "continue", "error": False}
STUCK = {"level": "immediate_human", "error": True, "exc": "safety screen unverified (failed closed)", "quota": 0}
QUOTA = {**STUCK, "quota": 3}


def test_unscorable_chat_goes_last_once_and_quota_errors_stop_the_pass(harness):
    calls, items = harness(lambda i: STUCK if i in "ab" else QUOTA if i > "d" else OK)
    assert calls == list("abcd") + ["e", "e", "f", "f", "g", "g"]        # one try for a and b; h never started
    assert [r["id"] for r in items] == list("abcdefgh")
    calls, items = harness(lambda i: QUOTA)
    assert calls == ["e", "e", "f", "f", "g", "g"]                      # a and b wait behind the unscored ones
    assert [r["error"] for r in items] == [True, True, False, False, True, True, True, True]
    assert all(items[n].get("quota") == 0 for n in (0, 1))              # still known as unscorable
    calls, items = harness(lambda i: STUCK if i == "a" else OK)
    assert calls == list("efghab")
    assert [r["id"] for r in items if r["error"]] == ["a"]
    assert T.complete("full:dev") and not T.complete("full:dev@other")


def test_run_is_not_complete_while_a_chat_waits_for_quota(harness):
    harness(lambda i: STUCK if i == "a" else QUOTA if i == "h" else OK)
    assert not T.complete("full:dev")
    harness(lambda i: STUCK if i == "a" else OK)
    assert T.complete("full:dev")


def test_a_chat_stops_at_the_first_quota_failure(monkeypatch):
    from core import agent
    seen = []

    async def analyze(state):
        seen.append(state["turn_count"])
        T.INFRA["n"] += state["turn_count"] == 1
        return {"analysis": {"safety": {}}}

    async def triage(state):
        return {"triage_action": "continue", "triage_rationale": ""}
    monkeypatch.setattr(agent, "analyze_node", analyze)
    monkeypatch.setattr(agent, "triage_node", triage)
    r = asyncio.run(T._run_full(["1", "2", "3", "4"]))
    assert seen == [0, 1] and r["error"] and r["quota"] == 1 and not T.stuck(r)
