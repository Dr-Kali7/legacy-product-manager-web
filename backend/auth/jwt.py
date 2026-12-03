"""
JWT Authentication Utilities

This module handles JWT token creation, validation, and management.
"""

import os
from datetime import UTC, datetime, timedelta

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from models.user import TokenData, User, UserRole

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise ValueError("SECRET_KEY is not set")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

security = HTTPBearer()


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """Create a new JWT access token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(UTC) + expires_delta
    else:
        expire = datetime.now(UTC) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire})
    encoded_jwt: str = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def verify_token(token: str) -> TokenData:
    """Verify and decode a JWT token."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("user_id")
        username = payload.get("sub")
        email = payload.get("email")
        role = payload.get("role")

        if user_id is None or username is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

        return TokenData(user_id=user_id, username=username, email=email, role=UserRole(role))
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> User:
    """Get current authenticated user from token."""
    token = credentials.credentials
    token_data = verify_token(token)

    from services.user_service import user_service

    user = user_service.get_user_by_id(token_data.user_id)

    if not user:
        now = datetime.now(UTC)
        return User(
            id=token_data.user_id,
            username=token_data.username,
            email=token_data.email or f"{token_data.username}@guest.local",
            role=token_data.role,
            is_active=True,
            created_at=now,
            updated_at=now,
        )

    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Get current active user."""
    if not current_user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Inactive user")
    return current_user


async def get_current_viewer_user(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """Get current viewer user."""
    if current_user.role not in [UserRole.VIEWER, UserRole.SUPER_ADMIN]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewer access required")
    return current_user


async def get_current_contributor_user(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """Get current contributor user."""
    if current_user.role not in [UserRole.CONTRIBUTOR, UserRole.SUPER_ADMIN]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Contributor access required"
        )
    return current_user


async def get_current_editor_user(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """Get current editor user."""
    if current_user.role not in [UserRole.EDITOR, UserRole.SUPER_ADMIN]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Editor access required")
    return current_user


async def get_current_super_admin_user(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """Get current super admin user."""
    if current_user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Super admin access required"
        )
    return current_user


async def require_editor_or_admin(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """Require user to be either editor or super admin."""
    if current_user.role not in [UserRole.EDITOR, UserRole.SUPER_ADMIN]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Editor or super admin access required",
        )
    return current_user


async def require_contributor_or_admin(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """Require user to be either contributor or super admin."""
    if current_user.role not in [UserRole.CONTRIBUTOR, UserRole.SUPER_ADMIN]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Contributor or super admin access required",
        )
    return current_user
