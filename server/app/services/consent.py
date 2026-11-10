"""
Consent service — user-controlled, revocable sharing + access logging.

The user is always in control: they grant a specific professional access to their
profile and/or transcripts, or mint a time-limited share token a professional
redeems. `has_consent` is the single gate the professional API must pass, and
`log_access` records every read for auditability.
"""

import secrets
from datetime import datetime, timedelta
from typing import List, Optional

from bson import ObjectId
from fastapi import HTTPException, status

from app.models.consent import (
    ConsentModel,
    ShareTokenModel,
    AccessLogModel,
    VALID_SCOPES,
    SCOPE_PROFILE,
)
from app.models.user import UserRole
from app.utils.database import get_collection


def _clean(doc: dict) -> dict:
    doc = dict(doc)
    if "_id" in doc:
        doc["id"] = str(doc.pop("_id"))
    return doc


def _normalise_scope(scope: Optional[List[str]]) -> List[str]:
    given = [s.strip().lower() for s in (scope or []) if s]
    scope = [s for s in given if s in VALID_SCOPES]
    if given and not scope:
        # Never silently swap an unknown scope for "profile" (it would overwrite a grant).
        raise HTTPException(status_code=422, detail=f"Scope must be one of: {', '.join(sorted(VALID_SCOPES))}")
    return scope or [SCOPE_PROFILE]


