"""Handoff metrics per priority (admin page; paper's live numbers).

time-to-ack = acked_at - ladder_started_at; time-to-claim likewise. Missed = expired,
or closed without any ack. Dismissed items are excluded from SLA and missed rates and
reported on their own. Percentiles are nearest-rank.
"""
import math
from datetime import datetime
from typing import Dict, List, Optional

from app.services.handoff_ladder import LadderConfig
from app.utils.database import get_collection


def _rank(xs: List[float], q: float) -> Optional[float]:
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[max(0, math.ceil(q * len(xs)) - 1)], 1)


def _secs(doc: dict, field: str) -> Optional[float]:
    start, end = doc.get("ladder_started_at") or doc.get("created_at"), doc.get(field)
    return (end - start).total_seconds() if start and end else None


async def handoff_metrics(start: datetime, end: datetime) -> Dict[str, dict]:
    sla = LadderConfig.from_settings().ack_s
    docs = await get_collection("escalations").find(
        {"created_at": {"$gte": start, "$lt": end}}).to_list(length=10000)
    out = {}
    for prio in ("high", "medium", "low"):
        items = [d for d in docs if d.get("priority", "high") == prio]
        if not items:
            continue
        counted = [d for d in items if d.get("status") != "dismissed"]
        acks = [s for s in (_secs(d, "first_acked_at") or _secs(d, "acked_at") for d in counted) if s is not None]
        claims = [s for s in (_secs(d, "claimed_at") for d in counted) if s is not None]
        missed = [d for d in counted if d.get("status") == "expired"
                  or (d.get("status") == "closed" and not (d.get("acked_at") or d.get("first_acked_at")))]
        out[prio] = {
            "count": len(items),
            "ack_p50_s": _rank(acks, .5), "ack_p90_s": _rank(acks, .9),
            "claim_p50_s": _rank(claims, .5), "claim_p90_s": _rank(claims, .9),
            "within_sla_pct": round(100 * sum(a <= sla for a in acks) / len(counted), 1) if counted else None,
            "fallback_count": sum(1 for d in counted if d.get("fallback_shown_at")),
            "missed_count": len(missed),
            "dismissed_count": len(items) - len(counted),
        }
    return out
