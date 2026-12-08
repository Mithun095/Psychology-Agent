"""
API Dependencies
JWT authentication and user dependency injection

Author: Vignesh (Backend Developer)
"""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from datetime import timezone
from typing import Optional

from app.utils.security import decode_access_token
from app.services.auth import get_user_by_id


# Security scheme
security = HTTPBearer()


async def _verify_token(token: str) -> dict:
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    user_id = payload.get("user_id")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")
    user = await get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if not user.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user")
    changed = user.get("password_changed_at")
    if changed and payload.get("iat", 0) < int(changed.replace(tzinfo=timezone.utc).timestamp()):
        # Issued before the latest password change: a stolen session ends with the change.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired, please sign in again")
    user["id"] = str(user["_id"])
    return user


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """Get current authenticated user from JWT token"""
    return await _verify_token(credentials.credentials)

async def get_current_active_user(
    current_user: dict = Depends(get_current_user)
) -> dict:
    """Get current active user (alias for get_current_user)"""
    return current_user


# ---------------------------------------------------------------------------
# Role-based access control (RBAC)
# ---------------------------------------------------------------------------
def require_role(*allowed_roles: str):
    """Dependency factory: allow only users whose role is in `allowed_roles`."""

    async def _checker(current_user: dict = Depends(get_current_user)) -> dict:
        if current_user.get("role", "user") not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires one of roles: {', '.join(allowed_roles)}",
            )
        return current_user

    return _checker


async def require_admin(current_user: dict = Depends(get_current_user)) -> dict:
    """Allow only admins."""
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user


async def require_verified_professional(
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Allow only professionals that an admin has verified."""
    if current_user.get("role") != "professional":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Professional access required",
        )
    if not current_user.get("is_verified", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your professional account is awaiting admin verification",
        )
    return current_user




async def require_professional(current_user: dict = Depends(get_current_user)) -> dict:
    """Any professional account, verified or still applying (for the application flow)."""
    if current_user.get("role") != "professional":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Professional access required")
    return current_user
