"""Service layer for brand operations."""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import BackgroundTasks

from models.brand import BrandCreate, BrandUpdate
from services.brand_shopify_sync_service import brand_shopify_sync_service
from services.firebase_manager import FirebaseManager
from services.firebase_service import FirebaseService
from services.redis_service import RedisService
from utils.file_validation import get_content_type_from_base64, get_file_extension_from_content_type
from utils.logging_config import get_logger

logger = get_logger(__name__)


class BrandService:
    """Encapsulates brand CRUD and Shopify sync orchestration."""

    def __init__(self) -> None:
        self.firebase_service = FirebaseService()
        self.firebase_manager = FirebaseManager()
        self.redis_service = RedisService()

    def _upload_brand_logo(self, brand_id: str, base64_logo: str) -> str | None:
        """Upload brand logo to Firebase Storage and return URL."""
        try:
            if not base64_logo:
                return None

            content_type = get_content_type_from_base64(base64_logo)
            extension = get_file_extension_from_content_type(content_type)
            filename = f"logos/{brand_id}_logo.{extension}"

            logo_url = self.firebase_manager.upload_file_from_base64(
                base64_logo, filename, content_type
            )
            logger.info("Uploaded brand logo to firebase: %s", filename)
            logger.info("Logo URL: %s", logo_url)
            return logo_url
        except Exception as exc:
            logger.error("Error uploading brand logo: %s", exc)
            return None

    def _upload_brand_images(self, brand_id: str, base64_images: list[str]) -> list[str]:
        """Upload brand images to Firebase Storage and return list of URLs."""
        uploaded_urls: list[str] = []
        try:
            for idx, base64_image in enumerate(base64_images):
                if not base64_image:
                    continue

                content_type = get_content_type_from_base64(base64_image)
                extension = get_file_extension_from_content_type(content_type)
                timestamp = int(datetime.now(UTC).timestamp() * 1000)
                filename = f"gallery/{brand_id}/{timestamp}_{idx}.{extension}"

                image_url = self.firebase_manager.upload_file_from_base64(
                    base64_image,
                    filename,
                    content_type,
                )
                logger.info("Uploaded brand image to firebase: %s", filename)
                if image_url:
                    uploaded_urls.append(image_url)
            return uploaded_urls
        except Exception as exc:
            logger.error("Error uploading brand images: %s", exc)
            return uploaded_urls

    def _delete_brand_images(self, image_urls: list[str]) -> None:
        """Delete brand images from Firebase Storage."""
        try:
            for image_url in image_urls:
                if image_url:
                    self.firebase_manager.delete_file_by_url(image_url)
                    logger.info("Deleted brand image from firebase: %s", image_url)
        except Exception as exc:
            logger.error("Error deleting brand images: %s", exc)

    def _sync_verified_brand_in_background(self, brand_id: str) -> None:
        """Run Shopify brand sync asynchronously and persist status."""
        try:
            latest_brand = self.firebase_service.get_brand(brand_id)
            if not latest_brand:
                logger.error("Background Shopify brand sync aborted: brand %s not found", brand_id)
                return

            sync_result = brand_shopify_sync_service.sync_verified_brand_to_shopify(
                brand_id,
                latest_brand,
            )
            latest_brand["shopify_sync_map"] = sync_result.get("collection_sync_map", {})
            latest_brand["description_languages"] = sync_result.get("description_languages", {})
            latest_brand["shopify_sync_summary"] = {
                "status": "completed",
                "default_language": sync_result.get("default_language"),
                "configured_languages": sync_result.get("configured_languages", []),
                "brand_products_total": sync_result.get("brand_products_total", 0),
                "synced_at": sync_result.get("synced_at"),
            }
            latest_brand["updated_at"] = datetime.now(UTC)
            self.firebase_service.update_brand(brand_id, latest_brand)
            self.redis_service.invalidate_brands_cache()
            logger.info("Background Shopify brand sync completed for %s", brand_id)
        except Exception as exc:
            logger.error("Background Shopify brand sync failed for %s: %s", brand_id, exc)
            latest_brand = self.firebase_service.get_brand(brand_id)
            if latest_brand:
                latest_brand["shopify_sync_summary"] = {
                    "status": "failed",
                    "error": str(exc),
                    "synced_at": datetime.now(UTC).isoformat(),
                }
                latest_brand["updated_at"] = datetime.now(UTC)
                self.firebase_service.update_brand(brand_id, latest_brand)
                self.redis_service.invalidate_brands_cache()

    def queue_brand_sync(self, background_tasks: BackgroundTasks, brand_id: str) -> None:
        """Queue brand Shopify sync background task."""
        background_tasks.add_task(self._sync_verified_brand_in_background, brand_id)

    def get_brands(self) -> tuple[list[dict[str, Any]], int]:
        """Get brands from Redis/Firebase cache layer."""
        return self.redis_service.get_brands()

    def get_brand(self, brand_id: str) -> dict[str, Any]:
        """Get a single brand by id."""
        return self.firebase_service.get_brand(brand_id)

    def create_brand(self, brand: BrandCreate) -> dict[str, Any]:
        """Create a brand and persist uploaded assets."""
        brand_id = str(uuid.uuid4())
        now = datetime.now(UTC)

        logo_url = None
        if brand.logo:
            logo_url = self._upload_brand_logo(brand_id, brand.logo)
            if not logo_url:
                logger.warning("Failed to upload logo, continuing without it")

        uploaded_image_urls: list[str] = []
        if brand.images:
            uploaded_image_urls = self._upload_brand_images(brand_id, brand.images)

        all_image_urls = uploaded_image_urls
        if brand.existing_images:
            all_image_urls = brand.existing_images + uploaded_image_urls

        brand_data = {
            "id": brand_id,
            "name": brand.name,
            "description": brand.description,
            "is_verified": False,
            "logo_url": logo_url,
            "images": all_image_urls,
            "eu_responsible": brand.eu_responsible,
            "created_at": now,
            "updated_at": now,
        }
        self.firebase_service.add_brand(brand_data)
        self.redis_service.invalidate_brands_cache()
        return brand_data

    def update_brand(self, brand_id: str, brand: BrandUpdate) -> tuple[dict[str, Any], bool]:
        """Update a brand and report if verification transitioned to true."""
        existing_brand = self.firebase_service.get_brand(brand_id)
        if not existing_brand:
            raise ValueError("Brand not found")

        previous_is_verified = bool(existing_brand.get("is_verified", False))

        if brand.name is not None and brand.name != existing_brand.get("name"):
            existing_brand["name"] = brand.name

        if brand.is_verified is not None:
            existing_brand["is_verified"] = brand.is_verified
        else:
            existing_brand["is_verified"] = previous_is_verified

        if brand.description is not None and brand.description != existing_brand.get("description"):
            existing_brand["description"] = brand.description

        eu_responsible = brand.eu_responsible.model_dump() if brand.eu_responsible else None
        if brand.eu_responsible is not None and eu_responsible != existing_brand.get(
            "eu_responsible"
        ):
            existing_brand["eu_responsible"] = eu_responsible

        if brand.logo is not None and brand.logo != existing_brand.get("logo_url"):
            old_logo_url = existing_brand.get("logo_url")
            if old_logo_url:
                self._delete_brand_images([old_logo_url])
            if brand.logo:
                existing_brand["logo_url"] = self._upload_brand_logo(brand_id, brand.logo)
            else:
                existing_brand["logo_url"] = None

        if brand.images or brand.existing_images is not None or brand.images_to_delete:
            if brand.images:
                uploaded_image_urls = self._upload_brand_images(brand_id, brand.images)
                existing_brand["images"] += uploaded_image_urls
            if brand.images_to_delete:
                self._delete_brand_images(brand.images_to_delete)
                existing_brand["images"] = [
                    image_url
                    for image_url in existing_brand["images"]
                    if image_url not in brand.images_to_delete
                ]
            existing_brand["updated_at"] = datetime.now(UTC)

        became_verified = (not previous_is_verified) and bool(existing_brand.get("is_verified"))
        if became_verified:
            existing_brand["shopify_sync_summary"] = {
                "status": "queued",
                "queued_at": datetime.now(UTC).isoformat(),
            }
            existing_brand["updated_at"] = datetime.now(UTC)

        self.firebase_service.update_brand(brand_id, existing_brand)
        self.redis_service.invalidate_brands_cache()
        return existing_brand, became_verified

    def delete_brand(self, brand_id: str) -> bool:
        """Delete brand record and associated images."""
        brand_data = self.firebase_service.get_brand(brand_id)
        if not brand_data:
            raise ValueError("Brand not found")

        brand_logo_url = brand_data.get("logo_url")
        if isinstance(brand_logo_url, str) and brand_logo_url:
            self._delete_brand_images([brand_logo_url])

        brand_images = brand_data.get("images")
        if isinstance(brand_images, list) and brand_images:
            self._delete_brand_images(brand_images)

        success = self.firebase_service.delete_brand(brand_id)
        self.redis_service.invalidate_brands_cache()
        return success


brand_service = BrandService()
