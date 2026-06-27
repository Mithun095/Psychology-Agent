"""
Response composer — the "thinking" agent.

Takes the aggregated analysis + conversation history + RAG grounding and writes
the empathetic reply. Uses the reasoning model (configurable) for nuanced
synthesis. Crisis cases short-circuit to a deterministic, safe template.
"""

import re
import asyncio
from typing import List, Optional, Sequence

from langchain_core.messages import SystemMessage, HumanMessage, BaseMessage

from core.config import settings
from core.llm import get_llm
from core import trace
from core.enums import CrisisLevel, ConversationPhase, TriageAction, GuardCategory, Intent, phase_for_turn
from core.analysis import Analysis
from prompts.system import (
    get_system_prompt,
    MoodType as PromptMoodType,
    CrisisLevel as PromptCrisisLevel,
)
from prompts.templates import (
    format_crisis_resources,
    CRISIS_COPING_AND_SAFETY,
    RESPONSE_TEMPLATES,
)

try:
    from rag.retriever import get_rag_context
    RAG_AVAILABLE = True
except ImportError:  # pragma: no cover
    RAG_AVAILABLE = False

    def get_rag_context(query: str) -> str:
        return ""


PHASE_GUIDANCE = {
    ConversationPhase.UNDERSTANDING: (
        "## CURRENT PHASE: UNDERSTANDING (Turn {turn})\n"
        "Your PRIMARY goal is to ask ONE thoughtful, open question to understand "
        "their situation better. Do NOT give advice yet."
    ),
    ConversationPhase.REFLECTING: (
        "## CURRENT PHASE: REFLECTING (Turn {turn})\n"
        "Reflect back what you've heard to show understanding, and check that you "
        "understand correctly before moving on."
    ),
    ConversationPhase.SUPPORTING: (
        "## CURRENT PHASE: SUPPORTING (Turn {turn})\n"
        "You understand their situation. Offer one or two gentle insights or coping "
        "strategies, grounded in what they specifically shared."
    ),
}


def _latest_user(messages: Sequence[BaseMessage]) -> str:
    for m in reversed(messages):
        if isinstance(m, HumanMessage):
            return m.content
    return ""


def _strip_reasoning(text: str) -> str:
    """Remove any <think>...</think> reasoning blocks some reasoning models emit."""
    if not text:
        return text
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def _signals_context(analysis: Analysis) -> str:
    s = analysis.signals
    parts = [
        f"- Detected mood: {s.mood} (tone: {s.tone})",
        f"- User intent: {s.intent}",
    ]
    if s.is_sarcastic and s.intended_meaning:
        parts.append(f"- Sarcasm detected — likely real meaning: {s.intended_meaning}")
    if s.clinical_categories:
        parts.append(f"- Possible themes (NOT a diagnosis): {', '.join(s.clinical_categories)}")
    if s.health_signals:
        parts.append(f"- Health cues: {', '.join(s.health_signals)}")
    if s.fitness_signals:
        parts.append(f"- Lifestyle cues: {', '.join(s.fitness_signals)}")
    
    parts.append(f"- Detected Language: {s.language.upper()}")
    parts.append(f"\nCRITICAL: You MUST write your reply entirely in {s.language.upper()}. Do NOT reply in English unless the user is speaking English.")

    return (
        "## Signals from analysis (use these to tailor your reply; do not list them back mechanically)\n"
        + "\n".join(parts)
    )


