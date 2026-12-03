"""
Shopify Service - Handles all Shopify operations for the Product Manager.
"""

import base64
import json
import os
import re
import time
from typing import Any

import requests
from dotenv import load_dotenv

from config.constants import (
    SHOPIFY_ARTICLE_CREATE_MUTATION,
    SHOPIFY_ARTICLE_DELETE_MUTATION,
    SHOPIFY_ARTICLE_UPDATE_MUTATION,
    SHOPIFY_BLOG_CREATE_MUTATION,
    SHOPIFY_COLLECTION_ADD_PRODUCTS_MUTATION,
    SHOPIFY_COLLECTION_BY_HANDLE_QUERY,
    SHOPIFY_COLLECTION_CREATE_MUTATION,
    SHOPIFY_COLLECTION_UPDATE_MUTATION,
    SHOPIFY_EAV_METAFIELD_DEFINITION_CREATE_MUTATION,
    SHOPIFY_EAV_METAFIELD_DEFINITION_DELETE_MUTATION,
    SHOPIFY_EAV_METAOBJECT_BY_HANDLE_QUERY,
    SHOPIFY_EAV_METAOBJECT_DEFINITION_CREATE_MUTATION,
    SHOPIFY_EAV_METAOBJECT_DEFINITION_UPDATE_MUTATION,
    SHOPIFY_EAV_METAOBJECT_DEFINITIONS_PREFLIGHT_QUERY,
    SHOPIFY_EAV_METAOBJECT_ENTRY_CREATE_MUTATION,
    SHOPIFY_EAV_METAOBJECT_ENTRY_UPDATE_MUTATION,
    SHOPIFY_EAV_METAOBJECTS_BY_GIDS_QUERY,
    SHOPIFY_EAV_PRODUCT_METAFIELD_DEFINITIONS_PREFLIGHT_QUERY,
    SHOPIFY_FILE_CREATE_QUERY_TEMPLATE,
    SHOPIFY_GET_SHOP_PUBLICATIONS_TEMPLATE,
    SHOPIFY_GET_VARIANT_BY_ID_TEMPLATE,
    SHOPIFY_IMAGE_BY_ID_QUERY_TEMPLATE,
    SHOPIFY_IMAGE_DELETE_QUERY_TEMPLATE,
    SHOPIFY_IMAGE_GET_QUERY_TEMPLATE,
    SHOPIFY_IMAGE_STAGE_UPLOAD_TEMPLATE,
    SHOPIFY_IMAGE_UPDATE_QUERY_TEMPLATE,
    SHOPIFY_INVENTORY_ACTIVATE_TEMPLATE,
    SHOPIFY_INVENTORY_ITEM_TRACK_TEMPLATE,
    SHOPIFY_INVENTORY_SET_QUANTITIES_TEMPLATE,
    SHOPIFY_METAFIELD_DEFINITION_CREATE_MUTATION,
    SHOPIFY_METAFIELD_DEFINITION_DELETE_MUTATION,
    SHOPIFY_METAFIELD_DEFINITION_UPDATE_MUTATION,
    SHOPIFY_METAFIELD_DEFINITIONS_QUERY,
    SHOPIFY_METAFIELDS_SET_MUTATION,
    SHOPIFY_PRODUCT_CREATE_TEMPLATE,
    SHOPIFY_PRODUCT_DELETE_QUERY_TEMPLATE,
    SHOPIFY_PRODUCT_MEDIA_CREATE_MUTATION,
    SHOPIFY_PRODUCT_MEDIA_DELETE_MUTATION,
    SHOPIFY_PRODUCT_MEDIA_QUERY,
    SHOPIFY_PRODUCT_QUERY_TEMPLATE,
    SHOPIFY_PRODUCT_UPDATE_TEMPLATE,
    SHOPIFY_PRODUCT_VARIANT_APPEND_MEDIA_TEMPLATE,
    SHOPIFY_PRODUCT_VARIANT_CREATE_TEMPLATE,
    SHOPIFY_PRODUCT_VARIANT_DELETE_QUERY_TEMPLATE,
    SHOPIFY_PRODUCT_VARIANT_DETACH_MEDIA_TEMPLATE,
    SHOPIFY_PRODUCT_VARIANT_MEDIA_QUERY,
    SHOPIFY_PRODUCT_VARIANT_SKU_UPDATE_TEMPLATE,
    SHOPIFY_PRODUCT_VARIANT_UPDATE_TEMPLATE,
    SHOPIFY_PRODUCTS_PAGINATED_QUERY,
    SHOPIFY_PUBLISH_PRODUCT_MUTATION,
    SHOPIFY_VARIANT_SKUS_QUERY,
)
from models.image import ImageResponse
from models.product import (
    ShopifyMetafield,
    ShopifyMetafields,
    ShopifyProduct,
    ShopifyProductCreate,
    ShopifyProductUpdateRequest,
    ShopifyProductVariant,
    ShopifyProductVariantCreate,
    ShopifyProductVariantUpdate,
    ShopifyVariantSkus,
    VariantModel,
)
from services.firebase_service import FirebaseService
from services.shopify_category_mapping_service import shopify_category_mapping_service
from utils.logging_config import get_logger

load_dotenv()

logger = get_logger(__name__)


