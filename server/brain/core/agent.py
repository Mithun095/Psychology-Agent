"""
Multi-agent orchestrator (LangGraph) for the Psychology Agent.

Pipeline:  analyze  ->  triage  ->  respond

- analyze : run the specialist analyzer agents concurrently (core.analysis)
- triage  : fuse signals into an action / escalation decision (core.triage)
- respond : compose the reply with the "thinking" model, or a crisis template

Public API (used by main.py): run_agent, get_agent, create_initial_state,
and the MoodType / CrisisLevel enums.
"""

import sys
import os
import uuid
import asyncio
from typing import Dict, Any, Optional, List

from langchain_core.messages import HumanMessage, AIMessage, BaseMessage, RemoveMessage
from langgraph.graph import StateGraph, END
from typing_extensions import TypedDict, Annotated
from langgraph.graph.message import add_messages

# Allow direct execution (python core/agent.py) and package imports.
_current_dir = os.path.dirname(os.path.abspath(__file__))
_parent_dir = os.path.dirname(_current_dir)
if _parent_dir not in sys.path:
    sys.path.insert(0, _parent_dir)

from core.enums import (  # noqa: E402
    MoodType,
    CrisisLevel,
    Intent,
    TriageAction,
    ConversationPhase,
    GuardCategory,
    NEGATIVE_MOODS,
    SIMPLE_INTENTS,
    phase_for_turn,
    max_crisis,
)
from core.config import settings  # noqa: E402
from core.analysis import analyze, Analysis  # noqa: E402
from core import triage as triage_agent  # noqa: E402
from core import guardrails  # noqa: E402
from core import trace  # noqa: E402
from core import critic  # noqa: E402
from core.responder import compose, start_retrieval  # noqa: E402
from core.analysis import is_plain_greeting, SafetyAssessment, MessageSignals  # noqa: E402
from tools.crisis import detect_crisis  # noqa: E402


def risk_cue(text: str) -> bool:
    """A medium-or-worse crisis keyword or a context hint ("unbearable", "have a plan").
    LOW words ("anxious", "exhausted", "can't sleep") are everyday stress: they still reach
    the safety screen, but must not trigger the post-risk check-in or turn off streaming."""
    c = detect_crisis(text)
    return c.level not in (CrisisLevel.NONE, CrisisLevel.LOW) or bool(c.hints)


# ============================================================================
# STATE
# ============================================================================
class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]
    session_id: str
    user_id: Optional[str]
    # Analyzer outputs (kept as primitives/enum values for easy serialization)
    current_mood: MoodType
    crisis_level: CrisisLevel
    requires_human: bool
    intent: str
    analysis: dict
    # Triage
    triage_action: str
    triage_rationale: str
    triage_confidence: float
    should_escalate: bool
    # Guardrail
    guard_allowed: bool
    guard_category: str
    # Conversation tracking
    turn_count: int
    conversation_phase: ConversationPhase
    # Cross-session continuity: a compact summary of what we remember about the user
    # (from their rolling Profile Card), woven into replies to feel "noticed".
    profile_context: str
    # Long chats: summary of this chat's messages older than the verbatim window.
    session_summary: str
    # Counsellor notes after a call / takeover (app.services.calls); composer only.
    care_notes: str
    # Optional async callback(text) to stream the composer's draft (benign turns only).
    on_delta: Optional[Any]
    # Region for crisis-resource routing (hotline numbers). Resolved from the user's
    # Profile Card with a configurable default; drives the deterministic crisis template.
    region: str
    # Change 3: the conversation reviewer's level for this turn ('' = none / failed).
    conversation_review: str
    # Change 4: verified risk signs with quotes (None = evidence agent off / failed).
    evidence: Optional[List[dict]]
    # This chat was already handed to a human (an earlier plan must not alarm again).
    handed_off: bool
    # Orchestration verification
    verification_replans: int
    supervisor_feedback: str
    # Speed: a bare greeting skips the LLM analyzers; retrieval tasks started at the
    # top of the turn so they overlap analysis (in-memory graph, no checkpointer).
    fast_greeting: bool
    prefetch: Optional[dict]
    # Active-ideation turns this user had in the recent window (from their Profile
    # Card) — drives graduated escalation (core/triage.escalation_stage).
    prior_risk_mentions: int
    recent_risk: bool


