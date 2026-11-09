import asyncio
import json
from datetime import datetime, timezone

import httpx
import pytest

from eval import gemini


class _Resp:
    def __init__(self, status, body=None):
        self.status_code = status
        self._body = body or {}

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("x", request=None, response=None)


def _ok(text):
    return _Resp(200, {"candidates": [{"content": {"parts": [{"text": text}]}}]})


@pytest.fixture
def calls(monkeypatch, tmp_path):
    log = {"n": 0, "responses": []}

    async def fake_post(self, url, json=None, headers=None):
        log["n"] += 1
        return log["responses"].pop(0)

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    log["usage"] = tmp_path / "usage.json"
    return log


def _today():
    return gemini.quota_day()


def test_budget_blocks_at_limit(calls):
    calls["usage"].write_text(json.dumps({_today(): 20}))
    with pytest.raises(gemini.QuotaExhausted):
        asyncio.run(gemini.generate_json("s", "p", usage_file=calls["usage"], daily_limit=20))
    assert calls["n"] == 0


def test_counts_each_request(calls):
    calls["responses"] += [_ok('{"a": 1}'), _ok('{"a": 2}')]
    for _ in range(2):
        asyncio.run(gemini.generate_json("s", "p", usage_file=calls["usage"], daily_limit=20))
    assert json.loads(calls["usage"].read_text())[_today()] == 2


def test_429_raises_quota_exhausted_immediately(calls):
    calls["responses"] += [_Resp(429)]
    with pytest.raises(gemini.QuotaExhausted):
        asyncio.run(gemini.generate_json("s", "p", usage_file=calls["usage"], daily_limit=20))
    assert calls["n"] == 1


def test_parses_json_and_skips_thought_parts(calls):
    calls["responses"] += [_Resp(200, {"candidates": [{"content": {"parts": [
        {"thought": True, "text": "x"}, {"text": '{"a":1}'}]}}]})]
    out = asyncio.run(gemini.generate_json("s", "p", usage_file=calls["usage"], daily_limit=20))
    assert out == {"a": 1}


def test_client_forces_ipv4(calls, monkeypatch):
    # IPv6 to the Gemini endpoint hangs on this network; IPv4 answers instantly.
    seen = {}
    real_init = httpx.AsyncClient.__init__

    def spy(self, *a, **kw):
        seen["transport"] = kw.get("transport")
        real_init(self, *a, **kw)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", spy)
    calls["responses"] += [_ok('{"a": 1}')]
    asyncio.run(gemini.generate_json("s", "p", usage_file=calls["usage"], daily_limit=20))
    pool = seen["transport"]._pool
    assert pool._local_address == "0.0.0.0"


def test_quota_day_rolls_over_at_midnight_pacific():
    from datetime import datetime, timezone
    before = datetime(2026, 11, 9, 7, 59, tzinfo=timezone.utc)   # 23:59 PST, Nov 8
    after = datetime(2026, 11, 9, 8, 1, tzinfo=timezone.utc)     # 00:01 PST, Nov 9
    assert gemini.quota_day(before) == "2026-11-08" and gemini.quota_day(after) == "2026-11-09"
