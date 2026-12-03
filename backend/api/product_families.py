"""Product Families API endpoints for Product Manager Web Application."""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool

from auth.jwt import (
    get_current_active_user,
    get_current_super_admin_user,
    require_contributor_or_admin,
    require_editor_or_admin,
)
from models.channel import ChannelProvider
from models.product_family import (
    ProductFamiliesListResponse,
    ProductFamilyCombineRequest,
    ProductFamilyCreate,
    ProductFamilyResponse,
    ProductFamilyUpdate,
)
from models.user import User
from services.channels_service import ChannelsService
from services.firebase_service import FirebaseService
from services.product_family_service import product_family_service
from services.product_workflow_service import product_workflow_service
from utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()
firebase_service = FirebaseService()


@router.get("", response_model=ProductFamiliesListResponse)
async def get_product_families(
    current_user: User = Depends(get_current_active_user),
) -> ProductFamiliesListResponse:
    """Get all product families (Contributor, Viewer, Editor, Super Admin)."""
    try:
        families, total = await run_in_threadpool(product_family_service.list_families)
        logger.info(
            f"Returning {total} product families to user "
            f"{current_user.username} {current_user.email}"
        )
        return ProductFamiliesListResponse(families=families, total=total)
    except Exception as e:
        logger.error(f"Error listing product families: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve product families",
        )


@router.get("/{family_id}", response_model=ProductFamilyResponse)
async def get_product_family(
    family_id: str, current_user: User = Depends(get_current_active_user)
) -> ProductFamilyResponse:
    """Get a single product family by ID (Contributor, Viewer, Editor, Super Admin)."""
    try:
        family = await run_in_threadpool(product_family_service.get_family, family_id)
        if not family:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Product family not found"
            )
        logger.info(
            f"Returning product family {family_id} to user "
            f"{current_user.username} {current_user.email}"
        )
        return ProductFamilyResponse(**family)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting product family {family_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve product family",
        )


@router.post("", response_model=ProductFamilyResponse, status_code=status.HTTP_201_CREATED)
async def create_product_family(
    family: ProductFamilyCreate,
    current_user: User = Depends(require_editor_or_admin),
) -> ProductFamilyResponse:
    """Create a new product family (Editor, Super Admin)."""
    try:
        family_data = await run_in_threadpool(
            product_family_service.create_family, family, current_user.username
        )
        logger.info("Product family created successfully: %s", family_data["family_id"])
        logger.info(f"Product family created by user {current_user.username} {current_user.email}")
        return ProductFamilyResponse(**family_data)
    except Exception as e:
        logger.error(f"Error creating product family: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create product family",
        )


@router.post("/combine", response_model=ProductFamilyResponse, status_code=status.HTTP_201_CREATED)
async def combine_products_into_family(
    request: ProductFamilyCombineRequest,
    current_user: User = Depends(require_contributor_or_admin),
) -> ProductFamilyResponse:
    """Combine existing standalone products into one PIM family (Contributor, Super Admin)."""
    logger.info(
        f"Combining products into a family (primary={request.primary_sku}) by user "
        f"{current_user.username} {current_user.email}"
    )
    try:
        family_data = await run_in_threadpool(
            product_family_service.get_or_create_for_members,
            request.primary_sku,
            request.member_skus,
            current_user.username,
        )
        return ProductFamilyResponse(**family_data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as e:
        logger.error(f"Error combining products into family: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to combine products into family",
        )


@router.patch("/{family_id}", response_model=ProductFamilyResponse)
async def update_product_family(
    family_id: str,
    family: ProductFamilyUpdate,
    current_user: User = Depends(require_contributor_or_admin),
) -> ProductFamilyResponse:
    """Update an existing product family (Contributor, Super Admin)."""
    logger.info(
        f"Updating product family {family_id} by user {current_user.username} {current_user.email}"
    )
    try:
        updated_family = await run_in_threadpool(
            product_family_service.update_family, family_id, family
        )
        return ProductFamilyResponse(**updated_family)
    except ValueError as exc:
        if str(exc) == "Product family not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Product family not found"
            ) from exc
        raise
    except Exception as e:
        logger.error(f"Error updating product family {family_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update product family",
        )


@router.delete("/{family_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product_family(
    family_id: str, current_user: User = Depends(get_current_super_admin_user)
) -> None:
    """Delete a product family (Super Admin only)."""
    logger.info(
        f"Deleting product family {family_id} by user {current_user.username} {current_user.email}"
    )
    try:
        success = await run_in_threadpool(product_family_service.delete_family, family_id)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to delete product family",
            )
        logger.info(f"Product family deleted successfully: {family_id}")
    except ValueError as exc:
        if str(exc) == "Product family not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Product family not found"
            ) from exc
        raise
    except Exception as e:
        logger.error(f"Error deleting product family {family_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete product family",
        )


@router.post("/{family_id}/members/{sku}", response_model=ProductFamilyResponse)
async def add_product_family_member(
    family_id: str,
    sku: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> ProductFamilyResponse:
    """Attach a product to a family (Contributor, Super Admin)."""
    logger.info(
        f"Adding member {sku} to product family {family_id} by user "
        f"{current_user.username} {current_user.email}"
    )
    try:
        family = await run_in_threadpool(product_family_service.add_member, family_id, sku)
        return ProductFamilyResponse(**family)
    except ValueError as exc:
        if str(exc) == "Product family not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Product family not found"
            ) from exc
        raise
    except Exception as e:
        logger.error(f"Error adding member {sku} to product family {family_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add product family member",
        )


@router.delete("/{family_id}/members/{sku}", response_model=ProductFamilyResponse)
async def remove_product_family_member(
    family_id: str,
    sku: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> ProductFamilyResponse:
    """Detach a product from a family (Contributor, Super Admin)."""
    logger.info(
        f"Removing member {sku} from product family {family_id} by user "
        f"{current_user.username} {current_user.email}"
    )
    try:
        family = await run_in_threadpool(product_family_service.remove_member, family_id, sku)
        return ProductFamilyResponse(**family)
    except ValueError as exc:
        if str(exc) == "Product family not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Product family not found"
            ) from exc
        raise
    except Exception as e:
        logger.error(f"Error removing member {sku} from product family {family_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to remove product family member",
        )


@router.post("/{family_id}/{channel_id}/push/")
async def push_product_family_to_channel(
    family_id: str,
    channel_id: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> dict:
    """Push a product family to one Shopify channel as one product with native variants."""
    channel = firebase_service.get_channel(channel_id)
    if not channel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found")

    raw_provider = channel.get("provider")
    try:
        channel_provider = ChannelProvider(raw_provider) if raw_provider else None
    except ValueError:
        channel_provider = None
    if not channel_provider or channel_provider.value not in ChannelsService.PROVIDER_SERVICE_MAP:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=f"Push to this channel is not implemented (provider={raw_provider})",
        )

    logger.info(
        f"Pushing product family {family_id} to channel {channel_id} by user "
        f"{current_user.username} {current_user.email}"
    )
    try:
        result = await product_workflow_service.push_product_family_to_channel_workflow(
            family_id, channel, current_user.username, current_user.email
        )
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error pushing product family {family_id} to channel {channel_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to push product family to channel",
        )