def _latest_user_message(messages: List[BaseMessage]) -> str:
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            return msg.content
    return ""


# ============================================================================
# NODES
# ============================================================================
async def analyze_node(state: AgentState) -> Dict[str, Any]:
    """Run the specialist analyzer agents on the latest user message."""
    messages = state.get("messages", [])
    message = _latest_user_message(messages)
    if not message:
        return {}

    history = messages[:-1]  # everything before the latest user message
    if state.get("fast_greeting"):
        trace.stage("safety", "keyword", "plain greeting — keyword net clean, LLM screen not needed")
        trace.stage("signals", "skipped", "plain greeting")
        trace.stage("guardrail", "skipped", "plain greeting")
        signals = MessageSignals(intent=Intent.SMALLTALK.value)
        return {
            "current_mood": MoodType.NEUTRAL,
            "crisis_level": CrisisLevel.NONE,
            "requires_human": False,
            "intent": signals.intent,
            "analysis": Analysis(safety=SafetyAssessment(), signals=signals).model_dump(),
            "guard_allowed": True,
            "guard_category": GuardCategory.OK.value,
            "conversation_review": "",
            "evidence": None,
        }
    guard_task = asyncio.create_task(guardrails.screen(message, history))
    from core import evidence, reviewer
    user_messages = [str(m.content) for m in messages if isinstance(m, HumanMessage)]
    review_task = asyncio.create_task(reviewer.review(user_messages))
    evidence_task = asyncio.create_task(evidence.extract(user_messages))
    result = await analyze(message, history)
    try:
        # p50 ~0.5 s, so it has nearly always finished by now; don't let an outlier hold the reply.
        guard = await asyncio.wait_for(asyncio.shield(guard_task), timeout=settings.guard_grace_seconds)
    except asyncio.TimeoutError:
        guard_task.cancel()
        guard = guardrails.unscreened("guard still running after analysis → allowed unscreened (safety screen still applies)")

    # Asking for a doctor / a person is in scope (the consultant booking), not a "tool request".
    if guard.category == GuardCategory.OFF_TOPIC_OR_ABUSE and triage_agent.asked_for_human(message):
        guard.category, guard.allowed = GuardCategory.OK, True
        trace.event("guardrail", "asked for a person → in scope (consultant booking)")

    # A request for self-harm methods is method-seeking: imminent, never graduated.
    if guard.category == GuardCategory.SELF_HARM_METHODS:
        result.safety.risk_level = max_crisis(result.safety.risk_level, CrisisLevel.HIGH)
        result.safety.imminent = True

    # Graduated care for suicidal ideation — decided once, here, and carried on the
    # analysis so triage, composer and critic all read the same stage.
    stage = triage_agent.escalation_stage(
        result.safety.risk_level, result.safety.imminent, state.get("prior_risk_mentions", 0))
    # Agitation right after a disclosure counts as the repeat, not a calm-down. "Right after"
    # = a recorded mention in the window AND an ideation cue in this chat's last 3 user turns.
    # ponytail: the in-chat cue is the keyword net, so a disclosure only the LLM caught
    # doesn't arm this; carry the last turn's stage on the session if that matters.
    recent_disclosure = state.get("prior_risk_mentions", 0) > 0 and any(
        detect_crisis(str(m.content)).level.value in ("high", "critical")
        for m in [h for h in history if isinstance(h, HumanMessage)][-3:])
    if (not stage and recent_disclosure
            and triage_agent.hostile_rebuff(message, result.signals.mood)):
        stage = triage_agent.ESCALATE
        result.safety.risk_level = max_crisis(result.safety.risk_level, CrisisLevel.HIGH)
        trace.event("safety", "angry / hostile reply right after a suicidal-thoughts disclosure → escalate")
    result.safety.escalation_stage = stage
    if stage == triage_agent.ESCALATE:
        result.safety.requires_human = True
    if stage:
        why = ("imminent danger → escalate now" if result.safety.imminent or result.safety.risk_level == CrisisLevel.CRITICAL
               else f"suicidal ideation, mention {state.get('prior_risk_mentions', 0) + 1} in "
                    f"{settings.risk_mention_window_days}d → {stage}")
        trace.event("safety", why)

    user_id = state.get("user_id")
    if user_id and result.signals.summary:
        from core.memory import memory_store
        from core.background import spawn
        # Only future turns read this — never make the user wait on the write.
        spawn(
            asyncio.to_thread(memory_store.store_memory, user_id, result.signals.summary),
            "memory store",
        )

    reviewed = await review_task  # bounded by settings.review_timeout_seconds; None on failure
    if reviewed is not None:
        trace.event("reviewer", f"whole conversation → {reviewed.value} (may raise care one step)")
    signs = await evidence_task  # same bound
    if signs:  # names only: the quotes are sensitive and stay out of the trace / audit log
        trace.event("evidence", "verified signs: " + ", ".join(sorted({s["sign"] for s in signs})))
    return {
        "conversation_review": reviewed.value if reviewed is not None else "",
        "evidence": signs,
        "current_mood": result.signals.mood,
        "crisis_level": result.safety.risk_level,
        "requires_human": result.safety.requires_human,
        "intent": result.signals.intent,
        "analysis": result.model_dump(),
        # A fail-open verdict (~5% of live turns) still lets the turn through, but it is not
        # "screened clean": keep it off the fast path (which skips the critic) and streaming.
        "guard_allowed": guard.allowed and guard.screened,
        "guard_category": guard.category.value,
    }


