"""
Products API Routes

This module contains product-related API endpoints.
"""

import asyncio
import json
import os
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool

from api.settings import get_supported_languages
from auth.jwt import (
    get_current_active_user,
    get_current_super_admin_user,
    require_contributor_or_admin,
    require_editor_or_admin,
)
from models.channel import ChannelProvider, ChannelsPushedResponse
from models.product import (
    BarcodeDuplicateCheckResponse,
    BarcodeSearchResponse,
    BarcodeUpdateResponse,
    CategoriesResponse,
    CategoryBindResponse,
    CategoryValidationResponse,
    ImageDeleteRequest,
    ImageDeleteResponse,
    ImageGalleryUploadRequest,
    ImageUploadRequest,
    ImageUploadResponse,
    Product,
    ProductCertificate,
    ProductCertificateDeleteRequest,
    ProductCertificateDeleteResponse,
    ProductCertificateUploadRequest,
    ProductCertificateUploadResponse,
    ProductCreate,
    ProductDashboardResponse,
    ProductEnhancementResponse,
    ProductList,
    ProductTranslationResponse,
    ProductUpdate,
    PushChannelRequest,
    PushFamilyChannelRequest,
    ShopifyProductUpdateRequest,
    ShopifyProductVariant,
    ShopifyProductVariantUpdate,
    TranslationStatusResponse,
    TranslationTaskResponse,
    generate_skus,
)
from models.responses import MessageResponse
from models.user import User
from services.ai_image_batch_service import ai_image_batch_service
from services.ai_service import ai_service
from services.channels_service import ChannelsService
from services.firebase_config import AppConfig
from services.firebase_manager import FirebaseManager
from services.firebase_service import FirebaseService
from services.image_service import image_service
from services.product_channel_price_service import apply_channel_formula_prices
from services.product_file_service import product_file_service
from services.product_metafields_service import product_taxonomy_service
from services.product_workflow_service import product_workflow_service
from services.redis_service import RedisService
from services.shopify_service import ShopifyService
from utils.file_validation import (
    get_file_extension_from_content_type,
    validate_base64_image,
    validate_image_dimensions,
    validate_sku,
)
from utils.logging_config import get_logger
from vat_data import get_vat_rate

logger = get_logger(__name__)
router = APIRouter()

firebase_service = FirebaseService()
firebase_manager = FirebaseManager()
redis_service = RedisService()
shopify_service = ShopifyService()


@router.get("/", response_model=ProductList)
async def get_products(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=5000),
    search: str | None = None,
    brand: str | None = None,
    categorie: str | None = None,
    is_dangerous: bool | None = None,
    is_dropshipping: bool | None = None,
    is_clearance: bool | None = None,
    stock_filter: Literal["in_stock", "low_stock", "out_of_stock"] | None = None,
    completed_products: str | None = None,
    channel_filter: str | None = Query(
        None,
        description="Channel filter (included, excluded, neutral) - format: channel_id:state",
    ),
    sort_field: Literal["sku", "title", "brand", "categorie", "pa", "stock", "is_dangerous"]
    | None = None,
    sort_direction: Literal["asc", "desc"] | None = None,
    lang: str | None = "en",
    current_user: User = Depends(get_current_active_user),
) -> ProductList:
    """Get list of products with pagination and filtering."""
    try:
        logger.info(f"Getting products by user {current_user.username} {current_user.email}")
        page = (skip // limit) + 1

        filters: dict[str, Any] = {}
        if search:
            filters["search"] = search
        if isinstance(brand, str):
            filters["brand"] = brand
        if isinstance(categorie, str):
            filters["categorie"] = categorie
        if is_dangerous is not None:
            filters["is_dangerous"] = is_dangerous
        if is_dropshipping is not None:
            filters["is_dropshipping"] = is_dropshipping
        if is_clearance is not None:
            filters["is_clearance"] = is_clearance
        if channel_filter is not None:
            filters["channels"] = json.loads(channel_filter)
        if stock_filter is not None:
            filters["stock_level"] = stock_filter
        if completed_products is not None:
            completed_products_data: dict[str, bool | None] = json.loads(completed_products)
            if any([value is not None for value in completed_products_data.values()]):
                filters["completed_products"] = completed_products_data

        products_list, total = await run_in_threadpool(
            redis_service.get_all_products,
            page,
            limit,
            sort_field,
            sort_direction,
            filters,
        )
        products = []
        for sku, product_data in products_list:
            product_data = product_taxonomy_service.normalize_product_category_fields(product_data)
            product_data = image_service.normalize_product_image_fields(product_data)
            category_path, category_title = product_taxonomy_service.get_product_category_display(
                product_data.get("category_id"),
                str(product_data.get("categorie", "") or "").strip(),
            )
            if product_data.get("title_languages", {}).get(lang, ""):
                title = product_data.get("title_languages", {}).get(lang, "")
            else:
                title = product_data.get("title", "")
            if product_data.get("title_MKTP_variants_languages", {}).get(lang, []):
                title_MKTP_variants = product_data.get("title_MKTP_variants_languages", {}).get(
                    lang, []
                )
            else:
                title_MKTP_variants = product_data.get("title_MKTP_variants", [])
            if product_data.get("desc_shopify_languages", {}).get(lang, ""):
                desc = product_data.get("desc_shopify_languages", {}).get(lang, "")
            else:
                desc = product_data.get("desc_shopify", "")
            if product_data.get("desc_html_languages", {}).get(lang, ""):
                desc_html = product_data.get("desc_html_languages", {}).get(lang, "")
            else:
                desc_html = product_data.get("desc_html", "")
            product_data["title"] = title
            product_data["title_MKTP_variants"] = title_MKTP_variants
            product_data["desc_shopify"] = desc
            product_data["desc_html"] = desc_html
            if category_path:
                product_data["categorie"] = category_path
            if category_title:
                product_data["category_title"] = category_title
            try:
                products.append(Product(**product_data))
            except Exception as product_err:
                logger.warning(
                    "Skipping invalid product %s: %s",
                    product_data.get("sku", "?"),
                    product_err,
                )

        return ProductList(products=products, total=total, page=page, per_page=limit)
    except Exception as e:
        logger.error(f"Error getting products: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve products",
        )


@router.post("/", response_model=Product)
async def create_product(
    product: ProductCreate,
    current_user: User = Depends(require_editor_or_admin),
) -> Product:
    """Create a new product."""
    try:
        product.fill_skus()
        product_id = product.sku
        if product_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Product ID is required",
            )

        product_data = {**product.model_dump()}
        product_data["title"] = product_data.get("title", "Title Placeholder " + product_id)

        if product_data.get("channels"):
            apply_channel_formula_prices(product_data)

        try:
            # Write-through: persists to Firebase, then caches only this new product (adds it to
            # the index + meta). Never invalidate before the write, and never flush the whole cache.
            success = redis_service.add_product(product_data)
            if not success:
                logger.error(f"Failed to create product {product_id}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to create product",
                )
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error creating product {product_id}: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create product",
            ) from e

        logger.info(
            f"Product created: {product_id} by user {current_user.username} {current_user.email}"
        )

        return Product(**product_data)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating product: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create product",
        )


