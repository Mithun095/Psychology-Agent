"""
Security Utilities
JWT token creation, password hashing, authentication

Author: Vignesh (Backend Developer)
"""

import secrets
import time
from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
import bcrypt
from app.config import settings

# bcrypt has a hard 72-byte limit on the password input.
_BCRYPT_MAX_BYTES = 72


def get_password_hash(password: str) -> str:
    """Hash a password with bcrypt."""
    pw = password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
    return bcrypt.hashpw(pw, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against a bcrypt hash."""
    try:
        pw = plain_password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
        return bcrypt.checkpw(pw, hashed_password.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create JWT access token"""
    to_encode = data.copy()
    
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    
    # iat lets a password change cut off every token issued before it (api/deps.py).
    to_encode.update({"exp": expire, "iat": int(time.time())})
    encoded_jwt = jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.ALGORITHM)
    
    return encoded_jwt


def decode_access_token(token: str) -> Optional[dict]:
    """Decode JWT token"""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.ALGORITHM])
        return payload
    except JWTError:
        return None




# --- WebSocket tickets ------------------------------------------------------
# Browsers can't set headers on a WebSocket, and a JWT in the URL lands in access logs
# and history. The client trades its JWT (in a header) for a 60s single-use ticket and
# puts only that in the URL.
# ponytail: in-process store (single instance, like the rate limiter); Redis to scale out.
_WS_TICKET_TTL = 60.0
_ws_tickets: dict = {}


def issue_ws_ticket(user_id: str) -> str:
    now = time.monotonic()
    for t, (_, exp) in list(_ws_tickets.items()):
        if exp < now:
            del _ws_tickets[t]
    ticket = secrets.token_urlsafe(24)
    _ws_tickets[ticket] = (user_id, now + _WS_TICKET_TTL)
    return ticket


def redeem_ws_ticket(ticket: Optional[str]) -> Optional[str]:
    """The ticket's user_id if it is valid; it is consumed either way."""
    entry = _ws_tickets.pop(ticket, None) if ticket else None
    return entry[0] if entry and entry[1] >= time.monotonic() else None
