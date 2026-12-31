"""
Per-request orchestration trace.

The whole point of this project is to *show* multiple thinking agents working
together, so every LLM call records which agent made it, which Groq model and key
it used, and how long it took. The trace is request-scoped via a contextvar, so
the concurrent analyzers each tag their own calls without threading state through
every function. The backend surfaces the trace so a UI can visualise the agents
deliberating.

Usage:
    trace = new_trace()                 # at the start of a request
    with label("safety"):               # tag the active logical agent
        await get_llm().astructured(...) # the router auto-records the call
    trace.event("triage", "escalate to human")   # non-LLM milestones
    result["trace"] = trace.as_dict()
"""

import contextvars
import time
from dataclasses import dataclass, field, asdict
from typing import Callable, Dict, List, Optional, Any

from core.config import settings


@dataclass
class AgentStep:
    """One LLM call made by a logical agent."""
    agent: str
    model: str
    key_index: int          # 1-based position in the Groq key pool (0 = unknown)
    latency_ms: int
    ok: bool
    note: str = ""


@dataclass
class AgentEvent:
    """A non-LLM orchestration milestone (decisions, fast-paths, revisions)."""
    agent: str
    detail: str


@dataclass
class AgentTrace:
    session_id: str = ""
    request_id: str = ""
    started_at: float = field(default_factory=time.time)
    steps: List[AgentStep] = field(default_factory=list)
    events: List[AgentEvent] = field(default_factory=list)
    # How each pipeline stage resolved this turn (e.g. critic: revised | skipped),
    # so a UI can tell "ran", "skipped by design" and "timed out" apart.
    stages: Dict[str, str] = field(default_factory=dict)
    # Live progress hook (e.g. a WebSocket push); called with a small dict per update.
    on_progress: Optional[Callable[[dict], None]] = None

    def _emit(self, update: dict) -> None:
        if self.on_progress is None:
            return
        try:
            self.on_progress(update)
        except Exception as e:  # noqa: BLE001 - progress is cosmetic; never break a turn
            print(f"⚠ progress hook failed: {e}")

    def add_step(self, step: AgentStep) -> None:
        self.steps.append(step)
        self._emit({"agent": step.agent, "status": "done" if step.ok else "error",
                    "latency_ms": step.latency_ms})

    def stage(self, agent: str, status: str, detail: str = "") -> None:
        self.stages[agent] = status
        if detail:
            self.events.append(AgentEvent(agent=agent, detail=detail))
        self._emit({"agent": agent, "status": status})

    def event(self, agent: str, detail: str) -> None:
        self.events.append(AgentEvent(agent=agent, detail=detail))

    def as_dict(self) -> dict:
        return {
            "total_ms": int((time.time() - self.started_at) * 1000),
            "llm_calls": len(self.steps),
            "agents": sorted({s.agent for s in self.steps if s.agent != "llm"}),
            "models": sorted({s.model for s in self.steps}),
            "steps": [asdict(s) for s in self.steps],
            "events": [asdict(e) for e in self.events],
            "stages": dict(self.stages),
        }


# Request-scoped state (async-safe via contextvars; gather() copies context per task).
_trace: contextvars.ContextVar[Optional[AgentTrace]] = contextvars.ContextVar("trace", default=None)
_label: contextvars.ContextVar[str] = contextvars.ContextVar("agent_label", default="llm")


def new_trace(session_id: str = "", request_id: str = "",
              on_progress: Optional[Callable[[dict], None]] = None) -> AgentTrace:
    """Start (and install) a fresh trace for the current request."""
    t = AgentTrace(session_id=session_id, request_id=request_id, on_progress=on_progress)
    _trace.set(t)
    return t


def get_trace() -> Optional[AgentTrace]:
    return _trace.get()


class label:
    """Context manager tagging the active logical agent for trace records."""

    def __init__(self, name: str):
        self._name = name
        self._token = None

    def __enter__(self):
        self._token = _label.set(self._name)
        t = _trace.get()
        if t is not None:
            t._emit({"agent": self._name, "status": "running"})
        return self

    def __exit__(self, *exc):
        if self._token is not None:
            _label.reset(self._token)
        return False


def record_call(model: str, key_index: int, latency_ms: int, ok: bool, note: str = "") -> None:
    """Called by the LLM router after each Groq call (no-op if tracing is off)."""
    if not settings.enable_trace:
        return
    t = _trace.get()
    if t is None:
        return
    t.add_step(AgentStep(
        agent=_label.get(),
        model=model,
        key_index=key_index,
        latency_ms=int(latency_ms),
        ok=ok,
        note=note,
    ))


def event(agent: str, detail: str) -> None:
    """Record a non-LLM orchestration milestone on the current trace."""
    if not settings.enable_trace:
        return
    t = _trace.get()
    if t is not None:
        t.event(agent, detail)

def stage(agent: str, status: str, detail: str = "") -> None:
    """Record how a pipeline stage resolved (ran / skipped / timed out ...)."""
    if not settings.enable_trace:
        return
    t = _trace.get()
    if t is not None:
        t.stage(agent, status, detail)


def record_audit(model: str, messages: list, response: Any, latency_ms: int) -> None:
    """Asynchronously persist an LLM audit record."""
    if not settings.enable_trace:
        return
    t = _trace.get()
    if t is None or not t.request_id:
        return
        
    try:
        from app.utils.database import get_collection
        from app.models.consent import ModelAuditLogModel
        import asyncio
        import json
        
        # What a call looked like, not a second copy of the conversation: the fixed system
        # prompt is dropped and every text is clipped. (The full text was 30-60 KB a turn, kept
        # for ever, and included the member's words and the evidence agent's quotes.)
        def _clip(x: Any, n: int) -> str:
            x = x if isinstance(x, str) else str(x)
            return x if len(x) <= n else f"{x[:n]}… [{len(x)} chars]"
        try:
            sanitized_in = str([{"type": getattr(m, "type", "unknown"), "content": _clip(getattr(m, "content", ""), 300)}
                                for m in messages if getattr(m, "type", "") != "system"])
        except Exception:
            sanitized_in = _clip(messages, 300)

        try:
            sanitized_out = _clip(response.content if hasattr(response, "content") else response, 500)
        except Exception:
            sanitized_out = _clip(response, 500)
            
        audit = ModelAuditLogModel(
            request_id=t.request_id,
            session_id=t.session_id,
            agent=_label.get(),
            model=model,
            sanitized_input=sanitized_in,
            sanitized_output=sanitized_out,
            decision_metadata={"latency_ms": latency_ms}
        )
        
        # Fire-and-forget DB insertion, via spawn() so the task is held to completion
        # (Motor's insert_one() returns a Future, which ensure_future() accepts).
        from core.background import spawn
        spawn(get_collection("audit_logs").insert_one(audit.model_dump(by_alias=True)), "audit log")
    except Exception as e:
        print(f"Failed to record audit: {e}")