async def _push_product_to_channel(
    product_data: dict,
    channel: dict,
    username: str | None,
    email: str | None,
) -> bool:
    return await product_workflow_service.push_product_to_channel_workflow(
        product_data,
        channel,
        username,
        email,
    )


@router.post("/{sku}/push/", response_model=ChannelsPushedResponse)
async def push_product_to_all_channels(
    sku: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> ChannelsPushedResponse:
    """Create or update a product listing on the channel (Shopify supported)."""
    channels, _ = redis_service.get_channels()
    product_data = firebase_service.get_product(sku)
    channels_succeed = []
    channels_failed = []
    for channel in channels:
        channel_name = channel.get("name", "")

        channel_product_data = product_data.get("channels", {}).get(channel_name, {})
        if not channel_product_data.get("enabled"):
            continue

        raw_provider = channel.get("provider")
        try:
            channel_provider = ChannelProvider(raw_provider) if raw_provider else None
        except ValueError:
            channel_provider = None

        if channel_provider != ChannelProvider.SHOPIFY:
            channels_failed.append(channel_name)
            continue

        pushed_status = await _push_product_to_channel(
            product_data, channel, current_user.username, current_user.email
        )
        if pushed_status:
            channels_succeed.append(channel_name)
        else:
            channels_failed.append(channel_name)

    return ChannelsPushedResponse(
        succeed_channel_names=channels_succeed, failed_channel_names=channels_failed
    )


@router.post("/{sku}/{channel_id}/push/", response_model=ShopifyProductVariant)
async def push_product_to_channel(
    sku: str,
    channel_id: str,
    body: PushChannelRequest | None = None,
    current_user: User = Depends(require_contributor_or_admin),
) -> ShopifyProductVariant:
    """Create or update a product listing on the channel (Shopify supported)."""
    channel = firebase_service.get_channel(channel_id)
    if not channel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found")
    channel_name = channel.get("name", "")

    raw_provider = channel.get("provider")
    try:
        channel_provider = ChannelProvider(raw_provider) if raw_provider else None
    except ValueError:
        channel_provider = None

    country: str = channel.get("country", "")
    channel_suffix = ChannelsService.SHOPIFY_SUFFIX_MAP.get(
        channel_name
    ) or ChannelsService.COUNTRY_LANG_MAP.get(country, "en")

    if not channel_provider or channel_provider.value not in ChannelsService.PROVIDER_SERVICE_MAP:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=f"Push to this channel is not implemented (provider={raw_provider})",
        )
    lang = ChannelsService.COUNTRY_LANG_MAP.get(country, "en")

    product_data = firebase_service.get_product(sku)
    if not product_data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    default_title = product_data.get("title", "").strip()
    title = product_data.get("title_languages", {}).get(lang) or default_title
    brand = product_data.get("brand", "")

    default_desc_html = product_data.get("desc_html", "").strip()
    desc_html = product_data.get("desc_html_languages", {}).get(lang, default_desc_html)

    if not title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Title",
        )
    channel_product_data = product_data.get("channels", {}).get(channel_name, {})
    if not channel_product_data.get("enabled"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Channel is not enabled",
        )
    channel_max_price = channel_product_data.get("max_price", "1000")

    _image_source: str
    if body and body.channel_image_urls is not None:
        channel_image_urls: list[str] | None = body.channel_image_urls
        _image_source = "body"
    else:
        _raw_channel_urls = (product_data.get("channel_images") or {}).get(channel_name, [])
        channel_image_urls = [str(u) for u in _raw_channel_urls if u] or None
        _image_source = "firebase"

    logger.info(
        "Push %s → %s: channel_image_urls=%s (source=%s)",
        sku,
        channel_name,
        channel_image_urls,
        _image_source,
    )

    raw_barcode = product_data.get("barcode", [])
    if isinstance(raw_barcode, str):
        barcode = raw_barcode
    elif isinstance(raw_barcode, list):
        barcode = ",".join(str(b) for b in raw_barcode if b is not None and str(b).strip())
    else:
        barcode = ""

    stock: int = int(product_data.get("stock") or 0)

    try:
        shopify_product = shopify_service.get_product(sku, channel_suffix, return_global_ids=True)
        if shopify_product:
            shopify_category_gid = product_workflow_service.shopify_category_gid_for_product(
                product_data
            )
            update_req = ShopifyProductUpdateRequest(
                product_id=shopify_product.product.id.split("/")[-1],
                title=title,
                status="ACTIVE",
                vendor=brand,
                description_html=desc_html,
                category=shopify_category_gid,
            )
            shopify_service.update_product(sku, update_req, channel_suffix)
            product_gid = shopify_product.product.id
            if not str(product_gid).startswith("gid://"):
                product_gid = f"gid://shopify/Product/{str(product_gid).split('/')[-1]}"
            variant_update = ShopifyProductVariantUpdate(
                id=shopify_product.id,
                price=channel_max_price,
                barcode=barcode or None,
            )
            ok = shopify_service.update_product_variant(product_gid, variant_update, channel_suffix)
            if not ok:
                raise ValueError("Shopify variant update returned user errors")
            inv_item_id = shopify_service.get_variant_inventory_item_id(
                shopify_product.id, channel_suffix
            )
            if inv_item_id:
                try:
                    shopify_service.sync_inventory_to_location(inv_item_id, stock, channel_suffix)
                except Exception as exc:
                    logger.error("Inventory sync failed for %s on %s: %s", sku, channel_suffix, exc)
            await product_workflow_service._run_shopify_metafield_and_image_sync_after_push(
                sku,
                channel_suffix,
                channel_image_urls,
                variant_context=product_workflow_service._shared_host_variant_context(
                    shopify_product, product_gid
                ),
            )
            updated = shopify_service.get_product(sku, channel_suffix)
            if not updated:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Product was updated but could not be reloaded from Shopify",
                )
            shopify_service.publish_product_in_shopify(product_gid, channel_suffix)
            logger.info(
                f"Product {sku} pushed (updated) to Shopify channel {channel_id} by "
                f"{current_user.username} {current_user.email}"
            )
            return updated

        product_create, variant_create = (
            product_workflow_service._build_shopify_create_bundle_for_push(
                sku=sku,
                product_data=product_data,
                title=title,
                vendor=brand,
                description_html=desc_html,
                status="ACTIVE",
                price=channel_max_price,
                barcode=barcode,
            )
        )
        created = shopify_service.create_product(
            product_create, variant_create, channel_suffix, stock=stock
        )
        await product_workflow_service._run_shopify_metafield_and_image_sync_after_push(
            sku, channel_suffix, channel_image_urls
        )
        final = shopify_service.get_product(sku, channel_suffix) or created
        logger.info(
            f"Product {sku} pushed (created) to Shopify channel {channel_id} by "
            f"{current_user.username} {current_user.email}"
        )
        return final
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error pushing product {sku} to channel {channel_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to push product to channel",
        )


@router.post("/{sku}/{channel_id}/push-family/")
async def push_product_as_family_to_channel(
    sku: str,
    channel_id: str,
    body: PushFamilyChannelRequest,
    current_user: User = Depends(require_contributor_or_admin),
) -> dict[str, Any]:
    """Push this product plus selected connected variants as one Shopify host product.

    Gets or creates the backing `product_families` record automatically (no dedicated
    family-management UI — the host only exists for Shopify's benefit) and pushes it via
    the same native-variant mechanism as the product family push endpoint.
    """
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

    try:
        return await product_workflow_service.push_product_as_family_to_channel_workflow(
            sku,
            body.member_skus,
            channel,
            current_user.username,
            current_user.email,
            member_image_urls=body.member_image_urls,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as e:
        logger.error(f"Error pushing product {sku} as family to channel {channel_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to push product family to channel",
        )


@router.get("/{sku}/", response_model=Product)
async def get_product(
    sku: str, lang: str = "en", current_user: User = Depends(get_current_active_user)
) -> Product:
    """Get a specific product by SKU."""
    try:
        validate_sku(sku)
        product_data = redis_service.get_product(sku)

        product_data = firebase_service.merge_attribute_values_into_product_dict(sku, product_data)
        if not product_data:
            logger.error(f"Product with SKU {sku} not found")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

        product_data = {
            **product_data,
            "title": product_data.get("title_languages", {}).get(lang, "")
            or (product_data.get("title", "")),
            "title_MKTP_variants": product_data.get("title_MKTP_variants_languages", {}).get(
                lang, []
            )
            or (product_data.get("title_MKTP_variants", []) if lang == "fr" else []),
            "desc_shopify": product_data.get("desc_shopify_languages", {}).get(lang, "")
            or (product_data.get("desc_shopify", "") if lang == "fr" else ""),
            "desc_html": product_data.get("desc_html_languages", {}).get(lang, "")
            or (product_data.get("desc_html", "") if lang == "fr" else ""),
        }
        product_data = product_taxonomy_service.normalize_product_category_fields(product_data)
        category_path, category_title = product_taxonomy_service.get_product_category_display(
            product_data.get("category_id"),
            str(product_data.get("categorie", "") or "").strip(),
        )
        if category_path:
            product_data["categorie"] = category_path
        if category_title:
            product_data["category_title"] = category_title
        product_data = image_service.normalize_product_image_fields(product_data)
        product = Product(**product_data)
        if not product.hashed_skus:
            product.hashed_skus = generate_skus(sku=sku)[1]
        product.checklist = product.validate_checklist()

        logger.info(f"Product {sku} returned to user {current_user.username} {current_user.email}")
        return product
    except Exception as e:
        logger.error(f"Error getting product {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve product",
        )


@router.get("/{sku}/shopify/", response_model=ShopifyProductVariant)
async def get_product_shopify(
    sku: str, lang: str = "en", current_user: User = Depends(get_current_active_user)
) -> ShopifyProductVariant:
    """Get a specific product by SKU from Shopify."""
    logger.info(
        f"Getting product {sku} from Shopify by user {current_user.username} {current_user.email}"
    )
    try:
        product = shopify_service.get_product(sku, lang)
    except Exception as e:
        logger.error(f"Error getting product {sku} from Shopify: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Shopify store is not configured for {lang}",
        )
    if not product:
        logger.error(f"Product with SKU {sku} not found in Shopify")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return product


@router.get("/vat-rate/{category_id}/{country}/", response_model=float)
async def get_vat_rate_by_category_and_country(
    category_id: str,
    country: str,
    current_user: User = Depends(get_current_active_user),
) -> float:
    """Get the VAT rate for a category and country."""
    try:
        vat = get_vat_rate(category_id, country)
        return vat
    except Exception as e:
        logger.error(
            f"Error getting VAT rate for category {category_id} and country {country}: {e}"
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get VAT rate",
        )


@router.put("/{sku}/", response_model=Product)
async def update_product(
    sku: str,
    product_update: ProductUpdate,
    current_user: User = Depends(require_contributor_or_admin),
) -> Product:
    """Update a product."""
    try:
        validate_sku(sku)
        product_data = firebase_service.get_product(sku)
        if not product_data:
            logger.error(f"Product with SKU {sku} not found")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
        if not product_data.get("hashed_skus"):
            product_data["hashed_skus"] = generate_skus(sku=sku)[1]
        elif len(product_data.get("hashed_skus", [])) != 2:
            product_data["hashed_skus"] = generate_skus(sku=sku)[1]
        elif any(len(hashed_sku) != 12 for hashed_sku in product_data.get("hashed_skus", [])):
            product_data["hashed_skus"] = generate_skus(sku=sku)[1]
        product_update.checklist = product_update.validate_checklist()
        update_data = product_update.model_dump(exclude_unset=True)

        if "product_variants" in update_data:
            variants = update_data.get("product_variants") or []
            update_data["variant_sku_index"] = [
                str(item["sku"]) for item in variants if item.get("sku")
            ]
            update_data["variant_barcode_index"] = [
                str(item["barcode"]) for item in variants if item.get("barcode")
            ]

        # Partial updates that only touch localized copy must not persist checklist
        # derived from an incomplete ProductUpdate body (would clear auto flags).
        _localized_only_keys = {
            "lang",
            "title",
            "desc_shopify",
            "desc_html",
            "title_MKTP_variants",
            "checklist",
        }
        if set(update_data.keys()) <= _localized_only_keys:
            update_data.pop("checklist", None)

        previous_category_id = str(product_data.get("category_id") or "").strip()
        effective_category_id = str(
            update_data.get("category_id", product_data.get("category_id") or "") or ""
        ).strip()
        category_changed = (
            "category_id" in update_data and effective_category_id != previous_category_id
        )
        metafields_in_request = "metafields" in update_data
        previous_ecommerce_images = list(product_data.get("ecommerce_images") or [])
        ecommerce_images_in_request = "ecommerce_images" in update_data
        previous_pa = str(product_data.get("pa") or "").strip()

        incoming_mf: dict[str, Any] = {}
        if metafields_in_request and update_data.get("metafields") is not None:
            raw_m = update_data.get("metafields") or {}
            if isinstance(raw_m, dict):
                incoming_mf.update({str(k): v for k, v in raw_m.items()})
        if (
            metafields_in_request and update_data.get("metafields") is not None
        ) or category_changed:
            try:
                update_data["metafields"] = (
                    product_workflow_service.metafields_for_product_category(
                        product_data=product_data,
                        category_id=effective_category_id,
                        incoming_metafields=incoming_mf,
                    )
                )
            except ValueError as validation_error:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(validation_error),
                ) from validation_error

        update_data.update(
            {
                "desc_shopify_languages": {
                    update_data.get("lang", "en"): update_data.get("desc_shopify", "")
                },
                "desc_html_languages": {
                    update_data.get("lang", "en"): update_data.get("desc_html", "")
                },
                "title_languages": {update_data.get("lang", "en"): update_data.get("title", "")},
                "title_MKTP_variants_languages": {
                    update_data.get("lang", "en"): update_data.get("title_MKTP_variants", [])
                },
            }
        )
        if (
            not update_data.get("ecommerce_images")
            and not product_data.get("ecommerce_images")
            and update_data.get("picture_url")
        ):
            update_data["ecommerce_images"] = [
                {"url": update_data.get("picture_url"), "alt_text": None}
            ]
            ecommerce_images_in_request = True
        if ecommerce_images_in_request:
            update_data["ecommerce_images"] = (
                product_workflow_service.merge_ecommerce_image_sync_metadata(
                    update_data.get("ecommerce_images") or [],
                    previous_ecommerce_images,
                )
            )
        for field, value in update_data.items():
            old_value = product_data.get(field, None)
            if (
                old_value
                and isinstance(old_value, dict)
                and isinstance(value, dict)
                and field != "metafields"
            ):
                old_value.update(value)
                product_data[field] = old_value
            else:
                product_data[field] = value

        new_pa = str(product_data.get("pa") or "").strip()
        if new_pa and not previous_pa:
            apply_channel_formula_prices(product_data)

        result = await redis_service.update_product(sku, product_data)
        if not result.get("success"):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update product in primary database",
            )
        if result.get("cache_degraded"):
            logger.warning(f"Redis projection degraded after updating product {sku}")

        logger.info(f"Product updated: {sku} by user {current_user.username} {current_user.email}")

        product_data = firebase_service.merge_attribute_values_into_product_dict(sku, product_data)
        return Product(**product_data)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating product {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update product",
        )