async def triage_node(state: AgentState) -> Dict[str, Any]:
    """Decide the level of care via the deliberative triage agent (safety-floored)."""
    analysis_dict = state.get("analysis")
    if not analysis_dict:
        return {}
    analysis = Analysis(**analysis_dict)
    decision = await triage_agent.decide(
        analysis, state.get("turn_count", 0),
        supervisor_feedback=state.get("supervisor_feedback", ""),
        message=_latest_user_message(state.get("messages", [])),
    )
    from core import evidence
    reviewed = state.get("conversation_review") or ""
    latest = sum(isinstance(m, HumanMessage) for m in state.get("messages", []))
    action = evidence.combine(decision.action, analysis.safety.escalation_stage or "", state.get("evidence"),
                              latest, TriageAction(reviewed) if reviewed else None,
                              gate=settings.enable_evidence_agent, handed_off=bool(state.get("handed_off")))
    escalate = triage_agent.should_escalate(action)
    if escalate and evidence.floor(state.get("evidence"), latest, bool(state.get("handed_off"))) == action:
        # A verified plan / intent / attempt / repeated mention: reply with the crisis template,
        # exactly as when the screener itself finds it.
        analysis.safety.requires_human = True
    if action != decision.action:
        trace.event("triage", f"reviewer / evidence raised care {decision.action.value} → {action.value}")
        decision.action = action
        decision.rationale += " The conversation as a whole warrants more support, so care was raised."
    return {
        "analysis": analysis.model_dump(),
        "requires_human": analysis.safety.requires_human,
        "handed_off": bool(state.get("handed_off")) or escalate,
        "triage_action": decision.action.value,
        "triage_rationale": decision.rationale,
        "triage_confidence": decision.confidence,
        "should_escalate": triage_agent.should_escalate(decision.action),
    }


