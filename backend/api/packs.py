"""
Packs API endpoints for Product Manager Web Application

This module provides API endpoints for pack management (CRUD operations).
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool

from auth.jwt import (
    get_current_active_user,
    get_current_super_admin_user,
    require_contributor_or_admin,
    require_editor_or_admin,
)
from models.pack import PackCreate, PackResponse, PacksListResponse, PackUpdate
from models.user import User
from services.firebase_service import FirebaseService
from services.redis_service import RedisService
from utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()

firebase_service = FirebaseService()
redis_service = RedisService()


################## TODO: Implement pack images ##################
# def _upload_brand_images(brand_id: str, base64_images: List[str]) -> List[str]:
#     """Upload brand images to Firebase Storage and return list of URLs."""
#     uploaded_urls = []

#     try:
#         for idx, base64_image in enumerate(base64_images):
#             if not base64_image:
#                 continue

#             content_type = get_content_type_from_base64(base64_image)
#             extension = get_file_extension_from_content_type(content_type)

#             timestamp = int(datetime.now(UTC).timestamp() * 1000)
#             filename = f"gallery/{brand_id}/{timestamp}_{idx}.{extension}"

#             image_url = firebase_manager.upload_file_from_base64(
#                 base64_image, filename, content_type
#             )
#             logger.info(f"Uploaded brand image to firebase: {filename}")

#             if image_url:
#                 uploaded_urls.append(image_url)

#         return uploaded_urls
#     except Exception as e:
#         logger.error(f"Error uploading brand images: {e}")
#         return uploaded_urls


# def _delete_brand_images(image_urls: List[str]) -> None:
#     """Delete brand images from Firebase Storage."""
#     try:
#         for image_url in image_urls:
#             if image_url:
#                 firebase_manager.delete_file_by_url(image_url)
#                 logger.info(f"Deleted brand image from firebase: {image_url}")
#     except Exception as e:
#         logger.error(f"Error deleting brand images: {e}")
################## END OF PACK IMAGES ##################


@router.get("", response_model=PacksListResponse)
async def get_packs(
    current_user: User = Depends(get_current_active_user),
) -> PacksListResponse:
    """
    Get all packs (Contributor, Viewer, Editor, Super Admin)
    """
    packs, total = await run_in_threadpool(redis_service.get_packs)
    logger.info(f"Returning {total} packs to user {current_user.username} {current_user.email}")

    return PacksListResponse(packs=packs, total=total)


@router.get("/{pack_id}", response_model=PackResponse)
async def get_pack(
    pack_id: str, current_user: User = Depends(get_current_active_user)
) -> PackResponse:
    """
    Get a single pack by ID (Contributor, Viewer, Editor, Super Admin)
    """
    pack = firebase_service.get_pack(pack_id)
    if not pack:
        logger.error(f"Pack with ID {pack_id} not found")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pack with ID {pack_id} not found",
        )
    logger.info(f"Returning pack {pack_id} to user {current_user.username} {current_user.email}")
    return PackResponse(**pack)


@router.post("", response_model=PackResponse, status_code=status.HTTP_201_CREATED)
async def create_pack(
    pack: PackCreate,
    current_user: User = Depends(require_editor_or_admin),
) -> PackResponse:
    """
    Create a new pack (Editor, Super Admin)
    """
    try:
        firebase_service.add_pack(pack.model_dump())
        redis_service.invalidate_packs_cache()
        logger.info(f"Pack created successfully: {pack.id}")
        logger.info(f"Pack created by user {current_user.username} {current_user.email}")
        return PackResponse(id=pack.id, pack_name=pack.pack_name, products=pack.products)

    except Exception as e:
        logger.error(f"Error creating pack: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create pack",
        )


@router.put("/{pack_id}", response_model=PackResponse)
async def update_pack(
    pack_id: str,
    pack: PackUpdate,
    current_user: User = Depends(require_contributor_or_admin),
) -> PackResponse:
    """
    Update an existing pack (Contributor, Super Admin)
    """

    existing_pack = firebase_service.get_pack(pack_id)
    if not existing_pack:
        logger.error(f"Pack with ID {pack_id} not found")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pack not found")

    logger.info(f"Updating pack {pack_id} by user {current_user.username} {current_user.email}")
    if pack.pack_name is not None and pack.pack_name != existing_pack.get("pack_name"):
        existing_pack["pack_name"] = pack.pack_name

    if pack.products is not None and pack.products != existing_pack.get("products"):
        existing_pack["products"] = [product.model_dump() for product in pack.products]
    success = firebase_service.update_pack(pack_id, existing_pack)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update pack",
        )
    redis_service.invalidate_packs_cache()
    logger.info(f"Pack {pack_id} updated by user {current_user.username} {current_user.email}")
    return PackResponse(**existing_pack)


@router.delete("/{pack_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_pack(
    pack_id: str, current_user: User = Depends(get_current_super_admin_user)
) -> None:
    """
    Delete a pack (Super Admin only)
    """
    pack_data = firebase_service.get_pack(pack_id)
    logger.info(f"Deleting pack {pack_id} by user {current_user.username} {current_user.email}")
    if not pack_data:
        logger.error(f"Pack with ID {pack_id} not found")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pack not found")

    success = firebase_service.delete_pack(pack_id)
    redis_service.invalidate_packs_cache()
    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete pack",
        )
    logger.info(f"Pack deleted successfully: {pack_id} {pack_data.get('name')}")
    logger.info(f"Deleted by user {current_user.username} {current_user.email}")
