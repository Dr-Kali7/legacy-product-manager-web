"""
Users API Routes

This module contains user management API endpoints using SQLite database.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool

from auth.jwt import get_current_active_user, get_current_super_admin_user
from models.user import User, UserCreate, UserList, UserRole, UserUpdate
from services.user_service import user_service
from utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.get("/roles")
async def get_user_roles(current_user: User = Depends(get_current_super_admin_user)) -> dict:
    """Get available user roles with their display names (accessible to all authenticated users)."""
    try:
        logger.info(f"Getting user roles by user {current_user.username} {current_user.email}")
        roles = []
        for role in UserRole:
            display_name = role.value.replace("_", " ").title()
            roles.append(
                {
                    "value": role.value,
                    "display_name": display_name,
                    "description": get_role_description(role),
                }
            )
        return {"roles": roles}
    except Exception as e:
        logger.error(f"Error getting user roles: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


def get_role_description(role: UserRole) -> str:
    """Get description for a user role."""
    descriptions = {
        UserRole.SUPER_ADMIN: "Full system access - can manage everything",
        UserRole.VIEWER: "View-only access - cannot add, edit, or delete",
        UserRole.EDITOR: "View and add access - cannot edit or delete",
        UserRole.CONTRIBUTOR: (
            "Can create, edit, and delete content (products, brands, images, categories)"
        ),
    }
    return descriptions.get(role, "")


@router.get("/", response_model=UserList)
async def get_users(
    skip: int = Query(0, ge=0, description="Number of users to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Number of users to return"),
    search: str | None = Query(None, description="Search query for email, username, or full name"),
    role: UserRole | None = Query(None, description="Filter by user role"),
    current_user: User = Depends(get_current_super_admin_user),
) -> UserList:
    """Get list of users with pagination and filtering (Super Admin only)."""
    try:
        if search:
            logger.info(
                f"Searching users by search by user {current_user.username} {current_user.email}"
            )
            users = await run_in_threadpool(user_service.search_users, search, skip, limit)
            total = len(users)
        elif role:
            users = await run_in_threadpool(user_service.get_users_by_role, role, skip, limit)
            total = len(users)
        else:
            users = await run_in_threadpool(user_service.get_all_users, skip, limit)
            total = await run_in_threadpool(user_service.get_users_count)
            logger.info(f"Getting all users by user {current_user.username} {current_user.email}")
        return UserList(users=users, total=total, page=(skip // limit) + 1, per_page=limit)
    except Exception as e:
        logger.error(f"Error getting users: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.get("/{user_id}/", response_model=User)
async def get_user(
    user_id: str, current_user: User = Depends(get_current_super_admin_user)
) -> User:
    """Get a specific user (Super Admin only)."""
    try:
        user = user_service.get_user_by_id(user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return user
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.post("/", response_model=User)
async def create_user(
    user: UserCreate, current_user: User = Depends(get_current_super_admin_user)
) -> User:
    """Create a new user (Super Admin only)."""
    try:
        created_user = user_service.create_user(user)
        logger.info(f"User created by user {current_user.username} {current_user.email}")
        logger.info(f"User created: {created_user.username} {created_user.email}")
        return created_user
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error creating user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.put("/{user_id}/", response_model=User)
async def update_user(
    user_id: str,
    user_update: UserUpdate,
    current_user: User = Depends(get_current_super_admin_user),
) -> User:
    """Update a user (Super Admin only)."""
    try:
        logger.info(f"Updating user {user_id} by user {current_user.username} {current_user.email}")
        updated_user = user_service.update_user(user_id, user_update)
        if not updated_user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        logger.info(f"User {user_id} updated by user {current_user.username} {current_user.email}")
        return updated_user
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.delete("/{user_id}/")
async def delete_user(
    user_id: str, current_user: User = Depends(get_current_super_admin_user)
) -> dict:
    """Delete a user (Super Admin only)."""
    try:
        if user_id == current_user.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot delete your own account",
            )

        deleted = user_service.delete_user(user_id)
        if not deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        return {"message": "User deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.get("/profile/me/", response_model=User)
async def get_my_profile(current_user: User = Depends(get_current_active_user)) -> User:
    """Get current user's profile (Contributor, Viewer, Editor, Super Admin)."""
    try:
        user = await run_in_threadpool(user_service.get_user_by_id, current_user.id)
        if not isinstance(user, User):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        logger.info(f"My profile returned to user {current_user.username} {current_user.email}")
        return user
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user profile: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.put("/profile/me/", response_model=User)
async def update_my_profile(
    user_update: UserUpdate, current_user: User = Depends(get_current_active_user)
) -> User:
    """Update current user's profile (Contributor, Viewer, Editor, Super Admin)."""
    try:
        if user_update.role and user_update.role != current_user.role:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot change your own role",
            )

        updated_user = user_service.update_user(current_user.id, user_update)
        if not updated_user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return updated_user
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user profile: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.get("/stats")
async def get_user_stats(current_user: User = Depends(get_current_super_admin_user)) -> dict:
    """Get user statistics (Super Admin only)."""
    try:
        logger.info(f"Getting user stats by user {current_user.username} {current_user.email}")
        total_users = user_service.get_users_count()

        viewer_users = user_service.get_users_by_role(UserRole.VIEWER)
        super_admin_users = user_service.get_users_by_role(UserRole.SUPER_ADMIN)
        editor_users = user_service.get_users_by_role(UserRole.EDITOR)
        contributor_users = user_service.get_users_by_role(UserRole.CONTRIBUTOR)

        with user_service.db_manager.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM users WHERE is_active = 1")
            active_users = cursor.fetchone()[0]
        logger.info(f"User stats returned to user {current_user.username} {current_user.email}")
        return {
            "total_users": total_users,
            "active_users": active_users,
            "super_admin_users": len(super_admin_users),
            "viewer_users": len(viewer_users),
            "editor_users": len(editor_users),
            "contributor_users": len(contributor_users),
            "last_updated": datetime.now(UTC).isoformat(),
        }
    except Exception as e:
        logger.error(f"Error getting user stats: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )
