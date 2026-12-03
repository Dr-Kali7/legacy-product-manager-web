"""
Product workflow service for non-routing product operations.
"""

import os
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
from fastapi.concurrency import run_in_threadpool

from models.product import (
    ShopifyMetafieldCreate,
    ShopifyProductCreate,
    ShopifyProductCreateOption,
    ShopifyProductUpdateRequest,
    ShopifyProductVariant,
    ShopifyProductVariantCreate,
    ShopifyProductVariantUpdate,
)
from services.ai_service import ai_service
from services.channels_service import ChannelsService
from services.firebase_manager import FirebaseManager
from services.firebase_service import FirebaseService
from services.product_channel_price_service import apply_channel_formula_prices
from services.product_family_service import product_family_service
from services.product_metafields_service import product_metafields_service
from services.redis_service import RedisService
from services.shopify_category_mapping_service import shopify_category_mapping_service
from services.shopify_service import ShopifyService
from utils.logging_config import get_logger

logger = get_logger(__name__)


class ProductWorkflowService:
    """Service layer for product workflows used by API routes."""

    def __init__(self) -> None:
        self.firebase_service = FirebaseService()
        self.firebase_manager = FirebaseManager()
        self.redis_service = RedisService()
        self.shopify_service = ShopifyService()
        self.translation_tasks: dict[str, dict[str, Any]] = {}

    def _get_configured_shopify_languages(self, languages: list[str]) -> list[str]:
        """Return only languages that have Shopify store + token configured."""
        configured_languages: list[str] = []
        for lang in languages:
            suffix = lang.upper()
            has_store = bool(os.getenv(f"SHOPIFY_STORE_{suffix}", "").strip())
            if has_store:
                configured_languages.append(lang)
        return configured_languages

    def delete_product_images(self, image_urls: list[str]) -> None:
        """Delete product images from Firebase Storage."""
        try:
            for image_url in image_urls:
                if image_url:
                    self.firebase_manager.delete_file_by_url(image_url)
        except Exception as e:
            logger.error(f"Error deleting product images: {e}")

    @staticmethod
    def category_metafield_default_value(definition: Any) -> str:
        """Extract the product default value from a category metafield definition."""
        if isinstance(definition, dict):
            return str(definition.get("default_value", definition.get("value", "")) or "")
        return str(definition or "")

    def metafields_for_product_category(
        self,
        product_data: dict[str, Any],
        category_id: str | None,
        incoming_metafields: dict[str, Any] | None = None,
    ) -> dict[str, str]:
        """Rebuild product metafields for the assigned category."""
        normalized_category_id = str(category_id or "").strip()
        if not normalized_category_id or normalized_category_id == "0":
            return {}

        category = self.firebase_service.get_category(normalized_category_id)
        raw_cat_mf = category.get("metafields") if isinstance(category, dict) else None
        category_metafields: dict[str, Any] = {}
        if isinstance(raw_cat_mf, list):
            for mid in raw_cat_mf:
                kid = str(mid).strip()
                if not kid:
                    continue
                doc = self.firebase_service.get_metafield(kid)
                if doc:
                    category_metafields[kid] = doc
        elif isinstance(raw_cat_mf, dict) and raw_cat_mf:
            category_metafields = dict(raw_cat_mf)
        if not category_metafields:
            return {}

        current_metafields = product_data.get("metafields")
        if not isinstance(current_metafields, dict):
            current_metafields = {}

        allowed_keys = {str(key) for key in category_metafields.keys()}
        candidate_metafields = {
            str(key): value for key, value in current_metafields.items() if str(key) in allowed_keys
        }
        for key, definition in category_metafields.items():
            normalized_key = str(key)
            if normalized_key not in candidate_metafields:
                candidate_metafields[normalized_key] = self.category_metafield_default_value(
                    definition
                )

        if incoming_metafields:
            candidate_metafields.update(
                {
                    str(key): value
                    for key, value in incoming_metafields.items()
                    if str(key) in allowed_keys
                }
            )

        validation_product = dict(product_data)
        validation_product["category_id"] = normalized_category_id
        return product_metafields_service.normalize_for_product_update(
            product_data=validation_product,
            incoming_metafields=candidate_metafields,
        )

    @staticmethod
    def normalize_ecommerce_image_entry(image: Any) -> dict[str, Any] | None:
        """Normalize one ecommerce image entry while preserving Shopify sync metadata."""
        if isinstance(image, str):
            image_url = image.strip()
            return {"url": image_url, "alt_text": None} if image_url else None
        if isinstance(image, dict):
            image_url = str(image.get("url") or "").strip()
            if not image_url:
                return None
            media_ids = image.get("shopify_media_ids")
            image_urls = image.get("shopify_image_urls")
            return {
                "url": image_url,
                "alt_text": image.get("alt_text"),
                "shopify_media_ids": dict(media_ids) if isinstance(media_ids, dict) else {},
                "shopify_image_urls": dict(image_urls) if isinstance(image_urls, dict) else {},
            }
        return None

    def merge_ecommerce_image_sync_metadata(
        self,
        incoming_images: Any,
        existing_images: Any,
    ) -> list[dict[str, Any]]:
        """Preserve Shopify media IDs when clients submit Firebase URL + alt only."""
        existing_by_url: dict[str, dict[str, Any]] = {}
        if isinstance(existing_images, list):
            for existing_image in existing_images:
                existing_entry = self.normalize_ecommerce_image_entry(existing_image)
                if existing_entry:
                    existing_by_url[existing_entry["url"]] = existing_entry

        merged_images: list[dict[str, Any]] = []
        if not isinstance(incoming_images, list):
            return merged_images

        for incoming_image in incoming_images:
            incoming_entry = self.normalize_ecommerce_image_entry(incoming_image)
            if not incoming_entry:
                continue
            existing_entry = existing_by_url.get(incoming_entry["url"]) or {}
            if not incoming_entry.get("shopify_media_ids"):
                incoming_entry["shopify_media_ids"] = dict(
                    existing_entry.get("shopify_media_ids") or {}
                )
            if not incoming_entry.get("shopify_image_urls"):
                incoming_entry["shopify_image_urls"] = dict(
                    existing_entry.get("shopify_image_urls") or {}
                )
            merged_images.append(incoming_entry)

        return merged_images

    def sync_product_eav_to_shopify_best_effort(
        self,
        sku: str,
        product_data: dict[str, Any],
        context: str,
        lang: str,
    ) -> None:
        """Sync product category attributes to Shopify without rolling back PIM writes."""
        try:
            sync_result = self.sync_product_metafields_to_shopify(
                sku=sku,
                product_data=product_data,
                lang=lang,
            )
            logger.info(
                f"Product {sku} Shopify EAV sync after {context}: {sync_result.get('message')}"
            )
        except Exception as sync_error:
            logger.warning(
                f"Product {sku} updated, but Shopify EAV sync failed after {context}: {sync_error}"
            )

    def sync_product_ecommerce_images_to_shopify_best_effort(
        self,
        sku: str,
        product_data: dict[str, Any],
        previous_ecommerce_images: list[Any],
        lang: str,
        channel_image_urls: list[str] | None = None,
    ) -> None:
        """Mirror PIM ecommerce images to Shopify media for one store language.

        Call only after a **channel push** (or equivalent) when the SKU already exists as a
        Shopify product in that language store. Not used on generic product PUT; avoids
        duplicate media by resolving the real product ID and deduping URLs.
        """
        try:
            shopify_variant = self.shopify_service.get_product(sku, lang, return_global_ids=True)
            if not shopify_variant or not shopify_variant.product:
                logger.info(
                    "Skipping Shopify ecommerce image sync for sku=%s lang=%s: no Shopify product",
                    sku,
                    lang,
                )
                return

            product_id = shopify_variant.product.id
            raw_images = list(product_data.get("ecommerce_images") or [])
            if not raw_images:
                raw_images = [
                    {"url": u, "alt_text": None}
                    for u in (product_data.get("all_images") or [])
                    if isinstance(u, str) and u.strip()
                ]
            seen_urls: set[str] = set()
            deduped_images: list[dict[str, Any]] = []
            for image in raw_images:
                entry = self.normalize_ecommerce_image_entry(image)
                if not entry:
                    continue
                url = str(entry.get("url") or "").strip()
                if not url or url in seen_urls:
                    continue
                seen_urls.add(url)
                deduped_images.append(entry)

            filter_set: set[str] | None = None
            if channel_image_urls is not None:
                filter_set = {u.strip() for u in channel_image_urls if u and u.strip()}

            logger.info(
                "Product %s image sync: %d ecommerce_images in Firebase, filter_set=%s",
                sku,
                len(deduped_images),
                filter_set,
            )

            if filter_set is not None:
                images_to_sync = [
                    e for e in deduped_images if str(e.get("url") or "").strip() in filter_set
                ]
                logger.info(
                    "Product %s channel filter matched %d/%d images",
                    sku,
                    len(images_to_sync),
                    len(deduped_images),
                )
                if not images_to_sync and filter_set:
                    logger.warning(
                        "Product %s channel_images filter matched nothing — skipping image sync.",
                        sku,
                    )
                    return
                previous_images_for_sync = previous_ecommerce_images
            else:
                images_to_sync = deduped_images
                if not images_to_sync:
                    logger.info("Product %s has no ecommerce images — skipping image sync.", sku)
                    return
                previous_images_for_sync = previous_ecommerce_images

            synced_images = self.shopify_service.sync_product_ecommerce_images(
                product_id,
                images_to_sync,
                previous_images_for_sync,
                lang,
            )
            logger.info(
                "Product %s ecommerce images synced to Shopify (lang=%s, images=%s/%s)",
                sku,
                lang,
                len(synced_images),
                len(deduped_images),
            )

            if filter_set is not None:
                synced_by_url = {
                    str(img.get("url") or "").strip(): img
                    for img in synced_images
                    if img.get("url")
                }
                lang_key = str(lang).lower()
                merged_images_list: list[dict[str, Any]] = []
                for e in deduped_images:
                    url = str(e.get("url") or "").strip()
                    if url in synced_by_url:
                        merged_images_list.append(synced_by_url[url])
                    else:
                        entry = dict(e)
                        media_ids = dict(entry.get("shopify_media_ids") or {})
                        media_ids.pop(lang_key, None)
                        entry["shopify_media_ids"] = media_ids
                        merged_images_list.append(entry)
                merged_images: list[dict[str, Any]] = merged_images_list
            else:
                merged_images = synced_images

            self.firebase_service.update_product(
                sku,
                {
                    "ecommerce_images": merged_images,
                    "all_images": [
                        image["url"]
                        for image in merged_images
                        if isinstance(image, dict) and image.get("url")
                    ],
                    "picture_url": merged_images[0]["url"] if merged_images else None,
                },
                mode="merge",
            )
            self.redis_service.refresh_product(sku)
        except Exception as sync_error:
            logger.warning(
                "Product %s Shopify ecommerce image sync failed (lang=%s): %s",
                sku,
                lang,
                sync_error,
            )

    def sync_channel_prices_after_category_change(self, sku: str) -> None:
        """Recompute channel min/max from formulas when category inputs change."""
        refreshed = self.firebase_service.get_product(sku)
        if not refreshed or not refreshed.get("channels"):
            return
        apply_channel_formula_prices(refreshed)
        self.firebase_service.update_product(sku, {"channels": refreshed["channels"]}, mode="merge")
        self.redis_service.refresh_product(sku)

    def apply_category_to_product(
        self,
        sku: str,
        product_data: dict[str, Any],
        category_id: str,
        category_path: str | None,
        category_title: str | None,
        *,
        timestamp_key: str,
        updated_by: str,
    ) -> bool:
        """Apply category fields, rebuild metafields, and persist the product."""
        update_data = {
            "category_id": category_id,
            "categorie": category_path,
            "category_title": category_title,
            "metafields": self.metafields_for_product_category(product_data, category_id),
            "datacha": {
                timestamp_key: datetime.now().isoformat(),
                "updated_by": updated_by,
            },
        }
        success = self.firebase_service.update_product(sku, update_data, mode="merge")
        if success:
            self.redis_service.refresh_product(sku)
        return success

    def shopify_category_gid_for_product(self, product_data: dict[str, Any]) -> str | None:
        """Return mapped Shopify taxonomy GID for a product's current category."""
        return shopify_category_mapping_service.get_shopify_category_gid(
            product_data.get("category_id")
        )

    def _build_shopify_create_bundle_for_push(
        self,
        sku: str,
        product_data: dict[str, Any],
        title: str,
        vendor: str,
        description_html: str,
        status: str,
        price: str,
        barcode: str,
    ) -> tuple[ShopifyProductCreate, ShopifyProductVariantCreate]:
        """Derive Shopify create payload from PIM product."""
        weight: str = product_data.get("weight", "")
        measurement: str = product_data.get("measurement", "")
        try:
            w = float(weight) if weight else None
        except (TypeError, ValueError):
            w = None
        option_value = (
            measurement if measurement else f"{int(w * 1000)}mg" if w is not None else "Default"
        )
        option_name = "Measurement" if measurement else "Weight"

        effective_cat = str(product_data.get("category_id") or "").strip()
        metafields_dict: dict[str, str] = {}
        if effective_cat:
            try:
                metafields_dict = self.metafields_for_product_category(
                    product_data=product_data,
                    category_id=effective_cat,
                    incoming_metafields=dict(product_data.get("metafields") or {}),
                )
            except ValueError:
                pass

        metafields_list = [
            ShopifyMetafieldCreate(key=str(k), value=str(v) if v is not None else "")
            for k, v in metafields_dict.items()
        ]
        product_create = ShopifyProductCreate(
            title=title.strip(),
            descriptionHtml=description_html,
            status=status,
            vendor=vendor,
            category=self.shopify_category_gid_for_product(product_data),
            productOptions=[
                ShopifyProductCreateOption(
                    name=option_name,
                    values=[{"name": option_value}],
                )
            ],
            metafields=metafields_list,
        )
        variant_create = ShopifyProductVariantCreate(
            sku=sku,
            price=price,
            barcode=barcode,
            optionValues=[{"name": option_name, "value": option_value}],
        )
        return product_create, variant_create

    @staticmethod
    def _shared_host_variant_context(
        shopify_product: ShopifyProductVariant, product_gid: str
    ) -> tuple[str, str] | None:
        """Return (product_id, variant_id) when this SKU's Shopify product has other
        variants too — i.e. it's already a shared multi-variant host, not this SKU's own
        standalone single-variant listing. None for the common single-variant case."""
        nodes = shopify_product.product.variants.nodes
        if len(nodes) > 1:
            return product_gid, shopify_product.id
        return None

    async def _run_shopify_metafield_and_image_sync_after_push(
        self,
        sku: str,
        lang: str,
        channel_image_urls: list[str] | None = None,
        variant_context: tuple[str, str] | None = None,
    ) -> None:
        """Sync metafields and ecommerce images after a Shopify channel push.

        Args:
            variant_context: (product_id, variant_id), set only when this SKU is one of
                several variants already sharing one Shopify product. Routes image sync to
                a variant-scoped assignment instead of the product-level diff/delete, so
                pushing one variant can never wipe another variant's image off the product.
        """
        refreshed = self.firebase_service.get_product(sku)
        if not refreshed:
            return
        previous_ecommerce_images = list(refreshed.get("ecommerce_images") or [])
        await run_in_threadpool(
            self.sync_product_eav_to_shopify_best_effort,
            sku,
            refreshed,
            "channel push",
            lang,
        )
        refreshed_after = self.firebase_service.get_product(sku) or refreshed
        if variant_context:
            product_id, variant_id = variant_context
            await self._sync_variant_dedicated_image_after_push(
                sku, lang, product_id, variant_id, refreshed_after, channel_image_urls
            )
        else:
            await run_in_threadpool(
                self.sync_product_ecommerce_images_to_shopify_best_effort,
                sku,
                refreshed_after,
                previous_ecommerce_images,
                lang,
                channel_image_urls,
            )

    async def _sync_variant_dedicated_image_after_push(
        self,
        sku: str,
        lang: str,
        product_id: str,
        variant_id: str,
        product_data: dict[str, Any],
        channel_image_urls: list[str] | None = None,
    ) -> None:
        """Attach this SKU's own image to its own Shopify variant, not the shared product.

        Used when this SKU is one of several variants already sharing one Shopify product
        (a family/host push, or a standalone listing later folded into one) — reusing the
        normal product-level image sync here would delete every other variant's media,
        since that sync treats "not in my own list" as "remove it".

        A Shopify variant holds exactly one attached image, so only the first selected image
        becomes this variant's dedicated/hero image; any further picks are still created as
        product-level media (so they land in the shared gallery and aren't lost) but never
        attempt a variant attach that's guaranteed to fail.

        Args:
            channel_image_urls: Explicit URLs to assign. When not provided, defaults to just
                this SKU's own first image, matching prior behavior.
        """
        try:
            raw_images = list(product_data.get("ecommerce_images") or [])
            if not raw_images:
                raw_images = [
                    {"url": u, "alt_text": None}
                    for u in (product_data.get("all_images") or [])
                    if isinstance(u, str) and u.strip()
                ]
            if channel_image_urls is not None:
                wanted = {u.strip() for u in channel_image_urls if u and u.strip()}
                selected_images = [
                    img for img in raw_images if str(img.get("url") or "").strip() in wanted
                ]
            else:
                selected_images = raw_images[:1]
            if not selected_images:
                return

            lang_key = str(lang).lower()
            full_images = list(product_data.get("ecommerce_images") or [])
            resolved: list[tuple[dict[str, Any], str, str]] = []

            for entry in selected_images:
                image_url = str(entry.get("url") or "").strip()
                if not image_url:
                    continue
                alt_text = entry.get("alt_text")
                known_media_id = str(
                    (entry.get("shopify_media_ids") or {}).get(lang_key) or ""
                ).strip()

                media_id = await run_in_threadpool(
                    self.shopify_service.get_or_create_media_for_url,
                    product_id,
                    image_url,
                    alt_text,
                    lang,
                    known_media_id or None,
                )
                if not media_id:
                    continue
                resolved.append((entry, image_url, media_id))

            if not resolved:
                return

            dedicated_media_id = resolved[0][2]
            synced = await run_in_threadpool(
                self.shopify_service.sync_variant_media,
                product_id,
                variant_id,
                [dedicated_media_id],
                lang,
            )
            if not synced:
                return

            for entry, image_url, media_id in resolved:
                media_ids = dict(entry.get("shopify_media_ids") or {})
                media_ids[lang_key] = media_id
                entry["shopify_media_ids"] = media_ids
                for img in full_images:
                    if str(img.get("url") or "").strip() == image_url:
                        img["shopify_media_ids"] = media_ids
                        break
                else:
                    full_images.append(entry)

            dedicated_url = resolved[0][1]
            full_images.sort(key=lambda img: str(img.get("url") or "").strip() != dedicated_url)

            self.firebase_service.update_product(
                sku, {"ecommerce_images": full_images}, mode="merge"
            )
            self.redis_service.invalidate_products_cache()
        except Exception as sync_error:
            logger.warning(
                "Product %s Shopify variant image sync failed (lang=%s): %s",
                sku,
                lang,
                sync_error,
            )

    async def push_product_to_channel_workflow(
        self,
        product_data: dict[str, Any],
        channel: dict[str, Any],
        username: str | None,
        email: str | None,
        channel_image_urls: list[str] | None = None,
    ) -> bool:
        """Create or update one product listing on one Shopify channel."""
        country: str = channel.get("country", "")
        channel_name: str = channel.get("name", "")
        lang = ChannelsService.COUNTRY_LANG_MAP.get(country, "en")
        channel_suffix = ChannelsService.SHOPIFY_SUFFIX_MAP.get(channel_name) or lang
        sku = product_data.get("sku")
        if not isinstance(sku, str):
            logger.error(f"product not found: {product_data}")
            return False

        default_title = product_data.get("title", "").strip()
        title = product_data.get("title_languages", {}).get(lang) or default_title
        brand = product_data.get("brand", "")

        default_desc_html = product_data.get("desc_html", "").strip()
        desc_html = product_data.get("desc_html_languages", {}).get(lang, default_desc_html)

        if not title:
            logger.warning(f"Missing Title for product {sku}")
            return False

        channel_product_data = product_data.get("channels", {}).get(channel_name, {})
        if not channel_product_data.get("enabled"):
            logger.warning(f"Channel is not enabled for product {sku}")
            return False
        channel_max_price = channel_product_data.get("max_price", "1000")
        _raw_stock = product_data.get("stock")
        stock: int | None = int(_raw_stock) if _raw_stock is not None else None

        if channel_image_urls is None:
            _raw_channel_urls = (product_data.get("channel_images") or {}).get(channel_name, [])
            channel_image_urls = [str(u) for u in _raw_channel_urls if u] or None

        raw_barcode = product_data.get("barcode", [])
        if isinstance(raw_barcode, str):
            barcode = raw_barcode
        elif isinstance(raw_barcode, list):
            barcode = ",".join(str(b) for b in raw_barcode if b is not None and str(b).strip())
        else:
            barcode = ""

        try:
            shopify_product = self.shopify_service.get_product(
                sku,
                channel_suffix,
                return_global_ids=True,
            )
            if shopify_product:
                update_req = ShopifyProductUpdateRequest(
                    product_id=shopify_product.product.id.split("/")[-1],
                    title=title,
                    status="ACTIVE",
                    vendor=brand,
                    description_html=desc_html,
                    category=self.shopify_category_gid_for_product(product_data),
                )
                self.shopify_service.update_product(sku, update_req, channel_suffix)
                product_gid = shopify_product.product.id
                if not str(product_gid).startswith("gid://"):
                    product_gid = f"gid://shopify/Product/{str(product_gid).split('/')[-1]}"
                variant_update = ShopifyProductVariantUpdate(
                    id=shopify_product.id,
                    price=channel_max_price,
                    barcode=barcode or None,
                )
                ok = self.shopify_service.update_product_variant(
                    product_gid,
                    variant_update,
                    channel_suffix,
                )
                if not ok:
                    raise ValueError("Shopify variant update returned user errors")
                if stock is not None:
                    inv_item_id = self.shopify_service.get_variant_inventory_item_id(
                        shopify_product.id, channel_suffix
                    )
                    if inv_item_id:
                        self.shopify_service.set_inventory_quantity(
                            inv_item_id, stock, channel_suffix
                        )
                await self._run_shopify_metafield_and_image_sync_after_push(
                    sku,
                    channel_suffix,
                    channel_image_urls,
                    variant_context=self._shared_host_variant_context(shopify_product, product_gid),
                )
                updated = self.shopify_service.get_product(sku, channel_suffix)
                if not updated:
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail="Product was updated but could not be reloaded from Shopify",
                    )
                self.shopify_service.publish_product_in_shopify(product_gid, channel_suffix)
                logger.info(
                    f"Product {sku} pushed (updated) to channel {channel_name} by "
                    f"{username} {email}"
                )
                return True

            product_create, variant_create = self._build_shopify_create_bundle_for_push(
                sku=sku,
                product_data=product_data,
                title=title,
                vendor=brand,
                description_html=desc_html,
                status="ACTIVE",
                price=channel_max_price,
                barcode=barcode,
            )
            self.shopify_service.create_product(
                product_create, variant_create, channel_suffix, stock
            )
            await self._run_shopify_metafield_and_image_sync_after_push(
                sku, channel_suffix, channel_image_urls
            )
            logger.info(
                f"Product {sku} pushed (created) to channel {channel_name} by {username} {email}"
            )
            return True
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error pushing product {sku} to channel {channel_name}: {e}")
            return False

    @staticmethod
    def _family_member_value(product: dict[str, Any]) -> str:
        return str(product.get("measurement") or product.get("title") or "")

    @staticmethod
    def _family_member_price(product: dict[str, Any], channel_name: str) -> str:
        channel_data = (product.get("channels") or {}).get(channel_name, {})
        return str(channel_data.get("max_price", "1000"))

    @staticmethod
    def _family_member_barcode(product: dict[str, Any]) -> str:
        raw = product.get("barcode", [])
        if isinstance(raw, str):
            return raw
        if isinstance(raw, list):
            return ",".join(str(b) for b in raw if b is not None and str(b).strip())
        return ""

    @staticmethod
    def _family_member_stock(product: dict[str, Any]) -> int | None:
        raw = product.get("stock")
        return int(raw) if raw is not None else None

    async def push_product_family_to_channel_workflow(
        self,
        family_id: str,
        channel: dict[str, Any],
        username: str | None,
        email: str | None,
        member_image_urls: dict[str, list[str]] | None = None,
    ) -> dict[str, Any]:
        """Push a product family to one Shopify channel as one product with N native variants.

        Channel policy is per-member: a member only takes part in a channel's push if it has
        that channel enabled on its own product doc — a member without it is excluded (not a
        reason to block the whole family), and reported back via `skipped_members`. First push
        creates the host product with one variant per eligible member; subsequent pushes update
        existing members in place, add newly-joined members via productVariantsBulkCreate, and
        remove departed members (including ones no longer channel-eligible) via
        productVariantsBulkDelete. A member found under a *different* Shopify product (a
        pre-existing standalone listing) is never touched — reported via `existing_listing_skus`
        (distinct from `skipped_members`, which is only channel-not-enabled exclusions) for
        manual deletion and re-push, not auto-deleted.

        Args:
            member_image_urls: Optional sku -> chosen ecommerce image URLs (a variant can carry
                more than one image), overriding the default (first image only) for that member.
        """
        member_image_urls = member_image_urls or {}
        family = product_family_service.get_family(family_id)
        if not family:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Product family not found"
            )

        member_skus: list[str] = family.get("member_skus") or []
        country: str = channel.get("country", "")
        channel_name: str = channel.get("name", "")
        channel_id = str(channel.get("id", ""))
        lang = ChannelsService.COUNTRY_LANG_MAP.get(country, "en")
        channel_suffix = ChannelsService.SHOPIFY_SUFFIX_MAP.get(channel_name) or lang

        members: dict[str, dict[str, Any]] = {}
        channel_ineligible_skus: list[str] = []
        for sku in member_skus:
            product = self.firebase_service.get_product(sku)
            if not product:
                logger.warning(f"Family {family_id} member {sku} not found, skipping")
                continue
            channel_data = (product.get("channels") or {}).get(channel_name, {})
            if not channel_data.get("enabled"):
                logger.warning(
                    f"Family {family_id} member {sku} excluded from {channel_name} push: "
                    f"channel not enabled on its own product doc"
                )
                channel_ineligible_skus.append(sku)
                continue
            members[sku] = product

        if not members:
            return {
                "skipped": True,
                "reason": f"No members have channel {channel_name} enabled",
            }

        variant_option_name = family.get("variant_option_name") or "Size"
        title = (family.get("title_languages") or {}).get(lang) or family.get("title") or ""
        desc_html = (
            (family.get("desc_html_languages") or {}).get(lang) or family.get("desc_html") or ""
        )
        vendor = family.get("vendor") or ""

        shopify_product_ids: dict[str, str] = dict(family.get("shopify_product_ids") or {})
        existing_product_gid = shopify_product_ids.get(channel_id)

        try:
            if not existing_product_gid:
                members_with_existing_listing: list[str] = []
                creatable_members: dict[str, dict[str, Any]] = {}
                for sku, p in members.items():
                    existing_listing = self.shopify_service.get_product(
                        sku, channel_suffix, return_global_ids=True
                    )
                    if existing_listing is not None:
                        logger.warning(
                            f"Family {family_id} member {sku} already has a standalone "
                            f"Shopify listing on {channel_name} — excluded from the new host, "
                            "not deleted"
                        )
                        members_with_existing_listing.append(sku)
                        continue
                    creatable_members[sku] = p

                if not creatable_members:
                    return {
                        "skipped": True,
                        "reason": (
                            "All eligible members already have their own standalone Shopify "
                            f"listing on {channel_name} — nothing left to create a new host from"
                        ),
                    }

                product_create = ShopifyProductCreate(
                    title=title.strip(),
                    descriptionHtml=desc_html,
                    status="ACTIVE",
                    vendor=vendor,
                    category=self.shopify_category_gid_for_product(
                        {"category_id": family.get("category_id")}
                    ),
                    productOptions=[
                        ShopifyProductCreateOption(
                            name=variant_option_name,
                            values=[
                                {"name": self._family_member_value(p)}
                                for p in creatable_members.values()
                            ],
                        )
                    ],
                    metafields=[],
                )
                variant_creates = [
                    ShopifyProductVariantCreate(
                        sku=sku,
                        price=self._family_member_price(p, channel_name),
                        barcode=self._family_member_barcode(p),
                        optionValues=[
                            {"name": variant_option_name, "value": self._family_member_value(p)}
                        ],
                    )
                    for sku, p in creatable_members.items()
                ]
                stocks_by_sku = {
                    sku: stock
                    for sku, p in creatable_members.items()
                    if (stock := self._family_member_stock(p)) is not None
                }

                result = self.shopify_service.create_product_multi_variant(
                    product_create, variant_creates, stocks_by_sku, channel_suffix
                )
                shopify_product_ids[channel_id] = result["product_gid"]
                self.firebase_service.update_family(
                    family_id, {"shopify_product_ids": shopify_product_ids}
                )
                for sku, variant_info in result["variants"].items():
                    await self._sync_variant_dedicated_image_after_push(
                        sku,
                        channel_suffix,
                        result["product_gid"],
                        variant_info["variant_gid"],
                        creatable_members[sku],
                        member_image_urls.get(sku),
                    )
                logger.info(
                    f"Family {family_id} pushed (created) to channel {channel_name} "
                    f"by {username} {email}"
                )
                return {
                    "created": True,
                    "product_gid": result["product_gid"],
                    "succeeded": list(result["variants"].keys()),
                    "skipped_members": channel_ineligible_skus,
                    "existing_listing_skus": members_with_existing_listing,
                }

            updated: list[str] = []
            skipped_members: list[str] = list(channel_ineligible_skus)
            existing_listing_skus: list[str] = []
            to_add: list[tuple[str, dict[str, Any]]] = []
            last_seen_variant = None

            for sku, product in members.items():
                shopify_variant = self.shopify_service.get_product(
                    sku, channel_suffix, return_global_ids=True
                )
                if shopify_variant is None:
                    to_add.append((sku, product))
                    continue
                if shopify_variant.product.id != existing_product_gid:
                    logger.warning(
                        f"Family {family_id} member {sku} has its own standalone Shopify "
                        f"listing ({shopify_variant.product.id}), not the family host "
                        f"({existing_product_gid}) — skipping, not deleting"
                    )
                    existing_listing_skus.append(sku)
                    continue
                last_seen_variant = shopify_variant
                variant_update = ShopifyProductVariantUpdate(
                    id=shopify_variant.id,
                    price=self._family_member_price(product, channel_name),
                    barcode=self._family_member_barcode(product) or None,
                )
                self.shopify_service.update_product_variant(
                    existing_product_gid, variant_update, channel_suffix
                )
                stock = self._family_member_stock(product)
                if stock is not None and shopify_variant.inventory_item_id:
                    self.shopify_service.set_inventory_quantity(
                        shopify_variant.inventory_item_id, stock, channel_suffix
                    )
                await self._sync_variant_dedicated_image_after_push(
                    sku,
                    channel_suffix,
                    existing_product_gid,
                    shopify_variant.id,
                    product,
                    member_image_urls.get(sku),
                )
                updated.append(sku)

            added: list[str] = []
            if to_add:
                variant_creates = [
                    ShopifyProductVariantCreate(
                        sku=sku,
                        price=self._family_member_price(p, channel_name),
                        barcode=self._family_member_barcode(p),
                        optionValues=[
                            {"name": variant_option_name, "value": self._family_member_value(p)}
                        ],
                    )
                    for sku, p in to_add
                ]
                stocks_by_sku = {
                    sku: stock
                    for sku, p in to_add
                    if (stock := self._family_member_stock(p)) is not None
                }
                added_variants = self.shopify_service.add_variants_bulk(
                    existing_product_gid, variant_creates, stocks_by_sku, channel_suffix
                )
                added = [sku for sku, _ in to_add]
                to_add_by_sku = dict(to_add)
                for sku, variant_info in added_variants.items():
                    await self._sync_variant_dedicated_image_after_push(
                        sku,
                        channel_suffix,
                        existing_product_gid,
                        variant_info["variant_gid"],
                        to_add_by_sku[sku],
                        member_image_urls.get(sku),
                    )

            removed: list[str] = []
            if last_seen_variant is not None:
                current_skus = set(members.keys())
                host_variant_nodes = last_seen_variant.product.variants.nodes
                removed_gids = [
                    node["id"]
                    for node in host_variant_nodes
                    if node.get("sku") and node["sku"] not in current_skus and node.get("id")
                ]
                if removed_gids:
                    self.shopify_service.remove_variants_bulk(
                        existing_product_gid, removed_gids, channel_suffix
                    )
                    removed = [
                        node["sku"] for node in host_variant_nodes if node.get("id") in removed_gids
                    ]

            logger.info(
                f"Family {family_id} pushed (updated) to channel {channel_name} "
                f"by {username} {email}"
            )
            return {
                "created": False,
                "product_gid": existing_product_gid,
                "succeeded": updated + added,
                "skipped_members": skipped_members,
                "existing_listing_skus": existing_listing_skus,
                "removed": removed,
            }
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error pushing family {family_id} to channel {channel_name}: {e}")
            raise

    async def push_product_as_family_to_channel_workflow(
        self,
        sku: str,
        member_skus: list[str],
        channel: dict[str, Any],
        username: str | None,
        email: str | None,
        member_image_urls: dict[str, list[str]] | None = None,
    ) -> dict[str, Any]:
        """Get-or-create the Shopify host family for `sku` + `member_skus`, then push it.

        Lets the existing "push product + variants" UI push connected products as one native
        Shopify product instead of N separate listings, without needing any dedicated family
        management UI — the `product_families` record is created/kept in sync automatically.
        """
        family = product_family_service.get_or_create_for_members(sku, member_skus, username)
        return await self.push_product_family_to_channel_workflow(
            family["family_id"], channel, username, email, member_image_urls=member_image_urls
        )

    def sync_product_metafields_to_shopify(
        self,
        sku: str,
        product_data: dict[str, Any],
        lang: str,
    ) -> dict[str, Any]:
        """Sync PIM category-bound attributes to Shopify EAV (list.metaobject_reference)."""

        result = self.shopify_service.sync_pim_metafields_to_shopify_category_attributes(
            sku,
            product_data,
            lang,
            firebase_service=self.firebase_service,
        )
        gids = list(result.get("entry_gids") or [])
        store_product_id = result.get("store_product_id")

        se = dict(product_data.get("shopify_eav") or {})
        se[str(lang).lower()] = {
            "entry_gids": gids,
            "synced_at": datetime.now(UTC).isoformat(),
        }
        self.firebase_service.update_product(sku, {"shopify_eav": se}, mode="merge")
        product_data["shopify_eav"] = se

        return {
            "success": True,
            "message": f"Shopify EAV sync for {sku}: {len(gids)} synced",
            "store_product_id": store_product_id or "",
        }

    def get_all_used_categories(self) -> list[dict[str, Any]]:
        """Return unique used product categories from current PIM products."""
        categories: dict[str, str] = {}
        page = 1
        per_page = 1000

        while True:
            products, total = self.firebase_service.get_all_products(page=page, per_page=per_page)
            if not products:
                break

            for _, product in products:
                category_id = product.get("category_id", "")
                category_path = product.get("category_path", "") or product.get("categorie", "")
                if category_id and category_path:
                    categories[str(category_id)] = category_path

            if len(products) < per_page or page * per_page >= total:
                break

            page += 1

        return [
            {"category_id": category_id, "category_path": categories[category_id]}
            for category_id in categories
        ]

    async def translate_products_background(
        self,
        task_id: str,
        count: int,
        target_lang: str,
        source_lang: str,
        username: str,
        language_names: dict[str, str],
    ) -> None:
        """Background task to translate products with status tracking."""
        try:
            self.translation_tasks[task_id] = {
                "status": "running",
                "progress": 0,
                "total": count,
                "completed": 0,
                "failed": 0,
                "started_at": datetime.now().isoformat(),
                "target_lang": target_lang,
                "source_lang": source_lang,
                "username": username,
                "message": "Translation in progress...",
            }

            lang_name = language_names[target_lang]
            logger.info(
                f"Starting background translation of {count} products to {lang_name} by {username} "
                f"(Task ID: {task_id})"
            )

            products, _ = self.firebase_service.get_all_products(page=1, per_page=count)
            translated_count = 0
            failed_count = 0

            for product in products:
                sku, product_data = product
                try:
                    original_description = product_data.get("desc_shopify_languages", {}).get(
                        source_lang, ""
                    ) or product_data.get("desc_shopify", "")
                    original_title = product_data.get("title_languages", {}).get(
                        source_lang, ""
                    ) or product_data.get("title", "")
                    original_title_MKTP_variants = product_data.get(
                        "title_MKTP_variants_languages", {}
                    ).get(source_lang, []) or product_data.get("title_MKTP_variants", [])

                    ai_result = ai_service.translate_product(
                        product=product_data,
                        source_lang=source_lang,
                        target_lang=target_lang,
                    )

                    self.firebase_service.update_product(
                        sku,
                        {
                            "desc_shopify_languages": {
                                target_lang: ai_result.get(
                                    "translated_shopify_description",
                                    original_description,
                                )
                            },
                            "title_languages": {
                                target_lang: ai_result.get("translated_title", original_title)
                            },
                            "title_MKTP_variants_languages": {
                                target_lang: ai_result.get(
                                    "translated_title_MKTP_variants",
                                    original_title_MKTP_variants,
                                )
                            },
                        },
                    )

                    translated_count += 1
                    self.translation_tasks[task_id].update(
                        {
                            "progress": int((translated_count / count) * 100),
                            "completed": translated_count,
                            "message": f"Translated {translated_count}/{count} products",
                        }
                    )
                except Exception as e:
                    failed_count += 1
                    logger.error(f"Error translating product {sku}: {e}")
                    continue

            self.translation_tasks[task_id].update(
                {
                    "status": "completed",
                    "progress": 100,
                    "completed": translated_count,
                    "failed": failed_count,
                    "completed_at": datetime.now().isoformat(),
                    "message": f"Translation completed: {translated_count} successful, "
                    f"{failed_count} failed",
                }
            )
        except Exception as e:
            self.translation_tasks[task_id].update(
                {
                    "status": "failed",
                    "completed_at": datetime.now().isoformat(),
                    "message": f"Translation failed: {str(e)}",
                }
            )
            logger.error(f"Background translation failed (Task ID: {task_id}): {e}")

    def get_translation_task(self, task_id: str) -> dict[str, Any] | None:
        """Get translation task status by task id."""
        return self.translation_tasks.get(task_id)


product_workflow_service = ProductWorkflowService()
