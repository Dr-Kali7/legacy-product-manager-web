"""
User Models and Schemas

This module contains Pydantic models for user authentication and authorization.
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserRole(StrEnum):
    """User roles enumeration."""

    SUPER_ADMIN = "super_admin"  # anything
    EDITOR = "editor"  # view + add/create (no edit/delete).
    VIEWER = "viewer"  # view-only (no add/edit/delete).
    CONTRIBUTOR = (
        "contributor"  # Can create/edit/delete content (not products/channels/brands themselves).
    )


class UserBase(BaseModel):
    """Base user model."""

    email: EmailStr | None = None
    username: str = Field(..., min_length=3, max_length=50)
    full_name: str | None = None
    role: UserRole = UserRole.VIEWER
    is_active: bool = True


class UserCreate(UserBase):
    """Model for creating a new user."""


class UserUpdate(BaseModel):
    """Model for updating user information."""

    email: EmailStr | None = None
    username: str | None = Field(None, min_length=3, max_length=50)
    full_name: str | None = None
    role: UserRole | None = None
    is_active: bool | None = None


class UserInDB(UserBase):
    """User model as stored in database."""

    id: str
    created_at: datetime
    updated_at: datetime
    last_login: datetime | None = None


class User(UserBase):
    """User model for API responses."""

    id: str
    created_at: datetime
    updated_at: datetime
    last_login: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class UserLogin(BaseModel):
    """Model for user login."""

    username: str | None = None
    email: EmailStr | None = None


class Token(BaseModel):
    """Token response model."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: User


class TokenData(BaseModel):
    """Token data model."""

    user_id: str = Field(..., min_length=1)
    username: str | None = None
    email: str | None = None
    role: UserRole | None = None


class UserList(BaseModel):
    """Model for user list response."""

    users: list[User]
    total: int
    page: int
    per_page: int


class GoogleLoginRequest(BaseModel):
    """Model for Google login request"""

    id_token: str
