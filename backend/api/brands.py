"""Brands API endpoints for Product Manager Web Application."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool

from auth.jwt import (
    get_current_active_user,
    get_current_super_admin_user,
    require_contributor_or_admin,
    require_editor_or_admin,
)
from models.brand import (
    BrandCreate,
    BrandResponse,
    BrandsListResponse,
    BrandUpdate,
    ExportBrandDataResponse,
)
from models.user import User
from services.brand_service import brand_service
from utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.get("", response_model=BrandsListResponse)
async def get_brands(
    current_user: User = Depends(get_current_active_user),
) -> BrandsListResponse:
    """
    Get all brands (Contributor, Viewer, Editor, Super Admin)
    """
    brands, total = await run_in_threadpool(brand_service.get_brands)
    logger.info(f"Returning {total} brands to user {current_user.username} {current_user.email}")

    return BrandsListResponse(brands=brands, total=total)


@router.get("/export-data", response_model=ExportBrandDataResponse)
async def export_brand_data(
    current_user: User = Depends(get_current_active_user),
) -> ExportBrandDataResponse:
    """
    Export all brand data including EU responsible info (Contributor, Viewer, Editor, Super Admin)
    """
    brands, total = await run_in_threadpool(brand_service.get_brands)
    logger.info(
        "Exporting %s brands for user %s %s", total, current_user.username, current_user.email
    )
    return ExportBrandDataResponse(items=brands, total=total)


@router.get("/{brand_id}", response_model=BrandResponse)
async def get_brand(
    brand_id: str, current_user: User = Depends(get_current_active_user)
) -> BrandResponse:
    """
    Get a single brand by ID (Contributor, Viewer, Editor, Super Admin)
    """
    brand = brand_service.get_brand(brand_id)
    if not brand:
        logger.error(f"Brand with ID {brand_id} not found")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Brand with ID {brand_id} not found",
        )
    logger.info(f"Returning brand {brand_id} to user {current_user.username} {current_user.email}")
    return BrandResponse(**brand)


@router.post("", response_model=BrandResponse, status_code=status.HTTP_201_CREATED)
async def create_brand(
    brand: BrandCreate,
    current_user: User = Depends(require_editor_or_admin),
) -> BrandResponse:
    """
    Create a new brand (Editor, Super Admin)
    Accepts base64-encoded images from frontend and uploads them to Firebase Storage
    """
    try:
        brand_data = await run_in_threadpool(brand_service.create_brand, brand)
        logger.info("Brand created successfully: %s", brand_data["id"])
        logger.info(f"Brand created by user {current_user.username} {current_user.email}")
        return BrandResponse(**brand_data)
    except Exception as exc:
        logger.error(f"Error creating brand: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create brand",
        )


@router.put("/{brand_id}", response_model=BrandResponse)
async def update_brand(
    brand_id: str,
    brand: BrandUpdate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_contributor_or_admin),
) -> BrandResponse:
    """
    Update an existing brand (Contributor, Super Admin)
    Accepts base64-encoded images from frontend and uploads them to Firebase Storage
    """

    logger.info(f"Updating brand {brand_id} by user {current_user.username} {current_user.email}")
    try:
        updated_brand, became_verified = await run_in_threadpool(
            brand_service.update_brand,
            brand_id,
            brand,
        )
    except ValueError as exc:
        if str(exc) == "Brand not found":
            logger.error("Brand with ID %s not found", brand_id)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found"
            ) from exc
        raise

    if became_verified:
        brand_service.queue_brand_sync(background_tasks, brand_id)
    logger.info(f"Brand {brand_id} updated by user {current_user.username} {current_user.email}")
    return BrandResponse(**updated_brand)


@router.delete("/{brand_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_brand(
    brand_id: str, current_user: User = Depends(get_current_super_admin_user)
) -> None:
    """
    Delete a brand (Super Admin only)
    """
    logger.info(f"Deleting brand {brand_id} by user {current_user.username} {current_user.email}")
    try:
        brand_data = brand_service.get_brand(brand_id)
        if not brand_data:
            logger.error("Brand with ID %s not found", brand_id)
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found")
        success = await run_in_threadpool(brand_service.delete_brand, brand_id)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to delete brand",
            )
        logger.info(f"Brand deleted successfully: {brand_id} {brand_data.get('name')}")
        logger.info(f"Deleted by user {current_user.username} {current_user.email}")
    except ValueError as exc:
        if str(exc) == "Brand not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found"
            ) from exc
        raise
