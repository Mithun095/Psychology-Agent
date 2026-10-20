"""
Consent API — the user controls who can see their data.

Users grant/revoke a specific professional, or mint a time-limited share token a
professional redeems. Users can also see an audit log of who accessed their data.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, require_verified_professional
from app.services.consent import (
    grant_consent,
    revoke_consent,
    list_my_consents,
    create_share_token,
    redeem_share_token,
    revoke_share_token,
    list_access_logs,
)

router = APIRouter()


class GrantRequest(BaseModel):
    professional_id: str
    scope: Optional[List[str]] = Field(default=None, description='Any of: "profile", "transcript"')
    ttl_hours: Optional[int] = Field(default=None, ge=1, le=720, description="Optional expiry in hours")


class ShareTokenRequest(BaseModel):
    scope: Optional[List[str]] = None
    ttl_hours: int = Field(default=24, ge=1, le=720)


class RedeemRequest(BaseModel):
    token: str


@router.post("/grant")
async def grant(payload: GrantRequest, current_user: dict = Depends(get_current_user)):
    """Grant a professional access to your profile and/or transcripts."""
    return await grant_consent(
        current_user["id"], payload.professional_id, payload.scope, payload.ttl_hours
    )


@router.get("/mine")
async def my_consents(current_user: dict = Depends(get_current_user)):
    """List your active grants."""
    return await list_my_consents(current_user["id"])


@router.post("/{consent_id}/revoke")
async def revoke(consent_id: str, current_user: dict = Depends(get_current_user)):
    """Revoke a grant you previously made."""
    return await revoke_consent(current_user["id"], consent_id)


@router.post("/share-token")
async def share_token(payload: ShareTokenRequest, current_user: dict = Depends(get_current_user)):
    """Mint a time-limited share token to hand to a professional."""
    return await create_share_token(current_user["id"], payload.scope, payload.ttl_hours)


@router.post("/share-token/{token}/revoke")
async def revoke_token(token: str, current_user: dict = Depends(get_current_user)):
    """Revoke a share token you minted (and any access it already granted)."""
    return await revoke_share_token(current_user["id"], token)


@router.post("/redeem")
async def redeem(payload: RedeemRequest, professional: dict = Depends(require_verified_professional)):
    """Professional: redeem a share token into a direct access grant."""
    return await redeem_share_token(professional["id"], payload.token)


@router.get("/access-logs")
async def access_logs(current_user: dict = Depends(get_current_user)):
    """See who accessed your data, and when."""
    return await list_access_logs(current_user["id"])