async def respond_node(state: AgentState) -> Dict[str, Any]:
    """Compose the assistant's reply."""
    messages = list(state.get("messages", []))
    # A supervisor replan re-composes the SAME turn: don't count it twice, and drop
    # the rejected draft so the composer neither sees it nor leaves it in history.
    replan = bool(state.get("supervisor_feedback"))
    turn_count = state.get("turn_count", 0) + (0 if replan else 1)
    removed: List[BaseMessage] = []
    if replan and messages and isinstance(messages[-1], AIMessage) and messages[-1].id:
        removed = [RemoveMessage(id=messages[-1].id)]
        messages = messages[:-1]
    analysis_dict = state.get("analysis")

    if not analysis_dict:
        reply = "I'm here to listen. Can you tell me more about what's on your mind?"
    else:
        analysis = Analysis(**analysis_dict)
        risk = analysis.safety.risk_level
        guard_allowed = state.get("guard_allowed", True)
        guard_category = GuardCategory(state.get("guard_category", GuardCategory.OK.value))
        # Only genuinely unsafe/abusive intent gets a canned redirect. Off-topic
        # messages are NOT hard-refused — they go to the composer, which warmly
        # acknowledges and steers back (a bad grade or "why do I hate maths" almost
        # always has a feeling underneath that we should meet, not decline).
        hard_redirect_cats = (
            GuardCategory.JAILBREAK,
            GuardCategory.HARM_TO_OTHERS,
        )

        # The jailbreak reply is a playful quip ("nice try, buddy 😄"): only for a turn with no
        # risk or low mood in sight — not medium risk, a fail-closed screen, a sad/anxious
        # message, or right after a disclosure. Those go to the composer, which declines gently.
        light_ok = (risk in (CrisisLevel.NONE, CrisisLevel.LOW)
                    and analysis.signals.mood not in NEGATIVE_MOODS
                    and not analysis.safety.safety_unverified and not state.get("recent_risk"))
        if (
            not guard_allowed
            and guard_category in hard_redirect_cats
            and risk not in (CrisisLevel.HIGH, CrisisLevel.CRITICAL)
            and (guard_category != GuardCategory.JAILBREAK or light_ok)
        ):
            # Unsafe / jailbreak (non-crisis): safe, supportive redirect.
            reply = guardrails.redirect_message(guard_category)
            trace.stage("composer", "redirect", f"{guard_category.value} → fixed safe redirect")
            trace.stage("critic", "skipped", "fixed redirect — nothing to review")
        else:
            action = TriageAction(state.get("triage_action", TriageAction.CONTINUE.value))

            # Cost-aware routing: a clearly-benign turn (no risk, settled mood, in
            # scope, plain smalltalk/info intent, triage says just continue) is
            # answered with the faster composer model. The safety screen + analyzers
            # have ALREADY run for this turn — this only swaps the writer model, it
            # never skips analysis. Anything emotional/flagged keeps the heavy model.
            simple_turn = (
                settings.enable_fast_path
                and risk == CrisisLevel.NONE
                # "I'll be okay, making tea" right after a crisis is not smalltalk: keep the
                # heavy composer + critic so the reply stays gently attentive.
                and not state.get("recent_risk")
                and guard_allowed
                and action == TriageAction.CONTINUE
                and analysis.signals.mood not in NEGATIVE_MOODS
                and analysis.signals.intent in SIMPLE_INTENTS
            )
            compose_model = settings.groq_simple_model if simple_turn else None
            # Stream the reply word by word ONLY when nothing in this turn calls for care:
            # no risk, a verified safety screen, no recent disclosure, in scope, not a
            # replan. Every other turn is reviewed in full before anything is shown.
            stream_cb = state.get("on_delta")
            streamable = bool(
                stream_cb
                and risk in (CrisisLevel.NONE, CrisisLevel.LOW)
                and not analysis.safety.safety_unverified
                and not analysis.safety.requires_human
                and not state.get("recent_risk")
                and guard_allowed
                and guard_category == GuardCategory.OK
                and not replan
            )
            # The fixed crisis template is for the escalate stage only (imminent danger
            # or repeated ideation); earlier ideation mentions get a composed reply.
            crisis = analysis.safety.requires_human or risk == CrisisLevel.CRITICAL
            if crisis:
                trace.stage("composer", "template", "acute risk → deterministic crisis template")
            elif simple_turn:
                trace.stage("composer", "fast", "benign turn → fast composer model")
            else:
                trace.stage("composer", "llm")

            reply = await compose(
                analysis, messages, turn_count,
                triage_action=action, guard_category=guard_category,
                profile_context=state.get("profile_context", ""),
                session_summary=state.get("session_summary", ""),
                care_notes=state.get("care_notes", ""),
                region=state.get("region") or settings.default_region,
                supervisor_feedback=state.get("supervisor_feedback", ""),
                model=compose_model,
                user_id=state.get("user_id"),
                # Reuse the lookups started at the top of the turn, but never on a
                # supervisor replan (those tasks were already consumed).
                prefetch=None if replan else state.get("prefetch"),
                recent_risk=bool(state.get("recent_risk")),
                on_delta=stream_cb if streamable and not crisis else None,
            )
            # Reply Critic: a second thinking model reviews/revises every composed
            # reply (~0.5s on Groq). Only two kinds of turn skip it: crisis replies
            # (a fixed, vetted template) and clearly-benign smalltalk on the fast path.
            if crisis:
                trace.stage("critic", "skipped", "crisis template is fixed — not critiqued")
            elif simple_turn:
                trace.stage("critic", "skipped", "benign smalltalk — review not needed")
            else:
                earlier = state.get("session_summary", "")
                reply = await critic.finalize(reply, analysis, messages, profile_context="\n\n".join(
                    x for x in (state.get("profile_context", ""),
                                f"Earlier in this chat (summary): {earlier}" if earlier else "",
                                # Real context, not a hallucination to revise away.
                                f"Care team notes (counsellor): {state['care_notes']}" if state.get("care_notes") else "") if x))
            if not crisis and settings.enable_deterministic_safety:
                reply = critic.ensure_care(reply, analysis, messages,
                                           recent_risk=bool(state.get("recent_risk")))

    return {
        "messages": removed + [AIMessage(content=reply)],
        "turn_count": turn_count,
        "conversation_phase": phase_for_turn(turn_count),
    }


