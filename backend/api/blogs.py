"""Blog API endpoints for Product Manager Web Application."""

from fastapi import APIRouter, Depends, HTTPException, status

from auth.jwt import get_current_active_user, require_editor_or_admin
from models.blog import (
    BlogCreate,
    BlogResponse,
    BlogsListResponse,
    BlogSyncRequest,
    BlogTranslationRequest,
    BlogUpdate,
)
from models.responses import MessageResponse
from models.user import User
from services.ai_service import ai_service
from services.blog_service import blog_service
from services.shopify_service import ShopifyService
from utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()
shopify_service = ShopifyService()


@router.get("", response_model=BlogsListResponse)
async def get_blogs(
    current_user: User = Depends(get_current_active_user),
) -> BlogsListResponse:
    """Get all blogs."""
    blogs, total = blog_service.get_all_blogs()
    logger.info(f"Returning {total} blogs to user {current_user.username} {current_user.email}")
    return BlogsListResponse(blogs=[BlogResponse(**blog) for blog in blogs], total=total)


@router.get("/{blog_id}", response_model=BlogResponse)
async def get_blog(
    blog_id: str,
    current_user: User = Depends(get_current_active_user),
) -> BlogResponse:
    """Get a single blog by ID."""
    blog = blog_service.get_blog(blog_id)
    if not blog:
        logger.error(f"Blog with ID {blog_id} not found")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blog not found")

    logger.info(f"Returning blog {blog_id} to user {current_user.username} {current_user.email}")
    return BlogResponse(**blog)


@router.post("", response_model=BlogResponse, status_code=status.HTTP_201_CREATED)
async def create_blog(
    blog: BlogCreate,
    current_user: User = Depends(require_editor_or_admin),
) -> BlogResponse:
    """Create a new blog."""
    try:
        payload = blog_service.prepare_create_payload(blog.model_dump())
        created_blog = blog_service.create_blog(payload)
        logger.info(
            "Blog created successfully: %s by user %s %s",
            created_blog.id,
            current_user.username,
            current_user.email,
        )
        return created_blog
    except Exception as e:
        logger.error(f"Error creating blog: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create blog",
        )


@router.put("/{blog_id}", response_model=BlogResponse)
async def update_blog(
    blog_id: str,
    blog: BlogUpdate,
    current_user: User = Depends(require_editor_or_admin),
) -> BlogResponse:
    """Update an existing blog."""
    try:
        update_data = blog_service.prepare_update_payload(blog.model_dump(exclude_unset=True))
        updated_blog = blog_service.update_blog(blog_id, update_data)
        if not updated_blog:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blog not found")

        logger.info(
            "Blog %s updated successfully by user %s %s",
            blog_id,
            current_user.username,
            current_user.email,
        )
        return updated_blog
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating blog {blog_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update blog",
        )


@router.delete("/{blog_id}", response_model=MessageResponse)
async def delete_blog(
    blog_id: str,
    current_user: User = Depends(require_editor_or_admin),
) -> MessageResponse:
    """Delete a blog."""
    deleted = blog_service.delete_blog_with_shopify_cleanup(blog_id, shopify_service)
    if deleted is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blog not found")

    logger.info(f"Blog {blog_id} deleted by user {current_user.username} {current_user.email}")
    return MessageResponse(message="Blog deleted successfully")


@router.post("/{blog_id}/translate", response_model=BlogResponse)
async def translate_blog(
    blog_id: str,
    request: BlogTranslationRequest,
    current_user: User = Depends(require_editor_or_admin),
) -> BlogResponse:
    """Translate a blog into the requested languages."""
    try:
        updated_blog = blog_service.translate_blog_content(
            blog_id,
            request.target_languages,
            ai_service,
        )
        if not updated_blog:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blog not found")

        logger.info(
            f"Blog {blog_id} translated by user {current_user.username} {current_user.email}"
        )
        return updated_blog
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error translating blog {blog_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to translate blog",
        )


@router.post("/{blog_id}/sync", response_model=BlogResponse)
async def sync_blog(
    blog_id: str,
    request: BlogSyncRequest,
    current_user: User = Depends(require_editor_or_admin),
) -> BlogResponse:
    """Sync a blog to Shopify stores, translating content automatically as needed."""
    try:
        updated_blog = blog_service.sync_blog_to_shopify(
            blog_id,
            request.store_codes,
            request.target_languages,
            ai_service,
            shopify_service,
            request.blog_snapshot.model_dump(exclude_unset=True) if request.blog_snapshot else None,
        )
        if not updated_blog:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blog not found")

        logger.info(f"Blog {blog_id} synced by user {current_user.username} {current_user.email}")
        return updated_blog
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error syncing blog {blog_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to sync blog to Shopify",
        )
