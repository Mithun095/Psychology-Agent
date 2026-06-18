"""
Profile Updater agent.

Maintains a user's rolling **Profile Card** across turns: it folds the latest
exchange into a concise rolling summary and a short list of durable key facts.
Deterministic signals (mood trend, issue categories, risk) are merged by the
backend; this agent owns the *narrative* fields that need an LLM.

Kept in the agent package so it uses the same Groq router + key pool as the brain.
"""

from typing import List

from pydantic import BaseModel, Field, ConfigDict
from langchain_core.messages import SystemMessage, HumanMessage

from core.config import settings
from core.llm import get_llm
from core import trace


class ProfileDelta(BaseModel):
    """The narrative fields the Profile Updater rewrites each turn."""
    model_config = ConfigDict(extra="ignore")

    rolling_summary: str = Field(default="", description="2-4 sentence summary of what the user is going through")
    key_facts: List[str] = Field(default_factory=list, description="Durable facts worth remembering across sessions")


_SYS = """You maintain a private clinical-style Profile Card for one user in a mental-health
support chat. You are given the existing rolling summary, the existing key facts, and the
latest exchange. Update them.

- rolling_summary: a warm, factual 2-4 sentence summary of what this person is going through
  over time (their situation, struggles, what helps). Evolve it — don't just restate the last
  message. Never diagnose; describe.
- key_facts: a SHORT deduplicated list of durable, specific facts worth remembering across
  sessions (e.g. "Final-year student", "Conflict with father", "Trouble sleeping for weeks").
  Keep at most ~12, drop stale/trivial ones. Omit anything sensitive that wasn't actually said.

Return a JSON object with these fields:
- "rolling_summary": string
- "key_facts": array of strings"""


async def refresh(
    old_summary: str,
    old_key_facts: List[str],
    user_message: str,
    assistant_message: str,
    turn_summary: str = "",
) -> ProfileDelta:
    """Fold the latest exchange into the rolling summary + key facts."""
    facts = "\n".join(f"- {f}" for f in old_key_facts) or "(none yet)"
    prompt = (
        f"EXISTING rolling summary:\n{old_summary or '(none yet)'}\n\n"
        f"EXISTING key facts:\n{facts}\n\n"
        f"LATEST exchange:\nUser: {user_message}\n"
        f"Assistant: {assistant_message}\n"
        f"(analyzer turn summary: {turn_summary or 'n/a'})"
    )
    try:
        with trace.label("profile_updater"):
            return await get_llm().astructured(
                [SystemMessage(content=_SYS), HumanMessage(content=prompt)],
                ProfileDelta,
                model=settings.groq_fast_model,
                max_tokens=512,
            )
    except Exception as e:  # noqa: BLE001
        print(f"⚠ profile updater error: {e}")
        # Fail safe: keep the old summary; never lose data on error.
        return ProfileDelta(rolling_summary=old_summary, key_facts=old_key_facts)
