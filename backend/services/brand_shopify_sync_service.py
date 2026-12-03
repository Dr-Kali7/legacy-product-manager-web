"""Brand Shopify sync workflow service."""

import os
import re
from datetime import UTC, datetime
from typing import Any

from models.product import (
    ShopifyProductCreate,
    ShopifyProductCreateOption,
    ShopifyProductVariantCreate,
)
from services.ai_service import ai_service
from services.firebase_service import FirebaseService
from services.settings_service import settings_service
from services.shopify_category_mapping_service import shopify_category_mapping_service
from services.shopify_service import ShopifyService
from utils.logging_config import get_logger

logger = get_logger(__name__)

DEFAULT_SUPPORTED_LANGUAGES = ["en", "fr", "es", "de", "it"]


class BrandShopifySyncService:
    """Sync verified brands to Shopify collections across configured stores."""

    def __init__(self) -> None:
        self.firebase_service = FirebaseService()
        self.shopify_service = ShopifyService()

    def _slugify(self, value: str) -> str:
        lowered = str(value or "").strip().lower()
        slug = re.sub(r"[^a-z0-9]+", "-", lowered)
        return slug.strip("-") or "brand"

    def _resolve_brand_image_url(self, brand_data: dict[str, Any]) -> str | None:
        """Resolve brand image URL for Shopify collection image."""
        logo_url = str(brand_data.get("logo_url") or "").strip()
        if logo_url:
            return logo_url

        gallery_images = brand_data.get("images")
        if isinstance(gallery_images, list):
            for image in gallery_images:
                image_url = str(image or "").strip()
                if image_url:
                    return image_url
        return None

    def _get_supported_languages(self) -> tuple[list[str], str]:
        try:
            language_settings = settings_service.get_system_settings("languages") or {}
            supported_languages = language_settings.get("languages", DEFAULT_SUPPORTED_LANGUAGES)
            default_language = str(language_settings.get("default", "en") or "en").lower()
            normalized_supported = [
                str(lang).strip().lower() for lang in supported_languages if str(lang).strip()
            ]
            if not normalized_supported:
                return DEFAULT_SUPPORTED_LANGUAGES, "en"
            if default_language not in normalized_supported:
                default_language = normalized_supported[0]
            return normalized_supported, default_language
        except Exception as exc:
            logger.warning("Failed to load language settings, using defaults: %s", exc)
            return DEFAULT_SUPPORTED_LANGUAGES, "en"

    def _get_configured_store_languages(self, languages: list[str]) -> list[str]:
        configured_languages: list[str] = []
        for language in languages:
            suffix = language.upper()
            has_store = bool(os.getenv(f"SHOPIFY_STORE_{suffix}", "").strip())
            if has_store:
                configured_languages.append(language)
        return configured_languages

    def _translate_descriptions(
        self,
        source_description: str,
        source_language: str,
        target_languages: list[str],
    ) -> dict[str, str]:
        descriptions_by_language: dict[str, str] = {
            source_language: source_description,
        }
        for language in target_languages:
            if language == source_language:
                continue
            translation_result = ai_service.translate_text(
                text=source_description,
                target_lang=language,
                source_lang=source_language,
            )
            descriptions_by_language[language] = str(
                translation_result.get("translated_text", source_description) or source_description
            )
        return descriptions_by_language

    def _get_brand_products(self, brand_name: str) -> list[tuple[str, dict[str, Any]]]:
        normalized_brand_name = str(brand_name or "").strip().lower()
        if not normalized_brand_name:
            return []

        products, _ = self.firebase_service.get_all_products(
            page=1,
            per_page=10000,
            filters={"brand": brand_name},
        )
        if products:
            return products

        all_products, _ = self.firebase_service.get_all_products(page=1, per_page=10000)
        return [
            (sku, product_data)
            for sku, product_data in all_products
            if str(product_data.get("brand") or "").strip().lower() == normalized_brand_name
        ]

    def _resolve_store_title(
        self, product_data: dict[str, Any], lang: str, fallback_lang: str
    ) -> str:
        title_languages = product_data.get("title_languages", {})
        if isinstance(title_languages, dict):
            localized_title = title_languages.get(lang) or title_languages.get(fallback_lang)
            if isinstance(localized_title, str) and localized_title.strip():
                return localized_title.strip()
        title = str(product_data.get("title") or "").strip()
        return title or str(product_data.get("sku") or "Untitled Product")

    def _ensure_product_in_store(
        self,
        sku: str,
        product_data: dict[str, Any],
        lang: str,
        default_language: str,
    ) -> str | None:
        existing_store_map = product_data.get("shopify_store_product_ids", {})
        if isinstance(existing_store_map, dict):
            mapped_product_id = str(existing_store_map.get(lang) or "").strip()
            if mapped_product_id:
                return mapped_product_id

        try:
            existing = self.shopify_service.get_product(sku, lang)
            if existing and existing.product and existing.product.id:
                resolved_id = str(existing.product.id).split("/")[-1]
                updated_map = (
                    dict(existing_store_map) if isinstance(existing_store_map, dict) else {}
                )
                updated_map[lang] = resolved_id
                self.firebase_service.update_product(
                    sku,
                    {"shopify_store_product_ids": updated_map},
                    mode="merge",
                )
                return resolved_id
        except Exception:
            # Missing product in store is expected in this workflow; we'll create it below.
            pass

        title = self._resolve_store_title(product_data, lang, default_language)
        category_gid = shopify_category_mapping_service.get_shopify_category_gid(
            product_data.get("category_id")
        )

        weight = product_data.get("weight")
        measurement = str(product_data.get("measurement") or "g").strip() or "g"
        weight_value = str(weight).strip() if weight not in (None, "") else "Default"
        option_label = f"{weight_value}{measurement}" if weight_value != "Default" else "Default"

        raw_price = str(product_data.get("pa", "0")).strip().replace(",", ".")
        if not raw_price:
            raw_price = "0"
        barcodes = product_data.get("barcode", [])
        barcode = ",".join([str(item).strip() for item in barcodes if str(item).strip()])

        shopify_product = ShopifyProductCreate(
            title=title,
            status="DRAFT",
            category=category_gid,
            productOptions=[
                ShopifyProductCreateOption(
                    name="Size",
                    values=[{"name": option_label}],
                )
            ],
            metafields=[],
        )
        variant = ShopifyProductVariantCreate(
            sku=sku,
            price=raw_price,
            barcode=barcode,
            optionValues=[{"Size": option_label}],
        )
        created = self.shopify_service.create_product(shopify_product, variant, lang)
        if not created or not created.product or not created.product.id:
            return None
        created_product_id = str(created.product.id).split("/")[-1]
        updated_map = dict(existing_store_map) if isinstance(existing_store_map, dict) else {}
        updated_map[lang] = created_product_id
        self.firebase_service.update_product(
            sku,
            {"shopify_store_product_ids": updated_map},
            mode="merge",
        )
        return created_product_id

    def sync_verified_brand_to_shopify(
        self,
        brand_id: str,
        brand_data: dict[str, Any],
    ) -> dict[str, Any]:
        """Translate description, sync collections, then attach brand products per store."""
        brand_name = str(brand_data.get("name") or "").strip()
        if not brand_name:
            raise ValueError("Brand name is required to sync Shopify collections.")

        source_description = str(brand_data.get("description") or "").strip()
        supported_languages, default_language = self._get_supported_languages()
        configured_languages = self._get_configured_store_languages(supported_languages)
        if not configured_languages:
            raise ValueError("No Shopify stores configured for supported languages.")

        description_by_language = self._translate_descriptions(
            source_description=source_description,
            source_language=default_language,
            target_languages=configured_languages,
        )

        collection_handle = self._slugify(brand_name)
        collection_sync_map: dict[str, dict[str, Any]] = {}
        brand_image_url = self._resolve_brand_image_url(brand_data)

        # Step 1: Create/update collections for all stores.
        for language in configured_languages:
            translated_description = description_by_language.get(language, source_description)
            try:
                if not brand_image_url:
                    raise ValueError(
                        "Brand image is required (logo_url or at least one images[] URL)."
                    )

                existing_collection = self.shopify_service.get_collection_by_handle(
                    collection_handle,
                    language,
                )

                if existing_collection and existing_collection.get("id"):
                    collection = self.shopify_service.update_collection(
                        collection_id=str(existing_collection["id"]),
                        title=brand_name,
                        description_html=translated_description,
                        image_url=brand_image_url,
                        handle=collection_handle,
                        lang=language,
                    )
                    action = "updated"
                else:
                    collection = self.shopify_service.create_collection(
                        title=brand_name,
                        description_html=translated_description,
                        image_url=brand_image_url,
                        handle=collection_handle,
                        lang=language,
                    )
                    action = "created"

                collection_sync_map[language] = {
                    "status": "ready",
                    "action": action,
                    "collection_id": self.shopify_service.strip_shopify_gid(collection.get("id")),
                    "handle": collection.get("handle") or collection_handle,
                    "description": translated_description,
                    "image_url": brand_image_url,
                    "synced_at": datetime.now(UTC).isoformat(),
                    "products_attached": 0,
                    "products_failed": 0,
                    "products_total": 0,
                    "error": None,
                }
            except Exception as exc:
                collection_sync_map[language] = {
                    "status": "failed",
                    "action": "create_or_update",
                    "collection_id": None,
                    "handle": collection_handle,
                    "description": translated_description,
                    "image_url": brand_image_url,
                    "synced_at": datetime.now(UTC).isoformat(),
                    "products_attached": 0,
                    "products_failed": 0,
                    "products_total": 0,
                    "error": str(exc),
                }

        # Step 2: Push products and add to prepared collections.
        brand_products = self._get_brand_products(brand_name)
        for language, sync_item in collection_sync_map.items():
            if sync_item.get("status") != "ready":
                continue
            collection_id = sync_item.get("collection_id")
            if not collection_id:
                continue

            attached_product_ids: list[str] = []
            product_failures = 0
            for sku, product_data in brand_products:
                try:
                    product_id = self._ensure_product_in_store(
                        sku=sku,
                        product_data=product_data,
                        lang=language,
                        default_language=default_language,
                    )
                    if product_id:
                        attached_product_ids.append(product_id)
                    else:
                        product_failures += 1
                except Exception:
                    product_failures += 1

            try:
                if attached_product_ids:
                    self.shopify_service.add_products_to_collection(
                        collection_id=collection_id,
                        product_ids=attached_product_ids,
                        lang=language,
                    )
                sync_item["products_attached"] = len(attached_product_ids)
                sync_item["products_failed"] = product_failures
                sync_item["products_total"] = len(brand_products)
                sync_item["status"] = "completed"
                sync_item["synced_at"] = datetime.now(UTC).isoformat()
            except Exception as exc:
                sync_item["products_attached"] = len(attached_product_ids)
                sync_item["products_failed"] = product_failures
                sync_item["products_total"] = len(brand_products)
                sync_item["status"] = "failed"
                sync_item["error"] = str(exc)
                sync_item["synced_at"] = datetime.now(UTC).isoformat()

        return {
            "brand_id": brand_id,
            "default_language": default_language,
            "configured_languages": configured_languages,
            "description_languages": description_by_language,
            "collection_sync_map": collection_sync_map,
            "brand_products_total": len(brand_products),
            "synced_at": datetime.now(UTC).isoformat(),
        }


brand_shopify_sync_service = BrandShopifySyncService()
