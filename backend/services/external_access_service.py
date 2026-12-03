"""
External access service for API key management and filtered product export.
"""

import hashlib
import hmac
import math
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from models.external_access import (
    ExternalAccessApiKeyCreateResponse,
    ExternalAccessApiKeyResponse,
    ExternalAccessApiKeyUpdate,
    ExternalAccessDimensions,
    ExternalAccessProduct,
    ExternalAccessProductsResponse,
)
from services.firebase_config import AppConfig
from services.firebase_service import FirebaseService
from services.settings_service import settings_service
from utils.logging_config import get_logger

logger = get_logger(__name__)


class ExternalAccessService:
    """Service class for managing external access API keys and product feed data."""

    def __init__(self) -> None:
        self.settings_key = "external_access_api_keys"
        self.firebase_service = FirebaseService()

    def _hash_api_key(self, api_key: str) -> str:
        """Hash a raw API key for storage."""
        return hashlib.sha256(api_key.encode("utf-8")).hexdigest()

    def _generate_api_key(self) -> tuple[str, str]:
        """Generate a new raw API key and its visible prefix."""
        token = secrets.token_urlsafe(32)
        raw_key = f"external_live_{token}"
        key_prefix = f"{raw_key[:18]}..."
        return raw_key, key_prefix

    def _load_keys(self) -> dict[str, dict[str, Any]]:
        """Load stored external access keys."""
        stored = settings_service.get_system_settings(self.settings_key) or {}
        keys = stored.get("keys", {})
        if isinstance(keys, dict):
            return keys
        if isinstance(keys, list):
            migrated_keys: dict[str, dict[str, Any]] = {}
            for key in keys:
                if not isinstance(key, dict):
                    continue
                key_id = key.get("id")
                if key_id:
                    migrated_keys[str(key_id)] = key
            return migrated_keys
        return {}

    def _normalize_key_record(self, key: dict[str, Any]) -> dict[str, Any]:
        """Normalize key records and preserve compatibility with older field names."""
        normalized_key = key.copy()
        if not normalized_key.get("api_key_name") and normalized_key.get("company_name"):
            normalized_key["api_key_name"] = normalized_key["company_name"]
        normalized_key.pop("company_name", None)
        return normalized_key

    def _save_keys(self, keys: dict[str, dict[str, Any]]) -> None:
        """Persist external access keys."""
        settings_service.save_system_settings({"keys": keys}, self.settings_key)

    def list_keys(self) -> list[ExternalAccessApiKeyResponse]:
        """Return all stored external access keys."""
        keys = list(self._load_keys().values())
        keys.sort(key=lambda item: item.get("created_at", ""), reverse=True)
        return [ExternalAccessApiKeyResponse(**self._normalize_key_record(key)) for key in keys]

    def create_key(
        self,
        api_key_name: str,
        notes: str | None = None,
    ) -> ExternalAccessApiKeyCreateResponse:
        """Create and persist a new external access key."""
        raw_key, key_prefix = self._generate_api_key()
        now = datetime.now(UTC).isoformat()
        key_id = str(uuid.uuid4())
        key_data = {
            "id": key_id,
            "api_key_name": api_key_name.strip(),
            "notes": notes.strip() if notes else None,
            "is_active": True,
            "key_prefix": key_prefix,
            "key_hash": self._hash_api_key(raw_key),
            "created_at": now,
            "updated_at": now,
            "last_used_at": None,
        }
        keys = self._load_keys()
        keys[key_id] = key_data
        self._save_keys(keys)
        return ExternalAccessApiKeyCreateResponse(
            key=ExternalAccessApiKeyResponse(**key_data),
            api_key=raw_key,
        )

    def update_key(
        self,
        key_id: str,
        update_data: ExternalAccessApiKeyUpdate,
    ) -> ExternalAccessApiKeyResponse | None:
        """Update metadata for an external access key."""
        keys = self._load_keys()
        payload = update_data.model_dump(exclude_unset=True)

        for stored_key_id, key in keys.items():
            if key.get("id") != key_id:
                continue

            normalized_key = self._normalize_key_record(key)

            if "api_key_name" in payload and payload["api_key_name"]:
                normalized_key["api_key_name"] = payload["api_key_name"].strip()
            if "notes" in payload:
                normalized_key["notes"] = payload["notes"].strip() if payload["notes"] else None
            if "is_active" in payload:
                normalized_key["is_active"] = payload["is_active"]
            normalized_key["updated_at"] = datetime.now(UTC).isoformat()
            keys[stored_key_id] = normalized_key
            self._save_keys(keys)
            return ExternalAccessApiKeyResponse(**normalized_key)

        return None

    def delete_key(self, key_id: str) -> bool:
        """Delete an external access key."""
        keys = self._load_keys()
        if key_id not in keys:
            return False
        keys.pop(key_id, None)
        self._save_keys(keys)
        return True

    def recreate_key(self, key_id: str) -> ExternalAccessApiKeyCreateResponse | None:
        """Recreate an external access key and return the new raw secret."""
        keys = self._load_keys()
        raw_key, key_prefix = self._generate_api_key()

        for stored_key_id, key in keys.items():
            if key.get("id") != key_id:
                continue

            normalized_key = self._normalize_key_record(key)
            normalized_key["key_hash"] = self._hash_api_key(raw_key)
            normalized_key["key_prefix"] = key_prefix
            normalized_key["updated_at"] = datetime.now(UTC).isoformat()
            normalized_key["last_used_at"] = None
            keys[stored_key_id] = normalized_key
            self._save_keys(keys)
            return ExternalAccessApiKeyCreateResponse(
                key=ExternalAccessApiKeyResponse(**normalized_key),
                api_key=raw_key,
            )

        return None

    def authenticate_api_key(self, api_key: str) -> ExternalAccessApiKeyResponse | None:
        """Validate an external access API key."""
        if not api_key:
            return None

        key_hash = self._hash_api_key(api_key)
        keys = self._load_keys()
        for key in keys.values():
            normalized_key = self._normalize_key_record(key)
            if not normalized_key.get("is_active", True):
                continue
            stored_hash = normalized_key.get("key_hash", "")
            if stored_hash and hmac.compare_digest(stored_hash, key_hash):
                return ExternalAccessApiKeyResponse(**normalized_key)

        return None

    def mark_key_used(self, key_id: str) -> None:
        """Update the last used timestamp for an external access key."""
        keys = self._load_keys()
        now = datetime.now(UTC).isoformat()

        for stored_key_id, key in keys.items():
            if key.get("id") != key_id:
                continue

            normalized_key = self._normalize_key_record(key)
            normalized_key["last_used_at"] = now
            normalized_key["updated_at"] = now
            keys[stored_key_id] = normalized_key
            self._save_keys(keys)
            return

    def _extract_primary_barcode(self, product_data: dict[str, Any]) -> str | None:
        """Extract the primary barcode from a product payload."""
        barcode: list[Any] | str | None = product_data.get("barcode")
        if isinstance(barcode, list):
            for value in barcode:
                if isinstance(value, str) and value.strip():
                    return value.strip()
        elif isinstance(barcode, str):
            normalized = barcode.strip() or None
            return normalized
        return None

    def _extract_ecommerce_image(self, product_data: dict[str, Any]) -> str | None:
        """Extract the best e-commerce image URL from a product payload."""
        ecommerce_images = product_data.get("ecommerce_images") or []
        if isinstance(ecommerce_images, list):
            for image in ecommerce_images:
                if isinstance(image, dict) and image.get("url"):
                    return str(image["url"]).strip()
                if isinstance(image, str) and image.strip():
                    return image.strip()

        picture_url = product_data.get("picture_url")
        if isinstance(picture_url, str) and picture_url.strip():
            return picture_url.strip()

        real_img_link = product_data.get("real_img_link") or []
        if isinstance(real_img_link, list):
            for image in real_img_link:
                normalized = str(image).strip()
                if normalized:
                    return normalized

        return None

    def _map_product(self, sku: str, product_data: dict[str, Any]) -> ExternalAccessProduct:
        """Map raw product data to the external access response schema."""
        return ExternalAccessProduct(
            title=product_data.get("title"),
            barcode=self._extract_primary_barcode(product_data),
            sku=product_data.get("sku") or sku,
            ecommerce_image=self._extract_ecommerce_image(product_data),
            stock=int(product_data.get("stock", 0) or 0),
            brand=product_data.get("brand"),
            category=product_data.get("categorie") or product_data.get("category"),
            measurement=product_data.get("measurement"),
            dimensions=ExternalAccessDimensions(
                weight=product_data.get("weight"),
                length=product_data.get("length"),
                width=product_data.get("width"),
                height=product_data.get("height"),
            ),
        )

    def _load_mapped_products(self) -> list[ExternalAccessProduct]:
        """Load and map all external access products."""
        raw_products = self.firebase_service.get_all_products_from_collection(
            AppConfig.EXTERNAL_ACCESS_COLLECTION_NAME
        )
        products = [
            self._map_product(sku, product_data) for sku, product_data in raw_products.items()
        ]
        products.sort(key=lambda product: product.sku.lower())
        return products

    def _normalize_filter_value(self, value: str | None) -> str | None:
        """Normalize string filters for case-insensitive exact matching."""
        if value is None:
            return None
        normalized = value.strip().casefold()
        return normalized or None

    def _filter_products(
        self,
        products: list[ExternalAccessProduct],
        *,
        barcode: str | None = None,
        brand: str | None = None,
        category: str | None = None,
    ) -> list[ExternalAccessProduct]:
        """Filter mapped products by approved lookup fields."""
        normalized_barcode = self._normalize_filter_value(barcode)
        normalized_brand = self._normalize_filter_value(brand)
        normalized_category = self._normalize_filter_value(category)

        def matches(product: ExternalAccessProduct) -> bool:
            product_barcode = (product.barcode or "").strip().casefold()
            product_brand = (product.brand or "").strip().casefold()
            product_category = (product.category or "").strip().casefold()

            if normalized_barcode and product_barcode != normalized_barcode:
                return False
            if normalized_brand and product_brand != normalized_brand:
                return False
            if normalized_category and product_category != normalized_category:
                return False
            return True

        return [product for product in products if matches(product)]

    def get_products(
        self,
        page: int = 1,
        per_page: int = 100,
        *,
        barcode: str | None = None,
        brand: str | None = None,
        category: str | None = None,
    ) -> ExternalAccessProductsResponse:
        """Return paginated filtered products from the configured product collection."""
        products = self._filter_products(
            self._load_mapped_products(),
            barcode=barcode,
            brand=brand,
            category=category,
        )

        total = len(products)
        total_pages = math.ceil(total / per_page) if total else 0
        start_index = (page - 1) * per_page
        end_index = start_index + per_page
        paginated_products = products[start_index:end_index]

        return ExternalAccessProductsResponse(
            products=paginated_products,
            total=total,
            page=page,
            per_page=per_page,
            total_pages=total_pages,
        )

    def get_product(self, sku: str) -> ExternalAccessProduct | None:
        """Return one filtered product by SKU."""
        product_data = self.firebase_service.get_product_from_collection(
            AppConfig.EXTERNAL_ACCESS_COLLECTION_NAME,
            sku,
        )
        if not product_data:
            return None
        return self._map_product(sku, product_data)

    def get_product_by_barcode(self, barcode: str) -> ExternalAccessProduct | None:
        """Return one filtered product by primary barcode."""
        normalized_barcode = self._normalize_filter_value(barcode)
        if not normalized_barcode:
            return None

        for product in self._load_mapped_products():
            if (product.barcode or "").strip().casefold() == normalized_barcode:
                return product
        return None

    def get_unique_brands(self) -> list[str]:
        """Return unique approved brands from the external access feed."""
        brands = {
            product.brand.strip()
            for product in self._load_mapped_products()
            if product.brand and product.brand.strip()
        }
        return sorted(brands, key=str.casefold)

    def get_unique_categories(self) -> list[str]:
        """Return unique approved categories from the external access feed."""
        categories = {
            product.category.strip()
            for product in self._load_mapped_products()
            if product.category and product.category.strip()
        }
        return sorted(categories, key=str.casefold)


external_access_service = ExternalAccessService()
