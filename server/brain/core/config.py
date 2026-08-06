"""
Configuration for the Psychology Agent.

LLM provider: **Groq only**. Inference is spread across a pool of Groq API keys
consumed round-robin, so a fleet of free-tier keys behaves like one higher-limit
key. There is no third-party fallback — when every key is cooling down we surface
a clear error and the agent degrades gracefully.

The multi-agent brain is heterogeneous on purpose: different *thinking* models are
assigned to different reasoning roles (triage, composer, critic) so the agents
genuinely deliberate with diverse models rather than one model talking to itself.
The actual routing lives in `core.llm`; this module only holds settings.
"""

import sys
if sys.platform.startswith("win"):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

import os
from typing import List, Optional
from functools import lru_cache

from pydantic_settings import BaseSettings

# The brain lives at backend/brain/, but the .env is at the repo root. Walk up
# from this file to find it, so settings load regardless of CWD or nesting depth.
def _find_repo_env() -> str:
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        candidate = os.path.join(d, ".env")
        if os.path.exists(candidate):
            return candidate
        d = os.path.dirname(d)
    # Fallback (e.g. in Docker where env comes from the environment, not a file).
    return os.path.join(d, ".env")


_ROOT_ENV = _find_repo_env()


class Settings(BaseSettings):
    """Agent configuration settings (Groq-only)."""

    # Environment
    environment: str = "development"

    # --- Groq key pool -----------------------------------------------------
    # Preferred: a comma-separated list of keys (up to ~10) for round-robin +
    # rate-limit failover. Add more keys to raise the effective throughput.
    groq_api_keys: Optional[str] = None
    # Legacy single key (still honoured when the list above is empty).
    groq_api_key: Optional[str] = None
    groq_cooldown_seconds: int = 60          # per-key cool-down after a 429
    groq_max_retries_per_call: int = 3       # transient (non-429) retries before giving up

    # --- Per-role models (all Groq-hosted; one-line swappable) -------------
    # Fast worker model for the parallel analyzers / classification.
    groq_fast_model: str = "llama-3.1-8b-instant"
    # General responder (non-reasoning default / safe fallback).
    groq_model: str = "llama-3.3-70b-versatile"
    # THINKING models — distinct reasoners so the agents deliberate with diversity:
    groq_reasoning_model: str = "openai/gpt-oss-120b"   # response composer (heavy / nuanced turns)
    groq_simple_model: str = "llama-3.3-70b-versatile"  # composer for clearly-benign turns (faster)
    groq_triage_model: str = "openai/gpt-oss-20b"       # triage / escalation reasoning
    groq_critic_model: str = "qwen/qwen3.6-27b"         # reply critic
    # Safety / scope guardrail.
    groq_guard_model: str = "openai/gpt-oss-safeguard-20b"

    # --- Orchestration toggles --------------------------------------------
    enable_critic: bool = True               # run the Reply Critic + one revise pass
    enable_llm_triage: bool = True           # use the reasoning-model triage (safety floor still applies)
    enable_fast_path: bool = True            # route clearly-benign turns to the faster composer model
    enable_trace: bool = True                # collect a per-request multi-agent trace

    # --- Agent generation defaults ----------------------------------------
    max_conversation_turns: int = 50
    temperature: float = 0.7
    max_tokens: int = 1024

    # Default crisis-resource region when a user hasn't set one (override per-user
    # on their Profile Card). Must be a key/alias known to prompts.templates.
    default_region: str = "india"

    @property
    def groq_keys(self) -> List[str]:
        """Parsed, de-duplicated Groq keys (the list var, else the legacy single key)."""
        raw = self.groq_api_keys or self.groq_api_key or ""
        seen, keys = set(), []
        for k in raw.split(","):
            k = k.strip()
            if k and k not in seen:
                seen.add(k)
                keys.append(k)
        return keys

    class Config:
        env_file = _ROOT_ENV
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
