"""
Authentication API Routes
Register, login, anonymous user creation

Author: Vignesh (Backend Developer)
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.schemas.user import (
    UserRegister,
    UserLogin,
    AnonymousUserCreate,
    ChangePassword,
    Token
)
from app.services.auth import (
    register_user,
    create_anonymous_user,
    login_user,
    change_password,
)
from app.utils.ratelimit import signup_limiter, login_limiter, login_account_limiter, client_ip
from app.utils.security import issue_ws_ticket
from app.api.deps import get_current_user


router = APIRouter()


@router.post("/ws-ticket")
async def ws_ticket(current_user: dict = Depends(get_current_user)):
    """Single-use, 60s ticket for opening a WebSocket (keeps the JWT out of URLs)."""
    return {"ticket": issue_ws_ticket(current_user["id"])}


def _check_signup_quota(request: Request) -> None:
    if not signup_limiter.allow(client_ip(request)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many new accounts from this network — please try again later.",
        )


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
async def register(user_data: UserRegister, request: Request):
    """
    Register a new user
    
    - **username**: Unique username (3-50 characters)
    - **password**: Password (minimum 6 characters)
    - **email**: Optional email address
    - **is_anonymous**: Whether this is an anonymous account
    """
    _check_signup_quota(request)
    return await register_user(user_data)


@router.post("/anonymous", response_model=Token, status_code=status.HTTP_201_CREATED)
async def create_anonymous(user_data: AnonymousUserCreate, request: Request):
    """
    Create an anonymous user (no password required)
    
    Perfect for users who want to chat without registration
    
    - **display_name**: Optional display name (defaults to "Anonymous")
    """
    # Guest access is turned off: everyone signs up (or signs in) first.
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                        detail="Guest access is turned off. Please create an account or sign in.")


@router.post("/login", response_model=Token)
async def login(login_data: UserLogin, request: Request):
    """
    Login with username and password
    
    - **username**: Your username
    - **password**: Your password
    
    Returns JWT access token
    """
    # Before the (expensive) bcrypt check, so guessing can't also burn the CPU.
    name = login_data.username.strip().lower()
    if not (login_limiter.allow(f"{client_ip(request)}:{name}") and login_account_limiter.allow(name)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many sign-in attempts — please wait a few minutes and try again.",
        )
    return await login_user(login_data)


@router.get("/test")
async def test_auth():
    """Test authentication endpoint"""
    return {
        "message": "Authentication API is working!",
        "endpoints": {
            "register": "/api/v1/auth/register",
            "login": "/api/v1/auth/login",
            "anonymous": "/api/v1/auth/anonymous"
        }
    }




@router.post("/change-password")
async def change_my_password(body: ChangePassword, current_user: dict = Depends(get_current_user)):
    """Change your password (requires the current one). Signs out every other session and
    returns a new token for this one."""
    return {"access_token": await change_password(current_user["id"], body.current_password, body.new_password)}
