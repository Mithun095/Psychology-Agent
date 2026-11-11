"""
User Pydantic Schemas
Request/Response validation schemas

Author: Vignesh (Backend Developer)
"""

from datetime import datetime
from typing import Annotated, Optional, Literal
from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator


# Request Schemas
class UserRegister(BaseModel):
    """User registration request"""
    # Whitespace is stripped first, so a blank/space-only name fails min_length.
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=50)]
    password: str = Field(..., min_length=6, max_length=128)
    email: Optional[EmailStr] = None
    is_anonymous: bool = False
    # Only `user` or `professional` may self-register. A professional account is
    # created UNVERIFIED and gains access only after an admin verifies it.
    # `admin` can never be self-assigned (see auth service / admin bootstrap).
    role: Literal["user", "professional"] = "user"

    @field_validator("email", mode="before")
    @classmethod
    def _empty_email_to_none(cls, v):
        """Treat an empty/whitespace email as omitted (avoids a 422 on '')."""
        if isinstance(v, str) and not v.strip():
            return None
        return v


class UserLogin(BaseModel):
    """User login request"""
    username: Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)]
    password: str = Field(..., max_length=1024)


class ChangePassword(BaseModel):
    current_password: str = Field(..., max_length=1024)
    new_password: str = Field(..., min_length=8, max_length=128)


class AnonymousUserCreate(BaseModel):
    """Anonymous user creation request"""
    display_name: Optional[str] = Field(default="Anonymous", max_length=100)


# Response Schemas
class UserResponse(BaseModel):
    """User response (public data)"""
    id: str
    username: str
    display_name: Optional[str] = None
    is_anonymous: bool
    is_professional: bool
    role: str = "user"
    is_verified: bool = False
    created_at: datetime

    class Config:
        from_attributes = True


class UserProfile(BaseModel):
    """User profile (detailed)"""
    id: str
    username: str
    email: Optional[EmailStr] = None
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None
    is_anonymous: bool
    is_professional: bool
    role: str = "user"
    is_verified: bool = False
    is_active: bool
    created_at: datetime
    last_active: datetime

    class Config:
        from_attributes = True


class Token(BaseModel):
    """JWT Token response"""
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class TokenData(BaseModel):
    """Token payload data"""
    user_id: Optional[str] = None