async def _require_professional(professional_id: str) -> dict:
    try:
        oid = ObjectId(professional_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid professional id")
    prof = await get_collection("users").find_one({"_id": oid})
    # Same rule as booking: consent only goes to clinicians an admin has verified.
    if not prof or prof.get("role") != UserRole.PROFESSIONAL.value or not prof.get("is_verified"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Professional not found or not verified")
    return prof


async def grant_consent(
    owner_user_id: str,
    professional_id: str,
    scope: Optional[List[str]] = None,
    ttl_hours: Optional[float] = None,
    source: str = "direct",
    share_token: Optional[str] = None,
) -> dict:
    """Grant (or refresh) a professional's access to the owner's data.

    Each redeemed share token gets its own grant (keyed by the token) so redeeming
    one never overwrites a direct grant, and revoking the token only removes it.
    """
    await _require_professional(professional_id)
    consents = get_collection("consents")
    scope = _normalise_scope(scope)
    expires_at = datetime.utcnow() + timedelta(hours=ttl_hours) if ttl_hours else None

    existing = await consents.find_one(
        {"owner_user_id": owner_user_id, "professional_id": professional_id, "revoked": False,
         "source": source, "share_token": share_token}
    )
    if existing:
        await consents.update_one(
            {"_id": existing["_id"]},
            {"$set": {"scope": scope, "expires_at": expires_at, "source": source}},
        )
        return _clean(await consents.find_one({"_id": existing["_id"]}))

    grant = ConsentModel(
        owner_user_id=owner_user_id, professional_id=professional_id,
        scope=scope, source=source, expires_at=expires_at,
    )
    doc = grant.model_dump(by_alias=True)
    if share_token:
        doc["share_token"] = share_token
    res = await consents.insert_one(doc)
    return _clean(await consents.find_one({"_id": res.inserted_id}))


async def revoke_consent(owner_user_id: str, consent_id: str) -> dict:
    """Revoke a grant the user owns."""
    consents = get_collection("consents")
    try:
        oid = ObjectId(consent_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid consent id")
    grant = await consents.find_one({"_id": oid})
    if not grant or grant.get("owner_user_id") != owner_user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consent not found")
    await consents.update_one({"_id": oid}, {"$set": {"revoked": True}})
    # Belt and braces: any token of theirs this professional redeemed is dead too.
    await get_collection("share_tokens").update_many(
        {"owner_user_id": owner_user_id, "redeemed_by": grant["professional_id"]},
        {"$set": {"revoked": True}},
    )
    return {"revoked": True, "consent_id": consent_id}


async def _names(user_ids) -> dict:
    """id -> display name, so the member sees who they shared with / who looked."""
    oids = [ObjectId(u) for u in set(user_ids) if ObjectId.is_valid(u)]
    users = await get_collection("users").find({"_id": {"$in": oids}}, {"display_name": 1, "username": 1}).to_list(length=None)
    return {str(u["_id"]): u.get("display_name") or u.get("username") for u in users}


async def list_my_consents(owner_user_id: str) -> List[dict]:
    consents = get_collection("consents")
    cursor = consents.find({"owner_user_id": owner_user_id, "revoked": False}).sort("created_at", -1)
    grants = [_clean(c) for c in await cursor.to_list(length=200)]
    names = await _names(g["professional_id"] for g in grants)
    for g in grants:
        g["professional_name"] = names.get(g["professional_id"])
    return grants


async def create_share_token(
    owner_user_id: str,
    scope: Optional[List[str]] = None,
    ttl_hours: int = 24,
) -> dict:
    """Mint a time-limited share token the user can hand to a professional."""
    tokens = get_collection("share_tokens")
    token = secrets.token_urlsafe(24)
    doc = ShareTokenModel(
        owner_user_id=owner_user_id,
        token=token,
        scope=_normalise_scope(scope),
        expires_at=datetime.utcnow() + timedelta(hours=max(1, ttl_hours)),
    )
    await tokens.insert_one(doc.model_dump(by_alias=True))
    return {"token": token, "scope": doc.scope, "expires_at": doc.expires_at}


async def redeem_share_token(professional_id: str, token: str) -> dict:
    """A professional redeems a token → creates a direct consent grant to them.

    Single-use: the token is consumed atomically, so it can't re-grant access
    after the user revokes the resulting consent.
    """
    tokens = get_collection("share_tokens")
    now = datetime.utcnow()
    doc = await tokens.find_one_and_update(
        {"token": token, "revoked": False,
         "$or": [{"expires_at": None}, {"expires_at": {"$gt": now}}]},
        {"$set": {"revoked": True, "redeemed_by": professional_id, "redeemed_at": now}},
    )
    if not doc:
        stale = await tokens.find_one({"token": token, "revoked": False})
        if stale:
            raise HTTPException(status_code=status.HTTP_410_GONE, detail="Share token expired")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid or revoked token")

    # Carry the token's remaining lifetime onto the grant.
    ttl_hours = None
    if doc.get("expires_at"):
        # Exact remaining lifetime (rounding down to whole hours ended access up to ~1 h early).
        ttl_hours = max(1 / 60, (doc["expires_at"] - now).total_seconds() / 3600)
    return await grant_consent(
        doc["owner_user_id"], professional_id, scope=doc.get("scope"),
        ttl_hours=ttl_hours, source="token", share_token=token,
    )


async def revoke_share_token(owner_user_id: str, token: str) -> dict:
    """Revoke a token the user minted; if already redeemed, revoke that grant too."""
    doc = await get_collection("share_tokens").find_one_and_update(
        {"token": token, "owner_user_id": owner_user_id},
        {"$set": {"revoked": True}},
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Share token not found")
    if doc.get("redeemed_by"):
        await get_collection("consents").update_many(
            # None also matches legacy token grants made before grants carried their token.
            {"owner_user_id": owner_user_id, "professional_id": doc["redeemed_by"], "source": "token",
             "share_token": {"$in": [token, None]}},
            {"$set": {"revoked": True}},
        )
    return {"revoked": True}


async def has_consent(owner_user_id: str, professional_id: str, resource: str) -> bool:
    """The single access gate: is there an active grant covering `resource`?"""
    # Expiry is in the query: an owner may hold several grants to one professional
    # (direct + per-token), and an expired one must not mask a live one.
    grant = await get_collection("consents").find_one({
        "owner_user_id": owner_user_id,
        "professional_id": professional_id,
        "revoked": False,
        "scope": resource,
        "$or": [{"expires_at": None}, {"expires_at": {"$gt": datetime.utcnow()}}],
    })
    return grant is not None


async def log_access(
    accessor_id: str,
    accessor_role: str,
    owner_user_id: str,
    resource: str,
    session_id: Optional[str] = None,
) -> None:
    """Audit a professional/admin reading user data."""
    entry = AccessLogModel(
        accessor_id=accessor_id, accessor_role=accessor_role,
        owner_user_id=owner_user_id, resource=resource, session_id=session_id,
    )
    await get_collection("access_logs").insert_one(entry.model_dump(by_alias=True))


async def list_access_logs(owner_user_id: str, limit: int = 100) -> List[dict]:
    """Let a user see who accessed their data (transparency)."""
    cursor = get_collection("access_logs").find(
        {"owner_user_id": owner_user_id}
    ).sort("at", -1).limit(limit)
    logs = [_clean(x) for x in await cursor.to_list(length=limit)]
    names = await _names(x["accessor_id"] for x in logs)
    for x in logs:
        x["accessor_name"] = names.get(x["accessor_id"])
    return logs
