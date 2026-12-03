"""
Product metafields service.

Enforces category-defined metafield keys for product-level metafield updates.
"""

import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlparse

from config.constants import SHOPIFY_METAFIELD_DEFINITION_TYPES
from services.firebase_service import FirebaseService
from services.shopify_category_mapping_service import shopify_category_mapping_service
from utils.logging_config import get_logger

_REFERENCE_TYPES = frozenset(
    {
        "article_reference",
        "collection_reference",
        "company_reference",
        "customer_reference",
        "file_reference",
        "metaobject_reference",
        "mixed_reference",
        "page_reference",
        "product_reference",
        "product_taxonomy_value_reference",
        "variant_reference",
    }
)
_LIST_TYPES = frozenset(t for t in SHOPIFY_METAFIELD_DEFINITION_TYPES if t.startswith("list."))
_JSON_OBJECT_TYPES = frozenset(
    {
        "link",
        "money",
        "dimension",
        "volume",
        "weight",
        "rating",
        "rich_text_field",
    }
)
_GID_PATTERN = re.compile(r"^gid://shopify/[A-Za-z]+/\d+$")
logger = get_logger(__name__)


class ProductMetafieldsService:
    """Service for validating and normalizing product metafields."""

    SUPPORTED_SHOPIFY_TYPES = SHOPIFY_METAFIELD_DEFINITION_TYPES
    NORMAL_TEXT_MAX_LENGTH = 25000
    SINGLE_LINE_MAX_LENGTH = 255

    def __init__(self) -> None:
        self.firebase_service = FirebaseService()

    @staticmethod
    def _coerce_legacy_value_type(raw_value_type: str) -> str:
        value_type = str(raw_value_type or "").strip().lower()
        if value_type == "text_option":
            return "single_line_text_field"
        if value_type == "normal_text":
            return "multi_line_text_field"
        return ""

    def _normalize_definition(self, raw_definition: Any) -> dict[str, Any]:
        """
        Normalize category metafield definition to a typed shape.

        Backward compatible with legacy definitions where value is a plain default string.
        """
        if isinstance(raw_definition, dict):
            shopify_type = str(raw_definition.get("shopify_type") or "").strip()
            if not shopify_type:
                shopify_type = self._coerce_legacy_value_type(
                    raw_definition.get("value_type") or ""
                )
            if shopify_type not in self.SUPPORTED_SHOPIFY_TYPES:
                shopify_type = "multi_line_text_field"

            default_value = str(raw_definition.get("default_value") or "")

            raw_options = raw_definition.get("value_options") or []
            value_options: list[str] = []
            if isinstance(raw_options, list):
                value_options = [
                    str(option).strip() for option in raw_options if str(option).strip()
                ]
            elif isinstance(raw_options, str):
                value_options = [item.strip() for item in raw_options.split(",") if item.strip()]

            return {
                "shopify_type": shopify_type,
                "default_value": default_value,
                "value_options": value_options,
            }

        return {
            "shopify_type": "multi_line_text_field",
            "default_value": str(raw_definition or ""),
            "value_options": [],
        }

    def _validate_value_by_type(
        self,
        key: str,
        value: Any,
        definition: dict[str, Any] | None,
    ) -> str:
        """Validate product metafield value using category metafield definition."""
        normalized_definition = definition or {
            "shopify_type": "multi_line_text_field",
            "default_value": "",
            "value_options": [],
        }
        shopify_type = str(
            normalized_definition.get("shopify_type") or "multi_line_text_field"
        ).strip()
        value_options = normalized_definition.get("value_options", [])
        candidate = "" if value is None else str(value).strip()

        if shopify_type == "multi_line_text_field":
            if len(candidate) > self.NORMAL_TEXT_MAX_LENGTH:
                raise ValueError(
                    "Metafield "
                    f"'{key}' exceeds maximum length of "
                    f"{self.NORMAL_TEXT_MAX_LENGTH} characters."
                )
            return candidate

        if shopify_type == "single_line_text_field":
            if len(candidate) > self.SINGLE_LINE_MAX_LENGTH:
                raise ValueError(
                    "Metafield "
                    f"'{key}' exceeds maximum length of "
                    f"{self.SINGLE_LINE_MAX_LENGTH} characters."
                )
            if candidate and value_options and candidate not in value_options:
                raise ValueError(
                    f"Invalid value for metafield '{key}'. "
                    "Allowed options: "
                    f"{', '.join(value_options) if value_options else '(none configured)'}."
                )
            return candidate

        if shopify_type == "boolean":
            if candidate == "":
                return ""

            lowered = candidate.lower()
            if lowered in {"true", "1", "yes", "on"}:
                return "true"
            if lowered in {"false", "0", "no", "off"}:
                return "false"
            raise ValueError(f"Metafield '{key}' must be true or false.")

        if shopify_type == "number_integer":
            if candidate == "":
                return ""

            try:
                parsed = int(candidate)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Metafield '{key}' must be a whole number.") from exc
            return str(parsed)

        if shopify_type == "number_decimal":
            if candidate == "":
                return ""

            try:
                parsed_decimal: Decimal = Decimal(candidate)
            except (InvalidOperation, ValueError) as exc:
                raise ValueError(f"Metafield '{key}' must be a decimal number.") from exc
            return format(parsed_decimal.normalize(), "f")

        if shopify_type == "url":
            if candidate == "":
                return ""

            parsed_url = urlparse(candidate)
            scheme = parsed_url.scheme.lower()
            if scheme not in {"http", "https", "mailto", "sms", "tel"}:
                raise ValueError(
                    "Metafield "
                    f"'{key}' must use an allowed URL scheme "
                    "(https, http, mailto, sms, tel)."
                )
            if scheme in {"http", "https"} and not parsed_url.netloc:
                raise ValueError(f"Metafield '{key}' must be a valid URL.")
            if scheme in {"mailto", "sms", "tel"} and not (parsed_url.netloc or parsed_url.path):
                raise ValueError(f"Metafield '{key}' must be a valid {scheme} URL.")
            return candidate

        if shopify_type == "date":
            if candidate == "":
                return ""

            try:
                datetime.strptime(candidate, "%Y-%m-%d")
            except ValueError as exc:
                raise ValueError(f"Metafield '{key}' must use YYYY-MM-DD format.") from exc
            return candidate

        if shopify_type == "date_time":
            if candidate == "":
                return ""
            if len(candidate) > 128:
                raise ValueError(f"Metafield '{key}' value is too long.")
            return candidate

        if shopify_type == "color":
            if candidate == "":
                return ""

            if not candidate.startswith("#") or len(candidate) not in {4, 7}:
                raise ValueError(f"Metafield '{key}' must be a hex color like #FF6600.")

            hex_part = candidate[1:]
            if any(char not in "0123456789abcdefABCDEF" for char in hex_part):
                raise ValueError(f"Metafield '{key}' must be a valid hex color like #FF6600.")
            return candidate.upper()

        if shopify_type == "id":
            if candidate == "":
                return ""
            if len(candidate) > self.SINGLE_LINE_MAX_LENGTH:
                raise ValueError(
                    "Metafield "
                    f"'{key}' exceeds maximum length of "
                    f"{self.SINGLE_LINE_MAX_LENGTH} characters."
                )
            return candidate

        if shopify_type == "json":
            if candidate == "":
                return ""
            try:
                json.loads(candidate)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Metafield '{key}' must be valid JSON.") from exc
            if len(candidate) > self.NORMAL_TEXT_MAX_LENGTH:
                raise ValueError(
                    "Metafield "
                    f"'{key}' exceeds maximum length of "
                    f"{self.NORMAL_TEXT_MAX_LENGTH} characters."
                )
            return candidate

        if shopify_type in _JSON_OBJECT_TYPES:
            if candidate == "":
                return ""
            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Metafield '{key}' must be valid JSON.") from exc
            if not isinstance(parsed, dict):
                raise ValueError(f"Metafield '{key}' must be a JSON object.")
            if len(candidate) > self.NORMAL_TEXT_MAX_LENGTH:
                raise ValueError(
                    "Metafield "
                    f"'{key}' exceeds maximum length of "
                    f"{self.NORMAL_TEXT_MAX_LENGTH} characters."
                )
            return candidate

        if shopify_type in _LIST_TYPES:
            if candidate == "":
                return ""
            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Metafield '{key}' must be a JSON array.") from exc
            if not isinstance(parsed, list):
                raise ValueError(f"Metafield '{key}' must be a JSON array.")
            if len(candidate) > self.NORMAL_TEXT_MAX_LENGTH:
                raise ValueError(
                    "Metafield "
                    f"'{key}' exceeds maximum length of "
                    f"{self.NORMAL_TEXT_MAX_LENGTH} characters."
                )
            return candidate

        if shopify_type in _REFERENCE_TYPES:
            if candidate == "":
                return ""
            if not _GID_PATTERN.match(candidate):
                raise ValueError(
                    f"Metafield '{key}' must be a Shopify GID (e.g. gid://shopify/Product/123)."
                )
            return candidate

        if len(candidate) > self.NORMAL_TEXT_MAX_LENGTH:
            raise ValueError(
                "Metafield "
                f"'{key}' exceeds maximum length of "
                f"{self.NORMAL_TEXT_MAX_LENGTH} characters."
            )
        return candidate

    def normalize_for_product_update(
        self,
        product_data: dict[str, Any],
        incoming_metafields: dict[str, Any],
    ) -> dict[str, str]:
        """
        Validate incoming product metafields against category schema and normalize values.

        Rules:
        - Metafield keys are defined only at category level (Settings -> Categories).
        - Product-level updates may only edit values for those existing keys.
        """
        raw_category_id = product_data.get("category_id", "")
        category_id = str(raw_category_id).strip()
        if not category_id or category_id == "0":
            raise ValueError(
                "Cannot update product metafields without a category. "
                "Assign a category first and define metafields in Settings -> Categories."
            )
        category = self.firebase_service.get_category(category_id)
        if not category:
            raise ValueError(
                f"Category '{category_id}' not found. "
                "Metafield keys must be defined in Settings -> Categories."
            )

        raw_cat_mf = category.get("metafields")
        category_metafields_map: dict[str, Any] = {}
        if isinstance(raw_cat_mf, list):
            for mid in raw_cat_mf:
                kid = str(mid).strip()
                if not kid:
                    continue
                doc = self.firebase_service.get_metafield(kid)
                if doc:
                    category_metafields_map[kid] = doc
        elif isinstance(raw_cat_mf, dict):
            category_metafields_map = dict(raw_cat_mf)
        category_definitions = {
            key: self._normalize_definition(raw_definition)
            for key, raw_definition in category_metafields_map.items()
        }
        allowed_keys = set(category_definitions.keys())
        incoming_keys = set(incoming_metafields.keys())

        disallowed_keys = incoming_keys - allowed_keys
        if disallowed_keys:
            raise ValueError(
                "Invalid metafield key(s) for this category: "
                + ", ".join(sorted(disallowed_keys))
                + ". Add keys in Settings -> Categories first."
            )

        normalized: dict[str, str] = {}
        for key, definition in category_definitions.items():
            if key in incoming_metafields:
                candidate_value = incoming_metafields.get(key)
            else:
                candidate_value = definition.get("default_value") or ""

            normalized[key] = self._validate_value_by_type(key, candidate_value, definition)

        return normalized