@router.delete("/{sku}/")
async def delete_product(
    sku: str, current_user: User = Depends(get_current_super_admin_user)
) -> MessageResponse:
    """Delete a product."""
    try:
        logger.info(f"Deleting product {sku} by user: {current_user.email} {current_user.username}")
        validate_sku(sku)
        supported_languages, _, _ = get_supported_languages()
        additional_prefixes = list(ChannelsService.SHOPIFY_SUFFIX_MAP.values())
        for lang in supported_languages + additional_prefixes:
            try:
                success = shopify_service.delete_product(sku, lang)
                if not success:
                    logger.error(f"Failed to delete product {sku} in Shopify store {lang}")
            except Exception as shopify_error:
                logger.warning(
                    f"Failed to delete product {sku} in Shopify store {lang}: {shopify_error}"
                )

        result = await redis_service.delete_product(sku)
        if not result.get("success"):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to delete product from primary database",
            )
        if result.get("cache_degraded"):
            logger.warning(f"Redis projection degraded after deleting product {sku}")

        ai_image_batch_service.delete_jobs_for_product(sku)
        logger.info(f"Product deleted: {sku} by user: {current_user.email} {current_user.username}")

        return MessageResponse(message="Product deleted successfully")
    except HTTPException:
        raise
    except Exception as e:
        redis_service.invalidate_products_cache()
        logger.error(f"Error deleting product {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete product",
        )