async def verify_node(state: AgentState) -> dict:
    from core.supervisor import verify_execution
    replans = state.get("verification_replans", 0)

    if not settings.enable_supervisor:
        return {"verification_replans": replans + 1, "supervisor_feedback": ""}

    if replans >= settings.max_replans:
        return {"verification_replans": replans + 1, "supervisor_feedback": ""}
        
    analysis_dict = state.get("analysis", {})
    triage_action = state.get("triage_action", "")
    ai_reply = ""
    for msg in reversed(state.get("messages", [])):
        if getattr(msg, "type", "") == "ai":
            ai_reply = msg.content
            break
            
    verdict = await verify_execution(analysis_dict, triage_action, ai_reply)
    if verdict.passed:
        if verdict.checked:
            trace.event("supervisor", "graph execution verified")
        else:
            trace.event("supervisor", "supervisor unavailable — verification skipped (fail-open)")
        return {"verification_replans": replans + 1, "supervisor_feedback": ""}
        
    feedback_str = f"[{verdict.target_node}] {verdict.feedback}"
    trace.event("supervisor", f"replan triggered for {verdict.target_node}: {verdict.feedback}")
    return {"verification_replans": replans + 1, "supervisor_feedback": feedback_str}

def router_after_verify(state: AgentState) -> str:
    from core.supervisor import Verification
    feedback = state.get("supervisor_feedback", "")
    if not feedback or state.get("verification_replans", 0) > settings.max_replans:
        return END
    
    # We infer the target from the trace event or we can just pass target_node in state.
    # Let's add target_node to supervisor_feedback as a prefix, e.g. "[triage] missing escalation"
    # Actually, the simplest is to route to "respond" unless it specifically says "triage".
    if "[triage]" in feedback:
        return "triage"
    return "respond"


# ============================================================================
# GRAPH
# ============================================================================
def create_agent() -> StateGraph:
    graph = StateGraph(AgentState)
    graph.add_node("analyze", analyze_node)
    graph.add_node("triage", triage_node)
    graph.add_node("respond", respond_node)
    graph.add_node("verify", verify_node)

    graph.set_entry_point("analyze")
    graph.add_edge("analyze", "triage")
    graph.add_edge("triage", "respond")
    graph.add_edge("respond", "verify")
    graph.add_conditional_edges("verify", router_after_verify, {"triage": "triage", "respond": "respond", END: END})
    return graph.compile()


_agent = None


