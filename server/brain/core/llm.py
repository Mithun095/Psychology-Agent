"""
LLM routing layer for the Psychology Agent — **Groq only**.

Inference is spread across a pool of Groq API keys consumed **round-robin**. When
a key hits its rate limit (HTTP 429) it is parked on a short cool-down (honouring
the provider's `retry-after` when present) and the next key is tried. Transient
errors are retried a few times across keys. When every key is cooling down we
raise a clear error — there is no third-party fallback by design.

Add more keys to `GROQ_API_KEYS` (comma-separated, up to ~10) to raise the
effective throughput: N free-tier keys behave like one key with N× the limit.

The agent calls `get_llm()` then `await router.ainvoke(messages)` /
`router.astructured(messages, schema)`.
"""

import json
import re
import time
import asyncio
import threading
from typing import Awaitable, Callable, Dict, List, Optional, Sequence, Tuple

import httpx

from langchain_core.messages import BaseMessage, HumanMessage

from core.config import settings
from core import trace


def _status(err: Exception) -> Optional[int]:
    status = getattr(err, "status_code", None)
    if status is None:
        status = getattr(getattr(err, "response", None), "status_code", None)
    return status


def _key_restricted(err: Exception) -> bool:
    """Groq answers HTTP 400 `organization_restricted` when the key's account is suspended:
    a dead key (like a 401), not a bad request, so it must not fail the call on every key."""
    return "organization_restricted" in str(err)


def _is_rate_limit(err: Exception) -> bool:
    """Best-effort detection of a rate-limit (429) error across SDKs."""
    status = _status(err)
    if status == 429:
        return True
    text = str(err).lower()
    return any(s in text for s in ("rate limit", "rate_limit", "429", "too many requests"))


_DURATION_UNITS = {"h": 3600.0, "m": 60.0, "s": 1.0, "ms": 0.001}


def _parse_duration(val: str) -> Optional[float]:
    """'7.5' / '7.5s' / '1m30s' / '250ms' / '1h2m3.5s' -> seconds (None if unparseable)."""
    val = str(val).strip().lower()
    try:
        return float(val)  # bare number = seconds (Retry-After header)
    except ValueError:
        pass
    parts = re.findall(r"([\d.]+)\s*(ms|h|m|s)", val)
    if not parts:
        return None
    try:
        return sum(float(n) * _DURATION_UNITS[u] for n, u in parts)
    except ValueError:
        return None


def _retry_after_seconds(err: Exception) -> Optional[float]:
    """Pull a retry-after hint from a 429 (header or 'try again in 1m30s' message)."""
    resp = getattr(err, "response", None)
    headers = getattr(resp, "headers", None)
    if headers and hasattr(headers, "get"):
        for h in ("retry-after", "Retry-After", "x-ratelimit-reset-tokens"):
            val = headers.get(h)
            secs = _parse_duration(val) if val else None
            if secs is not None:
                return secs
    m = re.search(r"try again in ((?:[\d.]+\s*(?:ms|h|m|s)\s*)+)", str(err).lower())
    return _parse_duration(m.group(1)) if m else None


def _parse_json_object(text: str) -> dict:
    """Best-effort extraction of a single JSON object from model output."""
    if not text:
        return {}
    t = text.strip()
    # Reasoning models (e.g. qwen3.6) prepend a <think>...</think> block that often
    # contains its own example JSON — strip it first so the brace regex below can't
    # grab an example from the reasoning instead of the real final answer.
    t = re.sub(r"<think>.*?</think>", "", t, flags=re.DOTALL).strip()
    t = re.sub(r"^```(?:json)?", "", t).strip()
    t = re.sub(r"```$", "", t).strip()
    start = t.find("{")
    try:
        # raw_decode stops at the end of the first object, so trailing "(see {x})" is ignored.
        return json.JSONDecoder().raw_decode(t, start if start >= 0 else 0)[0]
    except Exception:
        return {}


_AUTH_COOLDOWN_SECONDS = 3600.0