async def compose(
    analysis: Analysis,
    messages: Sequence[BaseMessage],
    turn_count: int,
    *,
    triage_action: Optional[TriageAction] = None,
    guard_category: Optional[GuardCategory] = None,
    profile_context: str = "",
    region: str = "india",
    supervisor_feedback: str = "",
    model: Optional[str] = None,
    user_id: Optional[str] = None,
) -> str:
    """Compose the assistant's reply for this turn.

    `model` overrides the composer model — the orchestrator passes the faster model
    on clearly-benign turns and leaves it None (heavy reasoning model) otherwise.
    """
    risk = analysis.safety.risk_level

    # Crisis: deterministic, safe template (no LLM in the loop).
    if risk in (CrisisLevel.HIGH, CrisisLevel.CRITICAL):
        return RESPONSE_TEMPLATES["crisis_immediate"].format(
            crisis_resources=format_crisis_resources(region),
            coping_and_safety=CRISIS_COPING_AND_SAFETY,
        )

    phase = phase_for_turn(turn_count)
    context_blocks: List[str] = [
        PHASE_GUIDANCE[phase].format(turn=turn_count),
        _signals_context(analysis),
    ]

    if supervisor_feedback and "[respond]" in supervisor_feedback:
        context_blocks.append(
            f"## SUPERVISOR FEEDBACK (Must Fix)\n"
            f"Your previous draft was rejected by the orchestration supervisor. Reason: {supervisor_feedback}\n"
            f"You MUST adjust your reply to address this feedback."
        )

    if user_id:
        from core.memory import memory_store
        user_query = ""
        for m in reversed(messages):
            if getattr(m, "type", "") == "human":
                user_query = m.content
                break
        
        memories = await asyncio.to_thread(memory_store.retrieve_memories, user_id, user_query)
        if memories:
            context_blocks.append(
                "## Past Context (Long-Term Memory)\n"
                "You remember the following things the user shared in the past:\n"
                + "\n".join(f"- {m}" for m in memories) + "\n"
                "Use this only if it naturally relates to their current message to show continuity. Don't force it."
            )

    # Continuity: what we remember about this person from past conversations.
    # Only offered at the very START of a session (later turns have the live history
    # for continuity) and used SPARINGLY — forcing a remembered detail onto every
    # message reads as mis-remembering them.
    if profile_context.strip() and turn_count <= 1:
        context_blocks.append(
            "## What you remember about them (from earlier conversations)\n"
            f"{profile_context.strip()}\n"
            "This is background ONLY. You may reference ONE detail — at most once — IF "
            "their current message clearly relates to it, to show you remember them "
            "(\"last time you mentioned…\"). Otherwise DON'T bring it up: never on a "
            "greeting, a vague or contentless message, or a new topic. Never recite this "
            "as a list, and never force a connection that isn't there. When unsure, leave it out."
        )

    if guard_category == GuardCategory.OFF_TOPIC_OR_ABUSE:
        context_blocks.append(
            "## Note on scope\nThe user's last message drifted a little from emotional "
            "support (it reads like a factual or off-topic question). Do NOT refuse or "
            "say you 'can't help with that' — that feels cold. Instead, respond warmly "
            "and human: acknowledge what they said with a light, friendly touch, then "
            "gently bring it back to them and how they're feeling. There's almost always "
            "a feeling underneath ('why do I hate maths?' usually means something real). "
            "Stay curious, kind, and genuinely interested in them."
        )

    if triage_action == TriageAction.SUGGEST_PROFESSIONAL:
        context_blocks.append(
            "## Guidance\nThis has been weighing on them for a while now. Warmly and "
            "caringly let them know that talking with a real consultant / psychologist "
            "could help more than you can on your own — and that they can book one right "
            "here whenever they feel ready. Frame it as a caring suggestion, an extra "
            "layer of support alongside you — never as you stepping away, never alarming "
            "or pushy. Keep leading with warmth."
        )

    # RAG grounding (off the event loop). Note: retrieval currently grounds only
    # this composer; the analyzer/triage agents run ungrounded by design.
    latest = _latest_user(messages)
    grounded = False
    if RAG_AVAILABLE and latest:
        try:
            rag = await asyncio.to_thread(get_rag_context, latest)
            if rag:
                context_blocks.append(rag)
                grounded = True
        except Exception as e:  # noqa: BLE001
            print(f"⚠ RAG retrieval error: {e}")

    # Out-of-knowledge-base abstain: if they're asking for information and we have
    # NO retrieved/verified grounding, steer the composer to be honest about the
    # limits of what it can confirm rather than confabulating authoritative-sounding
    # facts. (RAG is optional here — with no index, every info turn is ungrounded.)
    if not grounded and analysis.signals.intent == Intent.INFORMATION.value:
        context_blocks.append(
            "## When you don't have a verified source\n"
            "They're asking for information, and you have NO retrieved source to ground a "
            "factual or clinical claim. Don't state specifics — statistics, study findings, "
            "diagnoses, medication/dosage details, definitive 'facts' — as if certain, and "
            "never invent a source or number to sound authoritative. It's warmer and more "
            "honest to share what you genuinely know in general terms, be upfront about the "
            "limits of what you can confirm, and gently suggest a trusted professional or "
            "reputable source for specifics — then come back to how they're feeling."
        )

    include_context = "\n\n".join(b for b in context_blocks if b)

    system_prompt = get_system_prompt(
        mood=PromptMoodType(analysis.signals.mood),
        crisis_level=PromptCrisisLevel(risk.value),
        include_context=include_context,
    )

    llm_messages: List[BaseMessage] = [SystemMessage(content=system_prompt)]
    # Keep a generous slice so the composer can recall facts the user stated several
    # turns ago (a smaller window caused it to falsely deny ever hearing them).
    recent = messages[-20:] if len(messages) > 20 else list(messages)
    llm_messages.extend(recent)

    try:
        with trace.label("composer"):
            resp = await get_llm().ainvoke(llm_messages, model=model or settings.groq_reasoning_model)
        return _strip_reasoning(resp.content) or (
            "I'm here with you. Can you tell me a little more about what's on your mind?"
        )
    except Exception as e:  # noqa: BLE001
        print(f"⚠ composer error: {e}")
        return (
            "I hear you, and I want to understand better. "
            "Can you tell me more about what's been on your mind?"
        )
