"""
Authentication Service
Handles user authentication, registration, and token management

Author: Vignesh (Backend Developer)
"""

import asyncio
from datetime import datetime
from typing import Optional
import re
import uuid
from fastapi import HTTPException, status
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.models.user import UserModel, UserRole
from app.schemas.user import UserRegister, UserLogin, AnonymousUserCreate, UserResponse, Token
from app.utils.database import get_collection
from app.utils.security import verify_password, get_password_hash, create_access_token


async def register_user(user_data: UserRegister) -> Token:
    """Register a new user"""
    users_collection = get_collection("users")
    
    # Usernames are stored lowercased; the case-insensitive check also catches
    # legacy mixed-case accounts created before that.
    username = user_data.username.lower()
    existing_user = await users_collection.find_one(
        {"username": {"$regex": f"^{re.escape(username)}$", "$options": "i"}}
    )
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered"
        )
    
    # Resolve role. Only `user`/`professional` may self-register; `admin` is never
    # self-assignable. A professional starts UNVERIFIED (no access until an admin
    # verifies them — never let anyone self-claim a clinician on a health product).
    role = user_data.role if user_data.role in (UserRole.USER.value, UserRole.PROFESSIONAL.value) else UserRole.USER.value
    is_professional = role == UserRole.PROFESSIONAL.value

    # Create new user
    new_user = UserModel(
        username=username,
        email=user_data.email,
        # bcrypt is ~seconds of CPU on a small instance: off the event loop, or every
        # WebSocket and the handoff sweeper stall while it runs.
        hashed_password=await asyncio.to_thread(get_password_hash, user_data.password),
        is_anonymous=user_data.is_anonymous,
        role=role,
        is_professional=is_professional,
        is_verified=False,
        display_name=user_data.username if not user_data.is_anonymous else "Anonymous"
    )

    # Insert into database (the unique index catches a concurrent same-name register).
    try:
        result = await users_collection.insert_one(new_user.model_dump(by_alias=True))
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered"
        )
    user_id = str(result.inserted_id)

    # Create access token
    access_token = create_access_token(data={"user_id": user_id})

    # Return token with user info
    user_response = UserResponse(
        id=user_id,
        username=new_user.username,
        display_name=new_user.display_name,
        is_anonymous=new_user.is_anonymous,
        is_professional=new_user.is_professional,
        role=new_user.role,
        is_verified=new_user.is_verified,
        created_at=new_user.created_at
    )

    return Token(access_token=access_token, user=user_response)


async def create_anonymous_user(user_data: AnonymousUserCreate) -> Token:
    """Create anonymous user (no password required)"""
    users_collection = get_collection("users")
    
    # Generate unique username
    username = f"anon_{uuid.uuid4().hex[:12]}"
    
    # Create anonymous user with dummy password
    new_user = UserModel(
        username=username,
        # Not a bcrypt hash, so no password can ever match (verify_password → False), and
        # no ~2s bcrypt round on a small CPU for a password nobody will ever type.
        hashed_password="!anonymous",
        is_anonymous=True,
        display_name=user_data.display_name or "Anonymous"
    )
    
    # Insert into database
    result = await users_collection.insert_one(new_user.model_dump(by_alias=True))
    user_id = str(result.inserted_id)
    
    # Create access token
    access_token = create_access_token(data={"user_id": user_id})
    
    # Return token with user info
    user_response = UserResponse(
        id=user_id,
        username=new_user.username,
        display_name=new_user.display_name,
        is_anonymous=new_user.is_anonymous,
        is_professional=new_user.is_professional,
        role=new_user.role,
        is_verified=new_user.is_verified,
        created_at=new_user.created_at
    )

    return Token(access_token=access_token, user=user_response)


# Checked against when the username doesn't exist, so a miss costs the same bcrypt time as
# a wrong password and response time doesn't reveal which names are registered.
_NO_USER_HASH = get_password_hash("no-such-user")


async def login_user(login_data: UserLogin) -> Token:
    """Login user with username and password"""
    users_collection = get_collection("users")
    
    # Find user by username: exact first (legacy mixed-case accounts), then the
    # lowercased form new accounts are stored under.
    user = (await users_collection.find_one({"username": login_data.username})
            or await users_collection.find_one({"username": login_data.username.lower()}))
    if not user:
        await asyncio.to_thread(verify_password, login_data.password, _NO_USER_HASH)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password"
        )
    
    # Verify password
    if not await asyncio.to_thread(verify_password, login_data.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password"
        )
    
    # Check if user is active
    if not user.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )
    
    # Update last active
    await users_collection.update_one(
        {"_id": user["_id"]},
        {"$set": {"last_active": datetime.utcnow()}}
    )
    
    # Create access token
    user_id = str(user["_id"])
    access_token = create_access_token(data={"user_id": user_id})
    
    # Return token with user info
    user_response = UserResponse(
        id=user_id,
        username=user["username"],
        display_name=user.get("display_name"),
        is_anonymous=user.get("is_anonymous", False),
        is_professional=user.get("is_professional", False),
        role=user.get("role", UserRole.USER.value),
        is_verified=user.get("is_verified", False),
        created_at=user["created_at"]
    )

    return Token(access_token=access_token, user=user_response)


async def get_user_by_id(user_id: str) -> Optional[dict]:
    """Get user by ID"""
    from bson import ObjectId
    users_collection = get_collection("users")
    
    try:
        user = await users_collection.find_one({"_id": ObjectId(user_id)})
        return user
    except Exception:
        return None




async def change_password(user_id: str, current_password: str, new_password: str) -> str:
    """Change a password after checking the current one (bcrypt off the event loop).
    Every older token stops working, so this returns a fresh one for the caller's device."""
    users_collection = get_collection("users")
    user = await users_collection.find_one({"_id": ObjectId(user_id)})
    if not user or not await asyncio.to_thread(verify_password, current_password, user.get("hashed_password", "")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your current password is incorrect.")
    if current_password == new_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose a password different from the current one.")
    await users_collection.update_one(
        {"_id": user["_id"]},
        {"$set": {"hashed_password": await asyncio.to_thread(get_password_hash, new_password),
                  "password_changed_at": datetime.utcnow()}})
    return create_access_token(data={"user_id": user_id})
