"""
LLM routing layer for the Psychology Agent.

Primary provider: **Groq**, using a pool of API keys consumed **round-robin**.
When a key hits its rate limit (HTTP 429) it is put on a short cool-down and the
next key is tried automatically. When every Groq key is missing or cooling down,
we fall back to **Google Gemini**.

(Ollama / local-dev fallback has been removed.)

The agent calls `get_llm()` and then `await router.ainvoke(messages)`. The router
exposes an `ainvoke` compatible with how LangChain chat models are used here.
"""

import json
import re
import time
import threading
from typing import Dict, List, Optional, Sequence

from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage

from core.config import settings


def _is_rate_limit(err: Exception) -> bool:
    """Best-effort detection of a rate-limit (429) error across providers/SDKs."""
    status = getattr(err, "status_code", None)
    if status is None:
        status = getattr(getattr(err, "response", None), "status_code", None)
    if status == 429:
        return True
    text = str(err).lower()
    return any(s in text for s in ("rate limit", "rate_limit", "429", "too many requests"))


def _parse_json_object(text: str) -> dict:
    """Best-effort extraction of a single JSON object from model output."""
    if not text:
        return {}
    t = text.strip()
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

    def mark_rate_limited(self, key: str) -> None:
        with self._lock:
            self._cooling[key] = time.time() + self._cooldown


class LLMRouter:
    """Invoke Groq (round-robin keys, 429 failover), then fall back to Gemini."""

    def __init__(self):
        self._pool = GroqKeyPool(settings.groq_keys, settings.groq_cooldown_seconds)

    # --- provider builders -------------------------------------------------
    def _groq(self, api_key: str, model: str, temperature: float, max_tokens: int):
        from langchain_groq import ChatGroq

        return ChatGroq(
            api_key=api_key,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    def _gemini(self, model: str, temperature: float, max_tokens: int):
        if not settings.google_api_key:
            return None
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            google_api_key=settings.google_api_key,
            model=model,
            temperature=temperature,
            max_output_tokens=max_tokens,
        )

    # --- core round-robin runner ------------------------------------------
    async def _run(self, make_model, messages):
        """Try each available Groq key (round-robin), then Gemini.

        `make_model(provider, key)` returns a ready-to-invoke chat model
        (or None when an unavailable Gemini is requested).
        """
        last_err: Optional[Exception] = None
        for api_key in self._pool.candidates():
            try:
                return await make_model("groq", api_key).ainvoke(messages)
            except Exception as e:  # noqa: BLE001 - classified below
                if _is_rate_limit(e):
                    self._pool.mark_rate_limited(api_key)
                    last_err = e
                    continue
                raise

        gemini = make_model("gemini", None)
        if gemini is not None:
            return await gemini.ainvoke(messages)

        if len(self._pool) == 0:
            raise RuntimeError(
                "No Groq API keys configured. Set GROQ_API_KEYS (comma-separated) in .env."
            )
        raise RuntimeError(
            "All Groq keys are rate-limited and no Gemini fallback is configured."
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
        """Free-text generation with Groq key round-robin + Gemini failover."""
        model = model or settings.groq_model
        temperature = settings.temperature if temperature is None else temperature
        max_tokens = max_tokens or settings.max_tokens

        def make(provider: str, key: Optional[str]):
            if provider == "groq":
                return self._groq(key, model, temperature, max_tokens)
            return self._gemini(settings.gemini_model, temperature, max_tokens)

        return await self._run(make, messages)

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

        # The caller's system prompt describes the exact JSON fields; here we just
        # nudge for clean JSON output (plain values, no prose/fences).
        nudge = HumanMessage(content=(
            "Respond with ONLY the JSON object described — plain JSON values "
            "(strings, numbers, booleans, arrays), no prose and no code fences."
        ))
        msgs = list(messages) + [nudge]

        def make(provider: str, key: Optional[str]):
            if provider == "groq":
                return self._groq(key, model, temperature, max_tokens)
            return self._gemini(settings.gemini_model, temperature, max_tokens)

        resp = await self._run(make, msgs)
        text = resp.content if hasattr(resp, "content") else str(resp)
        try:
            return schema(**_parse_json_object(text))
        except Exception as e:  # noqa: BLE001
            print(f"⚠ structured parse fallback ({getattr(schema, '__name__', 'schema')}): {e}")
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
    providers: List[str] = []
    if settings.groq_keys:
        providers.append("groq")
    if settings.google_api_key:
        providers.append("gemini")
    return providers
