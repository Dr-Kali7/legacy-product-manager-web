"""
Shopify category mapping service.

Resolves Product Manager taxonomy category IDs to Shopify taxonomy category IDs.
"""

import json
from pathlib import Path
from typing import Any

from utils.logging_config import get_logger

logger = get_logger(__name__)


class ShopifyCategoryMappingService:
    """Load and resolve Product Manager to Shopify category mappings."""

    def __init__(self) -> None:
        backend_dir = Path(__file__).resolve().parent.parent
        project_root_dir = backend_dir.parent
        self._mapping_path = backend_dir / "google_to_shopify.json"
        self._shopify_categories_export_path = project_root_dir / "shopify_category_ids.json"
        self._shopify_handle_titles = self._load_shopify_handle_titles()
        self._mapping = self._load_mapping()
        self._reverse_mapping = self._build_reverse_mapping(self._mapping)

    def _load_shopify_handle_titles(self) -> dict[str, str]:
        """Load official Shopify taxonomy titles keyed by handle."""
        if not self._shopify_categories_export_path.exists():
            return {}

        try:
            with self._shopify_categories_export_path.open(encoding="utf-8") as file_obj:
                payload = json.load(file_obj)

            categories = payload.get("categories", [])
            handle_titles: dict[str, str] = {}
            for category in categories:
                if not isinstance(category, dict):
                    continue
                handle = str(category.get("shopify_handle") or "").strip()
                title = str(category.get("title") or "").strip()
                if handle and title:
                    handle_titles[handle] = title
            return handle_titles
        except Exception as exc:
            logger.warning(
                "Failed to load Shopify category export from %s: %s",
                self._shopify_categories_export_path,
                exc,
            )
            return {}

    def _load_bindings_mapping(self) -> dict[str, dict[str, str]]:
        """Load flat bindings data generated from Google and Shopify taxonomy exports."""
        with self._mapping_path.open(encoding="utf-8") as file_obj:
            payload = json.load(file_obj)

        raw_mappings = payload.get("mappings", {})
        normalized_mapping: dict[str, dict[str, str]] = {}
        for google_id, binding in raw_mappings.items():
            if not isinstance(binding, dict):
                continue

            handle = str(binding.get("shopify_handle") or "").strip()
            gid = str(binding.get("shopify_gid") or "").strip()
            if not handle or not gid:
                continue

            normalized_mapping[str(google_id)] = {
                "shopify_handle": handle,
                "shopify_gid": gid,
                "google_title": str(binding.get("google_title") or "").strip(),
                "google_path": str(binding.get("google_path") or "").strip(),
                "shopify_title": str(binding.get("shopify_title") or "").strip(),
                "shopify_path": str(binding.get("shopify_path") or "").strip(),
            }

        logger.info(
            "Loaded %s Google-to-Shopify category bindings from %s",
            len(normalized_mapping),
            self._mapping_path,
        )
        return normalized_mapping

    def _load_mapping(self) -> dict[str, dict[str, str]]:
        """Load mapping data from the active flat taxonomy bindings file."""
        try:
            if self._mapping_path.exists():
                return self._load_bindings_mapping()
        except Exception as exc:
            logger.error(f"Failed to load Shopify category mapping file: {exc}")
            return {}
            logger.error(f"Shopify category mapping file not found at {self._mapping_path}")
        return {}

    def get_mapping(self, google_category_id: Any) -> dict[str, str] | None:
        """Return the mapping entry for a taxonomy category ID."""
        category_id = str(google_category_id or "").strip()
        if not category_id or category_id == "0":
            return None
        return self._mapping.get(category_id)

    def get_shopify_category_gid(self, google_category_id: Any) -> str | None:
        """Return the Shopify taxonomy GID for a taxonomy category ID."""
        mapping = self.get_mapping(google_category_id)
        if not mapping:
            return None
        return mapping.get("shopify_gid")

    def get_shopify_category_handle(self, google_category_id: Any) -> str | None:
        """Return the Shopify taxonomy handle for a taxonomy category ID."""
        mapping = self.get_mapping(google_category_id)
        if not mapping:
            return None
        return mapping.get("shopify_handle")

    def get_google_category_path(self, google_category_id: Any) -> str | None:
        """Return the category path for a Google or synthetic taxonomy category ID."""
        mapping = self.get_mapping(google_category_id)
        if not mapping:
            return None
        category_path = str(mapping.get("google_path") or "").strip()
        return category_path or None

    def get_shopify_category_title(self, google_category_id: Any) -> str | None:
        """Return the Shopify category title for a taxonomy category ID."""
        mapping = self.get_mapping(google_category_id)
        if not mapping:
            return None
        category_title = str(mapping.get("shopify_title") or "").strip()
        return category_title or None

    def get_shopify_category_path(self, google_category_id: Any) -> str | None:
        """Return the Shopify category path/title for a taxonomy category ID."""
        mapping = self.get_mapping(google_category_id)
        if not mapping:
            return None
        handle = str(mapping.get("shopify_handle") or "").strip()
        category_path = self._build_full_shopify_path(handle)
        if category_path:
            return category_path
        fallback_path = str(mapping.get("shopify_path") or "").strip()
        if not fallback_path:
            return None

        merged_path = self._merge_partial_shopify_path(mapping, fallback_path)
        return merged_path or fallback_path

    @staticmethod
    def _merge_partial_shopify_path(
        mapping: dict[str, str], partial_shopify_path: str
    ) -> str | None:
        """Recover a fuller Shopify path when only a partial path is stored.

        The active bindings file contains Shopify leaf/partial paths such as
        ``Cosmetics > Perfumes & Colognes`` or ``Decor > Home Fragrances``.
        When the full Shopify taxonomy export is unavailable, use the Google
        path as the ancestor source and append the Shopify-specific tail.
        """
        shopify_segments = [
            segment.strip()
            for segment in str(partial_shopify_path or "").split(" > ")
            if segment.strip()
        ]
        google_segments = [
            segment.strip()
            for segment in str(mapping.get("google_path") or "").split(" > ")
            if segment.strip()
        ]

        if not shopify_segments:
            return None

        if not google_segments or len(google_segments) <= len(shopify_segments):
            return partial_shopify_path or None

        missing_prefix_count = len(google_segments) - len(shopify_segments)
        prefix_segments = google_segments[:missing_prefix_count]
        return " > ".join(prefix_segments + shopify_segments)

    def _build_full_shopify_path(self, handle: str) -> str | None:
        """Reconstruct the full Shopify taxonomy path from a taxonomy handle."""
        cleaned_handle = str(handle or "").strip()
        if not cleaned_handle:
            return None

        if not self._shopify_handle_titles:
            return None

        segments = cleaned_handle.split("-")
        cumulative_handles = [segments[0]]
        for segment in segments[1:]:
            cumulative_handles.append(f"{cumulative_handles[-1]}-{segment}")

        titles: list[str] = []
        for cumulative_handle in cumulative_handles:
            title = self._shopify_handle_titles.get(cumulative_handle)
            if not title:
                return None
            titles.append(title)

        return " > ".join(titles)

    def get_parent_google_category_id(self, google_category_id: Any) -> str | None:
        """Return the parent/base category ID for a synthetic category ID."""
        category_id = str(google_category_id or "").strip()
        if not category_id or category_id == "0":
            return None

        mapping = self.get_mapping(category_id)
        parent_from_mapping = (
            str(mapping.get("parent_google_category_id") or "").strip() if mapping else ""
        )
        if parent_from_mapping:
            return parent_from_mapping

        if "-" in category_id:
            return category_id.split("-", 1)[0]
        return category_id

    @staticmethod
    def _build_reverse_mapping(mapping: dict[str, dict[str, str]]) -> dict[str, str]:
        """Build a reverse index from Shopify identifiers to taxonomy category IDs."""
        reverse_mapping: dict[str, str] = {}
        for google_id, values in mapping.items():
            handle = str(values.get("shopify_handle") or "").strip()
            gid = str(values.get("shopify_gid") or "").strip()
            if handle:
                reverse_mapping[handle] = google_id
            if gid:
                reverse_mapping[gid] = google_id
                gid_suffix = gid.rsplit("/", 1)[-1].strip()
                if gid_suffix:
                    reverse_mapping[gid_suffix] = google_id
        return reverse_mapping

    def get_google_category_id_for_shopify_value(self, shopify_value: Any) -> str | None:
        """Return the taxonomy category ID for a Shopify category gid/handle value."""
        value = str(shopify_value or "").strip()
        if not value:
            return None
        return self._reverse_mapping.get(value)

    def build_unmapped_warning(self, google_category_id: Any) -> str | None:
        """Build a user-facing warning for missing category mappings."""
        category_id = str(google_category_id or "").strip()
        if not category_id or category_id == "0":
            return "Product has no taxonomy category assigned, so no Shopify category was synced."
        if self.get_mapping(category_id):
            return None
        return (
            "No Shopify category mapping found for taxonomy category "
            f"'{category_id}'. Product sync continued without updating Shopify category."
        )


shopify_category_mapping_service = ShopifyCategoryMappingService()
