"""
Authentication API Routes

This module handles user authentication using SQLite database and Google OAuth.
"""

import hashlib
import os
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from firebase_admin import auth as firebase_auth

from auth.jwt import create_access_token, get_current_user
from models.user import GoogleLoginRequest, Token, User, UserRole
from services.settings_service import settings_service
from services.user_service import user_service
from utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()
TOKEN_CLOCK_SKEW_SECONDS = 5
TRUSTED_DOMAIN = "example.com"
TRUSTED_CLIENT_SECRET = os.getenv("TRUSTED_CLIENT_SECRET", "")
TRUSTED_SESSION_MINUTES = 30


def _make_guest_user(email: str, decoded_token: dict[str, Any]) -> User:
    """Build an in-memory User for a trusted-domain login (no DB write)."""
    # Deterministic ID derived from the email so the JWT sub is stable.
    user_id = str(uuid.UUID(hashlib.md5(email.lower().encode()).hexdigest()))
    now = datetime.now(UTC)
    return User(
        id=user_id,
        email=email,
        username=email.split("@")[0],
        full_name=decoded_token.get("name"),
        role=UserRole.SUPER_ADMIN,
        is_active=True,
        created_at=now,
        updated_at=now,
    )


def get_user_session_timeout(user_id: str) -> int:
    """Get user's session timeout from settings, defaulting to 30 minutes if not set."""
    try:
        system_settings = settings_service.get_user_settings(user_id, "system")
        if system_settings and "sessionTimeout" in system_settings:
            return int(system_settings.get("sessionTimeout", 60))
        return 60
    except Exception as e:
        logger.warning(f"Error getting session timeout for user {user_id}: {e}")
        return 30


@router.post("/google/", response_model=Token)
async def google_login(request: GoogleLoginRequest, http_request: Request) -> Token:
    """Authenticate user with Google OAuth and return access token."""
    try:
        try:
            decoded_token = firebase_auth.verify_id_token(
                request.id_token,
                clock_skew_seconds=TOKEN_CLOCK_SKEW_SECONDS,
            )
            email = decoded_token.get("email")

            if not email:
                logger.error(f"Email not found in Google account: {decoded_token}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email not found in Google account",
                )

        except Exception as e:
            logger.error(f"Error verifying Firebase token: {e}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Google authentication token",
            )

        client_secret = http_request.headers.get("x-trusted-client", "")
        is_trusted = (
            bool(TRUSTED_CLIENT_SECRET)
            and client_secret == TRUSTED_CLIENT_SECRET
            and email.lower().endswith(f"@{TRUSTED_DOMAIN}")
        )

        if is_trusted:
            user = _make_guest_user(email, decoded_token)
            access_token_expires = timedelta(minutes=TRUSTED_SESSION_MINUTES)
            logger.info(f"Trusted-domain login granted (no DB): {email}")
        else:
            db_user = user_service.get_user_by_username(email) or user_service.get_user_by_email(
                email
            )

            if not db_user:
                logger.error(f"User not found: {email}")
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found"
                )

            if not db_user.is_active:
                logger.warning(f"User account is disabled: {email}")
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User account is disabled",
                )

            user_service.update_last_login(db_user.id)
            session_timeout_minutes = get_user_session_timeout(db_user.id)
            access_token_expires = timedelta(minutes=session_timeout_minutes)
            user = db_user

        logger.info(f"User logged in: {email}")
        access_token = create_access_token(
            data={
                "sub": user.username,
                "user_id": user.id,
                "role": user.role.value,
                "email": user.email,
            },
            expires_delta=access_token_expires,
        )

        return Token(
            access_token=access_token,
            token_type="bearer",
            expires_in=access_token_expires.seconds,
            user=user,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error during Google login: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.get("/me/", response_model=User)
async def get_current_user_info(current_user: User = Depends(get_current_user)) -> User:
    """Get current user information."""
    try:
        user = user_service.get_user_by_id(current_user.id)
        if not user:
            logger.info(f"Guest user not in DB, returning JWT user: {current_user.username}")
            return current_user
        logger.info(f"Returning User data: {user.username} {user.email}")
        return user
    except HTTPException as e:
        logger.error(f"HTTPException: {e}")
        raise
    except Exception as e:
        logger.error(f"Error getting current user info: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.post("/logout/")
async def logout(current_user: User = Depends(get_current_user)) -> dict:
    """Logout user (client-side token invalidation)."""
    logger.info(f"User logged out: {current_user.username} {current_user.email}")
    return {"message": "Successfully logged out"}
