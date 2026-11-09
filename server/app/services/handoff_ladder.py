"""
Acknowledgement ladder: a pure decision of what alert (if any) an escalation is due.

No I/O, no clock of its own: the sweeper (app/services/handoff.py) and the handoff
simulation (brain/eval/handoff_sim.py) both drive this one function, so the paper's
simulation measures the exact policy the product runs.

High priority (escalate stage), t measured from `ladder_started_at`:
  0 s     step 1  alert on-call professionals
  60 s    step 2  + busy professionals + admins
  180 s   step 3  member helpline fallback, SLA breached; re-alert every 120 s
  1800 s  expire  counts as missed, alerts stop
  nobody on call at 0 s -> step 2 + fallback at once.
  Acked but not claimed within 180 s of the ack -> the ladder resumes.
Medium: step 1 at 0 s, step 2 (+ admins) at 15 min, no fallback. Low: no ladder.
A late tick jumps straight to the step that is due (one alert batch, not several).
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, Optional


@dataclass(frozen=True)
class LadderConfig:
    ack_s: int = 60
    fallback_s: int = 180
    realert_s: int = 120
    expire_s: int = 1800
    ack_claim_s: int = 180
    medium_admin_s: int = 900

    @classmethod
    def from_settings(cls) -> "LadderConfig":
        from app.config import settings
        return cls(**{f: getattr(settings, f"HANDOFF_{f.upper()}")
                      for f in cls.__dataclass_fields__ if hasattr(settings, f"HANDOFF_{f.upper()}")})


@dataclass(frozen=True)
class LadderAction:
    step: int
    audience: Literal["on_call", "everyone"]
    fallback: bool = False
    expire: bool = False
    sla_breached: bool = False
    next_alert_at: Optional[datetime] = None


def _high_step_at(t: float, cfg: LadderConfig) -> int:
    if t < cfg.ack_s:
        return 1
    if t < cfg.fallback_s:
        return 2
    return 3 + int((t - cfg.fallback_s) // cfg.realert_s)


def _high_next(step: int, t0: datetime, cfg: LadderConfig) -> datetime:
    if step <= 1:
        return t0 + timedelta(seconds=cfg.ack_s)
    if step == 2:
        return t0 + timedelta(seconds=cfg.fallback_s)
    return t0 + timedelta(seconds=cfg.fallback_s + (step - 2) * cfg.realert_s)


def next_action(esc: dict, now: datetime, on_call_count: int, cfg: LadderConfig) -> Optional[LadderAction]:
    priority = esc.get("priority")
    if esc.get("status") != "open" or priority not in ("high", "medium"):
        return None
    due = esc.get("next_alert_at")
    if due is not None and now < due:
        return None
    t0 = esc.get("ladder_started_at") or now
    t = (now - t0).total_seconds()
    step = esc.get("ladder_step", 0)
    acked = esc.get("acked_at")

    if priority == "medium":
        if acked:
            return None
        target = 1 if t < cfg.medium_admin_s else 2
        if target <= step:
            return None
        audience = "everyone" if target == 2 or on_call_count == 0 else "on_call"
        nxt = t0 + timedelta(seconds=cfg.medium_admin_s) if target == 1 else None
        return LadderAction(step=target, audience=audience, next_alert_at=nxt)

    if t >= cfg.expire_s and not esc.get("claimed_at"):
        return LadderAction(step=step, audience="everyone", expire=True, sla_breached=True)

    if acked:
        if now < acked + timedelta(seconds=cfg.ack_claim_s):
            return None
        target = max(step + 1, 2)  # spec: resume at step 2, then climb one step per re-alert
    else:
        target = _high_step_at(t, cfg)
        if step == 0 and on_call_count == 0:
            target = max(target, 2)
        if target <= step:
            return None

    fallback = not esc.get("fallback_shown_at") and (target >= 3 or (step == 0 and on_call_count == 0))
    # Resumed after an unclaimed ack: re-alert on the 120 s rhythm from now.
    nxt = now + timedelta(seconds=cfg.realert_s) if acked else _high_next(target, t0, cfg)
    return LadderAction(step=target, audience="on_call" if target == 1 else "everyone",
                        fallback=fallback, sla_breached=target >= 3, next_alert_at=nxt)
