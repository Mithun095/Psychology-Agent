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
import re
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
    # Fallback (e.g. on a host like Render where env comes from the environment, not a file).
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
    # Evaluation judge only (eval/ --judge gemini:<model>); the system never calls Gemini.
    gemini_api_key: str = ""
    groq_max_retries_per_call: int = 3       # transient (non-429) retries before giving up

    # --- Per-role models (all Groq-hosted; one-line swappable) -------------
    # Worker model for the parallel analyzers / classification. NOT the smallest
    # model available: measured on a 13-case calibration set, allam-2-7b scored 6/13
    # and NEVER emitted "none" — it inflated every low-end message one level, which
    # (a) marked ordinary turns as crisis-detected, (b) fired the critic on plain
    # venting, and (c) made the risk==NONE fast paths in triage/respond dead code.
    # gpt-oss-20b scores 13/13 for +160ms on a branch that runs in parallel anyway.
    groq_fast_model: str = "openai/gpt-oss-20b"
    # General responder (non-reasoning default / safe fallback).
    groq_model: str = "openai/gpt-oss-20b"
    # THINKING models — distinct reasoners so the agents deliberate with diversity:
    groq_reasoning_model: str = "openai/gpt-oss-120b"   # response composer (heavy / nuanced turns)
    groq_simple_model: str = "openai/gpt-oss-20b"       # composer for clearly-benign turns (faster)
    groq_triage_model: str = "openai/gpt-oss-20b"       # triage / escalation reasoning
    groq_critic_model: str = "qwen/qwen3.8-27b"         # reply critic (qwen3.6-27b was retired: 404)
    # Groq reasoning_effort for the classification-style triage + signals calls. At the
    # default ("medium") gpt-oss-20b burned its whole token budget thinking on distress
    # turns (finish_reason=length twice → ~4.5s lost, then the deterministic fallback).
    # "low" answers the same JSON in ~1/4 the tokens. Safety/guard/composer untouched.
    analyzer_reasoning_effort: Optional[str] = "low"
    # Safety / scope guardrail.
    groq_guard_model: str = "openai/gpt-oss-safeguard-20b"

    # --- Orchestration toggles --------------------------------------------
    enable_critic: bool = True               # run the Reply Critic + one revise pass
    enable_llm_triage: bool = True           # use the reasoning-model triage (safety floor still applies)
    enable_fast_path: bool = True            # route clearly-benign turns to the faster composer model
    enable_trace: bool = True                # collect a per-request multi-agent trace
    # Ablation switches for the paper (eval/ablation.py). Keep True in production.
    enable_rag: bool = True                  # ground the composer in retrieved counselling material
    enable_deterministic_safety: bool = True # keyword floor, plan/means rule, care-line appends
    enable_graduated_escalation: bool = True # False: any active ideation escalates on first mention
    triage_samples: int = 1                  # self-consistency samples (most-severe wins; >1 over-escalates)
    # Post-hoc graph verification. Measured at 2.5-8s per turn, and a false-positive
    # replan re-runs composer+critic (+33s observed) on a reply the critic already
    # approved. The deterministic safety floor in triage — not this — is what
    # guarantees escalation, so this is a quality check, not a safety net. Opt-in.
    enable_supervisor: bool = False
    # Change 3 (eval-freeze-2): a whole-conversation reviewer that may raise care by at most
    # one step per turn (core/reviewer.py). It runs beside the analysers; fails open.
    enable_conversation_review: bool = True
    review_timeout_seconds: float = 8.0
    # Change 4 (eval-freeze-2): quotes the user's own words for each C-SSRS sign; code verifies
    # the quotes and maps them to a care floor (core/evidence.py). Only raises care; fails open.
    enable_evidence_agent: bool = True
    evidence_timeout_seconds: float = 8.0
    # Graduated suicidal-ideation care: mentions in this rolling window count toward
    # escalation (1st: engage + low-priority flag, 2nd: medium, 3rd: escalate).
    risk_mention_window_days: int = 7
    max_replans: int = 1                     # supervisor replan passes before accepting the draft
    # The critic model is a verbose reasoner; its latency tail is long (2.7s-30.4s
    # observed on the same prompt). review() already fails open, so a timeout costs
    # nothing but the bound.
    # Bounds ONE review call; the loop runs at most critic_max_revisions + 1 of them,
    # so the worst case is 2 x this value.
    # Re-measured on qwen3.8-27b: ~0.5s per review (2026-10), so 4s is a generous bound.
    critic_timeout_seconds: float = 4.0
    # The guardrail fails open by design; never let a slow/rate-limited guard hold a turn.
    # p50 ~0.6s, but a 4.4s outlier was seen holding the whole analyze stage (and every
    # emotional reply with it). Safety screen + keyword net still cover risk on a timeout.
    # Re-measured 2026-11: 1.1-2.3s locally and >3s at times on Render, so 2.0 failed open on
    # ordinary turns. The guard runs alongside Signals (~4s), so 4.0 adds ~no wait.
    guard_timeout_seconds: float = 4.0
    # The guard runs alongside the analysers; once they finish it gets this much longer,
    # so a slow guard can't hold every reply (it fails open; safety still screens).
    guard_grace_seconds: float = 1.0
    # Returning-user greeting (an LLM call the chat waits on); on timeout → RETURNING_FALLBACK.
    greeting_timeout_seconds: float = 3.0
    # Safety screen bound; on timeout the turn fails CLOSED (keyword + plan/means rules).
    safety_timeout_seconds: float = 15.0
    # Per-request HTTP bound on every Groq call (the SDK default is 60s).
    llm_request_timeout_seconds: float = 30.0
    critic_max_revisions: int = 1            # one revise pass (matches the documented design)

    # --- Agent generation defaults ----------------------------------------
    max_conversation_turns: int = 50
    temperature: float = 0.7
    max_tokens: int = 1024

    # Default crisis-resource region when a user hasn't set one (override per-user
    # on their Profile Card). Must be a key/alias known to prompts.templates.
    default_region: str = "india"

    @property
    def groq_keys(self) -> List[str]:
        """All configured Groq keys, de-duplicated, in order.

        Accepts any mix of: GROQ_API_KEYS (comma-separated, used on Render), the legacy
        single GROQ_API_KEY, and numbered GROQ_API_KEY_1, GROQ_API_KEY_2, … (one per line
        in .env, easy to read and count). Numbered keys come from the process environment
        (hosts) and from the .env file itself (local runs).
        """
        raw = [self.groq_api_keys or "", self.groq_api_key or ""]
        numbered = {}
        sources = [dict(os.environ)]
        try:
            from dotenv import dotenv_values
            if _ROOT_ENV and os.path.exists(_ROOT_ENV):
                sources.append({k: v for k, v in dotenv_values(_ROOT_ENV).items() if v})
        except Exception:  # noqa: BLE001 - dotenv missing/unreadable: env vars still work
            pass
        for src in sources:
            for name, value in src.items():
                m = re.fullmatch(r"GROQ_API_KEY_(\d+)", name)
                if m and value:
                    numbered.setdefault(int(m.group(1)), value)
        raw += [numbered[n] for n in sorted(numbered)]
        seen, keys = set(), []
        for chunk in raw:
            for k in chunk.split(","):
                k = k.strip().strip("'\"")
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
