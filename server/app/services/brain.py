"""
In-process bridge to the multi-agent brain.

Replaces the old HTTP ai_bridge: the backend runs the multi-agent brain in the same
process (behind auth + DB) instead of calling a separate service. The brain code
lives in backend/brain/ and is imported as a package.
"""

import os
import sys
import uuid
from typing import Any, Dict, List, Optional

# Make the multi-agent brain importable. It lives at server/brain/ (a sources
# root whose top-level packages are core/, tools/, prompts/, rag/, eval/).
_SERVER_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_BRAIN_DIR = os.path.join(_SERVER_DIR, "brain")
if _BRAIN_DIR not in sys.path:
    sys.path.insert(0, _BRAIN_DIR)

from core.agent import run_agent, create_initial_state  # noqa: E402
from core.config import settings as _brain_settings  # noqa: E402
from core.profile import refresh as _refresh_profile, merge_facts as _merge_facts, active_facts as _active_facts  # noqa: E402
from core.greeting import greet as _greet  # noqa: E402
from core.chat_summary import summarize as _summarize_chat, make_title as _make_title  # noqa: E402
from core.skills import suggest_skill as _suggest_skill  # noqa: E402
from prompts.templates import (  # noqa: E402
    normalize_region as _normalize_region,
    format_crisis_resources as _format_crisis_resources,
)
from langchain_core.messages import HumanMessage, AIMessage  # noqa: E402


def _to_messages(history: Optional[List[dict]]):
    """Convert stored history dicts ({role/sender_type, content}) to LC messages."""
    msgs = []
    for h in history or []:
        role = (h.get("role") or h.get("sender_type") or "").lower()
        content = h.get("content", "")
        if not content:
            continue
        if role in ("user", "human"):
            msgs.append(HumanMessage(content=content))
        else:
            msgs.append(AIMessage(content=content))
    return msgs


def _profile_context(profile: Optional[Dict[str, Any]]) -> str:
    """Compact 'what we remember' summary from the Profile Card for the composer."""
    if not profile:
        return ""
    parts: List[str] = []
    summary = (profile.get("rolling_summary") or "").strip()
    if summary:
        parts.append(summary)
    facts = [f for f in (profile.get("key_facts") or []) if f][:5]
    if facts:
        parts.append("Key things they've shared: " + "; ".join(facts))
    current = _active_facts(profile.get("facts") or [])[-8:]
    if current:
        parts.append("Current facts: " + "; ".join(
            f"{f['subject']} {f['relation'].replace('_', ' ')} {f['object']}" for f in current
        ))
    issues = [c for c in (profile.get("issue_categories") or []) if c][:5]
    if issues:
        parts.append("Recurring themes: " + ", ".join(issues))
    return "\n".join(parts)


def _resolve_region(profile: Optional[Dict[str, Any]]) -> str:
    """Pick the crisis-resource region: the user's saved override, else the server
    default. Normalised to a canonical key (unknown values -> 'international')."""
    raw = (profile or {}).get("region")
    if raw:
        return _normalize_region(raw)
    return _brain_settings.default_region


def normalize_region(region: Optional[str]) -> str:
    """Public wrapper: map a free-form region string to a canonical key."""
    return _normalize_region(region)


def default_region() -> str:
    """The server's fallback crisis-resource region (when a user hasn't set one)."""
    return _brain_settings.default_region


def crisis_resources_for(region: Optional[str]) -> str:
    """Region-aware crisis-resource block (markdown with tappable tel:/sms: links)."""
    return _format_crisis_resources(_normalize_region(region) if region else _brain_settings.default_region)


# Regions a user can explicitly choose on their Profile Card (canonical keys).
SELECTABLE_REGIONS: List[str] = ["india", "us", "uk", "canada", "australia", "international"]


