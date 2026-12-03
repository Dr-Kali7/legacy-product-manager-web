"""
Metafields API endpoints for Product Manager Web Application

This module provides API endpoints for metafield management (CRUD operations).
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool

from auth.jwt import (
    get_current_active_user,
    get_current_super_admin_user,
    require_contributor_or_admin,
    require_editor_or_admin,
)
from models.metafield import (
    MetafieldCreate,
    MetafieldResponse,
    MetafieldsListResponse,
    MetafieldUpdate,
)
from models.user import User
from services.channels_service import ChannelsService
from services.firebase_service import FirebaseService
from services.redis_service import RedisService
from utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()

firebase_service = FirebaseService()
redis_service = RedisService()


def _provision_shopify_eav_metaobject_for_channel(channel_id: str) -> None:
    """Best-effort: ensure PIM EAV metaobject definition exists on the channel's Shopify store."""
    channel = firebase_service.get_channel(channel_id)
    if not channel:
        logger.warning("Channel %s not found; skipping EAV metaobject provisioning", channel_id)
        return
    provider = str(channel.get("provider") or "").strip().lower()
    channel_service_cls = ChannelsService.PROVIDER_SERVICE_MAP.get(provider)
    if not channel_service_cls:
        return
    country = str(channel.get("country") or "").strip()
    lang = ChannelsService.COUNTRY_LANG_MAP.get(country, "FR")
    try:
        channel_service_cls(lang).ensure_pim_eav_metaobject_definition(lang)
    except Exception as exc:
        logger.warning(
            "Could not ensure Shopify EAV metaobject definition for channel %s: %s",
            channel_id,
            exc,
        )


@router.get("", response_model=MetafieldsListResponse)
async def get_metafields(
    current_user: User = Depends(get_current_active_user),
) -> MetafieldsListResponse:
    """
    Get all metafields (Contributor, Viewer, Editor, Super Admin)
    """
    metafields, total = await run_in_threadpool(redis_service.get_metafields)
    logger.info(
        f"Returning {total} metafields to user {current_user.username} {current_user.email}"
    )
    metafields_response = [MetafieldResponse(**metafield) for metafield in metafields]

    return MetafieldsListResponse(metafields=metafields_response, total=total)


@router.get("/{metafield_id}", response_model=MetafieldResponse)
async def get_metafield(
    metafield_id: str, current_user: User = Depends(get_current_active_user)
) -> MetafieldResponse:
    """
    Get a single metafield by ID (Contributor, Viewer, Editor, Super Admin)
    """
    metafield = firebase_service.get_metafield(metafield_id)
    if not metafield:
        logger.error(f"Metafield with ID {metafield_id} not found")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Metafield with ID {metafield_id} not found",
        )
    logger.info(
        f"Returning metafield {metafield_id} to user {current_user.username} {current_user.email}"
    )
    return MetafieldResponse(**metafield)


@router.post("", response_model=MetafieldResponse, status_code=status.HTTP_201_CREATED)
async def create_metafield(
    metafield: MetafieldCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_editor_or_admin),
) -> MetafieldResponse:
    """
    Create a new metafield (Editor, Super Admin)
    """
    try:
        metafield_id = str(uuid.uuid4())
        now = datetime.now(UTC)

        metafields_dict = {
            "id": metafield_id,
            "name": metafield.name,
            "value_type": metafield.value_type,
            "shopify_type": metafield.shopify_type,
            "default_value": metafield.default_value,
            "value_options": metafield.value_options,
            "source": metafield.source,
            "channel_ids": metafield.channel_ids,
            "created_at": now,
            "updated_at": now,
        }
        firebase_service.add_metafield(metafields_dict)

        for category_id in metafield.categories_to_bind:
            category = firebase_service.get_category(category_id)
            if not category:
                logger.error(f"Category with ID {category_id} not found")
                raise HTTPException(
                    status_code=status.HTTP_406_NOT_ACCEPTABLE, detail="Category not found"
                )
            mf_list = category.get("metafields")
            if not isinstance(mf_list, list):
                mf_list = []
            if metafield_id not in mf_list:
                mf_list.append(metafield_id)
            category["metafields"] = mf_list
            firebase_service.update_category(category_id, category)
            background_tasks.add_task(
                redis_service.propagate_category_metafields_to_products,
                category_id,
            )

        for channel_id in metafield.channel_ids:
            background_tasks.add_task(_provision_shopify_eav_metaobject_for_channel, channel_id)

        redis_service.invalidate_metafields_cache()
        redis_service.invalidate_categories_cache()
        logger.info(f"Metafield created successfully: {metafield_id}")
        logger.info(f"Metafield created by user {current_user.username} {current_user.email}")
        return MetafieldResponse(
            id=metafield_id,
            name=metafield.name,
            value_type=metafield.value_type,
            shopify_type=metafield.shopify_type,
            default_value=metafield.default_value,
            value_options=metafield.value_options,
            source=metafield.source,
            channel_ids=metafield.channel_ids,
            created_at=now,
            updated_at=now,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating metafield: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create metafield",
        )


