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
import threading
from typing import Dict, List, Optional, Sequence, Tuple

from langchain_core.messages import BaseMessage, HumanMessage

from core.config import settings
from core import trace


def _is_rate_limit(err: Exception) -> bool:
    """Best-effort detection of a rate-limit (429) error across SDKs."""
    status = getattr(err, "status_code", None)
    if status is None:
        status = getattr(getattr(err, "response", None), "status_code", None)
    if status == 429:
        return True
    text = str(err).lower()
    return any(s in text for s in ("rate limit", "rate_limit", "429", "too many requests"))


def _retry_after_seconds(err: Exception) -> Optional[float]:
    """Pull a retry-after hint from a 429 (header or 'try again in 7.5s' message)."""
    resp = getattr(err, "response", None)
    headers = getattr(resp, "headers", None)
    if headers:
        for h in ("retry-after", "Retry-After", "x-ratelimit-reset-tokens"):
            val = headers.get(h) if hasattr(headers, "get") else None
            if val:
                cleaned = re.sub(r"[^\d.]", "", str(val))
                if cleaned:
                    try:
                        return float(cleaned)
                    except ValueError:
                        pass
    m = re.search(r"try again in ([\d.]+)\s*s", str(err).lower())
    return float(m.group(1)) if m else None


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
    m = re.search(r"\{.*\}", t, re.DOTALL)
    if m:
        t = m.group(0)
    try:
        return json.loads(t)
    except Exception:
        return {}


class GroqKeyPool:
    """Round-robin pool of Groq API keys with per-key cool-down on rate limit."""

    def __init__(self, keys: Sequence[str], cooldown_seconds: int = 60):
        # De-duplicate, drop empties, preserve order.
        self._keys: List[str] = list(dict.fromkeys(k for k in keys if k))
        self._cooldown = cooldown_seconds
        self._cooling: Dict[str, float] = {}  # key -> timestamp when usable again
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

    def candidates(self) -> List[str]:
        """Keys to try this request, in round-robin order, skipping cooling keys."""
        now = time.time()
        with self._lock:
            n = len(self._keys)
            if n == 0:
                return []
            order = [self._keys[(self._idx + i) % n] for i in range(n)]
            self._idx = (self._idx + 1) % n  # advance the round-robin pointer
        return [k for k in order if self._cooling.get(k, 0.0) <= now]

    def mark_rate_limited(self, key: str, retry_after: Optional[float] = None) -> None:
        with self._lock:
            self._cooling[key] = time.time() + (retry_after or self._cooldown)

    def stats(self) -> dict:
        """Snapshot for health checks: total keys and how many are cooling now."""
        now = time.time()
        with self._lock:
            cooling = sum(1 for t in self._cooling.values() if t > now)
            return {"total_keys": len(self._keys), "cooling": cooling,
                    "available": len(self._keys) - cooling}


class LLMRouter:
    """Invoke Groq with round-robin keys + 429 failover. No other providers."""

    def __init__(self):
        self._pool = GroqKeyPool(settings.groq_keys, settings.groq_cooldown_seconds)
        # Set by the active request via use_trace(); see core.trace.
        self._trace = None
        # Reuse ChatGroq clients (and their HTTP clients) across calls.
        self._clients: Dict[Tuple[str, str, float, int], object] = {}
        self._clients_lock = threading.Lock()

    @property
    def pool(self) -> GroqKeyPool:
        return self._pool

    # --- provider builder --------------------------------------------------
    def _groq(self, api_key: str, model: str, temperature: float, max_tokens: int):
        cache_key = (api_key, model, temperature, max_tokens)
        client = self._clients.get(cache_key)
        if client is None:
            from langchain_groq import ChatGroq

            client = ChatGroq(
                api_key=api_key,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            with self._clients_lock:
                self._clients.setdefault(cache_key, client)
            client = self._clients[cache_key]
        return client

    # --- core round-robin runner ------------------------------------------
    async def _run(self, model: str, temperature: float, max_tokens: int, messages):
        """Try each available Groq key (round-robin) with bounded transient retries."""
        candidates = self._pool.candidates()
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
            try:
                model_obj = self._groq(api_key, model, temperature, max_tokens)
                resp = await model_obj.ainvoke(messages)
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
                latency = (time.perf_counter() - started) * 1000
                if _is_rate_limit(e):
                    self._pool.mark_rate_limited(api_key, _retry_after_seconds(e))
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
    ):
        """Free-text generation with Groq key round-robin failover."""
        model = model or settings.groq_model
        temperature = settings.temperature if temperature is None else temperature
        max_tokens = max_tokens or settings.max_tokens
        return await self._run(model, temperature, max_tokens, messages)

    async def astructured(
        self,
        messages: Sequence[BaseMessage],
        schema,
        *,
        model: Optional[str] = None,
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
    ):
        """Structured (Pydantic) output via JSON + lenient parsing.

        Robust to model quirks (string booleans, out-of-vocab enums, extra keys):
        we ask for JSON, parse leniently, and let the schema's validators/defaults
        coerce. Defaults to the fast model — meant for analyzers/classification.
        """
        model = model or settings.groq_fast_model
        max_tokens = max_tokens or settings.max_tokens

        nudge = HumanMessage(content=(
            "Respond with ONLY the JSON object described — plain JSON values "
            "(strings, numbers, booleans, arrays), no prose and no code fences."
        ))
        msgs = list(messages) + [nudge]

        resp = await self._run(model, temperature, max_tokens, msgs)
        text = resp.content if hasattr(resp, "content") else str(resp)
        try:
            return schema(**_parse_json_object(text))
        except Exception as e:  # noqa: BLE001
            # One stricter retry before defaulting — a silent all-defaults result
            # can mean "allowed/continue" for guardrail/triage, which is unsafe.
            print(f"⚠ structured parse retry ({getattr(schema, '__name__', 'schema')}): {e}")
            strict = HumanMessage(content=(
                "Your previous reply could not be parsed. Respond with ONLY a single "
                "valid JSON object — no prose, no code fences, no explanation."
            ))
            try:
                resp = await self._run(model, temperature, max_tokens, msgs + [strict])
                text = resp.content if hasattr(resp, "content") else str(resp)
                return schema(**_parse_json_object(text))
            except Exception as e2:  # noqa: BLE001
                print(f"⚠ structured parse fallback ({getattr(schema, '__name__', 'schema')}): {e2}")
                return schema()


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
