"""Blog Service - Firebase-backed blog management operations."""

import re
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status

from models.blog import BlogResponse, BlogSyncReference, BlogTranslation
from services.firebase_config import AppConfig
from services.firebase_manager import FirebaseManager
from utils.blog_content import html_to_plain_text, normalize_blog_content, plain_text_to_html
from utils.logging_config import get_logger

logger = get_logger(__name__)

STORE_LANGUAGE_MAP = {
    "DEFAULT": "en",
    "DE": "de",
    "ES": "es",
    "FR": "fr",
    "IT": "it",
    "UK": "en",
}


class BlogService:
    """Service class for blog management operations."""

    def __init__(self) -> None:
        self.firebase = FirebaseManager()
        self.collection_name = AppConfig.BLOGS_COLLECTION_NAME

    def _normalize_translations(
        self,
        translations: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """Normalize translated blog content and keep a derived HTML copy."""
        normalized_translations = dict(translations or {})
        for language, translation in normalized_translations.items():
            if not isinstance(translation, dict):
                continue

            content = translation.get("content")
            if not content:
                content = html_to_plain_text(translation.get("content_html"))
            normalized_content = normalize_blog_content(content)
            translation["content"] = normalized_content
            translation["content_html"] = plain_text_to_html(normalized_content)

        return normalized_translations

    def _strip_shopify_gid(self, value: Any) -> Any:
        """Strip the object id from a Shopify GID when present."""
        if isinstance(value, str) and value.startswith("gid://"):
            return value.rsplit("/", 1)[-1]
        return value

    def _normalize_sync_map(self, sync_map: dict[str, Any] | None) -> dict[str, Any]:
        """Normalize stored Shopify sync references to plain IDs."""
        normalized_sync_map = dict(sync_map or {})
        for store_code, sync_reference in normalized_sync_map.items():
            if not isinstance(sync_reference, dict):
                continue
            sync_reference["blog_id"] = self._strip_shopify_gid(sync_reference.get("blog_id"))
            sync_reference["article_id"] = self._strip_shopify_gid(sync_reference.get("article_id"))
            normalized_sync_map[store_code] = sync_reference
        return normalized_sync_map

    def _normalize_blog_payload(self, blog_data: dict[str, Any]) -> dict[str, Any]:
        """Normalize blog payloads so responses always use plain text content."""
        payload = dict(blog_data)

        content = payload.get("content")
        if not content:
            content = html_to_plain_text(payload.get("content_html"))
        normalized_content = normalize_blog_content(content)
        payload["content"] = normalized_content
        payload["content_html"] = plain_text_to_html(normalized_content)
        payload["is_published"] = self._coerce_bool(payload.get("is_published", False))
        payload["translations"] = self._normalize_translations(payload.get("translations"))
        payload["sync_map"] = self._normalize_sync_map(payload.get("sync_map"))
        return payload

    def normalize_store_codes(self, store_codes: list[str]) -> list[str]:
        """Normalize and deduplicate store codes while preserving order."""
        normalized = []
        seen = set()
        for store_code in store_codes:
            normalized_code = store_code.strip().upper()
            if not normalized_code or normalized_code in seen:
                continue
            seen.add(normalized_code)
            normalized.append(normalized_code)
        return normalized

    def normalize_language_codes(self, language_codes: list[str]) -> list[str]:
        """Normalize and deduplicate language codes while preserving order."""
        normalized = []
        seen = set()
        for language_code in language_codes:
            normalized_code = language_code.strip().lower()
            if not normalized_code or normalized_code in seen:
                continue
            seen.add(normalized_code)
            normalized.append(normalized_code)
        return normalized

    def store_language(self, store_code: str, fallback_language: str) -> str:
        """Resolve the language for a target store."""
        return STORE_LANGUAGE_MAP.get(store_code.upper(), fallback_language)

    def build_handle(self, title: str) -> str:
        """Build a Shopify-friendly handle from the blog title."""
        lowered = title.lower().strip()
        slug = re.sub(r"[^a-z0-9]+", "-", lowered)
        return slug.strip("-") or "blog-post"

    def build_article_payload(
        self,
        blog: dict[str, Any],
        translated_blog: BlogTranslation,
    ) -> dict[str, object]:
        """Build a Shopify article payload from a blog entry."""
        excerpt = translated_blog.excerpt
        summary_html = plain_text_to_html(excerpt) if excerpt else None
        payload: dict[str, object] = {
            "title": translated_blog.title,
            "author": blog.get("author"),
            "body_html": plain_text_to_html(translated_blog.content),
            "summary_html": summary_html,
            "tags": blog.get("tags", []),
            "published": self._coerce_bool(blog.get("is_published", False)),
            "handle": self.build_handle(translated_blog.title),
        }
        image_url = blog.get("image_url")
        if image_url:
            payload["image"] = {
                "url": image_url,
                "altText": blog.get("image_alt_text") or translated_blog.title,
            }
        return payload

    def resolve_translation(
        self,
        blog: dict[str, Any],
        target_language: str,
    ) -> BlogTranslation:
        """Resolve translated content, falling back to source values when needed."""
        if target_language == blog.get("source_language"):
            return BlogTranslation(
                title=blog.get("title", ""),
                excerpt=blog.get("excerpt"),
                content=blog.get("content") or html_to_plain_text(blog.get("content_html", "")),
            )

        translations = blog.get("translations", {})
        translation = translations.get(target_language)
        if not translation:
            raise ValueError(f"Translation for language '{target_language}' is not available")

        return BlogTranslation(**translation)

    def _coerce_bool(self, value: Any) -> bool:
        """Normalize truthy values that may come back from storage as strings."""
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"true", "1", "yes", "on"}:
                return True
            if normalized in {"false", "0", "no", "off", ""}:
                return False
        return bool(value)

    def get_all_blogs(self) -> tuple[list[dict[str, Any]], int]:
        """Get all blogs sorted by update date descending."""
        try:
            blogs = self.firebase.get_data(self.collection_name) or {}
            blogs_list = []
            for blog_id, blog_data in blogs.items():
                blog_entry = self._normalize_blog_payload(
                    {**blog_data, "id": blog_data.get("id", blog_id)}
                )
                blogs_list.append(blog_entry)

            blogs_list.sort(
                key=lambda item: str(item.get("updated_at") or item.get("created_at") or ""),
                reverse=True,
            )
            return blogs_list, len(blogs_list)
        except Exception as e:
            logger.error(f"Error getting all blogs: {e}")
            raise

    def get_blog(self, blog_id: str) -> dict[str, Any] | None:
        """Get a single blog by ID."""
        try:
            blog = self.firebase.get_data(self.collection_name, False, blog_id)
            if not blog:
                return None
            return self._normalize_blog_payload({**blog, "id": blog.get("id", blog_id)})
        except Exception as e:
            logger.error(f"Error getting blog {blog_id}: {e}")
            raise

    def create_blog(self, blog_data: dict[str, Any]) -> BlogResponse:
        """Create a new blog in Firebase."""
        try:
            blog_id = str(uuid.uuid4())
            now = datetime.now(UTC)
            payload = self._normalize_blog_payload(
                {
                    **blog_data,
                    "id": blog_id,
                    "created_at": now,
                    "updated_at": now,
                    "translations": blog_data.get("translations", {}),
                    "sync_map": blog_data.get("sync_map", {}),
                }
            )
            success = self.firebase.add_document(payload, self.collection_name)
            if not success:
                raise ValueError("Failed to create blog in Firebase")
            return BlogResponse(**payload)
        except Exception as e:
            logger.error(f"Error creating blog: {e}")
            raise

    def update_blog(self, blog_id: str, update_data: dict[str, Any]) -> BlogResponse | None:
        """Update an existing blog in Firebase."""
        try:
            existing = self.get_blog(blog_id)
            if not existing:
                return None

            payload = self._normalize_blog_payload(
                {**existing, **update_data, "updated_at": datetime.now(UTC)}
            )
            success = self.firebase.update_data(
                payload, self.collection_name, "set", False, blog_id
            )
            if not success:
                raise ValueError("Failed to update blog in Firebase")
            return BlogResponse(**payload)
        except Exception as e:
            logger.error(f"Error updating blog {blog_id}: {e}")
            raise

    def delete_blog(self, blog_id: str) -> bool:
        """Delete a blog from Firebase."""
        try:
            return self.firebase.delete_document(self.collection_name, blog_id)
        except Exception as e:
            logger.error(f"Error deleting blog {blog_id}: {e}")
            raise

    def prepare_create_payload(self, blog_data: dict[str, Any]) -> dict[str, Any]:
        """Prepare a create payload for blog persistence."""
        return {
            **blog_data,
            "target_stores": self.normalize_store_codes(blog_data.get("target_stores", [])),
            "source_store": str(blog_data.get("source_store", "FR")).upper(),
            "translations": {},
            "sync_map": {},
        }

    def prepare_update_payload(self, update_data: dict[str, Any]) -> dict[str, Any]:
        """Prepare an update payload for blog persistence."""
        payload = dict(update_data)
        if "target_stores" in payload and payload["target_stores"] is not None:
            payload["target_stores"] = self.normalize_store_codes(payload["target_stores"])
        if "source_store" in payload and payload["source_store"]:
            payload["source_store"] = str(payload["source_store"]).upper()
        return payload

    def translate_blog_content(
        self,
        blog_id: str,
        target_languages: list[str],
        ai_service: Any,
    ) -> BlogResponse | None:
        """Translate a blog into the requested languages."""
        blog = self.get_blog(blog_id)
        if not blog:
            return None

        translations = dict(blog.get("translations", {}))
        source_language = blog.get("source_language", "en")

        for target_language in self.normalize_language_codes(target_languages):
            if target_language == source_language:
                continue

            ai_result = ai_service.translate_blog(blog, source_language, target_language)
            translations[target_language] = BlogTranslation(
                title=ai_result.get("translated_title", blog.get("title", "")),
                excerpt=ai_result.get("translated_excerpt", blog.get("excerpt")),
                content=ai_result.get(
                    "translated_content",
                    blog.get("content") or html_to_plain_text(blog.get("content_html", "")),
                ),
            ).model_dump()

        return self.update_blog(blog_id, {"translations": translations})

    def delete_blog_with_shopify_cleanup(
        self,
        blog_id: str,
        shopify_service: Any,
    ) -> bool | None:
        """Delete Shopify articles referenced by the blog, then remove the blog."""
        blog = self.get_blog(blog_id)
        if not blog:
            return None

        sync_map = dict(blog.get("sync_map", {}))
        deletion_errors: list[str] = []
        for store_code, sync_reference in sync_map.items():
            if not isinstance(sync_reference, dict):
                continue
            article_id = sync_reference.get("article_id")
            if not article_id:
                continue
            try:
                shopify_service.delete_article(article_id, store_code)
            except Exception as exc:
                deletion_errors.append(f"{store_code}: {exc}")

        if deletion_errors:
            logger.error(
                "Failed to delete Shopify articles for blog %s before local deletion: %s",
                blog_id,
                "; ".join(deletion_errors),
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to delete synced Shopify articles before deleting the blog",
            )

        return self.delete_blog(blog_id)

    def sync_blog_to_shopify(
        self,
        blog_id: str,
        store_codes: list[str] | None,
        target_languages: list[str] | None,
        ai_service: Any,
        shopify_service: Any,
        blog_snapshot: dict[str, Any] | None = None,
    ) -> BlogResponse | None:
        """Sync a blog to Shopify stores, generating translations when needed."""
        blog = self.get_blog(blog_id)
        if not blog:
            return None

        if blog_snapshot:
            prepared_snapshot = self.prepare_update_payload(blog_snapshot)
            blog = self._normalize_blog_payload({**blog, **prepared_snapshot})

        source_store = blog.get("source_store", "FR").upper()
        requested_stores = store_codes or []
        sync_stores = self.normalize_store_codes(
            [source_store, *blog.get("target_stores", []), *requested_stores]
        )
        translations = dict(blog.get("translations", {}))
        sync_map = dict(blog.get("sync_map", {}))
        source_language = blog.get("source_language", "en")

        extra_languages = self.normalize_language_codes(target_languages or [])
        allowed_languages = set(extra_languages)
        if extra_languages:
            for target_language in extra_languages:
                if target_language == source_language:
                    continue
                ai_result = ai_service.translate_blog(blog, source_language, target_language)
                translations[target_language] = BlogTranslation(
                    title=ai_result.get("translated_title", blog.get("title", "")),
                    excerpt=ai_result.get("translated_excerpt", blog.get("excerpt")),
                    content=ai_result.get(
                        "translated_content",
                        blog.get("content") or html_to_plain_text(blog.get("content_html", "")),
                    ),
                ).model_dump()

        for store_code in sync_stores:
            existing_sync = sync_map.get(store_code)
            target_language = self.store_language(store_code, source_language)
            try:
                if target_language != source_language and target_language not in translations:
                    if allowed_languages and target_language not in allowed_languages:
                        raise ValueError(
                            f"Translation for language '{target_language}' was not selected"
                        )
                    ai_result = ai_service.translate_blog(blog, source_language, target_language)
                    translations[target_language] = BlogTranslation(
                        title=ai_result.get("translated_title", blog.get("title", "")),
                        excerpt=ai_result.get("translated_excerpt", blog.get("excerpt")),
                        content=ai_result.get(
                            "translated_content",
                            blog.get("content") or html_to_plain_text(blog.get("content_html", "")),
                        ),
                    ).model_dump()

                translated_blog = self.resolve_translation(
                    {**blog, "translations": translations},
                    target_language,
                )
                article_payload = self.build_article_payload(blog, translated_blog)
                shopify_blog = shopify_service.ensure_blog(
                    blog.get("shopify_blog_title", "PIM Blog"),
                    blog.get("shopify_blog_handle"),
                    store_code,
                    existing_sync.get("blog_id") if existing_sync else None,
                )
                shopify_blog_id = shopify_blog.get("id")
                if not shopify_blog_id:
                    raise ValueError(f"Shopify blog container unavailable for store {store_code}")

                existing_article_id = existing_sync.get("article_id") if existing_sync else None
                if existing_article_id:
                    synced_article = shopify_service.update_article(
                        shopify_blog_id,
                        existing_article_id,
                        article_payload,
                        store_code,
                    )
                    sync_status = "updated"
                else:
                    synced_article = shopify_service.create_article(
                        shopify_blog_id,
                        article_payload,
                        store_code,
                    )
                    sync_status = "created"

                sync_map[store_code] = BlogSyncReference(
                    store_code=store_code,
                    language=target_language,
                    blog_id=shopify_service.strip_shopify_gid(shopify_blog_id),
                    article_id=shopify_service.strip_shopify_gid(synced_article.get("id")),
                    article_handle=synced_article.get("handle") or str(article_payload["handle"]),
                    synced_at=datetime.now(UTC),
                    status=sync_status,
                    last_sync_result=(
                        f"Blog synced to store {store_code} ({target_language}) as "
                        f"'{translated_blog.title}'."
                    ),
                    error=None,
                ).model_dump()
            except Exception as store_error:
                logger.error(
                    "Error syncing blog %s to store %s: %s",
                    blog_id,
                    store_code,
                    store_error,
                )
                sync_map[store_code] = BlogSyncReference(
                    store_code=store_code,
                    language=target_language,
                    blog_id=existing_sync.get("blog_id") if existing_sync else None,
                    article_id=existing_sync.get("article_id") if existing_sync else None,
                    article_handle=existing_sync.get("article_handle") if existing_sync else None,
                    synced_at=datetime.now(UTC),
                    status="failed",
                    last_sync_result=f"Failed to sync blog to store {store_code}.",
                    error=str(store_error),
                ).model_dump()

        return self.update_blog(
            blog_id,
            {
                "content": normalize_blog_content(
                    blog.get("content") or html_to_plain_text(blog.get("content_html", ""))
                ),
                "content_html": plain_text_to_html(
                    blog.get("content") or html_to_plain_text(blog.get("content_html", ""))
                ),
                "translations": translations,
                "sync_map": sync_map,
            },
        )


blog_service = BlogService()