@router.put("/{metafield_id}", response_model=MetafieldResponse)
async def update_metafield(
    metafield_id: str,
    metafield: MetafieldUpdate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_contributor_or_admin),
) -> MetafieldResponse:
    """
    Update an existing metafield (Contributor, Super Admin)
    Accepts base64-encoded images from frontend and uploads them to Firebase Storage
    """

    existing_metafield = firebase_service.get_metafield(metafield_id)
    if not existing_metafield:
        logger.error(f"Metafield with ID {metafield_id} not found")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Metafield not found")

    previous_channel_ids = {
        str(x).strip() for x in (existing_metafield.get("channel_ids") or []) if str(x).strip()
    }

    logger.info(
        f"Updating metafield {metafield_id} by user {current_user.username} {current_user.email}"
    )
    if metafield.value_type != existing_metafield.get("value_type"):
        existing_metafield["value_type"] = metafield.value_type

    if metafield.shopify_type != existing_metafield.get("shopify_type"):
        existing_metafield["shopify_type"] = metafield.shopify_type

    if metafield.default_value != existing_metafield.get("default_value"):
        existing_metafield["default_value"] = metafield.default_value

    if metafield.value_options != existing_metafield.get("value_options"):
        existing_metafield["value_options"] = metafield.value_options

    if metafield.source != existing_metafield.get("source"):
        existing_metafield["source"] = metafield.source

    if metafield.name != existing_metafield.get("name"):
        existing_metafield["name"] = metafield.name

    if metafield.channel_ids != existing_metafield.get("channel_ids"):
        existing_metafield["channel_ids"] = metafield.channel_ids

    existing_metafield["updated_at"] = datetime.now(UTC)

    firebase_service.update_metafield(metafield_id, existing_metafield)
    categories, _ = redis_service.get_categories()
    bind_ids = {str(x).strip() for x in (metafield.categories_to_bind or []) if str(x).strip()}
    touched_categories: set[str] = set()
    for category in categories:
        if not isinstance(category.metafields, list):
            category.metafields = []
        cid = str(category.id).strip()
        if cid in bind_ids:
            if metafield_id in category.metafields:
                continue
            category.metafields.append(metafield_id)
        else:
            if metafield_id not in category.metafields:
                continue
            category.metafields.remove(metafield_id)

        category_dict = category.model_dump()
        firebase_service.update_category(category.id, category_dict)
        touched_categories.add(str(category.id))

    for category_id in touched_categories:
        background_tasks.add_task(
            redis_service.propagate_category_metafields_to_products,
            category_id,
        )
    new_channel_ids = {
        str(x).strip() for x in (existing_metafield.get("channel_ids") or []) if str(x).strip()
    }
    for ch_id in sorted(new_channel_ids - previous_channel_ids):
        background_tasks.add_task(_provision_shopify_eav_metaobject_for_channel, ch_id)
    logger.info(
        f"Metafield {metafield_id} updated by user {current_user.username} {current_user.email}"
    )
    redis_service.invalidate_metafields_cache()
    redis_service.invalidate_categories_cache()

    return MetafieldResponse(**existing_metafield)


@router.delete("/{metafield_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_metafield(
    metafield_id: str,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_super_admin_user),
) -> None:
    """
    Delete a metafield (Super Admin only)
    """
    metafield_data = firebase_service.get_metafield(metafield_id)
    logger.info(
        f"Deleting metafield {metafield_id} by user {current_user.username} {current_user.email}"
    )
    if not metafield_data:
        logger.error(f"Metafield with ID {metafield_id} not found")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Metafield not found")

    success = firebase_service.delete_metafield(metafield_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete metafield",
        )

    categories, _ = redis_service.get_categories()
    for category in categories:
        category_metafields = category.metafields or []
        if metafield_id in category_metafields:
            category_metafields.remove(metafield_id)
            category_dict = category.model_dump()
            category_dict["metafields"] = category_metafields
            firebase_service.update_category(category.id, category_dict)

            background_tasks.add_task(
                redis_service.propagate_category_metafields_to_products,
                category.id,
            )

    redis_service.invalidate_metafields_cache()
    redis_service.invalidate_categories_cache()
    logger.info(f"Metafield deleted successfully: {metafield_id}")
    logger.info(f"Deleted by user {current_user.username} {current_user.email}")