class ShopifyService:
    """Shopify Service - Handles all Shopify operations for the Product Manager."""

    def __init__(self, country: str | None = None):
        self.country = country or "FR"
        self._token_cache: dict[tuple[str, str], tuple[str, float]] = {}

    @staticmethod
    def _coerce_bool(value: Any) -> bool:
        """Normalize booleans that may be stored or submitted as strings."""
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"true", "1", "yes", "on"}:
                return True
            if normalized in {"false", "0", "no", "off", ""}:
                return False
        return bool(value)

    def __get_api_version(self, country: str) -> str:
        """Get the API version for the country."""
        return os.getenv(f"SHOPIFY_API_VERSION_{country.upper()}", "2025-10")

    def __get_env_value(
        self,
        country: str,
        key_prefix: str,
        override_prefix: str | None = None,
        default: str = "",
    ) -> str:
        """Get an env value, preferring an override namespace when provided."""
        country_code = country.upper()
        if override_prefix:
            override_key = key_prefix
            if override_key.startswith("SHOPIFY_"):
                override_key = override_key.removeprefix("SHOPIFY_")
            override_value = os.getenv(f"{override_prefix}_{override_key}_{country_code}")
            if override_value:
                return override_value
        return os.getenv(f"{key_prefix}_{country_code}", default)

    def __get_location_id(self, country: str) -> str | None:
        """Get the Shopify location GID for inventory updates, if configured."""
        return os.getenv(f"SHOPIFY_LOCATION_ID_{country.upper()}") or None

    def _enable_inventory_tracking(self, inventory_item_id: str, lang: str) -> None:
        """Set tracked=true on a Shopify inventory item so quantities can be managed."""
        data_json = {
            "query": SHOPIFY_INVENTORY_ITEM_TRACK_TEMPLATE,
            "variables": {"id": inventory_item_id, "input": {"tracked": True}},
        }
        payload = self.__shopify_request(data_json, lang)["data"]["inventoryItemUpdate"]
        if payload["userErrors"]:
            raise ValueError(f"inventoryItemUpdate errors: {payload['userErrors']}")

    def _activate_inventory_at_location(
        self, inventory_item_id: str, location_id: str, lang: str
    ) -> None:
        """
        Activate an inventory item at a location so quantities can be set there.

        Safe to call even if already active — Shopify returns a userError in that case
        which we intentionally ignore.
        """
        data_json = {
            "query": SHOPIFY_INVENTORY_ACTIVATE_TEMPLATE,
            "variables": {"inventoryItemId": inventory_item_id, "locationId": location_id},
        }
        payload = self.__shopify_request(data_json, lang)["data"]["inventoryActivate"]
        errors = payload.get("userErrors") or []
        already_active = any("already stocked" in str(e.get("message", "")).lower() for e in errors)
        if errors and not already_active:
            raise ValueError(f"inventoryActivate errors: {errors}")

    def sync_inventory_to_location(self, inventory_item_id: str, quantity: int, lang: str) -> None:
        """
        Enable tracking, activate at the configured warehouse location, and set quantity.

        Args:
            inventory_item_id: Shopify GID of the inventory item
            quantity: Absolute stock count from PIM
            lang: Store suffix (e.g. 'fr', 'de', 'AUBERVILLIERS')
        """
        country = (lang or self.country).upper()
        location_id = self.__get_location_id(country)
        if not location_id:
            logger.warning(
                "No SHOPIFY_LOCATION_ID_%s configured — skipping inventory sync", country
            )
            return
        self._enable_inventory_tracking(inventory_item_id, lang)
        self._activate_inventory_at_location(inventory_item_id, location_id, lang)
        variables = {
            "input": {
                "name": "available",
                "reason": "correction",
                "ignoreCompareQuantity": True,
                "quantities": [
                    {
                        "inventoryItemId": inventory_item_id,
                        "locationId": location_id,
                        "quantity": quantity,
                    }
                ],
            }
        }
        data_json = {"query": SHOPIFY_INVENTORY_SET_QUANTITIES_TEMPLATE, "variables": variables}
        response_json = self.__shopify_request(data_json, lang)
        errors = (
            response_json.get("data", {}).get("inventorySetQuantities", {}).get("userErrors", [])
        )
        if errors:
            logger.warning("Inventory sync userErrors for %s: %s", inventory_item_id, errors)

    def __get_store_domain(self, country: str, app_env_prefix: str | None = None) -> str:
        """Get the store domain for the country."""
        return self.__get_env_value(country, "SHOPIFY_STORE", app_env_prefix)

    def __get_token(self, country: str, app_env_prefix: str | None = None) -> str:
        """Get the token for the country."""
        generated_token = self.__get_generated_token(country, app_env_prefix)
        if generated_token:
            logger.info(
                "Using generated Shopify token for %s %s",
                app_env_prefix or "SHOPIFY",
                country.upper(),
            )
            return generated_token
        logger.info(
            "Using env Shopify token for %s %s",
            app_env_prefix or "SHOPIFY",
            country.upper(),
        )
        return self.__get_env_value(country, "SHOPIFY_TOKEN", app_env_prefix, "shpss_81..")

    def __get_app_client_id(self, country: str, app_env_prefix: str | None = None) -> str:
        """Get the app client ID for the country."""
        if app_env_prefix:
            country_code = country.upper()
            return os.getenv(f"{app_env_prefix}_API_APP_CLIENT_ID_{country_code}", "")
        return self.__get_env_value(country, "SHOPIFY_API_APP_CLIENT_ID")

    def __get_app_secret(self, country: str, app_env_prefix: str | None = None) -> str:
        """Get the app secret for the country."""
        if app_env_prefix:
            country_code = country.upper()
            return os.getenv(f"{app_env_prefix}_API_APP_SECRET_{country_code}", "")
        return self.__get_env_value(country, "SHOPIFY_API_APP_SECRET")

    def __get_generated_token(
        self,
        country: str,
        app_env_prefix: str | None = None,
    ) -> str:
        """Generate and cache a short-lived Shopify token when client credentials are configured."""
        if not app_env_prefix:
            return ""

        client_id = self.__get_app_client_id(country, app_env_prefix)
        client_secret = self.__get_app_secret(country, app_env_prefix)
        store_domain = self.__get_store_domain(country, app_env_prefix)

        if not client_id or not client_secret or not store_domain:
            return ""

        cache_key = (app_env_prefix, country.upper())
        cached_entry = self._token_cache.get(cache_key)
        now = time.time()
        if cached_entry and cached_entry[1] > now:
            return cached_entry[0]

        token_url = f"https://{store_domain}.myshopify.com/admin/oauth/access_token"
        payload = {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        }

        try:
            response = requests.post(
                token_url,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                data=payload,
                timeout=30,
            )
            response.raise_for_status()
            response_json: dict[str, Any] = response.json()
            access_token_value = response_json.get("access_token", "")
            expires_in = int(response_json.get("expires_in", 0) or 0)

            if not isinstance(access_token_value, str) or not access_token_value:
                return ""

            # Refresh one minute early to avoid edge-of-expiry failures during sync.
            expiry_ts = now + max(expires_in - 60, 60)
            self._token_cache[cache_key] = (access_token_value, expiry_ts)
            return access_token_value
        except Exception as exc:
            logger.error(
                "Failed to generate Shopify token for %s %s: %s",
                app_env_prefix,
                country.upper(),
                exc,
            )
            return ""

    def __get_url_token(self, country: str, app_env_prefix: str | None = None) -> tuple[str, str]:
        """Get the URL and token for the country."""
        store_domain = self.__get_store_domain(country, app_env_prefix)
        api_version = self.__get_api_version(country)
        token = self.__get_token(country, app_env_prefix)
        return (
            f"https://{store_domain}.myshopify.com/admin/api/{api_version}/graphql.json",
            token,
        )

    def __get_rest_url_token(
        self, country: str, app_env_prefix: str | None = None
    ) -> tuple[str, str]:
        """Get the REST base URL and token for the country."""
        store_domain = self.__get_store_domain(country, app_env_prefix)
        api_version = self.__get_env_value(
            country,
            "SHOPIFY_API_VERSION",
            app_env_prefix,
            "2025-10",
        )
        token = self.__get_token(country, app_env_prefix)
        return (
            f"https://{store_domain}.myshopify.com/admin/api/{api_version}",
            token,
        )

    def __shopify_request(
        self,
        data_json: dict,
        lang: str | None = None,
        app_env_prefix: str | None = None,
    ) -> dict:
        """Make a request to the Shopify API"""

        url, token = self.__get_url_token(lang or self.country, app_env_prefix)
        headers = {
            "Content-Type": "application/json",
            "X-Shopify-Access-Token": token,
        }
        error_data = ""
        try:
            for _ in range(3):
                try:
                    response = requests.post(url, headers=headers, json=data_json, timeout=30)
                    response.raise_for_status()
                    response_json: dict = response.json()
                    if response_json.get("errors"):
                        error_data = response_json["errors"][0]
                        raise Exception(response_json["errors"])
                    return response_json
                except Exception as e:
                    logger.error(f"Error making Shopify request: {e}")
                    if (
                        isinstance(error_data, dict)
                        and error_data.get("message").lower() == "throttled"
                    ):
                        time.sleep(1)
                    else:
                        break
            raise Exception(f"Failed to make Shopify request: {error_data}")
        except Exception as e:
            logger.error(f"Error making Shopify request: {e}\n\n{error_data}")
            print(url)
            raise e

    def __shopify_rest_request(
        self,
        method: str,
        endpoint: str,
        payload: dict[str, Any] | None = None,
        lang: str | None = None,
        app_env_prefix: str | None = None,
    ) -> dict:
        """Make a REST request to Shopify."""
        base_url, token = self.__get_rest_url_token(lang or self.country, app_env_prefix)
        headers = {
            "Content-Type": "application/json",
            "X-Shopify-Access-Token": token,
        }
        url = f"{base_url}{endpoint}"

        try:
            response = requests.request(
                method=method,
                url=url,
                headers=headers,
                json=payload,
                timeout=30,
            )
            response.raise_for_status()
            response_json: dict = response.json()
            return response_json
        except Exception as e:
            logger.error(f"Error making Shopify REST request: {method} {url} {e}\n\n{payload}")
            raise

    def __get_store_publication_channels(self, lang: str) -> list[str]:
        """Get available publication channel ids from shopify"""

        data_json = {"query": SHOPIFY_GET_SHOP_PUBLICATIONS_TEMPLATE}
        response_json = self.__shopify_request(data_json, lang)
        edges = response_json["data"]["publications"]["edges"]
        ids = [edge["node"]["id"] for edge in edges]

        return ids

    def _normalize_image_filename(self, filename: str) -> str:
        """Normalize image filename to a Shopify-safe value."""

        normalized_name = re.sub(r"[^\w.\-]+", "-", filename.strip())
        normalized_name = re.sub(r"-{2,}", "-", normalized_name).strip("-.")
        return normalized_name

    def get_product(
        self, sku: str, lang: str | None = None, return_global_ids: bool = False
    ) -> ShopifyProductVariant | None:
        """Get a product variant from shopify.

        Uses a field-scoped `sku:` query rather than a bare text search — Shopify's bare
        search is fuzzy/full-text and can match a *different* SKU (e.g. searching for
        "test1234demo" as a bare string returns "test123demo" instead). Also verifies the
        returned variant's own sku field matches exactly, as a second line of defense against
        ever silently returning the wrong variant to a caller that updates price/barcode/
        inventory/media on it.
        """
        if not lang:
            lang = self.country

        data_json = {
            "query": SHOPIFY_PRODUCT_QUERY_TEMPLATE,
            "variables": {
                "skuQuery": f"sku:{sku}",
            },
        }
        response_json = self.__shopify_request(data_json, lang)
        nodes = response_json["data"]["productVariants"]["nodes"]
        product_json = nodes[0] if nodes else None
        if not isinstance(product_json, dict):
            logger.error(f"Product with SKU {sku} not found")
            return None
        if product_json.get("sku") != sku:
            logger.error(
                "Shopify SKU search for %s returned a different variant (sku=%s) — "
                "treating as not found",
                sku,
                product_json.get("sku"),
            )
            return None

        inventory_item = product_json.pop("inventoryItem", None) or {}
        product_json["inventory_item_id"] = inventory_item.get("id")
        if not return_global_ids:
            product_json["id"] = product_json["id"].split("/")[-1]
            product_json["product"]["id"] = product_json["product"]["id"].split("/")[-1]
        return ShopifyProductVariant(**product_json)

    def get_variant_inventory_item_id(self, variant_id: str, lang: str | None = None) -> str | None:
        """Return the inventory item GID for a variant, or None if unavailable."""
        try:
            return self.__get_variant_model(variant_id, lang).inventory_item_id
        except Exception:
            return None

    def __get_variant_model(self, variant_id: str, lang: str | None = None) -> VariantModel:
        """Get a variant model from shopify"""
        if not lang:
            lang = self.country
        data_json = {
            "query": SHOPIFY_GET_VARIANT_BY_ID_TEMPLATE,
            "variables": {
                "id": variant_id,
            },
        }
        response_json = self.__shopify_request(data_json, lang)
        variant_json = response_json["data"]["productVariant"]
        return VariantModel.from_graphql_node(variant_json)

    def get_products(
        self,
        lang: str | None = None,
    ) -> dict[str, dict]:
        """Get all products from shopify"""

        if not lang:
            lang = self.country

        products: list[dict] = []
        cursor = None
        has_next_page = True

        while has_next_page:
            data_json = {
                "query": SHOPIFY_PRODUCTS_PAGINATED_QUERY,
                "variables": {
                    "first": 250,
                    "after": cursor,
                },
            }

            response_json = self.__shopify_request(data_json, lang)

            products_conn = response_json["data"]["products"]
            nodes = products_conn["nodes"]
            page_info = products_conn["pageInfo"]

            for product_json in nodes:
                products.append(product_json)

            has_next_page = page_info["hasNextPage"]
            cursor = page_info["endCursor"]

        return {product["id"]: product for product in products}

    def get_all_variant_skus(self, lang: str | None = None) -> set[str]:
        """Fetch every variant SKU listed on this Shopify store (paginated)."""
        country = lang or self.country
        skus: set[str] = set()
        cursor: str | None = None
        has_next_page = True

        while has_next_page:
            data_json = {
                "query": SHOPIFY_VARIANT_SKUS_QUERY,
                "variables": {"first": 250, "after": cursor},
            }
            response_json = self.__shopify_request(data_json, country)
            conn = response_json["data"]["productVariants"]
            for node in conn["nodes"]:
                sku = node.get("sku")
                if sku:
                    skus.add(sku)
            page_info = conn["pageInfo"]
            has_next_page = page_info["hasNextPage"]
            cursor = page_info["endCursor"]

        logger.debug("Fetched %s variant SKUs from Shopify store %s", len(skus), country)
        return skus

    def _format_graphql_errors(self, user_errors: list[dict[str, Any]]) -> str:
        """Format Shopify GraphQL user errors into a readable message."""
        formatted_errors = []
        for error in user_errors:
            field = ".".join(error.get("field", [])) if error.get("field") else "unknown"
            message = error.get("message", "Unknown Shopify error")
            formatted_errors.append(f"{field}: {message}")
        return "; ".join(formatted_errors)

    def normalize_shopify_gid(self, value: str | int | None, resource: str) -> str | None:
        """Return a Shopify GID for a resource when an ID value is provided."""
        if value is None:
            return None
        raw_value = str(value)
        if raw_value.startswith("gid://"):
            return raw_value
        return f"gid://shopify/{resource}/{raw_value}"

    def strip_shopify_gid(self, value: str | int | None) -> str | None:
        """Strip the numeric/object identifier from a Shopify GID."""
        if value is None:
            return None
        raw_value = str(value)
        if raw_value.startswith("gid://"):
            return raw_value.rsplit("/", 1)[-1]
        return raw_value

    def ensure_blog(
        self,
        blog_title: str,
        blog_handle: str | None = None,
        lang: str | None = None,
        existing_blog_id: str | None = None,
    ) -> dict[str, Any]:
        """Ensure a Shopify blog container exists and return it.

        Some Shopify app installs currently receive write access without read access
        for the blogs field. In that mode we cannot list existing blogs, so we prefer
        reusing a previously stored blog ID and otherwise create the container directly.
        """
        if existing_blog_id:
            return {"id": str(existing_blog_id)}

        normalized_handle = blog_handle.strip() if blog_handle else None

        payload = {"title": blog_title}
        if normalized_handle:
            payload["handle"] = normalized_handle

        response_json = self.__shopify_request(
            {
                "query": SHOPIFY_BLOG_CREATE_MUTATION,
                "variables": {"blog": payload},
            },
            lang,
            app_env_prefix="SHOPIFY_BLOG",
        )
        payload_data = response_json.get("data", {}).get("blogCreate", {})
        user_errors = payload_data.get("userErrors", [])
        if user_errors:
            raise ValueError(
                "Unable to create Shopify blog container with write-only access: "
                f"{self._format_graphql_errors(user_errors)}"
            )
        blog = payload_data.get("blog", {})
        return blog if isinstance(blog, dict) else {}

    def create_article(
        self,
        shopify_blog_id: str | int,
        article_data: dict[str, Any],
        lang: str | None = None,
    ) -> dict[str, Any]:
        """Create a Shopify article inside a blog container."""
        blog_gid = self.normalize_shopify_gid(shopify_blog_id, "Blog")

        payload: dict[str, Any] = {
            "blogId": blog_gid,
            "title": article_data["title"],
            "body": article_data["body_html"],
            "isPublished": self._coerce_bool(article_data.get("published", False)),
            "tags": article_data.get("tags", []),
        }
        if article_data.get("author"):
            payload["author"] = {"name": article_data["author"]}
        if article_data.get("summary_html"):
            payload["summary"] = article_data["summary_html"]
        if article_data.get("handle"):
            payload["handle"] = article_data["handle"]
        if article_data.get("image"):
            payload["image"] = article_data["image"]

        response_json = self.__shopify_request(
            {
                "query": SHOPIFY_ARTICLE_CREATE_MUTATION,
                "variables": {"article": payload},
            },
            lang,
            app_env_prefix="SHOPIFY_BLOG",
        )
        payload_data = response_json.get("data", {}).get("articleCreate", {})
        user_errors = payload_data.get("userErrors", [])
        if user_errors:
            raise ValueError(self._format_graphql_errors(user_errors))
        article = payload_data.get("article", {})
        return article if isinstance(article, dict) else {}

    def update_article(
        self,
        shopify_blog_id: str | int,
        article_id: str | int,
        article_data: dict[str, Any],
        lang: str | None = None,
    ) -> dict[str, Any]:
        """Update a Shopify article inside a blog container."""
        payload: dict[str, Any] = {
            "title": article_data["title"],
            "body": article_data["body_html"],
            "isPublished": self._coerce_bool(article_data.get("published", False)),
            "tags": article_data.get("tags", []),
        }
        if article_data.get("author"):
            payload["author"] = {"name": article_data["author"]}
        if article_data.get("summary_html"):
            payload["summary"] = article_data["summary_html"]
        if article_data.get("handle"):
            payload["handle"] = article_data["handle"]
        if article_data.get("image"):
            payload["image"] = article_data["image"]

        article_gid = str(article_id)
        if not article_gid.startswith("gid://"):
            article_gid = self.normalize_shopify_gid(article_id, "Article") or str(article_id)

        response_json = self.__shopify_request(
            {
                "query": SHOPIFY_ARTICLE_UPDATE_MUTATION,
                "variables": {
                    "id": article_gid,
                    "article": payload,
                },
            },
            lang,
            app_env_prefix="SHOPIFY_BLOG",
        )
        payload_data = response_json.get("data", {}).get("articleUpdate", {})
        user_errors = payload_data.get("userErrors", [])
        if user_errors:
            raise ValueError(self._format_graphql_errors(user_errors))
        article = payload_data.get("article", {})
        return article if isinstance(article, dict) else {}

    def delete_article(self, article_id: str | int, lang: str | None = None) -> str | None:
        """Delete a Shopify article."""
        article_gid = self.normalize_shopify_gid(article_id, "Article")
        if not article_gid:
            return None

        response_json = self.__shopify_request(
            {
                "query": SHOPIFY_ARTICLE_DELETE_MUTATION,
                "variables": {"id": article_gid},
            },
            lang,
            app_env_prefix="SHOPIFY_BLOG",
        )
        payload_data = response_json.get("data", {}).get("articleDelete", {})
        user_errors = payload_data.get("userErrors", [])
        if user_errors:
            raise ValueError(self._format_graphql_errors(user_errors))
        deleted_article_id = payload_data.get("deletedArticleId")
        return self.strip_shopify_gid(deleted_article_id)

    def get_collection_by_handle(
        self,
        handle: str,
        lang: str | None = None,
    ) -> dict[str, Any] | None:
        """Get a collection by handle for a specific Shopify store."""
        normalized_handle = str(handle or "").strip()
        if not normalized_handle:
            return None

        response_json = self.__shopify_request(
            {
                "query": SHOPIFY_COLLECTION_BY_HANDLE_QUERY,
                "variables": {"query": f"handle:{normalized_handle}"},
            },
            lang,
        )
        nodes = response_json.get("data", {}).get("collections", {}).get("nodes", [])
        if not isinstance(nodes, list) or not nodes:
            return None
        collection = nodes[0]
        return collection if isinstance(collection, dict) else None

    def create_collection(
        self,
        title: str,
        description_html: str | None,
        image_url: str | None = None,
        handle: str | None = None,
        lang: str | None = None,
    ) -> dict[str, Any]:
        """Create a Shopify manual collection."""
        payload: dict[str, Any] = {"title": title}
        if description_html:
            payload["descriptionHtml"] = description_html
        if handle:
            payload["handle"] = handle
        if image_url:
            payload["image"] = {"src": image_url, "altText": title}

        response_json = self.__shopify_request(
            {
                "query": SHOPIFY_COLLECTION_CREATE_MUTATION,
                "variables": {"input": payload},
            },
            lang,
        )
        result = response_json.get("data", {}).get("collectionCreate", {})
        user_errors = result.get("userErrors", [])
        if user_errors:
            raise ValueError(self._format_graphql_errors(user_errors))
        collection = result.get("collection")
        if not isinstance(collection, dict):
            raise ValueError("Shopify did not return a created collection.")
        return collection

    def update_collection(
        self,
        collection_id: str | int,
        title: str,
        description_html: str | None,
        image_url: str | None = None,
        handle: str | None = None,
        lang: str | None = None,
    ) -> dict[str, Any]:
        """Update a Shopify manual collection."""
        collection_gid = self.normalize_shopify_gid(collection_id, "Collection")
        if not collection_gid:
            raise ValueError("Invalid collection id.")

        payload: dict[str, Any] = {"id": collection_gid, "title": title}
        if description_html is not None:
            payload["descriptionHtml"] = description_html
        if handle:
            payload["handle"] = handle
        if image_url:
            payload["image"] = {"src": image_url, "altText": title}

        response_json = self.__shopify_request(
            {
                "query": SHOPIFY_COLLECTION_UPDATE_MUTATION,
                "variables": {"input": payload},
            },
            lang,
        )
        result = response_json.get("data", {}).get("collectionUpdate", {})
        user_errors = result.get("userErrors", [])
        if user_errors:
            raise ValueError(self._format_graphql_errors(user_errors))
        collection = result.get("collection")
        if not isinstance(collection, dict):
            raise ValueError("Shopify did not return an updated collection.")
        return collection

    def add_products_to_collection(
        self,
        collection_id: str | int,
        product_ids: list[str],
        lang: str | None = None,
    ) -> bool:
        """Attach products to a Shopify collection."""
        collection_gid = self.normalize_shopify_gid(collection_id, "Collection")
        if not collection_gid:
            raise ValueError("Invalid collection id.")

        normalized_ids = [
            self.normalize_shopify_gid(product_id, "Product")
            for product_id in product_ids
            if str(product_id or "").strip()
        ]
        normalized_ids = [pid for pid in normalized_ids if isinstance(pid, str) and pid]
        if not normalized_ids:
            return True

        for offset in range(0, len(normalized_ids), 200):
            batch_ids = normalized_ids[offset : offset + 200]
            response_json = self.__shopify_request(
                {
                    "query": SHOPIFY_COLLECTION_ADD_PRODUCTS_MUTATION,
                    "variables": {
                        "id": collection_gid,
                        "productIds": batch_ids,
                    },
                },
                lang,
            )
            result = response_json.get("data", {}).get("collectionAddProducts", {})
            user_errors = result.get("userErrors", [])
            if user_errors:
                raise ValueError(self._format_graphql_errors(user_errors))
        return True

    @staticmethod
    def _parse_definition_options(validations: list[dict[str, Any]] | None) -> list[str]:
        """Extract allowed option values from Shopify metafield validations."""
        if not validations:
            return []

        for validation in validations:
            name = str(validation.get("name") or "").strip().lower()
            raw_value = validation.get("value")
            if name not in {"choices", "allowed_values"} or raw_value in (None, ""):
                continue

            if isinstance(raw_value, list):
                return [str(item).strip() for item in raw_value if str(item).strip()]

            if isinstance(raw_value, str):
                stripped = raw_value.strip()
                if not stripped:
                    return []

                try:
                    parsed = json.loads(stripped)
                    if isinstance(parsed, list):
                        return [str(item).strip() for item in parsed if str(item).strip()]
                except json.JSONDecodeError:
                    pass

                return [item.strip() for item in re.split(r"[,/]", stripped) if item.strip()]

        return []

    def get_product_metafield_definitions(self, lang: str | None = None) -> list[dict[str, Any]]:
        """Fetch Shopify product metafield definitions for a specific store/locale."""
        if not lang:
            lang = self.country

        definitions: list[dict[str, Any]] = []
        cursor = None
        has_next_page = True

        while has_next_page:
            data_json = {
                "query": SHOPIFY_METAFIELD_DEFINITIONS_QUERY,
                "variables": {
                    "first": 100,
                    "after": cursor,
                },
            }

            response_json = self.__shopify_request(data_json, lang)
            connection = response_json["data"]["metafieldDefinitions"]
            nodes = connection["nodes"]
            page_info = connection["pageInfo"]

            for node in nodes:
                type_name = str((node.get("type") or {}).get("name") or "").strip()
                value_options = self._parse_definition_options(node.get("validations"))
                constraints = node.get("constraints") or {}
                constraint_values = constraints.get("values", {}).get("nodes", [])

                definitions.append(
                    {
                        "id": node.get("id"),
                        "name": node.get("name"),
                        "namespace": node.get("namespace"),
                        "key": node.get("key"),
                        "description": node.get("description"),
                        "type_name": type_name,
                        "value_options": value_options,
                        "constraint_key": constraints.get("key"),
                        "constraint_values": [
                            str(item.get("value")).strip()
                            for item in constraint_values
                            if str(item.get("value") or "").strip()
                        ],
                    }
                )

            has_next_page = bool(page_info["hasNextPage"])
            cursor = page_info["endCursor"]

        return definitions

    def create_metafield_definition(
        self, definition: dict[str, Any], lang: str | None = None
    ) -> dict[str, Any]:
        """Create a Shopify product metafield definition."""
        if not lang:
            lang = self.country

        data_json = {
            "query": SHOPIFY_METAFIELD_DEFINITION_CREATE_MUTATION,
            "variables": {"definition": definition},
        }
        response_json = self.__shopify_request(data_json, lang)
        payload = response_json["data"]["metafieldDefinitionCreate"]
        if payload["userErrors"]:
            raise ValueError(payload["userErrors"])
        created_definition = payload.get("createdDefinition")
        if not isinstance(created_definition, dict):
            raise ValueError("Shopify did not return a created metafield definition.")
        return dict(created_definition)

    def update_metafield_definition(
        self, definition: dict[str, Any], lang: str | None = None
    ) -> dict[str, Any]:
        """Update a Shopify product metafield definition."""
        if not lang:
            lang = self.country

        data_json = {
            "query": SHOPIFY_METAFIELD_DEFINITION_UPDATE_MUTATION,
            "variables": {"definition": definition},
        }
        response_json = self.__shopify_request(data_json, lang)
        payload = response_json["data"]["metafieldDefinitionUpdate"]
        if payload["userErrors"]:
            raise ValueError(payload["userErrors"])
        updated_definition = payload.get("updatedDefinition")
        if not isinstance(updated_definition, dict):
            raise ValueError("Shopify did not return an updated metafield definition.")
        return dict(updated_definition)

    def delete_metafield_definition(
        self,
        definition_id: str,
        lang: str | None = None,
        *,
        delete_all_associated_metafields: bool = False,
    ) -> str:
        """Delete a Shopify product metafield definition by ID."""
        if not lang:
            lang = self.country

        data_json = {
            "query": SHOPIFY_METAFIELD_DEFINITION_DELETE_MUTATION,
            "variables": {
                "id": definition_id,
                "deleteAllAssociatedMetafields": delete_all_associated_metafields,
            },
        }
        response_json = self.__shopify_request(data_json, lang)
        payload = response_json["data"]["metafieldDefinitionDelete"]
        if payload["userErrors"]:
            raise ValueError(payload["userErrors"])

        deleted_definition_id = str(payload.get("deletedDefinitionId") or "").strip()
        if not deleted_definition_id:
            raise ValueError("Shopify did not return a deleted metafield definition ID.")
        return deleted_definition_id

    def create_product(
        self,
        product: ShopifyProductCreate,
        variant: ShopifyProductVariantCreate,
        lang: str | None = None,
        stock: int | None = None,
    ) -> ShopifyProductVariant:
        """Create a product in shopify"""
        if not lang:
            lang = self.country

        variables = {"input": product.model_dump(exclude_none=True)}
        data_json = {"query": SHOPIFY_PRODUCT_CREATE_TEMPLATE, "variables": variables}
        response_json = self.__shopify_request(data_json, lang)

        payload = response_json["data"]["productCreate"]
        if payload["userErrors"]:
            raise ValueError(payload["userErrors"])

        payload = response_json["data"]["productCreate"]
        if payload["userErrors"]:
            raise ValueError(payload["userErrors"])

        product_shopify_data = payload.get("product")
        if not isinstance(product_shopify_data, dict):
            raise ValueError("Shopify did not return a created product.")
        product_gid = product_shopify_data.get("id", "")
        self.publish_product_in_shopify(product_gid, lang)

        variants_nodes = (product_shopify_data.get("variants") or {}).get("nodes") or []
        if not variants_nodes:
            raise ValueError("Shopify did not return a created variant for the product.")

        variant_shopify_data = variants_nodes[0]
        inventory_item = variant_shopify_data.get("inventoryItem") or {}
        inventory_item_id = inventory_item.get("id")
        if not inventory_item_id:
            raise ValueError("Shopify did not return an inventory item ID for the created variant.")

        variant_update = ShopifyProductVariantUpdate(
            id=variant_shopify_data["id"],
            price=variant.price,
            barcode=variant.barcode,
            inventoryItem={"sku": variant.sku},
        )
        success = self.update_product_variant(product_shopify_data["id"], variant_update, lang)
        if not success:
            errs = response_json["data"]["productCreate"]["userErrors"]
            raise Exception(f"Failed to create product variant: {errs}")

        variables_sku = {
            "id": inventory_item_id,
            "input": {"sku": variant.sku, "tracked": True},
        }
        data_json_sku = {
            "query": SHOPIFY_PRODUCT_VARIANT_SKU_UPDATE_TEMPLATE,
            "variables": variables_sku,
        }
        response_json_sku = self.__shopify_request(data_json_sku, lang)
        sku_update_payload = response_json_sku["data"]["inventoryItemUpdate"]
        if sku_update_payload["userErrors"]:
            raise ValueError(sku_update_payload["userErrors"])

        if stock is not None:
            self.set_inventory_quantity(inventory_item_id, stock, lang)

        metafields = [
            ShopifyMetafield(key=k, value=v)
            for k, v in product_shopify_data.get("metafields", {}).items()
        ]
        return ShopifyProductVariant(
            id=variant_shopify_data["id"],
            sku=variant.sku,
            title=variant_shopify_data["title"],
            price=variant.price,
            barcode=variant.barcode,
            inventoryQuantity=0,
            product=ShopifyProduct(
                id=product_shopify_data["id"],
                title=product_shopify_data["title"],
                metafields=ShopifyMetafields(nodes=metafields),
                variants=ShopifyVariantSkus(
                    nodes=product_shopify_data.get("variants", {}).get("nodes", [])
                ),
            ),
        )

    def _finalize_variant(
        self,
        product_gid: str,
        variant_gid: str,
        inventory_item_id: str,
        sku: str,
        price: str,
        barcode: str,
        stock: int | None,
        lang: str,
    ) -> None:
        """Set real sku/price/barcode, mark the inventory item tracked+SKU'd, and set stock.

        Shared finalize sequence for a newly-created variant, whether it came from
        `productCreate` (host's first variant set) or `productVariantsBulkCreate`
        (a member added to an already-pushed family).
        """
        variant_update = ShopifyProductVariantUpdate(
            id=variant_gid,
            price=price,
            barcode=barcode,
            inventoryItem={"sku": sku},
        )
        success = self.update_product_variant(product_gid, variant_update, lang)
        if not success:
            raise ValueError(f"Failed to finalize variant for sku {sku}")

        variables_sku = {"id": inventory_item_id, "input": {"sku": sku, "tracked": True}}
        data_json_sku = {
            "query": SHOPIFY_PRODUCT_VARIANT_SKU_UPDATE_TEMPLATE,
            "variables": variables_sku,
        }
        response_json_sku = self.__shopify_request(data_json_sku, lang)
        sku_update_payload = response_json_sku["data"]["inventoryItemUpdate"]
        if sku_update_payload["userErrors"]:
            raise ValueError(sku_update_payload["userErrors"])

        if stock is not None:
            self.set_inventory_quantity(inventory_item_id, stock, lang)

    def create_product_multi_variant(
        self,
        product: ShopifyProductCreate,
        variants: list[ShopifyProductVariantCreate],
        stocks_by_sku: dict[str, int],
        lang: str | None = None,
    ) -> dict[str, Any]:
        """Create a host product with N variants (one productOptions value per member).

        Returns {"product_gid": ..., "variants": {sku: {"variant_gid", "inventory_item_id"}}}.
        """
        if not lang:
            lang = self.country

        variables = {"input": product.model_dump(exclude_none=True)}
        data_json = {"query": SHOPIFY_PRODUCT_CREATE_TEMPLATE, "variables": variables}
        response_json = self.__shopify_request(data_json, lang)

        payload = response_json["data"]["productCreate"]
        if payload["userErrors"]:
            raise ValueError(payload["userErrors"])

        product_shopify_data = payload.get("product")
        if not isinstance(product_shopify_data, dict):
            raise ValueError("Shopify did not return a created product.")
        product_gid = product_shopify_data["id"]
        self.publish_product_in_shopify(product_gid, lang)

        variant_nodes = (product_shopify_data.get("variants") or {}).get("nodes") or []
        nodes_by_option_value = {
            (node.get("selectedOptions") or [{}])[0].get("value"): node for node in variant_nodes
        }

        result_variants: dict[str, dict[str, str]] = {}
        remaining: list[ShopifyProductVariantCreate] = []
        for variant in variants:
            option_value = variant.optionValues[0]["value"]
            node = nodes_by_option_value.get(option_value)
            if node is None:
                remaining.append(variant)
                continue
            inventory_item_id = (node.get("inventoryItem") or {}).get("id")
            if not inventory_item_id:
                raise ValueError(f"No inventory item returned for sku {variant.sku}")
            self._finalize_variant(
                product_gid=product_gid,
                variant_gid=node["id"],
                inventory_item_id=inventory_item_id,
                sku=variant.sku,
                price=variant.price,
                barcode=variant.barcode,
                stock=stocks_by_sku.get(variant.sku),
                lang=lang,
            )
            result_variants[variant.sku] = {
                "variant_gid": node["id"],
                "inventory_item_id": inventory_item_id,
            }

        if remaining:
            result_variants.update(
                self.add_variants_bulk(product_gid, remaining, stocks_by_sku, lang)
            )

        return {"product_gid": product_gid, "variants": result_variants}

    def add_variants_bulk(
        self,
        product_gid: str,
        variants: list[ShopifyProductVariantCreate],
        stocks_by_sku: dict[str, int],
        lang: str | None = None,
    ) -> dict[str, dict[str, str]]:
        """Add variants to an already-created host product via productVariantsBulkCreate.

        Returns {sku: {"variant_gid":..., "inventory_item_id":...}}.
        """
        if not lang:
            lang = self.country

        variants_bulk_input = [
            {
                "price": v.price,
                "barcode": v.barcode,
                "optionValues": [
                    {"optionName": ov["name"], "name": ov["value"]} for ov in v.optionValues
                ],
                "inventoryItem": {"sku": v.sku, "tracked": True},
            }
            for v in variants
        ]
        variables = {"productId": product_gid, "variants": variants_bulk_input}
        data_json = {"query": SHOPIFY_PRODUCT_VARIANT_CREATE_TEMPLATE, "variables": variables}
        response_json = self.__shopify_request(data_json, lang)

        payload = response_json["data"]["productVariantsBulkCreate"]
        if payload["userErrors"]:
            raise ValueError(payload["userErrors"])

        variant_nodes = (payload.get("product") or {}).get("variants", {}).get("nodes") or []
        nodes_by_sku = {
            (node.get("inventoryItem") or {}).get("sku"): node for node in variant_nodes
        }

        result_variants: dict[str, dict[str, str]] = {}
        for variant in variants:
            node = nodes_by_sku.get(variant.sku)
            if node is None:
                raise ValueError(f"Could not match bulk-created variant for sku {variant.sku}")
            inventory_item_id = (node.get("inventoryItem") or {}).get("id")
            if not inventory_item_id:
                raise ValueError(f"No inventory item returned for sku {variant.sku}")
            self._finalize_variant(
                product_gid=product_gid,
                variant_gid=node["id"],
                inventory_item_id=inventory_item_id,
                sku=variant.sku,
                price=variant.price,
                barcode=variant.barcode,
                stock=stocks_by_sku.get(variant.sku),
                lang=lang,
            )
            result_variants[variant.sku] = {
                "variant_gid": node["id"],
                "inventory_item_id": inventory_item_id,
            }
        return result_variants

    def remove_variants_bulk(
        self, product_gid: str, variant_gids: list[str], lang: str | None = None
    ) -> bool:
        """Remove variants from a host product via productVariantsBulkDelete."""
        if not lang:
            lang = self.country
        if not variant_gids:
            return True

        variables = {"productId": product_gid, "variantIds": variant_gids}
        data_json = {
            "query": SHOPIFY_PRODUCT_VARIANT_DELETE_QUERY_TEMPLATE,
            "variables": variables,
        }
        response_json = self.__shopify_request(data_json, lang)
        payload = response_json["data"]["productVariantsBulkDelete"]
        if payload["userErrors"]:
            raise ValueError(payload["userErrors"])
        return True

    def _build_variant_bulk_input(
        self, original: VariantModel, updated: ShopifyProductVariantUpdate
    ) -> dict:
        """
        Returns a ProductVariantsBulkInput dict with only changed fields.
        Must always include 'id'.
        """
        payload: dict = {"id": updated.id}

        if updated.price is not None and updated.price != original.price:
            payload["price"] = updated.price

        if updated.barcode != original.barcode:
            payload["barcode"] = updated.barcode

        return payload

    def update_product_variant(
        self,
        product_id: str,
        variant: ShopifyProductVariantUpdate,
        lang: str | None = None,
    ) -> bool:
        """Update a product variant in shopify"""
        if not lang:
            lang = self.country

        variant_model = self.__get_variant_model(variant.id, lang)

        variant_bulk_input = self._build_variant_bulk_input(variant_model, variant)
        variables = {"productId": product_id, "variants": [variant_bulk_input]}
        data_json = {
            "query": SHOPIFY_PRODUCT_VARIANT_UPDATE_TEMPLATE,
            "variables": variables,
        }
        response_json = self.__shopify_request(data_json, lang)
        if response_json["data"]["productVariantsBulkUpdate"]["userErrors"]:
            return False

        if not variant_model.tracked and variant_model.inventory_item_id:
            variables_track = {
                "id": variant_model.inventory_item_id,
                "input": {"tracked": True},
            }
            data_json_track = {
                "query": SHOPIFY_PRODUCT_VARIANT_SKU_UPDATE_TEMPLATE,
                "variables": variables_track,
            }
            self.__shopify_request(data_json_track, lang)

        return True

    def get_variant_media_ids(self, variant_id: str, lang: str | None = None) -> list[str]:
        """Return the GIDs of all media currently attached to a specific variant (live query)."""
        if not lang:
            lang = self.country
        data_json = {
            "query": SHOPIFY_PRODUCT_VARIANT_MEDIA_QUERY,
            "variables": {"id": variant_id},
        }
        response_json = self.__shopify_request(data_json, lang)
        variant = (response_json.get("data") or {}).get("productVariant") or {}
        nodes = (variant.get("media") or {}).get("nodes") or []
        return [str(node["id"]) for node in nodes if node.get("id")]

    def sync_variant_media(
        self,
        product_id: str,
        variant_id: str,
        media_ids: list[str],
        lang: str | None = None,
    ) -> bool:
        """Make a variant's attached media match `media_ids` exactly.

        Does not touch any other variant's media or the product's own media list — safe to
        call for a product that has other variants with their own images.

        A Shopify variant holds only one attached media at a time. Each `variantMedia` entry
        accepts a single id, and a variant already holding media rejects further appends —
        detach must run before append. Diffing against current live media keeps repeated
        calls idempotent instead of accumulating stale images.
        """
        if not lang:
            lang = self.country
        wanted = {media_id for media_id in media_ids if media_id}
        current = set(self.get_variant_media_ids(variant_id, lang))
        to_append = list(wanted - current)
        to_detach = list(current - wanted)
        success = True

        for media_id in to_detach:
            data_json = {
                "query": SHOPIFY_PRODUCT_VARIANT_DETACH_MEDIA_TEMPLATE,
                "variables": {
                    "productId": product_id,
                    "variantMedia": [{"variantId": variant_id, "mediaIds": [media_id]}],
                },
            }
            response_json = self.__shopify_request(data_json, lang)
            errors = response_json["data"]["productVariantDetachMedia"]["userErrors"]
            if errors:
                logger.warning("Variant media detach userErrors for %s: %s", variant_id, errors)
                success = False

        for media_id in to_append:
            data_json = {
                "query": SHOPIFY_PRODUCT_VARIANT_APPEND_MEDIA_TEMPLATE,
                "variables": {
                    "productId": product_id,
                    "variantMedia": [{"variantId": variant_id, "mediaIds": [media_id]}],
                },
            }
            response_json = self.__shopify_request(data_json, lang)
            errors = response_json["data"]["productVariantAppendMedia"]["userErrors"]
            if errors:
                logger.warning("Variant media append userErrors for %s: %s", variant_id, errors)
                success = False

        return success

    def set_inventory_quantity(
        self,
        inventory_item_id: str,
        quantity: int,
        lang: str | None = None,
    ) -> None:
        """
        Set the available inventory quantity for a variant.

        Args:
            inventory_item_id: Shopify GID of the inventory item
            quantity: Absolute quantity to set
            lang: Country/language code used to resolve store and location
        """
        country = (lang or self.country).upper()
        location_id = self.__get_location_id(country)
        if not location_id:
            logger.warning(
                "No SHOPIFY_LOCATION_ID_%s configured — skipping inventory sync", country
            )
            return
        variables = {
            "input": {
                "name": "available",
                "reason": "correction",
                "ignoreCompareQuantity": True,
                "quantities": [
                    {
                        "inventoryItemId": inventory_item_id,
                        "locationId": location_id,
                        "quantity": quantity,
                    }
                ],
            }
        }
        data_json = {"query": SHOPIFY_INVENTORY_SET_QUANTITIES_TEMPLATE, "variables": variables}
        response_json = self.__shopify_request(data_json, lang)
        errors = (
            response_json.get("data", {}).get("inventorySetQuantities", {}).get("userErrors", [])
        )
        if errors:
            logger.warning("Inventory sync userErrors for %s: %s", inventory_item_id, errors)

    def update_product(
        self, sku: str, product: ShopifyProductUpdateRequest, lang: str | None = None
    ) -> ShopifyProductVariant | None:
        """Update a product in shopify"""
        if not lang:
            lang = self.country

        variables: dict[str, Any] = {
            "product": {
                "id": ("gid://shopify/Product/" + product.product_id)
                if not product.product_id.startswith("gid://")
                else product.product_id
            }
        }
        if product.title:
            variables["product"]["title"] = product.title
        if product.status:
            variables["product"]["status"] = product.status
        if product.description_html is not None:
            variables["product"]["descriptionHtml"] = product.description_html
        if product.category:
            variables["product"]["category"] = product.category
        if product.vendor:
            variables["product"]["vendor"] = product.vendor
        metafields_payload: list[dict[str, Any]] = []
        if product.metafields:
            metafields_payload.extend(m.model_dump() for m in product.metafields)
        if product.category_attributes_metaobject_gids is not None:
            gid_nodes: list[str] = []
            for gid in product.category_attributes_metaobject_gids:
                g = str(gid).strip()
                if not g:
                    continue
                if not g.startswith("gid://"):
                    g = f"gid://shopify/Metaobject/{g.rsplit('/', 1)[-1]}"
                gid_nodes.append(g)
            metafields_payload.append(
                {
                    "namespace": "custom",
                    "key": "category_attributes",
                    "type": "list.metaobject_reference",
                    "value": json.dumps(gid_nodes),
                }
            )
        if metafields_payload:
            variables["product"]["metafields"] = metafields_payload
        data_json = {"query": SHOPIFY_PRODUCT_UPDATE_TEMPLATE, "variables": variables}
        response_json = self.__shopify_request(data_json, lang)
        payload = (response_json.get("data") or {}).get("productUpdate") or {}
        user_errors = payload.get("userErrors") or []
        if user_errors:
            raise ValueError(self._format_graphql_errors(user_errors))
        product_shopify_data_final = self.get_product(sku, lang)

        return product_shopify_data_final

    @staticmethod
    def _normalize_media_gid(value: str | None) -> str | None:
        if not value:
            return None
        media_id = str(value).strip()
        if not media_id:
            return None
        if media_id.startswith("gid://"):
            return media_id
        return f"gid://shopify/MediaImage/{media_id.rsplit('/', 1)[-1]}"

    def create_product_media_from_url(
        self,
        product_id: str,
        image_url: str,
        alt: str | None = None,
        lang: str | None = None,
    ) -> dict[str, Any]:
        """Attach a product image to Shopify from a public Firebase URL."""
        if not lang:
            lang = self.country
        product_gid = self.normalize_shopify_gid(product_id, "Product")
        if not product_gid:
            raise ValueError("Shopify product id is required to create product media")

        media_input: dict[str, Any] = {
            "mediaContentType": "IMAGE",
            "originalSource": image_url,
        }
        if alt:
            media_input["alt"] = alt

        data_json = {
            "query": SHOPIFY_PRODUCT_MEDIA_CREATE_MUTATION,
            "variables": {"productId": product_gid, "media": [media_input]},
        }
        response_json = self.__shopify_request(data_json, lang)
        payload = (response_json.get("data") or {}).get("productCreateMedia") or {}
        media_errors = payload.get("mediaUserErrors") or []
        if media_errors:
            raise ValueError(self._format_graphql_errors(media_errors))
        media_items = payload.get("media") or []
        if not media_items:
            raise ValueError("Shopify did not return created product media")

        media = media_items[0] or {}
        image = media.get("image") if isinstance(media.get("image"), dict) else {}
        return {
            "id": str(media.get("id") or ""),
            "url": image.get("url") if isinstance(image, dict) else None,
            "status": media.get("status"),
        }

    def get_product_media(
        self, product_id: str, lang: str | None = None
    ) -> list[dict[str, str | None]]:
        """Return all media currently on a Shopify product as [{id, url}] (live query)."""
        if not lang:
            lang = self.country
        product_gid = self.normalize_shopify_gid(product_id, "Product")
        if not product_gid:
            return []
        data_json = {
            "query": SHOPIFY_PRODUCT_MEDIA_QUERY,
            "variables": {"productId": product_gid},
        }
        response_json = self.__shopify_request(data_json, lang)
        product = (response_json.get("data") or {}).get("product") or {}
        nodes = (product.get("media") or {}).get("nodes") or []
        result: list[dict[str, str | None]] = []
        for node in nodes:
            gid = str(node.get("id") or "").strip()
            if not gid:
                continue
            image = node.get("image") if isinstance(node.get("image"), dict) else {}
            url = str(image.get("url") or "").strip() or None if image else None
            status = str(node.get("status") or "").strip() or None
            result.append({"id": gid, "url": url, "status": status})
        return result

    def get_product_media_ids(self, product_id: str, lang: str | None = None) -> list[str]:
        """Return only the GIDs of all media on a Shopify product (live query)."""
        return [str(m["id"]) for m in self.get_product_media(product_id, lang) if m.get("id")]

    def delete_product_media(
        self,
        product_id: str,
        media_ids: list[str],
        lang: str | None = None,
    ) -> list[str]:
        """Remove product media entries from a Shopify product."""
        if not lang:
            lang = self.country
        product_gid = self.normalize_shopify_gid(product_id, "Product")
        normalized_ids = [
            media_gid
            for media_gid in (self._normalize_media_gid(media_id) for media_id in media_ids)
            if media_gid
        ]
        if not product_gid or not normalized_ids:
            return []

        data_json = {
            "query": SHOPIFY_PRODUCT_MEDIA_DELETE_MUTATION,
            "variables": {"productId": product_gid, "mediaIds": normalized_ids},
        }
        response_json = self.__shopify_request(data_json, lang)
        payload = (response_json.get("data") or {}).get("productDeleteMedia") or {}
        media_errors = payload.get("mediaUserErrors") or []
        if media_errors:
            raise ValueError(self._format_graphql_errors(media_errors))
        return [str(media_id) for media_id in payload.get("deletedMediaIds") or []]

    def sync_product_ecommerce_images(
        self,
        product_id: str,
        ecommerce_images: list[Any],
        previous_ecommerce_images: list[Any] = [],
        lang: str | None = None,
    ) -> list[dict[str, Any]]:
        """Mirror PIM ecommerce images to Shopify product media using Firebase URLs as source."""
        if not lang:
            lang = self.country
        lang_key = str(lang).lower()
        previous_ecommerce_images = previous_ecommerce_images or []

        def _image_entry(image: Any) -> dict[str, Any] | None:
            if isinstance(image, str):
                return {"url": image, "alt_text": None}
            if isinstance(image, dict):
                image_url = image.get("url")
                if isinstance(image_url, str) and image_url.strip():
                    return dict(image)
            return None

        seen_input_urls: set[str] = set()
        deduped_ecommerce_images: list[Any] = []
        for raw in ecommerce_images or []:
            ent = _image_entry(raw)
            if not ent:
                continue
            u = str(ent.get("url") or "").strip()
            if not u or u in seen_input_urls:
                continue
            seen_input_urls.add(u)
            deduped_ecommerce_images.append(raw)
        ecommerce_images = deduped_ecommerce_images

        previous_by_url: dict[str, dict[str, Any]] = {}
        for previous_image in previous_ecommerce_images:
            entry = _image_entry(previous_image)
            if not entry:
                continue
            previous_by_url[str(entry.get("url"))] = entry

        try:
            live_media = self.get_product_media(product_id, lang)
        except Exception as exc:
            logger.warning("Could not fetch live Shopify media for product %s: %s", product_id, exc)
            live_media = []
        previous_media_ids: set[str] = {
            str(m["id"]) for m in live_media if m.get("id") and m.get("status") != "FAILED"
        }
        live_url_to_gid: dict[str, str] = {}
        for m in live_media:
            if m.get("url") and m.get("id") and m.get("status") != "FAILED":
                base_url = str(m["url"]).split("?")[0]
                live_url_to_gid[base_url] = str(m["id"])
                live_url_to_gid[str(m["url"])] = str(m["id"])

        synced_images: list[dict[str, Any]] = []
        retained_media_ids: set[str] = set()
        for image in ecommerce_images or []:
            entry = _image_entry(image)
            if not entry:
                continue

            image_url = str(entry.get("url") or "").strip()
            alt_text = entry.get("alt_text")
            media_ids = (
                entry.get("shopify_media_ids", {})
                if isinstance(entry.get("shopify_media_ids"), dict)
                else {}
            )
            image_urls = (
                entry.get("shopify_image_urls", {})
                if isinstance(entry.get("shopify_image_urls"), dict)
                else {}
            )

            previous_entry = previous_by_url.get(image_url) or {}
            previous_ids = (
                previous_entry.get("shopify_media_ids", {})
                if isinstance(previous_entry.get("shopify_media_ids"), dict)
                else {}
            )
            firebase_id = str(media_ids.get(lang_key) or previous_ids.get(lang_key) or "").strip()
            if firebase_id and firebase_id in previous_media_ids:
                media_id = firebase_id
            else:
                media_ids.pop(lang_key, None)
                base_input_url = image_url.split("?")[0]
                media_id = (
                    live_url_to_gid.get(image_url) or live_url_to_gid.get(base_input_url) or ""
                )

            if media_id:
                retained_media_ids.add(media_id)
                media_ids[lang_key] = media_id
            else:
                try:
                    _alt = str(alt_text or "") or None
                    if _alt and len(_alt) > 512:
                        _alt = _alt[:512]
                    created = self.create_product_media_from_url(
                        product_id,
                        image_url,
                        alt=_alt,
                        lang=lang,
                    )
                    media_id = str(created.get("id") or "").strip()
                    if media_id:
                        media_ids[lang_key] = media_id
                        retained_media_ids.add(media_id)
                    if created.get("url"):
                        image_urls[lang_key] = str(created["url"])
                except Exception as exc:
                    logger.warning("Failed to create Shopify media from %s: %s", image_url, exc)

            synced_images.append(
                {
                    "url": image_url,
                    "alt_text": str(alt_text) if alt_text is not None else None,
                    "shopify_media_ids": media_ids,
                    "shopify_image_urls": image_urls,
                }
            )

        if not retained_media_ids and ecommerce_images:
            logger.warning(
                "sync_product_ecommerce_images: no images retained for product %s "
                "(all creates/updates failed?); skipping deletion to avoid data loss.",
                product_id,
            )
            return synced_images

        media_ids_to_delete = sorted(previous_media_ids - retained_media_ids)
        if media_ids_to_delete:
            self.delete_product_media(product_id, media_ids_to_delete, lang)

        try:
            post_live = self.get_product_media(product_id, lang)
            failed_ids: set[str] = {
                str(m["id"]) for m in post_live if m.get("id") and m.get("status") == "FAILED"
            }
            if failed_ids:
                logger.warning(
                    "Product %s has %d FAILED media item(s) after sync; clearing their GIDs.",
                    product_id,
                    len(failed_ids),
                )
                for img in synced_images:
                    stored = str((img.get("shopify_media_ids") or {}).get(lang_key) or "").strip()
                    if stored in failed_ids:
                        img["shopify_media_ids"][lang_key] = None
        except Exception as exc:
            logger.warning(
                "Post-sync media verification failed for product %s: %s", product_id, exc
            )

        return synced_images

    def get_or_create_media_for_url(
        self,
        product_id: str,
        image_url: str,
        alt_text: str | None = None,
        lang: str | None = None,
        known_media_id: str | None = None,
    ) -> str | None:
        """Return the GID of existing product media matching this URL, creating it if needed.

        Args:
            known_media_id: A previously-stored GID for this exact image (e.g. from
                Firebase's ``shopify_media_ids``), checked first. Needed because the source
                URL (our storage URL) never matches Shopify's own re-hosted CDN URL, so a
                URL-only comparison can never find an already-synced image — without this,
                every call would create a brand new duplicate media item.

        Never deletes or otherwise touches any other media on the product — safe to use
        when other variants' images already live on the same product.
        """
        if not lang:
            lang = self.country
        try:
            live_media = self.get_product_media(product_id, lang)
        except Exception as exc:
            logger.warning("Could not fetch live Shopify media for product %s: %s", product_id, exc)
            live_media = []

        if known_media_id:
            for m in live_media:
                if str(m.get("id") or "") == known_media_id and m.get("status") != "FAILED":
                    return known_media_id

        base_url = image_url.split("?")[0]
        for m in live_media:
            if m.get("status") == "FAILED" or not m.get("id") or not m.get("url"):
                continue
            if str(m["url"]) == image_url or str(m["url"]).split("?")[0] == base_url:
                return str(m["id"])

        try:
            _alt = str(alt_text or "") or None
            if _alt and len(_alt) > 512:
                _alt = _alt[:512]
            created = self.create_product_media_from_url(product_id, image_url, alt=_alt, lang=lang)
            media_id = str(created.get("id") or "").strip()
            return media_id or None
        except Exception as exc:
            logger.warning("Failed to create Shopify media from %s: %s", image_url, exc)
            return None

    def delete_product(self, sku: str, lang: str | None = None) -> bool:
        """Delete a product from shopify"""
        if not lang:
            lang = self.country
        product_variant_shopify_data = self.get_product(sku, lang, return_global_ids=True)
        if not product_variant_shopify_data:
            return True
        shopify_product = product_variant_shopify_data.product
        variants_count = len(shopify_product.variants.nodes)

        if variants_count > 1:
            variables = {
                "productId": shopify_product.id,
                "variantIds": [product_variant_shopify_data.id],
            }
            data_json = {
                "query": SHOPIFY_PRODUCT_VARIANT_DELETE_QUERY_TEMPLATE,
                "variables": variables,
            }
        elif variants_count == 1:
            variables = {"id": shopify_product.id}
            data_json = {"query": SHOPIFY_PRODUCT_DELETE_QUERY_TEMPLATE, "variables": variables}
        else:
            return True

        response_json = self.__shopify_request(data_json, lang)
        product_data = response_json["data"].get("productDelete", {}) or response_json["data"].get(
            "productVariantsBulkDelete", {}
        )
        if product_data.get("userErrors"):
            raise Exception(product_data.get("userErrors"))
        return True

    def upload_image(
        self,
        filename: str,
        image_base64: str,
        alt: str | None = None,
        lang: str | None = None,
    ) -> str:
        """Upload an image to shopify"""
        if not lang:
            lang = self.country

        data_uri_match = re.match(r"data:(.*?);base64,(.*)", image_base64)
        if data_uri_match:
            mime_type = data_uri_match.group(1)
            base64_str = data_uri_match.group(2)
        else:
            raise ValueError("Invalid image base64")

        file_bytes = base64.b64decode(base64_str)
        file_size = len(file_bytes)
        variables = {
            "input": [
                {
                    "resource": "IMAGE",
                    "filename": filename,
                    "mimeType": mime_type,
                    "httpMethod": "POST",
                    "fileSize": str(file_size),
                }
            ]
        }
        data_json = {
            "query": SHOPIFY_IMAGE_STAGE_UPLOAD_TEMPLATE,
            "variables": variables,
        }
        staged_data = self.__shopify_request(data_json, lang)["data"]["stagedUploadsCreate"]
        if staged_data["userErrors"]:
            raise Exception(staged_data["userErrors"])

        target = staged_data["stagedTargets"][0]
        upload_url = target["url"]
        resource_url = target["resourceUrl"]
        params = {p["name"]: p["value"] for p in target["parameters"]}
        files = {"file": (filename, file_bytes, mime_type)}

        upload_response = requests.post(upload_url, data=params, files=files)
        upload_response.raise_for_status()

        variables = {
            "files": [
                {
                    "contentType": "IMAGE",
                    "originalSource": resource_url,
                    **({"alt": alt} if alt else {}),
                }
            ]
        }
        data_json = {
            "query": SHOPIFY_FILE_CREATE_QUERY_TEMPLATE,
            "variables": variables,
        }
        response_json = self.__shopify_request(data_json, lang)
        response_data = response_json["data"]["fileCreate"]
        if response_data["userErrors"]:
            raise Exception(response_data["userErrors"])

        file = response_data["files"][0]
        if file["fileStatus"] in ["READY", "UPLOADED"]:
            return str(file.get("id", "").split("/")[-1])
        return ""

    def update_image(
        self,
        image_id: str,
        alt: str | None = None,
        filename: str | None = None,
        lang: str | None = None,
    ) -> dict[str, Any]:
        """Update an image in shopify"""
        if not lang:
            lang = self.country

        image_id = self._normalize_media_gid(image_id) or ""
        if not image_id:
            logger.error("Error updating image: empty or invalid image_id")
            return {"success": False, "url": None}
        file_input: dict[str, Any] = {"id": image_id}
        if alt is not None:
            file_input["alt"] = alt
        if filename:
            normalized_filename = self._normalize_image_filename(filename)
            if not normalized_filename:
                logger.error(f"Error updating image {image_id}: invalid filename {filename!r}")
                return {"success": False, "url": None}
            file_input["filename"] = normalized_filename

        variables = {"files": [file_input]}
        data_json = {
            "query": SHOPIFY_IMAGE_UPDATE_QUERY_TEMPLATE,
            "variables": variables,
        }
        response_json = self.__shopify_request(data_json, lang)
        if response_json["data"]["fileUpdate"]["userErrors"]:
            errs = response_json["data"]["fileUpdate"]["userErrors"]
            logger.error(f"Error updating image {image_id}: {errs}")
            return {"success": False, "url": None}

        updated_file = response_json["data"]["fileUpdate"]["files"][0]
        updated_url = updated_file.get("image", {}).get("url")
        return {"success": True, "url": updated_url}

    def get_image_url(self, image_id: str, lang: str | None = None) -> str | None:
        """Get the current Shopify CDN URL for an image."""

        if not lang:
            lang = self.country

        image_id = self._normalize_media_gid(image_id) or ""
        if not image_id:
            return None

        variables = {"id": image_id}
        data_json = {
            "query": SHOPIFY_IMAGE_BY_ID_QUERY_TEMPLATE,
            "variables": variables,
        }
        response_json = self.__shopify_request(data_json, lang)
        node = response_json.get("data", {}).get("node") or {}
        image = node.get("image", {})
        image_url = image.get("url") if isinstance(image, dict) else None
        return image_url if isinstance(image_url, str) else None

    def delete_image(self, image_id: str, lang: str | None = None) -> bool:
        """Delete an image from shopify"""
        if not lang:
            lang = self.country

        image_id = self._normalize_media_gid(image_id) or ""
        if not image_id:
            return False
        variables = {"ids": [image_id]}
        data_json = {
            "query": SHOPIFY_IMAGE_DELETE_QUERY_TEMPLATE,
            "variables": variables,
        }
        response_json = self.__shopify_request(data_json, lang)
        if response_json["data"]["fileDelete"]["userErrors"]:
            errs = response_json["data"]["fileDelete"]["userErrors"]
            logger.error(f"Error deleting image {image_id}: {errs}")
            return False
        return True

    def get_images(self, lang: str | None = "fr") -> list[ImageResponse]:
        """Get all images from shopify."""
        if not lang:
            lang = self.country

        images: list[ImageResponse] = []
        after = None
        while True:
            variables = {"first": 250, "after": after}
            data_json = {
                "query": SHOPIFY_IMAGE_GET_QUERY_TEMPLATE,
                "variables": variables,
            }
            response_json = self.__shopify_request(data_json, lang)

            files_data = response_json["data"]["files"]
            nodes = files_data["nodes"]
            page_info = files_data["pageInfo"]

            images_list = [
                ImageResponse(
                    id=image["id"],
                    filename=image["image"]["url"].split("?")[0].split("/")[-1],
                    url=image["image"]["url"],
                    alt_text=image.get("alt"),
                    shopify_image_id=image["id"],
                    created_at=image["createdAt"],
                )
                for image in nodes
            ]
            images.extend(images_list)

            if not page_info["hasNextPage"]:
                break

            after = page_info["endCursor"]

        return images

    @staticmethod
    def _eav_metaobject_handle(sku: str, attribute_id: str) -> str:
        raw = f"eav-{sku}-{attribute_id}"
        handle = re.sub(r"[^a-z0-9-]", "-", raw.lower())
        return handle[:255] if len(handle) > 255 else handle

    @staticmethod
    def _flatten_pim_metafields(product_data: dict[str, Any]) -> dict[str, str]:
        """Normalize product.metafields to definition-id -> string (PIM EAV uses the same map)."""
        flat: dict[str, str] = {}
        raw = product_data.get("metafields")
        if isinstance(raw, dict):
            for k, v in raw.items():
                kid = str(k)
                if isinstance(v, dict):
                    flat[kid] = str(v.get("default_value", v.get("value", "")) or "")
                else:
                    flat[kid] = str(v or "")
        return flat

    def _category_bound_pim_metafields(
        self, product_data: dict[str, Any], firebase_service: FirebaseService
    ) -> dict[str, str]:
        category_id = str(product_data.get("category_id") or "").strip()
        if not category_id:
            return {}
        cat = firebase_service.get_category(category_id)
        if not cat:
            return {}
        raw_cat_mf = cat.get("metafields")
        allowed: set[str] = set()
        if isinstance(raw_cat_mf, list):
            allowed = {str(x).strip() for x in raw_cat_mf if str(x).strip()}
        elif isinstance(raw_cat_mf, dict):
            allowed = {str(k) for k in raw_cat_mf.keys()}
        else:
            return {}
        if not allowed:
            return {}
        merged = self._flatten_pim_metafields(product_data)
        return {k: v for k, v in merged.items() if k in allowed}

    def sync_pim_metafields_to_shopify_category_attributes(
        self,
        sku: str,
        product_data: dict[str, Any],
        lang: str | None = None,
        *,
        firebase_service: FirebaseService | None = None,
    ) -> dict[str, Any]:
        """Map PIM product.metafields (category-bound) to Shopify EAV entries and ``productUpdate``.

        Returns keys ``status`` (``synced`` | ``skipped`` | ``failed``), ``reason``, ``entry_gids``,
        ``store_product_id``.
        """
        if not lang:
            lang = self.country
        fb = firebase_service or FirebaseService()

        caps = self.get_eav_store_capabilities(lang)
        reason = str(caps.get("reason") or "")
        mf_missing = "missing_product_metafield" in reason
        logger.info(
            "EAV caps for sku=%s lang=%s: ready=%s reason=%r mo_def_gid=%s",
            sku,
            lang,
            caps.get("ready"),
            reason,
            caps.get("mo_def_gid"),
        )
        if not caps.get("ready") and not mf_missing:
            return {
                "status": "skipped",
                "reason": reason or "skipped",
                "entry_gids": [],
                "store_product_id": None,
            }

        resolved_owner_type: str | None = caps.get("mf_owner_type")
        if mf_missing and caps.get("mo_def_gid"):
            try:
                def_result = self.ensure_pim_eav_product_metafield_definition(
                    caps["mo_def_gid"], lang
                )
                logger.info(
                    "EAV metafield definition ensure result for lang=%s: %s", lang, def_result
                )
                resolved_owner_type = str(def_result.get("owner_type") or "PRODUCT")
            except Exception as exc:
                logger.warning(
                    "Could not create category_attributes definition for lang=%s: %s", lang, exc
                )
        elif mf_missing:
            logger.warning(
                "EAV metafield definition missing but mo_def_gid is unset "
                "for lang=%s — skipping auto-create",
                lang,
            )
        else:
            mo_def_gid = caps.get("mo_def_gid") or ""
            mf_validations: list[dict[str, Any]] = caps.get("mf_validations") or []
            mf_def_id: str = caps.get("mf_def_id") or ""
            mo_def_val = next(
                (
                    v.get("value")
                    for v in mf_validations
                    if v.get("name") == "metaobject_definition_id"
                ),
                None,
            )
            if mo_def_gid and mf_def_id and mo_def_val and mo_def_val != mo_def_gid:
                logger.warning(
                    "Fixing stale metafield definition for lang=%s: "
                    "current validation=%s expected=%s",
                    lang,
                    mo_def_val,
                    mo_def_gid,
                )
                try:
                    fix_result = self._delete_and_recreate_metafield_definition(
                        mf_def_id, mo_def_gid, lang
                    )
                    logger.info("Metafield definition fix result for lang=%s: %s", lang, fix_result)
                    resolved_owner_type = "PRODUCT"
                except Exception as exc:
                    logger.warning(
                        "Could not fix stale metafield definition for lang=%s: %s", lang, exc
                    )

        shopify_variant = self.get_product(sku, lang)
        if not shopify_variant or not shopify_variant.product or not shopify_variant.product.id:
            return {
                "status": "failed",
                "reason": "Shopify product not found for this store/language",
                "entry_gids": [],
                "store_product_id": None,
            }

        bound = self._category_bound_pim_metafields(product_data, fb)
        shopify_category_gid = shopify_category_mapping_service.get_shopify_category_gid(
            product_data.get("category_id")
        )
        product_id = shopify_variant.product.id.split("/")[-1]
        product_gid = (
            shopify_variant.product.id
            if shopify_variant.product.id.startswith("gid://")
            else f"gid://shopify/Product/{product_id}"
        )
        variant_gid = (
            shopify_variant.id
            if shopify_variant.id.startswith("gid://")
            else f"gid://shopify/ProductVariant/{shopify_variant.id.split('/')[-1]}"
        )
        mf_owner_type = str(resolved_owner_type or "PRODUCT")
        owner_gid = variant_gid if mf_owner_type == "PRODUCTVARIANT" else product_gid
        mo_access_admin = str(caps.get("mo_access_admin") or "")
        mo_def_gid_val: str | None = caps.get("mo_def_gid")
        mo_publishable_enabled: bool = bool(caps.get("mo_publishable_enabled"))
        _access_ok = mo_access_admin in (
            "PUBLIC_READ",
            "MERCHANT_READ",
            "PUBLIC_READ_WRITE",
            "MERCHANT_READ_WRITE",
        )
        logger.info(
            "MetaobjectDefinition check for lang=%s: access=%s (ok=%s) publishable_enabled=%s",
            lang,
            mo_access_admin,
            _access_ok,
            mo_publishable_enabled,
        )
        if mo_def_gid_val and (not _access_ok or not mo_publishable_enabled):
            try:
                self._ensure_eav_metaobject_definition_access(mo_def_gid_val, lang)
            except Exception as exc:
                logger.warning(
                    "Could not update MetaobjectDefinition access/capabilities for lang=%s: %s",
                    lang,
                    exc,
                )

        mf_def_id_val: str | None = caps.get("mf_def_id")
        if not bound:
            clear_payload = ShopifyProductUpdateRequest(
                product_id=product_id,
                category=shopify_category_gid,
                metafields=None,
                category_attributes_metaobject_gids=None,
            )
            self.update_product(sku, clear_payload, lang)
            self._set_category_attributes_metafield(
                owner_gid, [], lang, mo_def_gid=mo_def_gid_val, mf_def_id=mf_def_id_val
            )
            return {
                "status": "synced",
                "reason": "cleared_empty_category_attributes",
                "entry_gids": [],
                "store_product_id": shopify_variant.product.id,
            }

        logger.info("EAV bound metafields for sku=%s lang=%s: %d attributes", sku, lang, len(bound))
        eav_type = str(caps.get("metaobject_type") or "")
        gids: list[str] = []
        for attr_id, raw_val in bound.items():
            meta_def = fb.get_metafield(attr_id) or {}
            attr_name = str(meta_def.get("name") or meta_def.get("id") or attr_id)[:500]
            val = str(raw_val) if raw_val is not None else ""
            handle = self._eav_metaobject_handle(sku, attr_id)
            gid = self.ensure_eav_metaobject_entry_gid(eav_type, attr_name, val, handle, lang)
            gids.append(gid)

        update_payload = ShopifyProductUpdateRequest(
            product_id=product_id,
            category=shopify_category_gid,
            metafields=None,
            category_attributes_metaobject_gids=gids,
        )
        try:
            self.update_product(sku, update_payload, lang)
        except ValueError as exc:
            err_lower = str(exc).lower()
            logger.warning(
                "productUpdate with category_attributes failed for sku=%s lang=%s: %s",
                sku,
                lang,
                exc,
            )
            if "owner subtype" in err_lower or "owner_subtype" in err_lower:
                fallback_payload = ShopifyProductUpdateRequest(
                    product_id=product_id,
                    category=shopify_category_gid,
                    metafields=None,
                    category_attributes_metaobject_gids=None,
                )
                self.update_product(sku, fallback_payload, lang)
                self._set_category_attributes_metafield(
                    owner_gid, gids, lang, mo_def_gid=mo_def_gid_val, mf_def_id=mf_def_id_val
                )
            else:
                raise

        return {
            "status": "synced",
            "reason": "",
            "entry_gids": gids,
            "store_product_id": shopify_variant.product.id,
        }

    @staticmethod
    def _metaobject_definition_type_slug(node: dict[str, Any]) -> str:
        t = node.get("type")
        if isinstance(t, str):
            return t
        if isinstance(t, dict):
            return str(t.get("name") or t.get("id") or "")
        return str(t or "")

    @staticmethod
    def _get_eav_icon_key(attribute_name: str) -> str:
        """Return a semantic icon key for the given attribute name.

        Used to drive icon selection in the Shopify theme without hardcoding attribute names there.
        Works across languages since checks are substring-based on lowercased input.
        """
        name = attribute_name.lower().strip()
        if any(k in name for k in ("gender", "geschlecht", "genre", "sexe", "genere")):
            return "gender"
        if any(
            k in name for k in ("volume", "volumen", "liter", "litre", "größe", "taille", "ml)")
        ):
            return "volume"
        if name.endswith("(ml)") or name.endswith("ml") or " ml" in name:
            return "volume"
        if any(k in name for k in ("concentration", "konzentration", "concentrat")):
            return "concentration"
        if any(k in name for k in ("family", "familie", "famille", "familia", "olfactive")):
            return "family"
        if any(k in name for k in ("color", "colour", "farbe", "couleur", "colore")):
            return "color"
        if any(
            k in name for k in ("material", "matière", "matiere", "stoff", "fabric", "composition")
        ):
            return "material"
        if any(k in name for k in ("weight", "gewicht", "poids", "peso", "gramm")):
            return "weight"
        if any(k in name for k in ("brand", "marke", "marque", "marca")):
            return "brand"
        if any(k in name for k in ("country", "land", "pays", "país", "origin", "herkunft")):
            return "origin"
        if any(k in name for k in ("scent", "parfum", "duft", "fragrance", "senteur")):
            return "scent"
        return "generic"

    def _ensure_eav_icon_field_on_definition(
        self, def_gid: str, existing_field_keys: set[str], lang: str
    ) -> None:
        """Add attribute_icon field to an existing metaobject definition if missing."""
        if "attribute_icon" in existing_field_keys:
            return
        logger.info(
            "Adding attribute_icon field to MetaobjectDefinition %s for lang=%s", def_gid, lang
        )
        response = self.__shopify_request(
            {
                "query": SHOPIFY_EAV_METAOBJECT_DEFINITION_UPDATE_MUTATION,
                "variables": {
                    "id": def_gid,
                    "definition": {
                        "fieldDefinitions": [
                            {
                                "create": {
                                    "key": "attribute_icon",
                                    "name": "Attribute icon",
                                    "type": "single_line_text_field",
                                }
                            }
                        ]
                    },
                },
            },
            lang,
        )
        payload = (response.get("data") or {}).get("metaobjectDefinitionUpdate") or {}
        user_errors = payload.get("userErrors") or []
        if user_errors:
            logger.warning(
                "Could not add attribute_icon field to definition %s: %s",
                def_gid,
                self._format_graphql_errors(user_errors),
            )

    def ensure_pim_eav_metaobject_definition(self, lang: str | None = None) -> dict[str, Any]:
        """Ensure the PIM EAV metaobject **definition** exists in Shopify (uses metaobjectCreate).

        Does not create the product metafield that references metaobjects; that is store setup.
        """
        if not lang:
            lang = self.country
        type_slug = os.getenv("SHOPIFY_EAV_METAOBJECT_TYPE", "product_attribute").strip()
        if not type_slug:
            raise ValueError("SHOPIFY_EAV_METAOBJECT_TYPE is not configured")

        r1 = self.__shopify_request(
            {
                "query": SHOPIFY_EAV_METAOBJECT_DEFINITIONS_PREFLIGHT_QUERY,
                "variables": {"first": 50},
            },
            lang,
        )
        nodes = ((r1.get("data") or {}).get("metaobjectDefinitions") or {}).get("nodes") or []
        for n in nodes:
            if self._metaobject_definition_type_slug(n) == type_slug:
                existing_keys = {
                    str(fd.get("key") or "") for fd in (n.get("fieldDefinitions") or [])
                }
                self._ensure_eav_icon_field_on_definition(
                    str(n.get("id") or ""), existing_keys, lang
                )
                return {"created": False, "type": type_slug, "definition": n}

        display_name = os.getenv(
            "SHOPIFY_EAV_METAOBJECT_DEFINITION_NAME", "Product Attribute"
        ).strip()
        definition_input: dict[str, Any] = {
            "name": display_name or "Product Attribute",
            "type": type_slug,
            "fieldDefinitions": [
                {
                    "key": "attribute_name",
                    "name": "Attribute name",
                    "type": "single_line_text_field",
                    "required": True,
                },
                {
                    "key": "attribute_value",
                    "name": "Attribute value",
                    "type": "multi_line_text_field",
                    "required": False,
                },
                {
                    "key": "attribute_icon",
                    "name": "Attribute icon",
                    "type": "single_line_text_field",
                    "required": False,
                },
            ],
            "capabilities": {"publishable": {"enabled": True}},
        }
        data_json = {
            "query": SHOPIFY_EAV_METAOBJECT_DEFINITION_CREATE_MUTATION,
            "variables": {"definition": definition_input},
        }
        response_json = self.__shopify_request(data_json, lang)
        payload = (response_json.get("data") or {}).get("metaobjectDefinitionCreate") or {}
        user_errors = payload.get("userErrors") or []
        if user_errors:
            raise ValueError(self._format_graphql_errors(user_errors))
        created_def = payload.get("metaobjectDefinition")
        if not isinstance(created_def, dict):
            raise ValueError("Shopify did not return a metaobject definition after create.")
        return {"created": True, "type": type_slug, "definition": created_def}

    def _find_metafield_definition_owner_type(
        self,
        ns: str,
        key: str,
        lang: str,
    ) -> dict[str, Any] | None:
        """Paginate through all metafield definitions to find ns.key.

        Shopify stores can have 250+ definitions per ownerType so a single page is not enough.
        Returns a dict with keys ``owner_type``, ``id``, and ``validations``, or None if not found.
        """
        for owner_type_candidate in ("PRODUCT", "PRODUCTVARIANT"):
            cursor: str | None = None
            while True:
                variables: dict[str, Any] = {
                    "first": 250,
                    "ownerType": owner_type_candidate,
                    "after": cursor,
                }
                r = self.__shopify_request(
                    {
                        "query": SHOPIFY_EAV_PRODUCT_METAFIELD_DEFINITIONS_PREFLIGHT_QUERY,
                        "variables": variables,
                    },
                    lang,
                )
                mf_data = (r.get("data") or {}).get("metafieldDefinitions") or {}
                nodes = mf_data.get("nodes") or []
                for node in nodes:
                    if str(node.get("namespace") or "") == ns and str(node.get("key") or "") == key:
                        validations = node.get("validations") or []
                        logger.info(
                            "Found metafield definition %s.%s "
                            "ownerType=%s type=%s id=%s validations=%s",
                            ns,
                            key,
                            owner_type_candidate,
                            (node.get("type") or {}).get("name"),
                            node.get("id"),
                            validations,
                        )
                        return {
                            "owner_type": owner_type_candidate,
                            "id": str(node.get("id") or ""),
                            "validations": validations,
                        }
                page_info = mf_data.get("pageInfo") or {}
                if not page_info.get("hasNextPage"):
                    break
                cursor = page_info.get("endCursor")
        return None

    def ensure_pim_eav_product_metafield_definition(
        self,
        mo_def_gid: str,
        lang: str,
    ) -> dict[str, Any]:
        """Create custom.category_attributes (list.metaobject_reference) on PRODUCT if missing.

        Args:
            mo_def_gid: MetaobjectDefinition GID that constrains which metaobjects can be referenced
            lang: Store language/suffix

        Returns:
            Dict with ``owner_type``, ``id``, ``created`` (bool)
        """
        ns = os.getenv("SHOPIFY_EAV_CATEGORY_METAFIELD_NAMESPACE", "custom").strip()
        key = os.getenv("SHOPIFY_EAV_CATEGORY_METAFIELD_KEY", "category_attributes").strip()
        existing = self._find_metafield_definition_owner_type(ns, key, lang)
        if existing:
            return {"owner_type": existing["owner_type"], "id": existing["id"], "created": False}
        definition_input: dict[str, Any] = {
            "name": "Category Attributes",
            "namespace": ns,
            "key": key,
            "type": "list.metaobject_reference",
            "ownerType": "PRODUCT",
            "validations": [{"name": "metaobject_definition_id", "value": mo_def_gid}],
        }
        response = self.__shopify_request(
            {
                "query": SHOPIFY_EAV_METAFIELD_DEFINITION_CREATE_MUTATION,
                "variables": {"definition": definition_input},
            },
            lang,
        )
        payload = (response.get("data") or {}).get("metafieldDefinitionCreate") or {}
        user_errors = payload.get("userErrors") or []
        if user_errors:
            raise ValueError(self._format_graphql_errors(user_errors))
        created = payload.get("createdDefinition") or {}
        logger.info(
            "Created metafield definition %s.%s for lang=%s id=%s",
            ns,
            key,
            lang,
            created.get("id"),
        )
        return {"owner_type": "PRODUCT", "id": str(created.get("id") or ""), "created": True}

    def _delete_and_recreate_metafield_definition(
        self,
        mf_def_id: str,
        mo_def_gid: str,
        lang: str,
        delete_all_metafields: bool = False,
    ) -> dict[str, Any]:
        """Delete custom.category_attributes definition and recreate it with correct validation.

        delete_all_metafields=True is required when Shopify rejects the delete because existing
        metafield values are attached to the definition (reference type constraint). Those values
        are always stale in the error-recovery path — the bulk re-push script restores them.
        """
        logger.info(
            "Deleting metafield definition %s for lang=%s (delete_all_metafields=%s) to recreate",
            mf_def_id,
            lang,
            delete_all_metafields,
        )
        del_response = self.__shopify_request(
            {
                "query": SHOPIFY_EAV_METAFIELD_DEFINITION_DELETE_MUTATION,
                "variables": {
                    "id": mf_def_id,
                    "deleteAllAssociatedMetafields": delete_all_metafields,
                },
            },
            lang,
        )
        del_payload = (del_response.get("data") or {}).get("metafieldDefinitionDelete") or {}
        del_errors = del_payload.get("userErrors") or []
        if del_errors:
            raise ValueError(self._format_graphql_errors(del_errors))
        return self.ensure_pim_eav_product_metafield_definition(mo_def_gid, lang)

    def _ensure_eav_metaobject_definition_access(self, def_gid: str, lang: str) -> None:
        """Set access=PUBLIC_READ and enable publishable capability on a MetaobjectDefinition.

        Required for metaobjects to be referenceable by product metafields
        (list.metaobject_reference)
        and to be publishable (ACTIVE) so they are accessible via the Storefront API.
        """
        logger.info(
            "Updating MetaobjectDefinition %s: enabling PUBLIC_READ access "
            "+ publishable for lang=%s",
            def_gid,
            lang,
        )
        response = self.__shopify_request(
            {
                "query": SHOPIFY_EAV_METAOBJECT_DEFINITION_UPDATE_MUTATION,
                "variables": {
                    "id": def_gid,
                    "definition": {
                        "access": {
                            "admin": "MERCHANT_READ",
                            "storefront": "PUBLIC_READ",
                        },
                        "capabilities": {"publishable": {"enabled": True}},
                    },
                },
            },
            lang,
        )
        payload = (response.get("data") or {}).get("metaobjectDefinitionUpdate") or {}
        user_errors = payload.get("userErrors") or []
        if user_errors:
            raise ValueError(self._format_graphql_errors(user_errors))
        updated = payload.get("metaobjectDefinition") or {}
        access = updated.get("access") or {}
        pub_enabled = ((updated.get("capabilities") or {}).get("publishable") or {}).get("enabled")
        logger.info(
            "MetaobjectDefinition %s updated: admin=%s storefront=%s publishable_enabled=%s",
            def_gid,
            access.get("admin"),
            access.get("storefront"),
            pub_enabled,
        )

    def _set_category_attributes_metafield(
        self,
        owner_gid: str,
        gids: list[str],
        lang: str,
        mo_def_gid: str | None = None,
        mf_def_id: str | None = None,
    ) -> None:
        """Set custom.category_attributes on an owner (product or variant) via metafieldsSet.

        owner_gid should match the ownerType of the metafield definition in Shopify Admin.
        mo_def_gid is the expected MetaobjectDefinition GID for diagnostic comparison.
        mf_def_id is the MetafieldDefinition GID — if set, INVALID_VALUE triggers an auto-recreate.
        """
        ns = os.getenv("SHOPIFY_EAV_CATEGORY_METAFIELD_NAMESPACE", "custom").strip()
        key = os.getenv("SHOPIFY_EAV_CATEGORY_METAFIELD_KEY", "category_attributes").strip()
        gid_nodes = [
            g if g.startswith("gid://") else f"gid://shopify/Metaobject/{g.rsplit('/', 1)[-1]}"
            for g in gids
            if g
        ]
        logger.info(
            "_set_category_attributes_metafield: owner_gid=%s count=%d "
            "mo_def_gid=%s mf_def_id=%s gids=%s",
            owner_gid,
            len(gid_nodes),
            mo_def_gid,
            mf_def_id,
            gid_nodes,
        )
        if gid_nodes:
            probe_r = self.__shopify_request(
                {"query": SHOPIFY_EAV_METAOBJECTS_BY_GIDS_QUERY, "variables": {"ids": gid_nodes}},
                lang,
            )
            probe_nodes = (probe_r.get("data") or {}).get("nodes") or []
            mismatch_found = False
            for i, node in enumerate(probe_nodes):
                gid_label = gid_nodes[i] if i < len(gid_nodes) else "?"
                if not node:
                    logger.error(
                        "PROBE NULL[%d]: gid=%s not found in store lang=%s "
                        "— metaobject from wrong store or deleted",
                        i,
                        gid_label,
                        lang,
                    )
                    mismatch_found = True
                    continue
                probe_def_id = (node.get("definition") or {}).get("id")
                probe_type = node.get("type")
                if mo_def_gid and probe_def_id != mo_def_gid:
                    logger.error(
                        "DEFINITION MISMATCH[%d]: gid=%s type=%s "
                        "has definition.id=%s but expects %s",
                        i,
                        node.get("id"),
                        probe_type,
                        probe_def_id,
                        mo_def_gid,
                    )
                    mismatch_found = True
                else:
                    logger.info(
                        "Probe OK[%d]: gid=%s type=%s definition.id=%s",
                        i,
                        node.get("id"),
                        probe_type,
                        probe_def_id,
                    )
            if mismatch_found:
                raise ValueError(
                    f"GID probe failed for lang={lang}: one or more metaobject GIDs are null "
                    f"or belong to a different definition than {mo_def_gid}. "
                    f"Check PROBE NULL / DEFINITION MISMATCH log entries above."
                )
            logger.info("All %d GID probes OK for lang=%s", len(probe_nodes), lang)

        user_errors = self._call_metafields_set(owner_gid, ns, key, gid_nodes, lang)
        if not user_errors:
            return

        codes = [str(e.get("code") or "").upper() for e in user_errors]
        if "INVALID_VALUE" in codes and mf_def_id and mo_def_gid:
            logger.warning(
                "metafieldsSet INVALID_VALUE for lang=%s "
                "— force-recreating definition %s and retrying",
                lang,
                mf_def_id,
            )
            try:
                self._delete_and_recreate_metafield_definition(
                    mf_def_id, mo_def_gid, lang, delete_all_metafields=True
                )
            except Exception as exc:
                logger.error(
                    "Force-recreate metafield definition failed for lang=%s: %s", lang, exc
                )
                raise ValueError(self._format_graphql_errors(user_errors)) from exc
            retry_errors = self._call_metafields_set(owner_gid, ns, key, gid_nodes, lang)
            if retry_errors:
                logger.error(
                    "metafieldsSet still failing after definition recreate for lang=%s: %s",
                    lang,
                    retry_errors,
                )
                raise ValueError(self._format_graphql_errors(retry_errors))
            logger.info(
                "metafieldsSet succeeded after definition recreate for lang=%s owner=%s",
                lang,
                owner_gid,
            )
            return

        logger.error("_set_category_attributes_metafield userErrors: %s", user_errors)
        raise ValueError(self._format_graphql_errors(user_errors))

    def _call_metafields_set(
        self,
        owner_gid: str,
        ns: str,
        key: str,
        gid_nodes: list[str],
        lang: str,
    ) -> list[dict[str, Any]]:
        """Execute metafieldsSet and return userErrors (empty list = success)."""
        response = self.__shopify_request(
            {
                "query": SHOPIFY_METAFIELDS_SET_MUTATION,
                "variables": {
                    "metafields": [
                        {
                            "ownerId": owner_gid,
                            "namespace": ns,
                            "key": key,
                            "value": json.dumps(gid_nodes),
                        }
                    ]
                },
            },
            lang,
        )
        payload = (response.get("data") or {}).get("metafieldsSet") or {}
        return list(payload.get("userErrors") or [])

    def get_eav_store_capabilities(self, lang: str | None = None) -> dict[str, Any]:
        """Preflight: manual Product Attribute definition + custom.category_attributes must exist"""
        if not lang:
            lang = self.country
        expected_type = os.getenv("SHOPIFY_EAV_METAOBJECT_TYPE", "product_attribute").strip()
        ns = os.getenv("SHOPIFY_EAV_CATEGORY_METAFIELD_NAMESPACE", "custom").strip()
        mf_key = os.getenv("SHOPIFY_EAV_CATEGORY_METAFIELD_KEY", "category_attributes").strip()
        try:
            r1 = self.__shopify_request(
                {
                    "query": SHOPIFY_EAV_METAOBJECT_DEFINITIONS_PREFLIGHT_QUERY,
                    "variables": {"first": 250},
                },
                lang,
            )
            nodes = ((r1.get("data") or {}).get("metaobjectDefinitions") or {}).get("nodes") or []

            mo_ok = False
            mo_def_gid: str | None = None
            mo_access_admin: str = ""
            mo_access_storefront: str = ""
            mo_publishable_enabled: bool = False
            for n in nodes:
                if self._metaobject_definition_type_slug(n) == expected_type:
                    mo_ok = True
                    mo_def_gid = str(n.get("id") or "")
                    mo_access = n.get("access") or {}
                    mo_access_admin = str(mo_access.get("admin") or "")
                    mo_access_storefront = str(mo_access.get("storefront") or "")
                    mo_publishable_enabled = bool(
                        ((n.get("capabilities") or {}).get("publishable") or {}).get("enabled")
                    )
                    logger.info(
                        "MetaobjectDefinition %s access: admin=%s storefront=%s publishable=%s",
                        expected_type,
                        mo_access_admin,
                        mo_access_storefront,
                        mo_publishable_enabled,
                    )
                    if mo_access_admin not in ("PUBLIC_READ", "MERCHANT_READ", "PUBLIC_READ_WRITE"):
                        logger.warning(
                            "MetaobjectDefinition %s has access.admin=%s — "
                            "metaobjects of this type cannot be referenced by product metafields; "
                            "needs PUBLIC_READ or MERCHANT_READ",
                            expected_type,
                            mo_access_admin,
                        )
                    break

            mf_def_found = self._find_metafield_definition_owner_type(ns, mf_key, lang)
            mf_owner_type: str | None = mf_def_found["owner_type"] if mf_def_found else None
            mf_def_id: str | None = mf_def_found["id"] if mf_def_found else None
            mf_validations: list[dict[str, Any]] = (
                mf_def_found["validations"] if mf_def_found else []
            )
            mf_ok = bool(mf_owner_type)
            if mf_owner_type == "PRODUCTVARIANT":
                logger.warning(
                    "custom.%s is defined as PRODUCTVARIANT in Shopify — "
                    "will attach to variant GID. Recreate it under Products "
                    "in Shopify Admin > Settings > Custom data for correct semantics.",
                    mf_key,
                )
            if mo_def_gid and mf_validations:
                mo_def_val = next(
                    (
                        v.get("value")
                        for v in mf_validations
                        if v.get("name") == "metaobject_definition_id"
                    ),
                    None,
                )
                if mo_def_val and mo_def_val != mo_def_gid:
                    logger.warning(
                        "Metafield definition %s.%s has wrong metaobject_definition_id: "
                        "validation=%s expected=%s "
                        "— metafieldsSet will fail with 'Owner subtype' error",
                        ns,
                        mf_key,
                        mo_def_val,
                        mo_def_gid,
                    )

            base: dict[str, Any] = {
                "metaobject_type": expected_type,
                "mf_owner_type": mf_owner_type,
                "mf_def_id": mf_def_id,
                "mf_validations": mf_validations,
                "mo_def_gid": mo_def_gid,
                "mo_access_admin": mo_access_admin,
                "mo_access_storefront": mo_access_storefront,
                "mo_publishable_enabled": mo_publishable_enabled,
            }
            if mo_ok and mf_ok:
                return {**base, "ready": True, "reason": ""}
            parts: list[str] = []
            if not mo_ok:
                parts.append(f"missing_metaobject_definition_{expected_type}")
            if not mf_ok:
                parts.append(f"missing_product_metafield_{ns}.{mf_key}")
            return {**base, "ready": False, "reason": ";".join(parts) or "preflight_failed"}
        except Exception as exc:
            logger.warning("EAV Shopify preflight failed for lang=%s: %s", lang, exc)
            return {
                "ready": False,
                "reason": f"access_or_api_error:{exc}",
                "metaobject_type": expected_type,
                "mf_owner_type": None,
                "mf_def_id": None,
                "mf_validations": [],
                "mo_def_gid": None,
                "mo_access_admin": "",
                "mo_access_storefront": "",
                "mo_publishable_enabled": False,
            }

    def get_metaobject_gid_by_handle(
        self, eav_type: str, handle: str, lang: str | None = None
    ) -> str | None:
        if not lang:
            lang = self.country
        variables = {"handle": {"type": eav_type, "handle": handle}}
        data_json = {"query": SHOPIFY_EAV_METAOBJECT_BY_HANDLE_QUERY, "variables": variables}
        response_json = self.__shopify_request(data_json, lang)
        mo = (response_json.get("data") or {}).get("metaobjectByHandle")
        if not mo or not mo.get("id"):
            return None
        return str(mo["id"])

    def create_eav_metaobject_entry(
        self,
        eav_type: str,
        attribute_name: str,
        attribute_value: str,
        handle: str,
        lang: str | None = None,
    ) -> str:
        if not lang:
            lang = self.country
        safe_handle = handle[:255] if len(handle) > 255 else handle
        metaobject_input: dict[str, Any] = {
            "type": eav_type,
            "handle": safe_handle,
            "fields": [
                {"key": "attribute_name", "value": str(attribute_name)[:5000]},
                {"key": "attribute_value", "value": str(attribute_value)[:5000]},
            ],
            "capabilities": {"publishable": {"status": "ACTIVE"}},
        }
        data_json = {
            "query": SHOPIFY_EAV_METAOBJECT_ENTRY_CREATE_MUTATION,
            "variables": {"metaobject": metaobject_input},
        }
        response_json = self.__shopify_request(data_json, lang)
        payload = (response_json.get("data") or {}).get("metaobjectCreate") or {}
        user_errors = payload.get("userErrors") or []
        if user_errors:
            raise ValueError(self._format_graphql_errors(user_errors))
        created = payload.get("metaobject") or {}
        gid = created.get("id")
        if not gid:
            raise ValueError("Shopify did not return a metaobject id for EAV entry")
        pub_status = ((created.get("capabilities") or {}).get("publishable") or {}).get("status")
        logger.info("EAV metaobject created: gid=%s publishable_status=%s", gid, pub_status)
        return str(gid)

    def update_eav_metaobject_entry(
        self,
        metaobject_gid: str,
        attribute_name: str,
        attribute_value: str,
        lang: str | None = None,
    ) -> str:
        if not lang:
            lang = self.country
        metaobject_input: dict[str, Any] = {
            "fields": [
                {"key": "attribute_name", "value": str(attribute_name)[:5000]},
                {"key": "attribute_value", "value": str(attribute_value)[:5000]},
            ],
            "capabilities": {"publishable": {"status": "ACTIVE"}},
        }
        data_json = {
            "query": SHOPIFY_EAV_METAOBJECT_ENTRY_UPDATE_MUTATION,
            "variables": {"id": metaobject_gid, "metaobject": metaobject_input},
        }
        response_json = self.__shopify_request(data_json, lang)
        payload = (response_json.get("data") or {}).get("metaobjectUpdate") or {}
        user_errors = payload.get("userErrors") or []
        if user_errors:
            raise ValueError(self._format_graphql_errors(user_errors))
        updated = payload.get("metaobject") or {}
        gid = updated.get("id") or metaobject_gid
        pub_status = ((updated.get("capabilities") or {}).get("publishable") or {}).get("status")
        logger.info("EAV metaobject updated: gid=%s publishable_status=%s", gid, pub_status)
        return str(gid)

    def ensure_eav_metaobject_entry_gid(
        self,
        eav_type: str,
        attribute_name: str,
        attribute_value: str,
        handle: str,
        lang: str | None = None,
    ) -> str:
        existing = self.get_metaobject_gid_by_handle(eav_type, handle, lang)
        if existing:
            return self.update_eav_metaobject_entry(existing, attribute_name, attribute_value, lang)
        return self.create_eav_metaobject_entry(
            eav_type, attribute_name, attribute_value, handle, lang
        )

    def publish_product_in_shopify(
        self,
        product_gid: str,
        lang: str,
    ) -> None:
        publication_ids = self.__get_store_publication_channels(lang)
        self.__shopify_request(
            {
                "query": SHOPIFY_PUBLISH_PRODUCT_MUTATION,
                "variables": {
                    "productId": product_gid,
                    "inputs": [{"publicationId": pub_id} for pub_id in publication_ids],
                },
            },
            lang,
        )
        return