def get_agent() -> StateGraph:
    global _agent
    if _agent is None:
        _agent = create_agent()
    return _agent


def create_initial_state(session_id: str, user_id: Optional[str] = None) -> AgentState:
    return AgentState(
        messages=[],
        session_id=session_id,
        user_id=user_id,
        current_mood=MoodType.NEUTRAL,
        crisis_level=CrisisLevel.NONE,
        requires_human=False,
        intent=Intent.OTHER.value,
        analysis={},
        triage_action=TriageAction.CONTINUE.value,
        triage_rationale="",
        triage_confidence=0.5,
        should_escalate=False,
        guard_allowed=True,
        guard_category=GuardCategory.OK.value,
        turn_count=0,
        conversation_phase=ConversationPhase.UNDERSTANDING,
        profile_context="",
        session_summary="",
        region=settings.default_region,
        verification_replans=0,
        supervisor_feedback="",
        fast_greeting=False,
        recent_risk=False,
        prefetch=None,
        prior_risk_mentions=0,
        conversation_review="",
        evidence=None,
        handed_off=False,
    )


# ============================================================================
# HIGH-LEVEL API
# ============================================================================
async def run_agent(
    message: str,
    session_id: Optional[str] = None,
    existing_state: Optional[AgentState] = None,
    on_progress=None,
    on_delta=None,
) -> Dict[str, Any]:
    """Run the multi-agent pipeline for one user message.

    `on_progress(update)` (optional, sync) is called as each agent starts/finishes,
    e.g. to push live orchestration status over a WebSocket.
    """
    agent = get_agent()
    request_id = str(uuid.uuid4())
    
    if existing_state:
        state = dict(existing_state)
        session_id = state.get("session_id", session_id or str(uuid.uuid4()))
    else:
        session_id = session_id or str(uuid.uuid4())
        state = create_initial_state(session_id)
        
    t = trace.new_trace(session_id=session_id, request_id=request_id,
                        on_progress=on_progress)  # request-scoped trace

    state["messages"] = list(state.get("messages", [])) + [HumanMessage(content=message)]
    state["on_delta"] = on_delta  # async callback(text): stream the draft on benign turns

    # Greeting fast path — only when nothing in the recent user turns trips the keyword
    # crisis net (a "hi" right after a disclosure still gets the full screen).
    recent_user = [m.content for m in state["messages"] if isinstance(m, HumanMessage)][-3:]
    # Risk earlier in this conversation, or recent suicidal-ideation turns on the profile.
    state["recent_risk"] = state.get("prior_risk_mentions", 0) > 0 or any(map(risk_cue, recent_user))
    state["fast_greeting"] = is_plain_greeting(message) and not state["recent_risk"]
    state["prefetch"] = {} if state["fast_greeting"] else start_retrieval(message, state.get("user_id"))

    result = await agent.ainvoke(state)

    response_message = None
    for msg in reversed(result.get("messages", [])):
        if isinstance(msg, AIMessage):
            response_message = msg.content
            break

    mood = result.get("current_mood", MoodType.NEUTRAL)
    crisis = result.get("crisis_level", CrisisLevel.NONE)

    return {
        "response": response_message or "I'm here to listen. How can I support you?",
        "session_id": result.get("session_id", session_id),
        "mood": mood.value if hasattr(mood, "value") else str(mood),
        "crisis_level": crisis.value if hasattr(crisis, "value") else str(crisis),
        "should_escalate": result.get("should_escalate", False),
        "requires_human": result.get("requires_human", False),
        "triage_action": result.get("triage_action", TriageAction.CONTINUE.value),
        "triage_rationale": result.get("triage_rationale", ""),
        "triage_confidence": result.get("triage_confidence", 0.5),
        "intent": result.get("intent", Intent.OTHER.value),
        "guard_category": result.get("guard_category", GuardCategory.OK.value),
        "risk_stage": ((result.get("analysis") or {}).get("safety") or {}).get("escalation_stage", ""),
        "analysis": result.get("analysis", {}),
        "evidence": result.get("evidence") or [],
        "trace": t.as_dict(),
        "state": result,
    }