@router.get("/search/barcode/{barcode}/", response_model=BarcodeSearchResponse)
async def search_by_barcode(
    barcode: str, current_user: User = Depends(get_current_active_user)
) -> BarcodeSearchResponse:
    """Search products by barcode."""
    try:
        results = firebase_service.search_by_barcode(barcode)
        if not results:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No products found with barcode: {barcode}",
            )

        products = [Product(**product_data) for product_data in results.values()]

        return BarcodeSearchResponse(products=products, count=len(products), barcode=barcode)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error searching by barcode {barcode}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to search products by barcode",
        )


@router.post("/{sku}/enhance-description/", response_model=ProductEnhancementResponse)
async def enhance_product_description(
    sku: str,
    lang: str = "en",
    enhancement_type: Literal["plain_text", "html"] = "plain_text",
    current_user: User = Depends(require_contributor_or_admin),
) -> ProductEnhancementResponse:
    """Enhance product description based on product details."""
    try:
        validate_sku(sku)
        product_data = firebase_service.get_product(sku)
        if not product_data:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
        current_description = (
            product_data.get("desc_shopify_languages", {}).get(lang, "")
            if enhancement_type == "plain_text"
            else product_data.get("desc_html_languages", {}).get(lang, "")
        )

        product_title = product_data.get("title_languages", {}).get(lang, "")
        product_brand = product_data.get("brand", "")
        product_category = product_data.get("categorie", "")

        ai_result = ai_service.enhance_product_description(
            title=product_title,
            brand=product_brand,
            current_description=current_description,
            category=product_category,
            lang=lang,
            enhancement_type=enhancement_type,
        )

        logger.info(
            f"Description enhancement requested for product: {sku} by user: {current_user.username}"
        )

        return ProductEnhancementResponse(
            sku=sku,
            original_description=current_description,
            enhanced_description=ai_result.get("enhanced_description", current_description),
            key_features=ai_result.get("key_features", []),
            marketing_highlights=ai_result.get("marketing_highlights", []),
            improvements_made=ai_result.get("improvements_made", []),
            enhancement_successful=ai_result.get("success", False),
            enhancement_applied=ai_result.get("success", False),
            error=(ai_result.get("error") if not ai_result.get("success", False) else None),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error enhancing description for product {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to enhance product description",
        )


@router.post("/{sku}/translate/", response_model=ProductTranslationResponse)
async def translate_product(
    sku: str,
    target_lang: str,
    source_lang: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> ProductTranslationResponse:
    """Translate product details based on original language."""
    try:
        validate_sku(sku)
        product_data = firebase_service.get_product(sku)
        if not product_data:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
        original_description = product_data.get("desc_shopify_languages", {}).get(
            source_lang, ""
        ) or product_data.get("desc_shopify", "")
        original_description_html = product_data.get("desc_html_languages", {}).get(
            source_lang, ""
        ) or product_data.get("desc_html", "")
        original_title = product_data.get("title_languages", {}).get(
            source_lang, ""
        ) or product_data.get("title", "")
        original_title_MKTP_variants = product_data.get("title_MKTP_variants_languages", {}).get(
            source_lang, ""
        ) or product_data.get("title_MKTP_variants", [])

        ai_result = ai_service.translate_product(
            product=product_data, source_lang=source_lang, target_lang=target_lang
        )

        logger.info(
            f"Product translation requested for product: {sku} by user: {current_user.username}"
        )

        return ProductTranslationResponse(
            sku=sku,
            translated_title=ai_result.get("translated_title", original_title),
            translated_title_MKTP_variants=ai_result.get(
                "translated_title_MKTP_variants", original_title_MKTP_variants
            ),
            translated_shopify_description=ai_result.get(
                "translated_shopify_description", original_description
            ),
            translated_html_description=ai_result.get(
                "translated_html_description", original_description_html
            ),
        )
    except Exception as e:
        logger.error(f"Error translating product {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to translate product",
        )


@router.get("/dashboard", response_model=ProductDashboardResponse)
async def products_dashboard(
    current_user: User = Depends(get_current_active_user),
) -> ProductDashboardResponse:
    """Get products dashboard."""
    try:
        results = redis_service.get_dashboard()
        if not results:
            logger.error("No products found")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No products found")

        logger.info(
            f"Products dashboard returned to user {current_user.username} {current_user.email}"
        )
        return ProductDashboardResponse(
            total=results.get("total", 0),
            low_stock=results.get("low_stock", 0),
            out_of_stock=results.get("out_of_stock", 0),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting products dashboard: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get products dashboard",
        )


@router.post("/translate", response_model=TranslationTaskResponse)
async def translate_products(
    count: int,
    target_lang: str,
    source_lang: str,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_contributor_or_admin),
) -> TranslationTaskResponse:
    """Translate product details based on original language in background."""
    try:
        _, supported_languages, _ = get_supported_languages()
        if target_lang not in supported_languages:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid language. Supported: {', '.join(supported_languages.keys())}",
            )

        lang_name = supported_languages[target_lang]

        task_id = str(uuid.uuid4())

        background_tasks.add_task(
            product_workflow_service.translate_products_background,
            task_id=task_id,
            count=count,
            target_lang=target_lang,
            source_lang=source_lang,
            username=current_user.username,
            language_names=supported_languages,
        )

        logger.info(
            f"Returning immediate response for translation task: {count} products to "
            f"{lang_name} (Task ID: {task_id})"
        )

        return TranslationTaskResponse(
            message=(
                f"Translation task started. {count} products will be translated to "
                f"{lang_name} in the background."
            ),
            status="queued",
            task_id=task_id,
            task_details={
                "count": count,
                "target_language": lang_name,
                "source_language": source_lang,
                "initiated_by": current_user.username,
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error starting translation task: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to start translation task",
        )


@router.get("/translate/{task_id}", response_model=TranslationStatusResponse)
async def get_translation_status(
    task_id: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> TranslationStatusResponse:
    """Get the status of a translation task."""
    try:
        task_info = product_workflow_service.get_translation_task(task_id)
        if not task_info:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Translation task {task_id} not found",
            )

        return TranslationStatusResponse(
            task_id=task_id,
            status=task_info["status"],
            progress=task_info["progress"],
            message=task_info["message"],
            details={
                "total_products": task_info["total"],
                "completed": task_info["completed"],
                "failed": task_info["failed"],
                "target_language": task_info["target_lang"],
                "source_language": task_info["source_lang"],
                "initiated_by": task_info["username"],
                "started_at": task_info["started_at"],
                "completed_at": task_info.get("completed_at"),
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting translation status for task {task_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get translation status",
        )


@router.put("/{sku}/barcodes/", response_model=BarcodeUpdateResponse)
async def update_product_barcodes(
    sku: str,
    barcode_data: dict,
    current_user: User = Depends(require_contributor_or_admin),
) -> BarcodeUpdateResponse:
    """Update product barcodes."""
    try:
        validate_sku(sku)
        if "barcodes" not in barcode_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="barcodes field is required",
            )

        barcodes = barcode_data["barcodes"]
        if not isinstance(barcodes, list):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="barcodes must be a list",
            )

        for barcode in barcodes:
            if not isinstance(barcode, str) or not barcode.strip():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="All barcodes must be non-empty strings",
                )

        product_data = firebase_service.get_product(sku)
        if not product_data:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

        for barcode in barcodes:
            barcode_check = firebase_service.search_by_barcode(barcode)
            if barcode_check:
                for existing_sku, existing_product in barcode_check.items():
                    if existing_sku != sku:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail=f"Barcode {barcode} already exists on product {existing_sku}",
                        )

        update_data = {
            "barcode": barcodes,
            "datacha": {
                "barcodes": datetime.now().isoformat(),
                "updated_by": current_user.username,
            },
        }

        success = firebase_service.update_product(sku, update_data)

        if not success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update product barcodes",
            )

        logger.info(f"Product barcodes updated for {sku} by user: {current_user.username}")

        return BarcodeUpdateResponse(
            sku=sku,
            barcodes=barcodes,
            message="Barcodes updated successfully",
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating barcodes for product {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update product barcodes",
        )


@router.post("/{sku}/bind-category", response_model=CategoryBindResponse)
async def bind_product_category(
    sku: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> CategoryBindResponse:
    """
    Bind category to a product using AI and the Product Manager taxonomy.
    The AI will search the taxonomy based on the product description.
    """
    try:
        validate_sku(sku)
        logger.info(
            f"Binding product {sku} category by user {current_user.username} {current_user.email}"
        )
        product_data = firebase_service.get_product(sku)
        if not product_data:
            logger.error(f"Product with SKU {sku} not found")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

        search_text = json.dumps(
            {
                "description": product_data.get("desc_shopify", ""),
                "title": product_data.get("title", ""),
                "title_MKTP_variants": product_data.get("title_MKTP_variants", []),
                "brand": product_data.get("brand", ""),
            }
        )

        category_result = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: ai_service.find_taxonomy_category(
                search_text,
                product_taxonomy_service.google_taxonomy,
            ),
        )

        if not category_result or not category_result.get("category_id"):
            logger.error(f"No matching category found in taxonomy for product {sku} by ai.")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No matching category found in taxonomy",
            )

        category_id = category_result["category_id"]
        category_path, category_title = product_taxonomy_service.get_product_category_display(
            category_id,
            category_result["category_path"],
        )

        success = product_workflow_service.apply_category_to_product(
            sku,
            product_data,
            category_id,
            category_path,
            category_title,
            timestamp_key="category_bound",
            updated_by=current_user.username,
        )

        if not success:
            logger.error(f"Failed to bind category to product {sku}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to bind category to product",
            )

        logger.info(
            f"Category bound to product {sku}: {category_id} - {category_path}\
                by user {current_user.username} {current_user.email}"
        )

        return CategoryBindResponse(
            sku=sku,
            category_id=category_id,
            category_path=category_path,
            message="Category bound successfully",
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error binding category to product {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to bind category to product: {str(e)}",
        )


@router.get("/taxonomy/validate/{category_id}", response_model=CategoryValidationResponse)
async def validate_category_id(
    category_id: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> CategoryValidationResponse:
    """
    Validate a taxonomy category ID against the runtime taxonomy.
    """
    try:
        if category_id in product_taxonomy_service.google_taxonomy_full:
            category_path, _ = product_taxonomy_service.get_product_category_display(
                category_id,
                product_taxonomy_service.google_taxonomy_full[category_id],
            )
            return CategoryValidationResponse(
                valid=True,
                category_id=category_id,
                category_path=category_path,
            )
        else:
            return CategoryValidationResponse(
                valid=False,
                category_id=category_id,
                message="Category ID not found in taxonomy",
            )

    except Exception as e:
        logger.error(f"Error validating category ID {category_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to validate category ID",
        )


@router.put("/{sku}/category", response_model=CategoryBindResponse)
async def update_product_category_manual(
    sku: str,
    data: dict,
    current_user: User = Depends(require_contributor_or_admin),
) -> CategoryBindResponse:
    """
    Manually update product category by ID.
    Validates the category ID against the runtime taxonomy.
    """
    try:
        validate_sku(sku)
        logger.info(
            f"Updating product category for {sku} by user "
            f"{current_user.username} {current_user.email}"
        )
        product_data = firebase_service.get_product(sku)
        if not product_data:
            logger.error(f"Product with SKU {sku} not found")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

        category_id = data.get("category_id", "").strip()
        if not category_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Category ID is required",
            )

        if category_id not in product_taxonomy_service.google_taxonomy_full:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid category ID. Category not found in taxonomy",
            )

        category_path, category_title = product_taxonomy_service.get_product_category_display(
            category_id,
            product_taxonomy_service.google_taxonomy_full[category_id],
        )

        success = product_workflow_service.apply_category_to_product(
            sku,
            product_data,
            category_id,
            category_path,
            category_title,
            timestamp_key="category_manual_update",
            updated_by=current_user.username,
        )

        if not success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update product category",
            )

        logger.info(
            f"Category manually updated for product {sku}: {category_id} - {category_path} "
            f"by user {current_user.username} {current_user.email}"
        )

        return CategoryBindResponse(
            sku=sku,
            category_id=category_id,
            category_path=category_path,
            message="Category updated successfully",
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating category for product {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update product category",
        )


@router.get(
    "/search/barcode/{barcode}/duplicate-check", response_model=BarcodeDuplicateCheckResponse
)
async def check_barcode_duplicate(
    barcode: str,
    current_user: User = Depends(require_contributor_or_admin),
) -> BarcodeDuplicateCheckResponse:
    """Check if a barcode exists in other products."""
    try:
        results = firebase_service.search_by_barcode(barcode)

        if not results:
            return BarcodeDuplicateCheckResponse(
                barcode=barcode,
                exists=False,
                message="Barcode is available",
            )

        first_product_sku = list(results.keys())[0]

        return BarcodeDuplicateCheckResponse(
            barcode=barcode,
            exists=True,
            product_sku=first_product_sku,
            message=f"Barcode exists on product {first_product_sku}",
        )

    except Exception as e:
        logger.error(f"Error checking barcode duplicate {barcode}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to check barcode duplicate",
        )


@router.get("/categories", response_model=CategoriesResponse)
async def get_categories(
    current_user: User = Depends(get_current_active_user),
) -> CategoriesResponse:
    """
    Return all unique (non-null) categories used by products.
    Returns list of dicts: {category_id, category_path}.
    Uses streaming to handle large datasets efficiently.
    """
    try:
        logger.info(
            f"Fetching used categories by user {current_user.username} {current_user.email}"
        )
        result = await run_in_threadpool(product_workflow_service.get_all_used_categories)
        return CategoriesResponse(categories=result, total_categories=len(result))

    except Exception as e:
        logger.error(f"Error fetching used categories: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch used categories",
        )


@router.get("/taxonomy/options", response_model=CategoriesResponse)
async def get_product_taxonomy_options(
    current_user: User = Depends(get_current_active_user),
) -> CategoriesResponse:
    """
    Return Shopify-facing taxonomy options for product category assignment UI.
    """
    try:
        logger.info(
            f"Fetching product taxonomy options by user "
            f"{current_user.username} {current_user.email}"
        )
        categories = product_taxonomy_service.get_product_taxonomy_options()
        return CategoriesResponse(categories=categories, total_categories=len(categories))
    except Exception as e:
        logger.error(f"Error fetching product taxonomy options: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch product taxonomy options",
        )


@router.post("/{sku}/images/primary/upload/", response_model=ImageUploadResponse)
async def upload_product_primary_image(
    sku: str,
    image_data: ImageUploadRequest,
    current_user: User = Depends(require_contributor_or_admin),
) -> ImageUploadResponse:
    """
    Upload primary product image to Firebase Storage.
    Accepts a single base64-encoded image and uploads it to Firebase Storage.
    """
    try:
        validate_sku(sku)

        content_type, decoded_bytes = validate_base64_image(image_data.image)

        validate_image_dimensions(decoded_bytes)

        extension = get_file_extension_from_content_type(content_type)
        timestamp = int(datetime.now(UTC).timestamp() * 1000)
        filename = f"products/{sku}/images/primary_{timestamp}.{extension}"

        product_images_bucket = AppConfig.PRODUCT_IMAGES_BUCKET
        uploaded_url = firebase_manager.upload_file_from_base64(
            image_data.image, filename, content_type, bucket_name=product_images_bucket
        )

        if not uploaded_url:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to upload primary image",
            )

        logger.info(f"Uploaded primary image for product {sku} by user: {current_user.username}")

        return ImageUploadResponse(
            sku=sku,
            uploaded_url=uploaded_url,
            message="Successfully uploaded primary image",
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading primary image for product {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload primary image",
        )


@router.post("/{sku}/images/gallery/upload/", response_model=ImageUploadResponse)
async def upload_product_gallery_images(
    sku: str,
    image_data: ImageGalleryUploadRequest,
    current_user: User = Depends(require_contributor_or_admin),
) -> ImageUploadResponse:
    """
    Upload gallery product images (Google) to Firebase Storage.
    Accepts base64-encoded images and uploads them to Firebase Storage.
    """
    try:
        validate_sku(sku)
        logger.info(
            f"Uploading gallery images for product {sku} by user "
            f"{current_user.username} {current_user.email}"
        )
        uploaded_urls = []
        product_images_bucket = AppConfig.PRODUCT_IMAGES_BUCKET

        for idx, base64_image in enumerate(image_data.images):
            try:
                content_type, decoded_bytes = validate_base64_image(base64_image)
                validate_image_dimensions(decoded_bytes)

                extension = get_file_extension_from_content_type(content_type)
                timestamp = int(datetime.now(UTC).timestamp() * 1000)
                filename = f"products/{sku}/images/gallery_{timestamp}_{idx}.{extension}"

                image_url = firebase_manager.upload_file_from_base64(
                    base64_image,
                    filename,
                    content_type,
                    bucket_name=product_images_bucket,
                )

                if image_url:
                    uploaded_urls.append(image_url)
                else:
                    logger.warning(f"Failed to upload gallery image {idx} for product {sku}")

            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error uploading gallery image {idx} for product {sku}: {e}")
                continue

        if not uploaded_urls:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to upload any gallery images. Please check image formats and sizes.",
            )

        logger.info(
            f"Uploaded {len(uploaded_urls)}/{len(image_data.images)} gallery image(s) for "
            f"product {sku} by user {current_user.username} {current_user.email}"
        )

        return ImageUploadResponse(
            sku=sku,
            uploaded_urls=uploaded_urls,
            uploaded_count=len(uploaded_urls),
            total_count=len(image_data.images),
            message=(
                f"Successfully uploaded {len(uploaded_urls)}/{len(image_data.images)} "
                "gallery image(s)"
            ),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading gallery images for product {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload gallery images",
        )


@router.delete("/{sku}/images/", response_model=ImageDeleteResponse)
async def delete_product_images(
    sku: str,
    image_data: ImageDeleteRequest,
    current_user: User = Depends(require_contributor_or_admin),
) -> ImageDeleteResponse:
    """
    Delete product images from Firebase Storage.
    """
    try:
        validate_sku(sku)
        logger.info(
            f"Deleting images for product {sku} by user "
            f"{current_user.username} {current_user.email}"
        )
        product_workflow_service.delete_product_images(image_data.image_urls)

        logger.info(
            f"Deleted {len(image_data.image_urls)} image(s) for product {sku} by user "
            f"{current_user.username} {current_user.email}"
        )

        return ImageDeleteResponse(
            sku=sku,
            deleted_count=len(image_data.image_urls),
            message=f"Successfully deleted {len(image_data.image_urls)} image(s)",
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting images for product {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete product images",
        )


@router.post(
    "/{sku}/certificates/upload/",
    response_model=ProductCertificateUploadResponse,
)
async def upload_product_certificates(
    sku: str,
    certificate_data: ProductCertificateUploadRequest,
    current_user: User = Depends(require_contributor_or_admin),
) -> ProductCertificateUploadResponse:
    """Upload product certificates to Firebase Storage."""
    try:
        validate_sku(sku)
        uploaded_files = []
        certificates_bucket = AppConfig.CERTIFICATES_BUCKET

        logger.info(
            f"Uploading certificates for product {sku} by user "
            f"{current_user.username} {current_user.email}"
        )

        for idx, file_item in enumerate(certificate_data.files):
            product_file_service.validate_certificate_content_type(file_item.content_type)
            product_file_service.validate_base64_file(file_item.file_data)

            safe_name = product_file_service.sanitize_file_name(file_item.filename)
            extension = product_file_service.get_file_extension(file_item.content_type, safe_name)
            file_stem, _ = os.path.splitext(safe_name)
            timestamp = int(datetime.now(UTC).timestamp() * 1000)
            storage_name = f"{sku}/{file_stem}_{timestamp}_{idx}.{extension}"

            uploaded_url = firebase_manager.upload_file_from_base64(
                file_item.file_data,
                storage_name,
                file_item.content_type,
                bucket_name=certificates_bucket,
            )
            if not uploaded_url:
                logger.warning(f"Failed to upload certificate {safe_name} for product {sku}")
                continue

            uploaded_files.append(
                ProductCertificate(
                    name=file_item.display_name or safe_name,
                    url=uploaded_url,
                    content_type=file_item.content_type,
                )
            )

        if not uploaded_files:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to upload any certificate files",
            )

        logger.info(
            f"Uploaded {len(uploaded_files)}/{len(certificate_data.files)} certificate file(s) "
            f"for product {sku} by user {current_user.username} {current_user.email}"
        )

        return ProductCertificateUploadResponse(
            sku=sku,
            uploaded_files=uploaded_files,
            uploaded_count=len(uploaded_files),
            total_count=len(certificate_data.files),
            message=(
                f"Successfully uploaded {len(uploaded_files)}/"
                f"{len(certificate_data.files)} certificate file(s)"
            ),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading certificates for product {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload product certificates",
        )


@router.delete(
    "/{sku}/certificates/",
    response_model=ProductCertificateDeleteResponse,
)
async def delete_product_certificates(
    sku: str,
    certificate_data: ProductCertificateDeleteRequest,
    current_user: User = Depends(require_contributor_or_admin),
) -> ProductCertificateDeleteResponse:
    """Delete product certificates from Firebase Storage."""
    try:
        validate_sku(sku)
        logger.info(
            f"Deleting certificates for product {sku} by user "
            f"{current_user.username} {current_user.email}"
        )

        product_file_service.delete_files_by_url(certificate_data.file_urls)

        return ProductCertificateDeleteResponse(
            sku=sku,
            deleted_count=len(certificate_data.file_urls),
            message=(f"Successfully deleted {len(certificate_data.file_urls)} certificate file(s)"),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting certificates for product {sku}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete product certificates",
        )
