"""
Channels API endpoints for Product Manager Web Application

This module provides API endpoints for channel management (CRUD operations),
similar to brands but with a single image instead of logo + gallery.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool

from auth.jwt import (
    get_current_active_user,
    get_current_super_admin_user,
    require_contributor_or_admin,
    require_editor_or_admin,
)
from models.channel import (
    AddProductToChannelRequest,
    AddProductToChannelResponse,
    ChannelCreate,
    ChannelProductsDiffResponse,
    ChannelProductsSummaryItem,
    ChannelResponse,
    ChannelsListResponse,
    ChannelUpdate,
    ExportChannelDataItem,
    ExportChannelDataResponse,
    ExportProductsByChannelsResponse,
)
from models.user import User
from services.channels_service import get_channels_service
from services.firebase_manager import FirebaseManager
from services.firebase_service import FirebaseService
from services.product_metafields_service import product_taxonomy_service
from services.redis_service import RedisService
from utils.file_validation import (
    get_content_type_from_base64,
    get_file_extension_from_content_type,
)
from utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()

firebase_manager = FirebaseManager()
firebase_service = FirebaseService()
channels_service = get_channels_service()
redis_service = RedisService()


def _upload_channel_image(channel_id: str, base64_image: str) -> str | None:
    """Upload channel image to Firebase Storage and return URL."""
    try:
        if not base64_image:
            return None

        content_type = get_content_type_from_base64(base64_image)
        extension = get_file_extension_from_content_type(content_type)

        filename = f"channels/{channel_id}_image.{extension}"

        image_url = firebase_manager.upload_file_from_base64(base64_image, filename, content_type)
        logger.info(f"Uploaded channel image to firebase: {filename}")
        logger.info(f"Image URL: {image_url}")
        return image_url
    except Exception as e:
        logger.error(f"Error uploading channel image: {e}")
        return None


def _delete_channel_image(image_url: str) -> None:
    """Delete channel image from Firebase Storage."""
    try:
        if image_url:
            firebase_manager.delete_file_by_url(image_url)
            logger.info(f"Deleted channel image from firebase: {image_url}")
    except Exception as e:
        logger.error(f"Error deleting channel image: {e}")


@router.get("", response_model=ChannelsListResponse)
async def get_channels(
    skip: int = 0,
    limit: int = 100,
    search: str | None = None,
    current_user: User = Depends(get_current_active_user),
) -> ChannelsListResponse:
    """
    Get all channels with optional filtering (Contributor, Viewer, Editor, Super Admin)
    """
    channels, total = await run_in_threadpool(redis_service.get_channels)
    for channel in channels:
        if "authorized_brands" not in channel:
            channel["authorized_brands"] = []
        if "country" not in channel:
            channel["country"] = ""
        if "provider" not in channel:
            channel["provider"] = None
        channel.pop("commisions")
    logger.info(f"Returning {total} channels to user {current_user.username} {current_user.email}")
    return ChannelsListResponse(channels=sorted(channels, key=lambda x: x["name"]), total=total)


@router.get("/export-data", response_model=ExportChannelDataResponse)
async def export_channel_data(
    current_user: User = Depends(get_current_active_user),
) -> ExportChannelDataResponse:
    """
    Export channel data (Contributor, Viewer, Editor, Super Admin)
    """

    channels, total = await run_in_threadpool(redis_service.get_channels)
    products, total_products = await run_in_threadpool(
        redis_service.get_all_products, page=1, per_page=10000
    )

    def get_channel_products(channel_name: str) -> list[dict[str, Any]]:
        return [x[-1] for x in products if x[-1].get("channels", {}).get(channel_name, False)]

    def get_channel_prodcut_min_price(channel_name: str, product: dict[str, Any]) -> float:
        min_price = 0
        product_channel = product.get("channels", {}).get(channel_name, {})
        if isinstance(product_channel, dict) and product_channel.get("enabled"):
            min_price = product_channel.get("min_price", 0)
        return min_price

    def get_channel_prodcut_max_price(channel_name: str, product: dict[str, Any]) -> float:
        max_price = 1000
        product_channel = product.get("channels", {}).get(channel_name, {})
        if isinstance(product_channel, dict) and product_channel.get("enabled"):
            max_price = product_channel.get("max_price", 1000)
        return max_price

    for channel in channels:
        channel_products = get_channel_products(channel["name"])

        channel["products_count"] = len(channel_products)
        channel["min_price"] = (
            min(map(lambda x: get_channel_prodcut_min_price(channel["name"], x), channel_products))
            if channel_products
            else 0
        )
        channel["max_price"] = (
            max(map(lambda x: get_channel_prodcut_max_price(channel["name"], x), channel_products))
            if channel_products
            else 1000
        )

    return ExportChannelDataResponse(items=channels, total=total)


@router.get(
    "/export-products-by-channels",
    response_model=ExportProductsByChannelsResponse,
)
async def export_products_by_channels(
    channel_ids: str = Query(
        ...,
        description="Comma-separated channel IDs to export",
    ),
    current_user: User = Depends(get_current_active_user),
) -> ExportProductsByChannelsResponse:
    """
    Return data for the 3-sheet 'Products by Channel' Excel export.

    Sheet 1 - Channel summary (id, name, country, min/max price, count, SKU list)
    Sheet 2 - Full channel details (same as /export-data)
    Sheet 3 - Product rows belonging to the selected channels
    """
    requested_ids = {cid.strip() for cid in channel_ids.split(",") if cid.strip()}
    if not requested_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one channel_id is required",
        )

    all_channels, _ = await run_in_threadpool(redis_service.get_channels)
    channels = [ch for ch in all_channels if ch.get("id") in requested_ids]
    if not channels:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No channels found for the given IDs",
        )

    products_raw, _ = await run_in_threadpool(
        redis_service.get_all_products, page=1, per_page=10000
    )

    def _channel_products(channel_name: str) -> list[dict[str, Any]]:
        result = []
        for item in products_raw:
            product = item[-1]
            ch_data = product.get("channels", {}).get(channel_name, {})
            enabled = (
                ch_data
                if isinstance(ch_data, bool)
                else (ch_data.get("enabled", False) if isinstance(ch_data, dict) else False)
            )
            if enabled:
                result.append(product)
        return result

    def _min_price(channel_name: str, product: dict[str, Any]) -> float:
        ch = product.get("channels", {}).get(channel_name, {})
        if isinstance(ch, dict) and ch.get("enabled"):
            min_price = ch.get("min_price")
            return min_price if isinstance(min_price, float) else 0
        return 0

    def _max_price(channel_name: str, product: dict[str, Any]) -> float:
        ch = product.get("channels", {}).get(channel_name, {})
        if isinstance(ch, dict) and ch.get("enabled"):
            max_price = ch.get("max_price", 1000)
            return max_price if isinstance(max_price, float) else 1000
        return 1000

    summaries: list[ChannelProductsSummaryItem] = []
    details: list[ExportChannelDataItem] = []
    seen_skus: set[str] = set()
    all_products: list[dict[str, Any]] = []

    for ch in channels:
        ch_name = ch["name"]
        ch_prods = _channel_products(ch_name)

        skus = [p.get("sku", "") for p in ch_prods]
        min_p = min((_min_price(ch_name, p) for p in ch_prods), default=0)
        max_p = max((_max_price(ch_name, p) for p in ch_prods), default=1000)

        summaries.append(
            ChannelProductsSummaryItem(
                channel_id=ch.get("id", ""),
                channel_name=ch_name,
                channel_country=ch.get("country"),
                min_price=min_p,
                max_price=max_p,
                products_count=len(ch_prods),
                products=skus,
            )
        )

        details.append(
            ExportChannelDataItem(
                **{
                    **ch,
                    "products_count": len(ch_prods),
                    "min_price": min_p,
                    "max_price": max_p,
                }
            )
        )

        for p in ch_prods:
            sku = p.get("sku", "")
            if sku and sku not in seen_skus:
                seen_skus.add(sku)
                all_products.append(p)

    return ExportProductsByChannelsResponse(
        channel_summaries=summaries,
        channel_details=details,
        products=all_products,
    )


@router.get("/{channel_id}", response_model=ChannelResponse)
async def get_channel(
    channel_id: str, current_user: User = Depends(get_current_active_user)
) -> ChannelResponse:
    """
    Get a specific channel by ID (Contributor, Viewer, Editor, Super Admin)
    """
    channel = firebase_service.get_channel(channel_id)
    if not channel:
        logger.error(f"Channel with ID {channel_id} not found")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Channel with ID {channel_id} not found",
        )
    if "country" not in channel:
        channel["country"] = ""
    if "authorized_brands" not in channel:
        channel["authorized_brands"] = []
    if "provider" not in channel:
        channel["provider"] = None
    logger.info(
        f"Returning channel {channel_id} to user {current_user.username} {current_user.email}"
    )
    return ChannelResponse(**channel)


@router.post("", response_model=ChannelResponse, status_code=status.HTTP_201_CREATED)
async def create_channel(
    channel_data: ChannelCreate, current_user: User = Depends(require_editor_or_admin)
) -> ChannelResponse:
    """
    Create a new channel (Editor, Super Admin only).
    New channel is added to all existing products with False value.
    """
    try:
        channel_id = str(uuid.uuid4())
        now = datetime.now(UTC).isoformat()

        logger.info(
            f"Creating new channel: {channel_data.name} by user "
            f"{current_user.username} {current_user.email}"
        )
        image_url = None
        if channel_data.image:
            image_url = _upload_channel_image(channel_id, channel_data.image)
            if not image_url:
                logger.warning(f"Failed to upload image for channel {channel_id}")

        channels_dict: dict[str, Any] = {
            "id": channel_id,
            "name": channel_data.name,
            "description": channel_data.description,
            "provider": channel_data.provider.value if channel_data.provider else None,
            "country": channel_data.country,
            "image_url": image_url,
            "authorized_brands": [],
            "commisions": {
                cat_id: {
                    "name": cat_name,
                    "percentage": 20,
                    "conditions": {
                        "selling_price_less_than": {
                            "value": None,
                            "commision": None,
                        },
                        "selling_price_greater_than": {
                            "value": None,
                            "commision": None,
                        },
                    },
                }
                for cat_id, cat_name in product_taxonomy_service.google_taxonomy.items()
            },
            "created_at": now,
            "updated_at": now,
        }
        logger.info(f"Adding new channel to firebase: {channels_dict}")
        success = firebase_service.add_channel(channels_dict) and firebase_manager.add_new_channel(
            channel_data.name, "product_beta"
        )
        if not success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create channel",
            )
        redis_service.invalidate_channels_cache()

        logger.info(
            f"New channel '{channel_data.name}' created by user "
            f"{current_user.username} {current_user.email}"
        )
        return ChannelResponse(
            id=channel_id,
            name=channel_data.name,
            description=channel_data.description,
            provider=channel_data.provider,
            image_url=image_url,
            country=channel_data.country,
            authorized_brands=[],
            commisions={},
            created_at=now,
            updated_at=now,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating channel: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create channel: {str(e)}",
        )


@router.put("/{channel_id}", response_model=ChannelResponse)
async def update_channel(
    channel_id: str,
    channel_data: ChannelUpdate,
    current_user: User = Depends(require_contributor_or_admin),
) -> ChannelResponse:
    """
    Update a channel (Contributor, Super Admin)
    """
    try:
        existing_channel = firebase_service.get_channel(channel_id)
        if not existing_channel:
            logger.error(f"Channel with ID {channel_id} not found")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found")
        logger.info(
            f"Updating channel {channel_id} by user {current_user.username} {current_user.email}"
        )
        now = datetime.now(UTC).isoformat()

        image_url = existing_channel.get("image_url")

        if channel_data.delete_image and image_url:
            _delete_channel_image(image_url)
            image_url = None

        if channel_data.image:
            if image_url:
                _delete_channel_image(image_url)

            image_url = _upload_channel_image(channel_id, channel_data.image)
            if not image_url:
                logger.warning(f"Failed to upload new image for channel {channel_id}")

        if channel_data.name and channel_data.name != existing_channel["name"]:
            firebase_manager.rename_channel(existing_channel["name"], channel_data.name)
            existing_channel["name"] = channel_data.name

        if channel_data.description and channel_data.description != existing_channel["description"]:
            existing_channel["description"] = channel_data.description

        if image_url is not None or channel_data.delete_image:
            existing_channel["image_url"] = image_url

        if channel_data.provider is not None:
            existing_channel["provider"] = (
                channel_data.provider.value if channel_data.provider else None
            )

        if (
            channel_data.authorized_brands
            and channel_data.authorized_brands != existing_channel["authorized_brands"]
        ):
            existing_channel["authorized_brands"] = channel_data.authorized_brands

        if channel_data.country and channel_data.country != existing_channel.get("country"):
            existing_channel["country"] = channel_data.country

        if channel_data.commisions is not None:
            existing_channel["commisions"] = channel_data.commisions

        if channel_data.min_price_formula != existing_channel.get("min_price_formula"):
            existing_channel["min_price_formula"] = channel_data.min_price_formula
        if channel_data.max_price_formula != existing_channel.get("max_price_formula"):
            existing_channel["max_price_formula"] = channel_data.max_price_formula

        existing_channel["updated_at"] = now

        success = firebase_service.update_channel(channel_id, existing_channel)
        if not success:
            logger.error(f"Failed to update channel {channel_id}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update channel",
            )

        redis_service.invalidate_channels_cache()
        logger.info(
            f"Channel {channel_id} updated successfully by user "
            f"{current_user.username} {current_user.email}"
        )
        return ChannelResponse(**existing_channel)

    except Exception as e:
        logger.error(f"Error updating channel {channel_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update channel: {str(e)}",
        )


@router.delete("/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_channel(
    channel_id: str, current_user: User = Depends(get_current_super_admin_user)
) -> None:
    """
    Delete a channel (Super Admin only)
    """
    channel = firebase_service.get_channel(channel_id)
    if not channel:
        logger.error(f"Channel with ID {channel_id} not found")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Channel with ID {channel_id} not found",
        )
    channel_url = channel.get("image_url")
    if isinstance(channel_url, str) and channel_url:
        _delete_channel_image(channel_url)
    logger.info(
        f"Deleting channel {channel_id} {channel.get('name')} by user "
        f"{current_user.username} {current_user.email}"
    )
    channel_name = channel.get("name")
    if not channel_name:
        logger.error(f"Channel name not found for channel {channel_id}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Channel name not found",
        )
    firebase_manager.remove_channel(channel_name=channel_name, collection_name="product_beta")
    success = firebase_service.delete_channel(channel_id)
    if not success:
        logger.error(f"Failed to delete channel {channel_id}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete channel",
        )
    logger.info(
        f"Channel {channel_id} {channel.get('name')} deleted successfully\
            by user {current_user.username} {current_user.email}"
    )
    redis_service.invalidate_channels_cache()


@router.get("/commision-categories/", response_model=dict)
async def get_commision_categories(
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """
    Get the commision categories (google taxonomy category code -> category path)
    """
    taxonomy_str = str(product_taxonomy_service.google_taxonomy)
    taxonomy_filtered = {}
    for key, value in product_taxonomy_service.google_taxonomy.items():
        item = value.split(" > ")[-1]
        if taxonomy_str.count(item) == 1:
            taxonomy_filtered[key] = value
    logger.info(
        f"Returning commision categories to user {current_user.username} {current_user.email}"
    )
    return taxonomy_filtered


################################### Not Implemented ###################################
@router.get("/{channel_id}/products")
async def get_channel_products(
    channel_id: str,
    page: int = 1,
    per_page: int = 20,
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """
    Get products from a channel using the API (Contributor, Viewer, Editor, Super Admin)

    This endpoint uses the ChannelsService to fetch products associated with the channel.
    """
    try:
        channel = firebase_service.get_channel(channel_id)
        if not channel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Channel with ID {channel_id} not found",
            )

        result = channels_service.get_channel_products(channel_id, page=page, per_page=per_page)

        if "error" in result and result["error"]:
            raise HTTPException(
                status_code=(
                    status.HTTP_404_NOT_FOUND
                    if "not found" in result["error"].lower()
                    else status.HTTP_500_INTERNAL_SERVER_ERROR
                ),
                detail=result["error"],
            )

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting channel products for {channel_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get channel products: {str(e)}",
        )


@router.get("/{channel_id}/diff", response_model=ChannelProductsDiffResponse)
async def get_channel_products_diff(
    channel_id: str,
    diff_products_limit: int = Query(
        10_000,
        ge=1,
        le=50_000,
        description=(
            "Max diff product rows returned in one response (full diff_count is always computed)."
        ),
    ),
    current_user: User = Depends(get_current_active_user),
) -> ChannelProductsDiffResponse:
    """
    PIM-active on this channel minus marketplace-listed SKUs (Contributor+).

    Marketplace list comes from ChannelsService.get_channel_products (stub until
    channel HTTP API exists). PIM side uses channel.enabled unless
    DIFF_LIST_PIM_ACTIVE_USES_ALL_PRODUCTS is true (testing: treat entire catalog as active).
    """
    try:
        result = channels_service.get_products_diff(
            channel_id, diff_products_limit=diff_products_limit
        )

        if "error" in result and result["error"]:
            raise HTTPException(
                status_code=(
                    status.HTTP_404_NOT_FOUND
                    if "not found" in result["error"].lower()
                    else status.HTTP_500_INTERNAL_SERVER_ERROR
                ),
                detail=result["error"],
            )

        return ChannelProductsDiffResponse(**result)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting channel products diff for {channel_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get channel products diff: {str(e)}",
        )


@router.post("/{channel_id}/products", response_model=AddProductToChannelResponse)
async def add_product_to_channel(
    channel_id: str,
    request: AddProductToChannelRequest,
    current_user: User = Depends(require_contributor_or_admin),
) -> AddProductToChannelResponse:
    """
    Add a product to a channel (Contributor, Editor, Super Admin)

    This endpoint adds a product to the specified channel by updating the product's
    channels field. The product will be associated with the channel.
    """
    try:
        channel = firebase_service.get_channel(channel_id)
        if not channel:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Channel with ID {channel_id} not found",
            )

        result = channels_service.add_product_to_channel(channel_id, request.product_sku)

        if not result.get("success", False):
            error_msg = result.get("error", "Failed to add product to channel")
            status_code = (
                status.HTTP_404_NOT_FOUND
                if "not found" in error_msg.lower()
                else status.HTTP_500_INTERNAL_SERVER_ERROR
            )
            raise HTTPException(status_code=status_code, detail=error_msg)

        logger.info(
            f"Product {request.product_sku} added to channel {channel_id} by user {current_user.id}"
        )
        return AddProductToChannelResponse(**result)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error adding product {request.product_sku} to channel {channel_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to add product to channel: {str(e)}",
        )