async def process_message(
    message: str,
    history: Optional[List[dict]] = None,
    profile: Optional[Dict[str, Any]] = None,
    session_id: Optional[str] = None,
    on_progress=None,
    prior_risk_mentions: int = 0,
    session_summary: str = "",
    on_delta=None,
    care_notes: str = "",
    session_risk: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run the multi-agent brain on a message given prior history.

    `profile` is the user's rolling Profile Card (optional); when present, a compact
    summary is woven into the composer for cross-session continuity.

    Returns the brain result: response + structured analysis (mood, crisis_level,
    should_escalate, requires_human, triage_action, intent, analysis).
    """
    prior = _to_messages(history)
    user_id = profile.get("user_id") if profile else None
    # The real session id tags the brain's audit_logs rows so account deletion can find them.
    state = create_initial_state(session_id or str(uuid.uuid4()), user_id=user_id)
    state["messages"] = prior
    state["turn_count"] = sum(1 for m in prior if isinstance(m, HumanMessage))
    state["profile_context"] = _profile_context(profile)
    state["region"] = _resolve_region(profile)
    state["prior_risk_mentions"] = prior_risk_mentions
    state["session_summary"] = session_summary or ""
    state["care_notes"] = care_notes or ""  # counsellor notes (calls / takeovers), composer only
    state["session_risk"] = dict(session_risk or {})  # this chat's disclosed history + peak risk
    return await run_agent(message, existing_state=state, on_progress=on_progress, on_delta=on_delta)


def to_metadata(result: Dict[str, Any]) -> Dict[str, Any]:
    """Flatten brain output into lean message metadata for persistence."""
    signals = (result.get("analysis") or {}).get("signals", {})
    clinical_categories = signals.get("clinical_categories", [])
    return {
        "mood": result.get("mood"),
        "crisis_level": result.get("crisis_level"),
        "intent": result.get("intent"),
        "triage_action": result.get("triage_action"),
        "triage_rationale": result.get("triage_rationale", ""),
        "triage_confidence": result.get("triage_confidence", 0.5),
        "guard_category": result.get("guard_category", "ok"),
        "requires_human": result.get("requires_human", False),
        "should_escalate": result.get("should_escalate", False),
        "risk_stage": result.get("risk_stage", ""),
        "is_sarcastic": bool(signals.get("is_sarcastic", False)),
        "clinical_categories": clinical_categories,
        "suggested_skill": _suggest_skill(
            result.get("mood", "neutral"),
            result.get("crisis_level", "none"),
            result.get("intent", "other"),
            clinical_categories,
        ),
    }


async def refresh_profile_narrative(
    old_summary: str,
    old_key_facts: List[str],
    exchanges: List[Dict[str, Any]],
    old_facts: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Run the Profile Updater agent over a batch of recent exchanges (narrative + typed facts)."""
    delta = await _refresh_profile(old_summary, old_key_facts, exchanges, old_facts)
    return {
        "rolling_summary": delta.rolling_summary,
        "key_facts": delta.key_facts,
        "facts": _merge_facts(old_facts or [], delta.facts),
    }


# Opening line for someone whose card shows recent risk (e.g. suicidal thoughts shared last
# time): calm and caring, never the upbeat "great to see you! 🌟" the greeter is tuned for.
GENTLE_RETURN_GREETING = (
    "Hi, it's good to see you again. 💛 Things felt really heavy when we last talked. "
    "How are you doing right now? I'm here, and we can go at whatever pace feels right."
)


async def generate_greeting(profile: Optional[Dict[str, Any]]) -> str:
    """Craft the session-opening greeting, personalised from the user's Profile Card."""
    if (profile or {}).get("current_risk") in ("medium", "high", "critical"):
        return GENTLE_RETURN_GREETING
    return await _greet(profile)


async def delete_user_memories(user_id: str) -> int:
    """Delete the user's semantic-memory vectors (Pinecone is sync → worker thread)."""
    import asyncio
    from core.memory import delete_user_memories as _delete
    return await asyncio.to_thread(_delete, user_id)


def risk_mention_window_days() -> int:
    return _brain_settings.risk_mention_window_days


def key_pool_stats() -> Dict[str, Any]:
    """Groq key-pool stats (total/available/cooling) for observability."""
    try:
        from core.llm import get_router
        return get_router().pool.stats()
    except Exception:
        return {}


def to_orchestration(result: Dict[str, Any]) -> Dict[str, Any]:
    """The per-request multi-agent trace (which agent/model/key ran each step).

    Returned live so a UI can visualise the agents collaborating; intentionally
    NOT persisted in message metadata to keep the DB lean.
    """
    return result.get("trace") or {}


async def summarize_chat(previous: str, messages: List[Dict[str, Any]]) -> str:
    """Fold older messages of a long chat into its running summary (Chat Summary agent)."""
    return await _summarize_chat(previous, messages)


async def make_chat_title(messages: List[Dict[str, Any]]) -> str:
    """A short, discreet title for a chat (Chat Title agent); "" when it can't make a safe one."""
    return await _make_title(messages)
