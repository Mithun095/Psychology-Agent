"""
Admin API — bootstrap the first admin and verify professionals.

- POST /bootstrap : promote a username to admin; guarded by the X-Bootstrap-Secret
  header (must equal settings.ADMIN_BOOTSTRAP_SECRET). This is how the very first
  admin is created; afterwards admins manage professionals via the routes below.
- GET  /professionals : list professional accounts (optionally only unverified).
- POST /professionals/{user_id}/verify   : verify a professional.
- POST /professionals/{user_id}/unverify : revoke verification.
- GET  /skill-outcomes : read-only per-skill rating report (suggested vs self-selected).
"""

import secrets
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from pydantic import BaseModel, Field

from app.api.deps import require_admin
from app.config import settings
from app.services.admin import (
    reject_application,
    bootstrap_admin,
    list_professionals,
    set_professional_verified,
    system_metrics,
)
from app.services.skills import skill_outcome_report
from app.services import credentials as cred_svc

router = APIRouter()


class BootstrapRequest(BaseModel):
    username: str = Field(..., description="Existing username to promote to admin")


@router.post("/bootstrap")
async def bootstrap(
    payload: BootstrapRequest,
    x_bootstrap_secret: Optional[str] = Header(default=None),
):
    """Promote an existing user to admin using the bootstrap secret."""
    if not settings.ADMIN_BOOTSTRAP_SECRET:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin bootstrap is disabled (set ADMIN_BOOTSTRAP_SECRET in .env)",
        )
    if not secrets.compare_digest((x_bootstrap_secret or "").encode(), settings.ADMIN_BOOTSTRAP_SECRET.encode()):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid bootstrap secret")
    return await bootstrap_admin(payload.username)


@router.get("/metrics")
async def metrics(_admin: dict = Depends(require_admin)):
    """System metrics: user/session/escalation counts + LLM key-pool stats."""
    return await system_metrics()


@router.get("/skill-outcomes")
async def skill_outcomes(_admin: dict = Depends(require_admin)):
    """Per-skill mean 'did this help?' rating with 95% CIs. Reporting only."""
    return await skill_outcome_report()


@router.get("/professionals")
async def get_professionals(
    verified: Optional[bool] = None,
    _admin: dict = Depends(require_admin),
):
    """List professional accounts (filter by `verified=true|false`)."""
    return await list_professionals(verified)


@router.post("/professionals/{user_id}/verify")
async def verify_professional(user_id: str, _admin: dict = Depends(require_admin)):
    """Verify a professional account so it gains clinician access."""
    return await set_professional_verified(user_id, True)


class RejectRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


@router.post("/professionals/{user_id}/reject")
async def reject_professional(user_id: str, body: RejectRequest, _admin: dict = Depends(require_admin)):
    """Decline an application with a reason the applicant sees (they can re-submit)."""
    return await reject_application(user_id, body.reason)


@router.get("/professionals/{user_id}/credential")
async def view_credential(user_id: str, _admin: dict = Depends(require_admin)):
    """The applicant's certificate file, for review. Served inert: no sniffing, sandboxed."""
    f = await cred_svc.file_for_admin(user_id)
    return Response(content=f["data"], media_type=f["content_type"], headers={
        "Content-Disposition": f'inline; filename="{f["filename"]}"',
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self' data:; object-src 'self'",
        "Cache-Control": "no-store",
    })


@router.post("/professionals/{user_id}/unverify")
async def unverify_professional(user_id: str, _admin: dict = Depends(require_admin)):
    """Revoke a professional's verification."""
    return await set_professional_verified(user_id, False)


class DismissRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=300)


@router.post("/escalations/{escalation_id}/dismiss")
async def dismiss_escalation(escalation_id: str, body: DismissRequest, admin: dict = Depends(require_admin)):
    """Close an unclaimed escalation (duplicate / test). Reported separately from missed handoffs."""
    from app.services import escalation as escalation_svc
    from app.utils.websocket import manager
    item = await escalation_svc.dismiss_escalation(escalation_id, admin["id"], body.reason)
    await manager.notify_professionals({"type": "escalation", "item": item})
    return item


@router.get("/handoff-metrics")
async def get_handoff_metrics(days: int = 30, _admin: dict = Depends(require_admin)):
    """Time-to-ack / time-to-claim / SLA / fallback / missed, per priority, last `days` days."""
    from datetime import datetime, timedelta
    from app.services.handoff_metrics import handoff_metrics
    end = datetime.utcnow()
    return await handoff_metrics(end - timedelta(days=max(1, min(days, 365))), end + timedelta(minutes=1))


@router.get("/escalations/open")
async def open_escalations(_admin: dict = Depends(require_admin)):
    """Unclaimed open escalations (admins may dismiss duplicates / tests)."""
    from app.services import escalation as escalation_svc
    return await escalation_svc.list_escalations("open")