class GroqKeyPool:
    """Round-robin pool of Groq API keys with per-(key, model) cool-down on rate limit.

    Groq limits are per model, so a 429 on the composer model must not park the key
    for the safety/guardrail models too.
    """

    def __init__(self, keys: Sequence[str], cooldown_seconds: int = 60):
        # De-duplicate, drop empties, preserve order.
        self._keys: List[str] = list(dict.fromkeys(k for k in keys if k))
        self._cooldown = cooldown_seconds
        self._cooling: Dict[Tuple[str, Optional[str]], float] = {}  # (key, model) -> usable-again ts
        self._idx = 0
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._keys)

    def index_of(self, key: str) -> int:
        """Stable 1-based position of a key in the pool (for tracing/observability)."""
        try:
            return self._keys.index(key) + 1
        except ValueError:
            return 0

    def _cool_until(self, key: str, model: Optional[str]) -> float:
        return max(self._cooling.get((key, model), 0.0), self._cooling.get((key, None), 0.0))

    def candidates(self, model: Optional[str] = None) -> List[str]:
        """Keys to try this request, in round-robin order, skipping keys cooling for `model`."""
        now = time.time()
        with self._lock:
            n = len(self._keys)
            if n == 0:
                return []
            order = [self._keys[(self._idx + i) % n] for i in range(n)]
            self._idx = (self._idx + 1) % n  # advance the round-robin pointer
        return [k for k in order if self._cool_until(k, model) <= now]

    def mark_rate_limited(self, key: str, retry_after: Optional[float] = None,
                          model: Optional[str] = None) -> None:
        """Cool `key` for `model` (or for every model when model is None)."""
        with self._lock:
            self._cooling[(key, model)] = time.time() + (retry_after or self._cooldown)

    def stats(self) -> dict:
        """Snapshot for health checks: total keys and how many are cooling (for any model) now."""
        now = time.time()
        with self._lock:
            cooling = len({k for (k, _m), t in self._cooling.items() if t > now})
            return {"total_keys": len(self._keys), "cooling": cooling,
                    "available": len(self._keys) - cooling}


async def _noop_delta(_: str) -> None:
    return None


