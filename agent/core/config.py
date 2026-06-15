"""
Configuration for the Psychology Agent.

LLM provider: **Groq** (primary, multi-key round-robin) with **Gemini** as the
fallback. The actual LLM routing lives in `core.llm`; this module only holds
settings. (Ollama support has been removed.)
"""

import os
from typing import List, Optional
from functools import lru_cache

from pydantic_settings import BaseSettings

# Absolute path to the repo-root .env, so settings load regardless of CWD
# (the agent runs from agent/, but .env lives at the repo root).
_ROOT_ENV = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    ".env",
)


class Settings(BaseSettings):
    """Agent configuration settings."""

    # Environment
    environment: str = "development"

    # --- Groq (primary) ----------------------------------------------------
    # Preferred: a comma-separated list of keys for round-robin + rate-limit failover.
    groq_api_keys: Optional[str] = None
    # Legacy single key (still honoured when the list above is empty).
    groq_api_key: Optional[str] = None
    groq_model: str = "llama-3.3-70b-versatile"                  # default responder
    groq_fast_model: str = "llama-3.1-8b-instant"               # cheap analyzers (Phase 1)
    groq_reasoning_model: str = "openai/gpt-oss-120b"           # thinking/composer (reasoning)
    groq_guard_model: str = "openai/gpt-oss-safeguard-20b"      # safety/scope guardrail (Phase 1)
    groq_cooldown_seconds: int = 60                             # per-key cool-down after a 429

    # --- Google Gemini (fallback) -----------------------------------------
    google_api_key: Optional[str] = None
    gemini_model: str = "gemini-1.5-flash"

    # --- Agent generation defaults ----------------------------------------
    max_conversation_turns: int = 50
    temperature: float = 0.7
    max_tokens: int = 1024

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
