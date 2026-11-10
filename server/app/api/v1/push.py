"""Web Push subscriptions (any signed-in role): handoff alerts reach closed tabs and phones."""
from typing import Dict

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.config import settings
from app.services import alerts

router = APIRouter()


class Subscription(BaseModel):
    # https only: the server POSTs to this URL, so a plain-http/internal address would
    # turn alerts into server-side requests to wherever the client pointed us.
    endpoint: str = Field(..., min_length=10, max_length=1000, pattern=r"^https://")
    keys: Dict[str, str] = Field(default_factory=dict, max_length=5)


class Unsubscribe(BaseModel):
    endpoint: str


@router.get("/vapid-public-key")
async def vapid_public_key():
    return {"key": settings.VAPID_PUBLIC_KEY or None}


@router.post("/subscriptions", status_code=201)
async def subscribe(sub: Subscription, user: dict = Depends(get_current_user)):
    await alerts.save_subscription(user["id"], sub.model_dump())
    return {"ok": True}


@router.delete("/subscriptions")
async def unsubscribe(body: Unsubscribe, user: dict = Depends(get_current_user)):
    await alerts.delete_subscription(user["id"], body.endpoint)
    return {"ok": True}