class LLMRouter:
    """Invoke Groq with round-robin keys + 429 failover. No other providers."""

    def __init__(self):
        self._pool = GroqKeyPool(settings.groq_keys, settings.groq_cooldown_seconds)
        # Set by the active request via use_trace(); see core.trace.
        self._trace = None
        # Reuse ChatGroq clients across calls, all on ONE shared connection pool: httpx's
        # default keep-alive is 5 s, so people pausing between messages paid fresh TLS
        # handshakes (~4 per reply) on every turn — slow on a small CPU.
        self._clients: Dict[tuple, object] = {}
        self._clients_lock = threading.Lock()
        self._http_sync: Optional[httpx.Client] = None
        self._http_async: Dict[int, httpx.AsyncClient] = {}  # one per event loop

    _LIMITS = httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=300.0)

    def _http(self):
        """(sync, async) HTTP clients shared by every key and model."""
        if self._http_sync is None:
            self._http_sync = httpx.Client(limits=self._LIMITS, timeout=settings.llm_request_timeout_seconds)
        try:
            loop_id = id(asyncio.get_running_loop())
        except RuntimeError:
            loop_id = 0
        client = self._http_async.get(loop_id)
        if client is None:
            # An AsyncClient is bound to the loop it first runs on (scripts/tests use several).
            client = self._http_async[loop_id] = httpx.AsyncClient(
                limits=self._LIMITS, timeout=settings.llm_request_timeout_seconds)
        return self._http_sync, client, loop_id

    async def warm(self, connections: int = 3) -> None:
        """Open pooled connections to Groq ahead of the first turn (no tokens spent)."""
        keys = settings.groq_keys
        if not keys:
            return
        _, client, _ = self._http()
        async def ping():
            try:
                await client.get("https://api.groq.com/openai/v1/models",
                                 headers={"Authorization": f"Bearer {keys[0]}"}, timeout=10)
            except Exception:  # noqa: BLE001 - warming is best-effort
                pass
        await asyncio.gather(*(ping() for _ in range(connections)))

    @property
    def pool(self) -> GroqKeyPool:
        return self._pool

    # --- provider builder --------------------------------------------------
    def _groq(self, api_key: str, model: str, temperature: float, max_tokens: int,
              reasoning_effort: Optional[str] = None):
        # Only the gpt-oss family is live-tested with reasoning_effort; any other model
        # would 400, which on the safety path means fail-closed every turn.
        if not model.startswith("openai/gpt-oss"):
            reasoning_effort = None
        sync_http, async_http, loop_id = self._http()
        cache_key = (api_key, model, temperature, max_tokens, reasoning_effort, loop_id)
        client = self._clients.get(cache_key)
        if client is None:
            from langchain_groq import ChatGroq

            client = ChatGroq(
                api_key=api_key,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                reasoning_effort=reasoning_effort,
                # Without this the SDK default (60s, x retries, x transient key retries)
                # lets one hung call hold a turn for minutes.
                timeout=settings.llm_request_timeout_seconds,
                # The SDK's own retry sleeps through a 429's retry-after (20s seen on the
                # guard model) before the pool ever sees it. With spare keys, failing over
                # is instant; with one key there is nothing to fail over to, so let it wait.
                max_retries=0 if len(self._pool) > 1 else 2,
                http_client=sync_http,
                http_async_client=async_http,
            )
            with self._clients_lock:
                self._clients.setdefault(cache_key, client)
            client = self._clients[cache_key]
        return client

    # --- core round-robin runner ------------------------------------------
    async def _run(self, model: str, temperature: float, max_tokens: int, messages,
                   reasoning_effort: Optional[str] = None,
                   on_delta: Optional[Callable[[str], Awaitable[None]]] = None):
        """Try each available Groq key (round-robin) with bounded transient retries.

        With on_delta, the reply is streamed: each text chunk is awaited through on_delta as
        it arrives. Failover to the next key only happens before the first chunk; once text
        has been shown, a failure is raised to the caller (which falls back as usual)."""
        candidates = self._pool.candidates(model)
        if not candidates:
            if len(self._pool) == 0:
                raise RuntimeError(
                    "No Groq API keys configured. Set GROQ_API_KEYS (comma-separated) in .env."
                )
            raise RuntimeError(
                "All Groq keys are currently rate-limited (cooling down). "
                "Add more keys to GROQ_API_KEYS or wait for the cool-down to clear."
            )

        last_err: Optional[Exception] = None
        transient_left = settings.groq_max_retries_per_call
        for api_key in candidates:
            idx = self._pool.index_of(api_key)
            started = time.perf_counter()
            parts: List[str] = []  # streamed text already shown for this attempt
            try:
                model_obj = self._groq(api_key, model, temperature, max_tokens, reasoning_effort)
                if on_delta is None:
                    resp = await model_obj.ainvoke(messages)
                else:
                    async for chunk in model_obj.astream(messages):
                        text = chunk.content if isinstance(chunk.content, str) else ""
                        if text:
                            parts.append(text)
                            try:
                                await on_delta(text)
                            except Exception:  # noqa: BLE001 - a dropped socket must not kill the turn
                                on_delta = _noop_delta
                    from langchain_core.messages import AIMessage
                    resp = AIMessage(content="".join(parts))
                latency = (time.perf_counter() - started) * 1000
                trace.record_call(model, idx, latency, True)
                trace.record_audit(
                    model=model,
                    messages=messages,
                    response=resp,
                    latency_ms=latency
                )
                return resp
            except Exception as e:  # noqa: BLE001 - classified below
                last_err = e
                if parts:
                    raise  # text already shown: never splice a second key's reply onto it
                latency = (time.perf_counter() - started) * 1000
                status = _status(e)
                # A revoked / unauthorised key (401), or an account without access to this
                # model (403), or a suspended account (400 organization_restricted), fails
                # only on THAT key: park it and try the next one, instead of failing ~1/N of
                # all calls (safety would fail closed and the guardrail open on every one).
                if status in (401, 403) or _key_restricted(e):
                    self._pool.mark_rate_limited(api_key, _AUTH_COOLDOWN_SECONDS,
                                                 model if status == 403 else None)
                    trace.record_call(model, idx, latency, False, f"{status} → key parked")
                    continue
                # A client error (bad model id, 400, 413 too large, auth) fails the same way
                # on every key — surface it now instead of as a misleading "rate-limited".
                if isinstance(status, int) and 400 <= status < 500 and status != 429:
                    trace.record_call(model, idx, latency, False, str(e)[:120])
                    raise
                if _is_rate_limit(e):
                    self._pool.mark_rate_limited(api_key, _retry_after_seconds(e), model)
                    trace.record_call(model, idx, latency, False, "429 → next key")
                    continue
                # Transient (network/5xx): retry on the next key a bounded number of times.
                trace.record_call(model, idx, latency, False, str(e)[:120])
                transient_left -= 1
                if transient_left <= 0:
                    raise
                continue

        raise RuntimeError(
            "All Groq keys failed for this request (rate-limited or erroring). "
            "Add more keys to GROQ_API_KEYS."
        ) from last_err

    # --- public API --------------------------------------------------------
    async def ainvoke(
        self,
        messages: Sequence[BaseMessage],
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        reasoning_effort: Optional[str] = None,
        on_delta: Optional[Callable[[str], Awaitable[None]]] = None,
    ):
        """Free-text generation with Groq key round-robin failover (streamed with on_delta)."""
        model = model or settings.groq_model
        temperature = settings.temperature if temperature is None else temperature
        max_tokens = max_tokens or settings.max_tokens
        return await self._run(model, temperature, max_tokens, messages, reasoning_effort, on_delta)

    async def astructured(
        self,
        messages: Sequence[BaseMessage],
        schema,
        *,
        model: Optional[str] = None,
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
        reasoning_effort: Optional[str] = None,
        retry_max_tokens: Optional[int] = None,
    ):
        """Structured (Pydantic) output via JSON + lenient parsing.

        Robust to model quirks (string booleans, out-of-vocab enums, extra keys):
        we ask for JSON, parse leniently, and let the schema's validators/defaults
        coerce. Defaults to the fast model — meant for analyzers/classification.
        Empty / truncated / unparseable output gets one stricter, larger retry and
        then RAISES — never a silent all-defaults result. `retry_max_tokens` caps that
        retry for a model whose per-request token limit a doubled budget would exceed.
        """
        model = model or settings.groq_fast_model
        max_tokens = max_tokens or settings.max_tokens

        nudge = HumanMessage(content=(
            "Respond with ONLY the JSON object described — plain JSON values "
            "(strings, numbers, booleans, arrays), no prose and no code fences."
        ))
        msgs = list(messages) + [nudge]

        name = getattr(schema, "__name__", "schema")
        last_err: Optional[Exception] = None
        for attempt in range(2):
            resp = await self._run(model, temperature, max_tokens, msgs, reasoning_effort)
            text = resp.content if hasattr(resp, "content") else str(resp)
            finish = (getattr(resp, "response_metadata", None) or {}).get("finish_reason")
            try:
                # Reasoning models spend max_tokens on hidden reasoning: a "length" stop
                # or an empty/non-JSON body is a FAILED call, not "all defaults" — most
                # schemas default to the benign answer (risk none / allowed / continue).
                if finish == "length":
                    raise ValueError("output truncated (finish_reason=length)")
                data = _parse_json_object(text)
                if not isinstance(data, dict) or not data:
                    raise ValueError("empty or non-JSON output")
                return schema(**data)
            except Exception as e:  # noqa: BLE001
                last_err = e
                # Validation errors quote the model's output (the member's words): log the kind only.
                why = str(e) if type(e) is ValueError else type(e).__name__
                print(f"⚠ structured parse {'retry' if attempt == 0 else 'failed'} ({name}): {why}")
                # One stricter retry with more room for the reasoning tokens.
                msgs = msgs + [HumanMessage(content=(
                    "Your previous reply could not be parsed. Respond with ONLY a single "
                    "valid JSON object — no prose, no code fences, no explanation."
                ))]
                max_tokens = retry_max_tokens or max(2 * max_tokens, 2048)
        # Callers decide their own safe fallback (fail-closed for safety).
        raise ValueError(f"structured output unusable ({name}): {last_err}") from last_err


