"""
Categories API endpoints for Product Manager Web Application

This module provides API endpoints for category management (CRUD operations).
"""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool

from auth.jwt import get_current_active_user
from models.category import (
    CategoriesListResponse,
    CategoryResponse,
    CategoryUpdate,
)
from models.user import User
from services.firebase_service import FirebaseService
from services.redis_service import RedisService
from utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()

redis_service = RedisService()
firebase_service = FirebaseService()


@router.get("", response_model=CategoriesListResponse)
async def get_categories(
    _: User = Depends(get_current_active_user),
    _lang: str | None = None,
) -> CategoriesListResponse:
    """
    Get all categories (Contributor, Viewer, Editor, Super Admin)
    """
    categories, total = await run_in_threadpool(redis_service.get_categories)
    return CategoriesListResponse(categories=categories, total=total)


@router.put("/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: str,
    category_update: CategoryUpdate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_active_user),
) -> CategoryResponse:
    """
    Update a category (Contributor, Viewer, Editor, Super Admin)
    """
    existing_category = firebase_service.get_category(category_id)
    if not existing_category:
        logger.error(f"Category with ID {category_id} not found")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    logger.info(
        f"Updating category {category_id} by user {current_user.username} {current_user.email}"
    )
    if category_update.metafields != existing_category.get("metafields", []):
        existing_category["metafields"] = category_update.metafields
    success = firebase_service.update_category(category_id, existing_category)
    if not success:
        logger.error(f"Failed to update category {category_id}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to update category"
        )
    redis_service.invalidate_categories_cache()
    background_tasks.add_task(
        redis_service.propagate_category_metafields_to_products,
        category_id,
    )
    logger.info(
        f"Category {category_id} updated by user {current_user.username} {current_user.email}"
    )

    return CategoryResponse(**existing_category)