product_metafields_service = ProductMetafieldsService()


class ProductTaxonomyService:
    """Load runtime product taxonomy and Shopify-facing taxonomy options."""

    def __init__(self) -> None:
        backend_dir = Path(__file__).resolve().parent.parent
        self._taxonomy_file_path = backend_dir / "taxonomy.json"
        self._full_taxonomy_file_path = backend_dir / "taxonomy_full.json"
        self._binding_taxonomy_file_path = backend_dir / "google_to_shopify.json"
        self.google_taxonomy = self._load_google_taxonomy()
        self.google_taxonomy_full = self._load_google_taxonomy_full()
        self.product_taxonomy_bindings = self._load_product_taxonomy_bindings()

    def _load_google_taxonomy(self) -> dict[str, str]:
        try:
            if self._binding_taxonomy_file_path.exists():
                with self._binding_taxonomy_file_path.open(encoding="utf-8") as file_obj:
                    binding_payload = json.load(file_obj)
                binding_mappings = binding_payload.get("mappings", {})
                taxonomy = {
                    str(category_id): (
                        str(binding.get("shopify_path") or "").strip()
                        or str(binding.get("shopify_title") or "").strip()
                    )
                    for category_id, binding in binding_mappings.items()
                    if isinstance(binding, dict)
                    and (
                        str(binding.get("shopify_path") or "").strip()
                        or str(binding.get("shopify_title") or "").strip()
                    )
                }
                logger.info(f"Loaded {len(taxonomy)} categories from google_to_shopify.json")
                return taxonomy

            with self._taxonomy_file_path.open(encoding="utf-8") as file_obj:
                taxonomy = cast(dict[str, str], json.load(file_obj))
                logger.info(f"Loaded {len(taxonomy)} categories from taxonomy.json")
            return taxonomy
        except Exception as exc:
            logger.error(f"Failed to load product taxonomy source: {exc}")
            return {}

    def _load_google_taxonomy_full(self) -> dict[str, str]:
        try:
            if self._binding_taxonomy_file_path.exists():
                return self.google_taxonomy

            with self._full_taxonomy_file_path.open(encoding="utf-8") as file_obj:
                taxonomy_full = cast(dict[str, str], json.load(file_obj))
            logger.info(f"Loaded {len(taxonomy_full)} categories from taxonomy_full.json")
            return taxonomy_full
        except Exception as exc:
            logger.error(f"Failed to load taxonomy_full.json: {exc}")
            return {}

    def _load_product_taxonomy_bindings(self) -> dict[str, dict[str, str]]:
        if not self._binding_taxonomy_file_path.exists():
            return {}

        try:
            with self._binding_taxonomy_file_path.open(encoding="utf-8") as file_obj:
                binding_payload = json.load(file_obj)
            raw_bindings = binding_payload.get("mappings", {})
            return {
                str(category_id): binding
                for category_id, binding in raw_bindings.items()
                if isinstance(binding, dict)
            }
        except Exception as exc:
            logger.error(f"Failed to load product taxonomy bindings payload: {exc}")
            return {}

    def get_product_category_display(
        self, category_id: Any, fallback_path: str = ""
    ) -> tuple[str, str | None]:
        """Resolve the product-facing Shopify category label/path for a category ID."""
        category_key = str(category_id or "").strip()
        if not category_key:
            return fallback_path, None

        shopify_path = shopify_category_mapping_service.get_shopify_category_path(category_key)
        shopify_title = shopify_category_mapping_service.get_shopify_category_title(category_key)
        if shopify_path:
            return shopify_path, shopify_title

        return fallback_path, None

    @staticmethod
    def normalize_product_category_fields(product_data: dict[str, Any]) -> dict[str, Any]:
        """Normalize category-related fields so old Firebase values don't break response models."""
        normalized_data = dict(product_data)

        category_id = normalized_data.get("category_id")
        if category_id is None:
            normalized_data["category_id"] = None
        else:
            normalized_data["category_id"] = str(category_id)

        category_title = normalized_data.get("category_title")
        if category_title is not None:
            normalized_data["category_title"] = str(category_title)

        categorie = normalized_data.get("categorie")
        if categorie is not None:
            normalized_data["categorie"] = str(categorie)

        return normalized_data

    def get_product_taxonomy_options(self) -> list[dict[str, str]]:
        """Return Shopify-facing category options for product category assignment."""
        options: list[dict[str, str]] = []

        for category_id in self.product_taxonomy_bindings:
            category_path = shopify_category_mapping_service.get_shopify_category_path(category_id)
            if not category_path:
                continue

            options.append(
                {
                    "category_id": str(category_id),
                    "category_path": category_path,
                }
            )

        options.sort(key=lambda item: item["category_path"].lower())
        return options


product_taxonomy_service = ProductTaxonomyService()