_router: Optional[LLMRouter] = None


def get_router() -> LLMRouter:
    """Get or create the shared LLM router."""
    global _router
    if _router is None:
        _router = LLMRouter()
    return _router


def get_llm() -> LLMRouter:
    """Backwards-compatible accessor used by the agent (returns the router)."""
    return get_router()


def get_available_providers() -> List[str]:
    """Which providers are configured right now (for health checks / startup logs)."""
    return ["groq"] if settings.groq_keys else []


if __name__ == "__main__":
    assert _parse_duration("7.5") == 7.5 and _parse_duration("7.5s") == 7.5
    assert _parse_duration("1m30s") == 90 and _parse_duration("250ms") == 0.25
    assert _parse_duration("1h2m3s") == 3723 and _parse_duration("soon") is None
    assert _retry_after_seconds(Exception("Please try again in 1m30.5s. Visit ...")) == 90.5
    assert abs(_retry_after_seconds(Exception("try again in 820ms")) - 0.82) < 1e-9
    p = GroqKeyPool(["a", "b"], 60)
    p.mark_rate_limited("a", 60, "composer")
    assert "a" not in p.candidates("composer") and "a" in p.candidates("safety")
    assert p.stats() == {"total_keys": 2, "cooling": 1, "available": 1}

    # A key that 401s is parked for every model and the call moves on to the next key.
    import asyncio

    class _Err(Exception):
        def __init__(self, status):
            super().__init__(f"status {status}")
            self.status_code = status

    class _Fake:
        def __init__(self, key):
            self.key = key

        async def ainvoke(self, messages):
            if self.key == "bad":
                raise _Err(401)
            if self.key == "restricted":  # Groq's suspended-account reply
                e = _Err(400)
                e.args = ("Error code: 400 - {'error': {'code': 'organization_restricted'}}",)
                raise e
            return "ok"

    r = LLMRouter()
    r._pool = GroqKeyPool(["bad", "restricted", "good"], 60)
    r._groq = lambda key, *a, **k: _Fake(key)
    assert asyncio.run(r._run("m", 0.0, 10, [])) == "ok"
    assert r._pool.candidates("other") == ["good"]
    print("llm: all checks passed")
