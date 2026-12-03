"""Image service utilities for gallery metadata and product image URL synchronization."""

import base64
import io
import re
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from typing import Any

import requests
from PIL import Image

from config.settings import settings
from models.image import ImageUpdateByUrl
from services.firebase_manager import FirebaseManager
from services.firebase_service import FirebaseService
from services.redis_service import RedisService
from services.shopify_service import ShopifyService
from utils.file_validation import validate_base64_image
from utils.logging_config import get_logger

logger = get_logger(__name__)


class ImageService:
    """Encapsulate image metadata and rename-related business logic."""

    def __init__(self) -> None:
        self.firebase_service = FirebaseService()
        self.firebase_manager = FirebaseManager()
        self.redis_service = RedisService()
        self.shopify_service = ShopifyService(country="FR")
        self.gallery_bucket = settings.FIREBASE_GALLERY_BUCKET
        self.image_rename_sync_tasks: dict[str, dict[str, Any]] = {}

    def upload_image_assets(
        self, filename: str, base_64: str | None, alt_text: str | None
    ) -> tuple:
        """Upload an image to Shopify and Firebase, returning (firebase_url, shopify_image_id)."""
        try:
            if not base_64:
                return None, None

            shopify_image_id = self.shopify_service.upload_image(filename, base_64, alt=alt_text)
            if not shopify_image_id:
                logger.error("Failed to upload image to Shopify: %s", filename)

            image_url = self.firebase_manager.upload_file_from_base64(
                base64_data=base_64,
                destination_path=filename,
                bucket_name=self.gallery_bucket,
            )
            logger.info("Uploaded image to firebase: %s", filename)
            return image_url, shopify_image_id
        except Exception as exc:
            logger.error("Error uploading image assets: %s", exc)
            return None, None

    def delete_image_assets(self, image_url: str, shopify_image_id: str | None = None) -> None:
        """Delete image files from Shopify/Firebase backends."""
        try:
            if shopify_image_id:
                shopify_success = self.shopify_service.delete_image(shopify_image_id)
                if not shopify_success:
                    logger.error("Failed to delete image %s from Shopify", shopify_image_id)
            self.firebase_manager.delete_file_by_url(image_url)
            logger.info("Deleted image from firebase: %s", image_url)
        except Exception as exc:
            logger.error("Error deleting image assets: %s", exc)

    def get_image_base64_from_url(
        self, image_url: str, session: requests.Session
    ) -> tuple[str | None, int]:
        """Download an image URL and return (base64, size)."""
        try:
            response = session.get(image_url, timeout=30)
            response.raise_for_status()
            file_size = len(response.content)
            return base64.b64encode(response.content).decode("utf-8"), file_size
        except Exception as exc:
            logger.error("Error getting image base64 from URL %s: %s", image_url, exc)
            return None, 0

    def copy_shopify_images_to_firebase_parallel(
        self, images: list[Any], max_workers: int = 8
    ) -> list[dict[str, Any]]:
        """Copy Shopify images to Firebase in parallel."""
        session = requests.Session()
        results: list[dict[str, Any]] = []
        errors = 0

        def worker(image: Any) -> dict[str, Any] | None:
            base64_data, file_size = self.get_image_base64_from_url(image.url, session)
            if not base64_data:
                return None

            image_url = self.firebase_manager.upload_file_from_base64(
                base64_data=base64_data,
                destination_path=image.filename,
                bucket_name=self.gallery_bucket,
            )
            image_data = {
                "id": str(uuid.uuid4()),
                "filename": image.filename,
                "size": file_size,
                "alt_text": image.alt_text,
                "url": image_url,
                "shopify_image_id": image.shopify_image_id,
                "created_at": image.created_at,
            }
            self.firebase_service.add_image(image_data)
            return image_data

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(worker, image) for image in images]
            for future in as_completed(futures):
                try:
                    image_data = future.result()
                    if image_data is None:
                        errors += 1
                    else:
                        results.append(image_data)
                except Exception as exc:
                    errors += 1
                    logger.error("Shopify->Firebase copy worker failed: %s", exc)

        self.redis_service.set_images(results)
        logger.info("Copied %s images to firebase. Failed: %s", len(results), errors)
        return results

    def build_ai_source_base64_data_url(self, image_url: str) -> str:
        """Fetch and convert a source image URL into a base64 data URL."""
        with requests.Session() as session:
            response = session.get(image_url, timeout=30)
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "image/jpeg")
            encoded = base64.b64encode(response.content).decode("utf-8")
            return f"data:{content_type};base64,{encoded}"

    def _resize_generated_image(
        self, image_bytes: bytes, max_size: int = 1600
    ) -> tuple[bytes, int, int]:
        """Resize generated images to a practical library size."""
        with Image.open(io.BytesIO(image_bytes)) as image:
            converted = image.convert("RGBA")
            width, height = converted.size
            longest = max(width, height)
            if longest > max_size:
                scale = max_size / float(longest)
                converted = converted.resize(
                    (int(width * scale), int(height * scale)),
                    Image.Resampling.LANCZOS,
                )
            output = io.BytesIO()
            converted.save(output, format="PNG")
            return output.getvalue(), converted.width, converted.height

    def _convert_to_webp(self, image_bytes: bytes) -> bytes:
        """Convert generated image bytes to WebP for storage."""
        with Image.open(io.BytesIO(image_bytes)) as image:
            converted = image.convert("RGBA")
            output = io.BytesIO()
            converted.save(output, format="WEBP", quality=92, method=6)
            return output.getvalue()

    def save_ai_generated_image(
        self,
        image_base64: str,
        provider: str,
        filename: str | None = None,
        alt_text: str | None = None,
    ) -> dict[str, Any]:
        """Save an AI-generated image into gallery storage and metadata store."""
        _, decoded_bytes = validate_base64_image(image_base64)
        resized_bytes, _, _ = self._resize_generated_image(decoded_bytes)
        webp_bytes = self._convert_to_webp(resized_bytes)
        image_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        safe_provider = provider.lower()
        resolved_filename = (
            filename or f"ai-generated/{safe_provider}_{int(now.timestamp() * 1000)}.webp"
        )
        if not resolved_filename.endswith(".webp"):
            resolved_filename = f"{resolved_filename.rsplit('.', 1)[0]}.webp"

        uploaded_image_url = self.firebase_manager.upload_file_from_base64(
            f"data:image/webp;base64,{base64.b64encode(webp_bytes).decode('utf-8')}",
            resolved_filename,
            "image/webp",
            bucket_name=self.gallery_bucket,
        )
        if not uploaded_image_url:
            raise RuntimeError("Failed to save generated image to media library")

        image_data = {
            "id": image_id,
            "filename": resolved_filename.split("/")[-1],
            "size": len(webp_bytes),
            "alt_text": alt_text,
            "url": uploaded_image_url,
            "shopify_image_id": None,
            "created_at": now,
        }
        self.firebase_service.add_image(image_data)
        self.redis_service.set_image(str(image_data["id"]), image_data)
        return image_data

    def upload_shopify_metafield_file(
        self,
        filename: str,
        image: str,
        lang: str | None = None,
    ) -> str:
        """Upload image to Shopify and return a MediaImage GID."""
        raw_id = self.shopify_service.upload_image(filename, image, filename, lang)
        if not raw_id:
            raise RuntimeError("Shopify did not return a file id")
        return raw_id if str(raw_id).startswith("gid://") else f"gid://shopify/MediaImage/{raw_id}"

    def extract_filename_from_url(self, image_url: str) -> str:
        """Extract filename from URL without query string."""
        return image_url.split("?")[0].split("/")[-1]

    def normalize_image_filename(self, filename: str) -> str:
        """Normalize image filename to a Shopify-safe value."""
        normalized_name = re.sub(r"[^\w.\-]+", "-", filename.strip())
        normalized_name = re.sub(r"-{2,}", "-", normalized_name).strip("-.")
        return normalized_name

    def get_shopify_image_url(self, existing_image: dict[str, Any]) -> str | None:
        """Get the current Shopify CDN URL for an image record."""
        existing_image_id = existing_image.get("shopify_image_id")
        if not isinstance(existing_image_id, str) or not existing_image_id:
            return None

        try:
            return self.shopify_service.get_image_url(existing_image_id)
        except Exception as exc:
            logger.error(f"Failed to fetch Shopify image URL for {existing_image_id}: {exc}")
            return None

    def find_image_by_url(self, image_url: str) -> dict[str, Any]:
        """Find gallery image metadata by URL or filename."""
        images, _ = self.redis_service.get_images()
        normalized_filename = self.extract_filename_from_url(image_url)

        for image in images:
            if image.get("url") == image_url:
                return image

        for image in images:
            if image.get("filename") == normalized_filename:
                return image

        for image in images:
            previous_urls = image.get("previous_urls", [])
            if isinstance(previous_urls, list) and image_url in previous_urls:
                return image

        for image in images:
            previous_filenames = image.get("previous_filenames", [])
            if isinstance(previous_filenames, list) and normalized_filename in previous_filenames:
                return image

        return {}

    def get_image_by_url(self, image_url: str) -> dict[str, Any]:
        """Return an image record hydrated with its Shopify URL when available."""
        image = self.find_image_by_url(image_url)
        if not image:
            return {}

        shopify_url = image.get("shopify_url") or self.get_shopify_image_url(image)
        if isinstance(shopify_url, str) and shopify_url and image.get("shopify_url") != shopify_url:
            image["shopify_url"] = shopify_url
            self.firebase_service.update_image(image["id"], image)
            self.redis_service.set_image(image["id"], image)

        return image

    def _update_product_image_url(
        self, product_data: dict[str, Any], old_url: str, new_url: str
    ) -> bool:
        """Update matching product image URLs in a product payload."""
        updated = False

        if product_data.get("picture_url") == old_url:
            product_data["picture_url"] = new_url
            updated = True

        ecommerce_images = product_data.get("ecommerce_images")
        if isinstance(ecommerce_images, list):
            next_images: list[Any] = []
            for image in ecommerce_images:
                if isinstance(image, dict) and image.get("url") == old_url:
                    next_images.append({**image, "url": new_url})
                    updated = True
                elif image == old_url:
                    next_images.append(new_url)
                    updated = True
                else:
                    next_images.append(image)
            if updated:
                product_data["ecommerce_images"] = next_images

        all_images = product_data.get("all_images")
        if isinstance(all_images, list):
            next_all_images = []
            all_images_updated = False
            for image_url in all_images:
                if image_url == old_url:
                    next_all_images.append(new_url)
                    all_images_updated = True
                else:
                    next_all_images.append(image_url)
            if all_images_updated:
                product_data["all_images"] = next_all_images
                updated = True

        return updated

    def replace_product_image_url(
        self, old_url: str, new_url: str, product_sku: str | None = None
    ) -> None:
        """Replace product image URLs that match a renamed image."""
        if product_sku:
            product_data = self.firebase_service.get_product(product_sku)
            if product_data and self._update_product_image_url(product_data, old_url, new_url):
                self.firebase_service.update_product(product_sku, product_data)
            return

        products = self.firebase_service._get_all_products_from_firebase()
        for sku, product_data in products.items():
            if self._update_product_image_url(product_data, old_url, new_url):
                self.firebase_service.update_product(sku, product_data)

    def create_rename_sync_task(self) -> str:
        """Create a background image-sync task entry."""
        task_id = str(uuid.uuid4())
        self.image_rename_sync_tasks[task_id] = {"status": "pending", "errors": []}
        return task_id

    def get_rename_sync_status(self, task_id: str) -> dict[str, Any] | None:
        """Return a background image-sync task status."""
        return self.image_rename_sync_tasks.get(task_id)

    def sync_related_product_image_urls(
        self,
        task_id: str,
        replacements: list[tuple[str, str]],
        excluded_sku: str | None = None,
    ) -> None:
        """Synchronize renamed image URLs across the remaining products."""
        self.image_rename_sync_tasks[task_id] = {"status": "running", "errors": []}
        errors: list[str] = []

        try:
            products = self.firebase_service._get_all_products_from_firebase()
            for sku, product_data in products.items():
                if excluded_sku and sku == excluded_sku:
                    continue

                try:
                    updated = False
                    for old_url, new_url in replacements:
                        if self._update_product_image_url(product_data, old_url, new_url):
                            updated = True

                    if updated:
                        self.firebase_service.update_product(sku, product_data)
                        # Refresh only the products actually changed, with the data already in
                        # hand — avoids flushing the whole products cache for a targeted rename.
                        self.redis_service.set_product(sku, product_data)
                except Exception as exc:
                    errors.append(f"Product {sku}: {exc}")
                    logger.error(f"Background image sync failed for {sku}: {exc}")

            self.image_rename_sync_tasks[task_id] = {
                "status": "failed" if errors else "completed",
                "errors": errors,
            }
        except Exception as exc:
            logger.error(f"Background image sync failed: {exc}")
            self.image_rename_sync_tasks[task_id] = {
                "status": "failed",
                "errors": [f"Background sync: {exc}"],
            }

    def rename_image_by_url(
        self, image: ImageUpdateByUrl
    ) -> tuple[dict[str, Any], list[tuple[str, str]]]:
        """Rename an image by URL and return response payload with sync replacements."""
        existing_image = self.find_image_by_url(image.image_url)
        if not existing_image:
            raise ValueError("Image not found")

        updated_filename = image.filename or existing_image.get("filename")
        normalized_filename = self.normalize_image_filename(updated_filename or "")
        if not normalized_filename:
            raise ValueError("Invalid image filename")

        updated_alt_text = (
            image.alt_text if image.alt_text is not None else existing_image.get("alt_text")
        )
        existing_image_id = existing_image.get("shopify_image_id")
        previous_filename = existing_image.get("filename")

        updated_shopify_url = None
        previous_shopify_url = None
        if isinstance(existing_image_id, str) and existing_image_id:
            previous_shopify_url = self.shopify_service.get_image_url(existing_image_id)
            shopify_update = self.shopify_service.update_image(
                existing_image_id,
                alt=updated_alt_text,
                filename=normalized_filename,
            )
            if not shopify_update.get("success"):
                raise RuntimeError("Failed to update image in Shopify")
            updated_shopify_url = shopify_update.get("url")

        with requests.Session() as session:
            response = session.get(existing_image.get("url") or image.image_url, timeout=30)
            response.raise_for_status()
            base64_data = base64.b64encode(response.content).decode("utf-8")
            content_type = response.headers.get("Content-Type", "image/jpeg")

        updated_firebase_url = self.firebase_manager.upload_file_from_base64(
            base64_data=base64_data,
            destination_path=normalized_filename,
            content_type=content_type,
            bucket_name=self.gallery_bucket,
        )
        if not updated_firebase_url:
            raise RuntimeError("Failed to update image in Firebase")

        old_firebase_url = existing_image.get("url")
        if isinstance(old_firebase_url, str) and old_firebase_url:
            self.firebase_manager.delete_file_by_url(old_firebase_url)

        previous_urls = existing_image.get("previous_urls", [])
        if not isinstance(previous_urls, list):
            previous_urls = []

        previous_filenames = existing_image.get("previous_filenames", [])
        if not isinstance(previous_filenames, list):
            previous_filenames = []

        for old_reference in [image.image_url, old_firebase_url, previous_shopify_url]:
            if (
                isinstance(old_reference, str)
                and old_reference
                and old_reference not in previous_urls
            ):
                previous_urls.append(old_reference)

        if (
            isinstance(previous_filename, str)
            and previous_filename
            and previous_filename != normalized_filename
            and previous_filename not in previous_filenames
        ):
            previous_filenames.append(previous_filename)

        existing_image["filename"] = normalized_filename
        existing_image["alt_text"] = updated_alt_text
        existing_image["url"] = updated_firebase_url
        existing_image["shopify_url"] = updated_shopify_url
        existing_image["previous_urls"] = previous_urls
        existing_image["previous_filenames"] = previous_filenames
        self.firebase_service.update_image(existing_image["id"], existing_image)

        sync_replacements: list[tuple[str, str]] = []
        if image.image_url != updated_firebase_url:
            replacement_url = updated_shopify_url or updated_firebase_url
            self.replace_product_image_url(image.image_url, replacement_url, image.product_sku)
            sync_replacements.append((image.image_url, replacement_url))
        if (
            previous_shopify_url
            and updated_shopify_url
            and previous_shopify_url != updated_shopify_url
        ):
            self.replace_product_image_url(
                previous_shopify_url,
                updated_shopify_url,
                image.product_sku,
            )
            sync_replacements.append((previous_shopify_url, updated_shopify_url))
        if old_firebase_url and old_firebase_url != updated_firebase_url:
            self.replace_product_image_url(
                old_firebase_url,
                updated_firebase_url,
                image.product_sku,
            )
            sync_replacements.append((old_firebase_url, updated_firebase_url))

        self.redis_service.set_image(existing_image["id"], existing_image)
        if image.product_sku:
            self.redis_service.refresh_product(image.product_sku)

        response_payload = {
            **existing_image,
            "shopify_url": (
                updated_shopify_url
                or existing_image.get("shopify_url")
                or self.get_shopify_image_url(existing_image)
            ),
        }
        return response_payload, sync_replacements

    def _extract_image_url(self, image: Any) -> str | None:
        """Extract a URL from a product image field."""
        if isinstance(image, str):
            return image
        if isinstance(image, dict):
            image_url = image.get("url")
            if isinstance(image_url, str):
                return image_url
        return None

    def _find_cached_shopify_image_url(self, candidate_url: str) -> str | None:
        """Resolve a Shopify URL for one image URL from cached gallery metadata."""
        images, _ = self.redis_service.get_images()
        candidate_filename = self.extract_filename_from_url(candidate_url)

        for image in images:
            cached_shopify_url = image.get("shopify_url")
            image_url = image.get("url")
            image_filename = image.get("filename")
            previous_urls = image.get("previous_urls", [])
            previous_filenames = image.get("previous_filenames", [])
            matches_candidate = (
                (isinstance(image_url, str) and image_url == candidate_url)
                or (isinstance(previous_urls, list) and candidate_url in previous_urls)
                or (isinstance(image_filename, str) and image_filename == candidate_filename)
                or (
                    isinstance(previous_filenames, list)
                    and candidate_filename in previous_filenames
                )
            )

            if not matches_candidate:
                continue

            if isinstance(cached_shopify_url, str) and cached_shopify_url:
                return cached_shopify_url

            shopify_image_id = image.get("shopify_image_id")
            if isinstance(shopify_image_id, str) and shopify_image_id:
                try:
                    resolved_shopify_url = self.shopify_service.get_image_url(shopify_image_id)
                    if resolved_shopify_url:
                        image["shopify_url"] = resolved_shopify_url
                        self.firebase_service.update_image(image["id"], image)
                        self.redis_service.set_image(image["id"], image)
                        return resolved_shopify_url
                except Exception as exc:
                    logger.error(
                        "Failed to resolve Shopify image URL for cached image "
                        f"{image.get('id')}: {exc}"
                    )

        return None

    def normalize_product_image_fields(self, product_data: dict[str, Any]) -> dict[str, Any]:
        """Normalize product image fields while keeping Firebase URLs as product source of truth."""
        normalized_data = dict(product_data)
        raw_ecommerce_images = normalized_data.get("ecommerce_images")
        if isinstance(raw_ecommerce_images, list) and raw_ecommerce_images:
            normalized_ecommerce_images = []
            for image in raw_ecommerce_images:
                image_url = self._extract_image_url(image)
                if not image_url:
                    continue

                normalized_image = {
                    "url": image_url,
                    "alt_text": image.get("alt_text") if isinstance(image, dict) else None,
                }
                if isinstance(image, dict):
                    if isinstance(image.get("shopify_media_ids"), dict):
                        normalized_image["shopify_media_ids"] = image["shopify_media_ids"]
                    if isinstance(image.get("shopify_image_urls"), dict):
                        normalized_image["shopify_image_urls"] = image["shopify_image_urls"]
                normalized_ecommerce_images.append(normalized_image)

            if normalized_ecommerce_images:
                normalized_data["ecommerce_images"] = normalized_ecommerce_images
                normalized_data["picture_url"] = normalized_ecommerce_images[0]["url"]
                normalized_data["all_images"] = [
                    normalized_image["url"] for normalized_image in normalized_ecommerce_images
                ]
                return normalized_data

        normalized_all_images: list[str] = []
        for image_url in normalized_data.get("all_images") or []:
            if not isinstance(image_url, str) or not image_url:
                continue

            resolved_image_url = image_url
            if "cdn.shopify.com" not in image_url:
                cached_shopify_url = self._find_cached_shopify_image_url(image_url)
                if cached_shopify_url:
                    resolved_image_url = cached_shopify_url
            if resolved_image_url not in normalized_all_images:
                normalized_all_images.append(resolved_image_url)

        if normalized_all_images:
            normalized_data["all_images"] = normalized_all_images
            if not normalized_data.get("picture_url"):
                normalized_data["picture_url"] = normalized_all_images[0]
            return normalized_data

        picture_url = normalized_data.get("picture_url")
        if isinstance(picture_url, str) and picture_url and "cdn.shopify.com" not in picture_url:
            cached_shopify_url = self._find_cached_shopify_image_url(picture_url)
            if cached_shopify_url:
                normalized_data["picture_url"] = cached_shopify_url

        return normalized_data


image_service = ImageService()
