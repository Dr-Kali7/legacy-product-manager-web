"""
Channels Service - Service layer for channel-related operations

This module provides service functions for channel operations,
specifically for fetching products from selected channels via API calls.
"""

import os
from typing import Any

from services.firebase_service import FirebaseService
from services.redis_service import RedisService
from services.shopify_service import ShopifyService
from utils.logging_config import get_logger

logger = get_logger(__name__)

# When true, every catalog product counts as "PIM active" for diff testing
# (ignores channel.enabled). Default false: only channel-enabled PIM products.
_PIM_ACTIVE_USES_ALL_FOR_TESTING = os.getenv(
    "DIFF_LIST_PIM_ACTIVE_USES_ALL_PRODUCTS", "false"
).lower() in ("1", "true", "yes")


def product_is_enabled_on_channel(product: dict[str, Any], channel_name: str) -> bool:
    """Same enabled semantics as export-products-by-channels (dict or legacy bool)."""
    ch_data = product.get("channels", {}).get(channel_name, {})
    if isinstance(ch_data, bool):
        return ch_data
    if isinstance(ch_data, dict):
        return bool(ch_data.get("enabled", False))
    return False


class ChannelsService:
    """Service class for channel-related operations."""

    COUNTRY_LANG_MAP = {
        "France": "fr",
        "Germany": "de",
        "Italy": "it",
        "Spain": "es",
        "United Kingdom": "en",
    }
    SHOPIFY_SUFFIX_MAP = {
        "Grossiste Parfums Aubervilliers": "AUBERVILLIERS",
        "Dupe of Perfumes": "DUPEMINE",
    }
    PROVIDER_SERVICE_MAP: dict[str, type[ShopifyService]] = {  # TODO complete abstract layer
        "shopify": ShopifyService
    }

    def __init__(self) -> None:
        self.firebase_service = FirebaseService()
        self.redis_service = RedisService()
        # TODO: Configure base URL from environment or config
        self.api_base_url = os.getenv("API_BASE_URL", "http://localhost:8000/api")
        self.timeout = 30.0

    async def _call_channel_api(
        self, endpoint: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any] | None:
        """
        Placeholder method to make API calls to the channel API.

        This is a placeholder implementation that will be replaced with actual API integration.

        Args:
            endpoint: API endpoint path (e.g., "/channels/{channel_id}/products")
            params: Query parameters for the API call

        Returns:
            API response as dictionary, or None if error
        """
        try:
            url = f"{self.api_base_url}{endpoint}"
            logger.debug(f"Making API call to: {url} with params: {params}")

            # TODO: Implement actual API call using httpx
            # Placeholder implementation:
            # async with httpx.AsyncClient(timeout=self.timeout) as client:
            #     response = await client.get(url, params=params)
            #     response.raise_for_status()
            #     return response.json()

            # Placeholder: Return None to indicate API call needs implementation
            logger.warning(f"Placeholder API call to {endpoint} - needs implementation")
            return None

        except Exception as e:
            logger.error(f"Error calling channel API {endpoint}: {e}")
            return None

    def _get_shopify_country_suffix(self, channel: dict[str, Any]) -> str | None:
        """Resolve the Shopify env-var suffix for this channel (e.g. 'de', 'fr', 'DUPEMINE')."""
        channel_name: str = channel.get("name") or ""
        country: str = channel.get("country") or ""
        return self.SHOPIFY_SUFFIX_MAP.get(channel_name) or self.COUNTRY_LANG_MAP.get(country)

    def get_channel_products(
        self, channel_id: str, page: int = 1, per_page: int = 20
    ) -> dict[str, Any]:
        """
        Get products listed on the channel's marketplace (Shopify or placeholder).

        This method retrieves products that are associated with the given channel via API call.
        Later, this will be used to filter which products are in that channel and which are not.
        For Shopify channels this fetches all variant SKUs from the store via GraphQL.
        For other providers a placeholder empty response is returned until the integration
        is implemented.

        Args:
            channel_id: The ID of the channel to get products from
            page: Page number for pagination (default: 1)
            per_page: Number of products per page (default: 20)

        Returns:
            Dictionary containing:
                - products: List of products in the channel
                - total: Total number of products in the channel
                - page: Current page number
                - per_page: Products per page
                - channel_id: The channel ID
                - channel_name: The channel name
        """
        try:
            logger.debug(f"Fetching products for channel_id: {channel_id} via API")

            channel = self.firebase_service.get_channel(channel_id)

            if not channel:
                logger.warning(f"Channel with ID {channel_id} not found")
                return {
                    "products": [],
                    "total": 0,
                    "page": page,
                    "per_page": per_page,
                    "channel_id": channel_id,
                    "channel_name": None,
                    "error": f"Channel with ID {channel_id} not found",
                }

            channel_name = channel.get("name")
            logger.debug(f"Found channel: {channel_name} (ID: {channel_id})")
            provider = str(channel.get("provider") or "").lower()

            if provider == "shopify":
                suffix = self._get_shopify_country_suffix(channel)
                if not suffix:
                    logger.warning(
                        "No Shopify env suffix found for channel %s (country=%s)",
                        channel_name,
                        channel.get("country"),
                    )
                    return {
                        "products": [],
                        "total": 0,
                        "page": page,
                        "per_page": per_page,
                        "channel_id": channel_id,
                        "channel_name": channel_name,
                        "note": "No Shopify env-var suffix mapping for this channel",
                        "marketplace_fetch_placeholder": True,
                    }

                logger.info(
                    "Fetching Shopify variant SKUs for channel %s (suffix=%s)",
                    channel_name,
                    suffix,
                )
                shopify = ShopifyService()
                skus = shopify.get_all_variant_skus(suffix)
                products = [{"sku": s} for s in skus]
                return {
                    "products": products,
                    "total": len(products),
                    "page": page,
                    "per_page": per_page,
                    "channel_id": channel_id,
                    "channel_name": channel_name,
                }

            # Non-Shopify provider — placeholder
            logger.info(
                "Placeholder: channel %s (provider=%s) has no marketplace integration",
                channel_name,
                provider or "none",
            )
            return {
                "products": [],
                "total": 0,
                "page": page,
                "per_page": per_page,
                "channel_id": channel_id,
                "channel_name": channel_name,
                "note": "Marketplace API not implemented for this provider",
                "marketplace_fetch_placeholder": True,
            }

        except Exception as e:
            logger.error(f"Error fetching products for channel {channel_id}: {e}")
            return {
                "products": [],
                "total": 0,
                "page": page,
                "per_page": per_page,
                "channel_id": channel_id,
                "channel_name": None,
                "error": str(e),
            }

    def fetch_marketplace_product_skus(self, channel_id: str) -> tuple[set[str], dict[str, Any]]:
        """
        SKUs listed on the external marketplace for this channel.

        Replace get_channel_products() internals with real HTTP integration; the
        diff endpoint always uses this method so call sites stay stable.
        """
        response = self.get_channel_products(channel_id, page=1, per_page=10000)
        products = response.get("products") or []
        skus: set[str] = set()
        for product in products:
            if isinstance(product, dict):
                sku = product.get("sku") or product.get("id")
                if sku:
                    skus.add(str(sku))
            elif isinstance(product, tuple) and len(product) == 2:
                skus.add(str(product[0]))
        return skus, response

    def get_pim_active_product_tuples_for_diff(
        self,
        channel_name: str,
        all_products_tuples: list[tuple[str, dict[str, Any]]],
    ) -> tuple[list[tuple[str, dict[str, Any]]], bool]:
        """
        Products treated as 'active on this channel' in the PIM for diff purposes.

        Returns (tuples, pim_active_uses_all_products_testing).
        """
        if _PIM_ACTIVE_USES_ALL_FOR_TESTING:
            return list(all_products_tuples), True
        active = [
            (sku, data)
            for sku, data in all_products_tuples
            if product_is_enabled_on_channel(data, channel_name)
        ]
        return active, False

    def get_products_diff(
        self, channel_id: str, *, diff_products_limit: int = 200
    ) -> dict[str, Any]:
        """
        Products that are PIM-active on this channel but not returned by the
        marketplace listing (fetch_marketplace_product_skus).

        Marketplace side is placeholder until channel HTTP API is implemented.
        """
        try:
            logger.debug(f"Calculating products difference for channel_id: {channel_id}")

            channel = self.firebase_service.get_channel(channel_id)

            if not channel:
                logger.warning(f"Channel with ID {channel_id} not found")
                return {
                    "diff_products": [],
                    "channel_products_count": 0,
                    "pim_active_count": 0,
                    "all_products_count": 0,
                    "diff_count": 0,
                    "diff_products_truncated": False,
                    "diff_products_limit": diff_products_limit,
                    "channel_id": channel_id,
                    "channel_name": None,
                    "pim_active_uses_all_products_testing": False,
                    "marketplace_fetch_placeholder": True,
                    "error": f"Channel with ID {channel_id} not found",
                }

            raw_name = channel.get("name")
            if not raw_name:
                return {
                    "diff_products": [],
                    "channel_products_count": 0,
                    "pim_active_count": 0,
                    "all_products_count": 0,
                    "diff_count": 0,
                    "diff_products_truncated": False,
                    "diff_products_limit": diff_products_limit,
                    "channel_id": channel_id,
                    "channel_name": None,
                    "pim_active_uses_all_products_testing": False,
                    "marketplace_fetch_placeholder": True,
                    "error": "Channel has no name",
                }
            channel_name: str = str(raw_name)

            all_products_tuples, all_products_total = self.firebase_service.get_all_products(
                page=1,
                per_page=10000,
                sort_field=None,
                sort_direction=None,
                filters=None,
            )

            pim_tuples, pim_testing_all = self.get_pim_active_product_tuples_for_diff(
                channel_name, all_products_tuples
            )

            marketplace_skus, channel_api_response = self.fetch_marketplace_product_skus(channel_id)
            marketplace_placeholder = bool(
                channel_api_response.get("marketplace_fetch_placeholder")
                or channel_api_response.get("note")
                or channel_api_response.get("error")
            )

            logger.debug(
                "PIM active (for diff): %s, marketplace SKUs: %s",
                len(pim_tuples),
                len(marketplace_skus),
            )

            diff_full: list[dict[str, Any]] = []
            for sku, product_data in pim_tuples:
                if str(sku) not in marketplace_skus:
                    diff_full.append({"sku": sku, **product_data})

            limit = max(1, min(int(diff_products_limit), 50_000))
            truncated = len(diff_full) > limit
            diff_page = diff_full[:limit]

            logger.info(
                f"Products diff for channel {channel_name} (ID: {channel_id}): "
                f"diff_count={len(diff_full)}, pim_active={len(pim_tuples)}, "
                f"marketplace={len(marketplace_skus)}"
            )

            return {
                "diff_products": diff_page,
                "channel_products_count": len(marketplace_skus),
                "pim_active_count": len(pim_tuples),
                "all_products_count": all_products_total,
                "diff_count": len(diff_full),
                "diff_products_truncated": truncated,
                "diff_products_limit": limit,
                "channel_id": channel_id,
                "channel_name": channel_name,
                "pim_active_uses_all_products_testing": pim_testing_all,
                "marketplace_fetch_placeholder": marketplace_placeholder,
            }

        except Exception as e:
            logger.error(f"Error calculating products difference for channel {channel_id}: {e}")
            return {
                "diff_products": [],
                "channel_products_count": 0,
                "pim_active_count": 0,
                "all_products_count": 0,
                "diff_count": 0,
                "diff_products_truncated": False,
                "diff_products_limit": diff_products_limit,
                "channel_id": channel_id,
                "channel_name": None,
                "pim_active_uses_all_products_testing": False,
                "marketplace_fetch_placeholder": True,
                "error": str(e),
            }

    def add_product_to_channel(self, channel_id: str, product_sku: str) -> dict[str, Any]:
        """
        Add a product to a channel by updating the product's channels field.

        This method sets the channel to True in the product's channels dictionary.

        Args:
            channel_id: The ID of the channel
            product_sku: The SKU of the product to add

        Returns:
            Dictionary containing:
                - success: Boolean indicating if the operation was successful
                - channel_id: The channel ID
                - channel_name: The channel name
                - product_sku: The product SKU
                - message: Success or error message
        """
        try:
            logger.debug(f"Adding product {product_sku} to channel {channel_id}")

            channel = self.firebase_service.get_channel(channel_id)
            if not channel:
                logger.warning(f"Channel with ID {channel_id} not found")
                return {
                    "success": False,
                    "channel_id": channel_id,
                    "channel_name": None,
                    "product_sku": product_sku,
                    "error": f"Channel with ID {channel_id} not found",
                }

            channel_name = channel.get("name")

            product_data = self.firebase_service.get_product(product_sku)
            if not product_data:
                logger.warning(f"Product with SKU {product_sku} not found")
                return {
                    "success": False,
                    "channel_id": channel_id,
                    "channel_name": channel_name,
                    "product_sku": product_sku,
                    "error": f"Product with SKU {product_sku} not found",
                }

            if "channels" not in product_data:
                product_data["channels"] = {}

            product_data["channels"][channel_name] = True

            # TODO: Implement actual product update via API
            # Placeholder: Update product using firebase_service
            # This should eventually call the products API endpoint
            success = self.firebase_service.update_product(product_sku, product_data)

            if success:
                self.redis_service.refresh_product(product_sku)
                logger.info(
                    f"Successfully added product {product_sku} to channel {channel_name} "
                    f"(ID: {channel_id})"
                )
                return {
                    "success": True,
                    "channel_id": channel_id,
                    "channel_name": channel_name,
                    "product_sku": product_sku,
                    "message": (
                        f"Product {product_sku} successfully added to channel {channel_name}"
                    ),
                }
            else:
                logger.error(f"Failed to update product {product_sku} in Firebase")
                return {
                    "success": False,
                    "channel_id": channel_id,
                    "channel_name": channel_name,
                    "product_sku": product_sku,
                    "error": "Failed to update product in Firebase",
                }

        except Exception as e:
            logger.error(f"Error adding product {product_sku} to channel {channel_id}: {e}")
            return {
                "success": False,
                "channel_id": channel_id,
                "channel_name": None,
                "product_sku": product_sku,
                "error": str(e),
            }


_channels_service_instance = None


def get_channels_service() -> ChannelsService:
    """Get or create the ChannelsService singleton instance."""
    global _channels_service_instance
    if _channels_service_instance is None:
        _channels_service_instance = ChannelsService()
    return _channels_service_instance
