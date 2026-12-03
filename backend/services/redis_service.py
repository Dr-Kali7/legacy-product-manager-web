"""Redis Service - Service layer for Redis operations
This module provides service functions for Redis operations,
specifically for caching and session management.
"""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock
from typing import Any, Optional, cast

import redis
import redis.commands.search.reducers as reducers
from dotenv import load_dotenv
from redis.commands.search.aggregation import AggregateRequest, Asc, Desc
from redis.commands.search.field import NumericField, TagField, TextField
from redis.commands.search.index_definition import IndexDefinition, IndexType

from models.category import Category
from models.product import ProductChecklistGroup
from services.firebase_service import FirebaseService
from services.product_family_service import derive_host_title, product_family_service
from services.redis_config import RedisConfig
from services.shopify_service import ShopifyService
from utils.exceptions import NotFoundError, RedisError
from utils.logging_config import get_logger

logger = get_logger(__name__)

load_dotenv()


def _prepare_categories_for_tree(categories: list[Category]) -> list[Category]:
    """Normalize the flat category list before the name-path tree is rebuilt.

    Two clean-ups, both required so each category renders exactly once:
    - Reset every node's ``children`` to empty. A handful of Firestore category
      docs carry a denormalized ``children`` subtree; if left in place the
      name-path builder appends those same children again, doubling every node
      under those parents.
    - Collapse any documents sharing the same id, unioning their metafields, so
      an accidental duplicate id still renders once.
    """
    by_id: dict[str, Category] = {}
    ordered: list[Category] = []
    for category in categories:
        existing = by_id.get(category.id)
        if existing is None:
            category.children = []
            by_id[category.id] = category
            ordered.append(category)
            continue
        for metafield in category.metafields:
            if metafield not in existing.metafields:
                existing.metafields.append(metafield)
    return ordered


class RedisService:
    """RedisService class for Redis operations.

    Thread-safe singleton implementation for Redis service operations.
    Provides caching layer between application and Firebase.
    """

    _instance: Optional["RedisService"] = None
    _initialized: bool = False
    _lock: Lock = Lock()

    def __new__(cls) -> "RedisService":
        """Create or return existing singleton instance (thread-safe)."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        """Initialize RedisService instance (thread-safe)."""
        if self._initialized:
            return

        with self._lock:
            if self._initialized:
                return

            try:
                self.client: redis.Redis | None = None
                self.firebase = FirebaseService()
                self.shopify_service = ShopifyService(country="FR")

                try:
                    self._connect()
                    logger.info("RedisService initialized successfully")
                except RedisError as e:
                    logger.warning(f"Redis unavailable, continuing without cache: {e}")

                self._initialized = True
            except Exception as e:
                logger.error(f"Failed to initialize RedisService: {e}")
                self._initialized = False
                raise RedisError(
                    message="Failed to initialize Redis service dependencies",
                    operation="init",
                    details={"error": str(e)},
                )

    def _connect(self) -> None:
        """Establish connection to Redis server."""
        try:
            client = redis.Redis(
                host=RedisConfig.REDIS_HOST or "localhost",
                port=int(RedisConfig.REDIS_PORT or 6379),
                password=RedisConfig.REDIS_PASSWORD or None,
                db=int(RedisConfig.REDIS_DB or 0),
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5,
            )
            client.ping()
            self.client = client
            logger.info(f"Connected to Redis at {RedisConfig.REDIS_HOST}:{RedisConfig.REDIS_PORT}")
        except redis.ConnectionError as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise RedisError(
                message="Failed to connect to Redis server",
                operation="connect",
                details={
                    "host": RedisConfig.REDIS_HOST,
                    "port": RedisConfig.REDIS_PORT,
                },
            )

    def is_connected(self) -> bool:
        """Check if Redis connection is active."""
        client = self.client
        if client is None:
            return False
        try:
            client.ping()
            return True
        except (redis.ConnectionError, AttributeError):
            return False

    # ==================== PRODUCTS ====================
    def _apply_search_filter(self, product_data: dict[str, Any], search_term: str) -> bool:
        """Apply search filter to products list.

        Args:
            product_data: Product data dictionary
            search_term: Search term to match against SKU, title, brand, category, etc.

        Returns:
            True if product matches search term, False otherwise
        """
        search_term_lower = search_term.lower()

        if search_term_lower in product_data.get("sku", "").lower():
            return True
        title = str(product_data.get("title")).lower()
        if search_term_lower in title:
            return True
        brand = str(product_data.get("brand")).lower()
        if search_term_lower in brand:
            return True
        categorie = str(product_data.get("categorie")).lower()
        if search_term_lower in categorie:
            return True
        batchcode = str(product_data.get("batchcode"))
        if batchcode and search_term_lower in batchcode:
            return True
        metafields = product_data.get("metafields", {})
        if metafields and search_term_lower in str(metafields).lower():
            return True
        barcodes = product_data.get("barcode", [])
        for barcode in barcodes:
            if search_term_lower in str(barcode).lower():
                return True
        return False

    def _apply_filters(
        self, product_data: dict[str, Any], filters: dict[str, Any] | None = None
    ) -> bool:
        """Apply filters to the product data.

        Args:
            product_data: Product data dictionary
            filters: Filters to apply to the product data

        Returns:
            True if product matches filters, False otherwise
        """
        try:
            if filters is None:
                return True
            search_filter = filters.get("search")
            if isinstance(search_filter, str) and not self._apply_search_filter(
                product_data, search_filter
            ):
                return False
            brand_filter = filters.get("brand")
            if (
                brand_filter
                and str(brand_filter).strip().lower()
                != str(product_data.get("brand") or "").strip().lower()
            ):
                return False
            if filters.get("categorie") and filters.get("categorie") != product_data.get(
                "categorie"
            ):
                return False
            if filters.get("is_dangerous") is not None and filters.get(
                "is_dangerous"
            ) != product_data.get("is_dangerous"):
                return False
            if filters.get("is_dropshipping") is not None and filters.get(
                "is_dropshipping"
            ) != bool(product_data.get("is_dropshipping")):
                return False
            if filters.get("is_clearance") is not None and filters.get("is_clearance") != bool(
                product_data.get("is_clearance")
            ):
                return False

            if filters.get("channels") and isinstance(filters.get("channels"), dict):
                for channel_name, channel_value in filters["channels"].items():
                    channel_data = product_data.get("channels", {}).get(channel_name, {})
                    channel_flag = None
                    if isinstance(channel_data, bool):
                        channel_flag = channel_data
                    elif isinstance(channel_data, dict):
                        channel_flag = channel_data.get("enabled", False)

                    if channel_flag is not None and channel_value != channel_flag:
                        return False

            if filters.get("stock_level") is not None:
                stock_level: str = filters["stock_level"]
                if stock_level == "in_stock":
                    if product_data.get("stock") is not None and int(product_data["stock"]) < 10:
                        return False
                elif stock_level == "low_stock":
                    if product_data.get("stock") is not None and (
                        int(product_data["stock"]) > 10 or int(product_data["stock"]) < 1
                    ):
                        return False
                elif stock_level == "out_of_stock":
                    if product_data.get("stock", 0) != 0:
                        return False

            if filters.get("completed_products") is not None:
                for field_type, value in filters["completed_products"].items():
                    if field_type == "logistics_completed" and value is not None:
                        if not (
                            value
                            and all(
                                product_data.get("checklist", {}).get(field) == value
                                for field in ProductChecklistGroup.LOGISTICS_FIELDS
                            )
                            or (not value)
                            and any(
                                product_data.get("checklist", {}).get(field) == value
                                for field in ProductChecklistGroup.LOGISTICS_FIELDS
                            )
                            or (not value)
                            and not product_data.get("checklist")
                        ):
                            return False
                    if field_type == "seo_completed" and value is not None:
                        if not (
                            value
                            and all(
                                product_data.get("checklist", {}).get(field) == value
                                for field in ProductChecklistGroup.SEO_FIELDS
                            )
                            or (not value)
                            and any(
                                product_data.get("checklist", {}).get(field) == value
                                for field in ProductChecklistGroup.SEO_FIELDS
                            )
                            or (not value)
                            and not product_data.get("checklist")
                        ):
                            return False
                    if field_type == "others_completed" and value is not None:
                        if not (
                            value
                            and all(
                                product_data.get("checklist", {}).get(field) == value
                                for field in ProductChecklistGroup.OTHER_FIELDS
                            )
                            or (not value)
                            and any(
                                product_data.get("checklist", {}).get(field) == value
                                for field in ProductChecklistGroup.OTHER_FIELDS
                            )
                            or (not value)
                            and not product_data.get("checklist")
                        ):
                            return False

            return True

        except Exception as e:
            logger.error(f"Error applying filters: {e}")
            return False

    def _collapse_family_members(
        self, products: list[tuple[str, dict[str, Any]]]
    ) -> list[tuple[str, dict[str, Any]]]:
        """Replace variant-member rows with one synthetic host row per group.

        Two grouping models collapse into a host row:
        - `family_id` — an explicit product_families record (host model).
        - `has_variants` + `product_variants` — the older mesh links, with no family record;
          derived live here so the list "looks like Shopify" without writing anything to the DB.

        A host surfaces if at least one of its members passed the caller's filters. Members that
        didn't pass simply aren't in `products` to begin with, same as any other product.
        """
        collapsed: list[tuple[str, dict[str, Any]]] = []
        seen_family_ids: set[str] = set()
        seen_mesh_keys: set[str] = set()
        for sku, product_data in products:
            family_id = product_data.get("family_id")
            if family_id:
                if family_id in seen_family_ids:
                    continue
                seen_family_ids.add(family_id)
                family_row = self._build_family_row(family_id)
                if family_row is not None:
                    collapsed.append((f"family-{family_id}", family_row))
                else:
                    # Cached family_id no longer resolves (e.g. the family was just deleted and
                    # this product's cache hasn't been refreshed yet) — show it standalone rather
                    # than silently dropping it from the list/search results.
                    collapsed.append((sku, product_data))
                continue

            member_skus = self._mesh_group_skus(sku, product_data)
            if member_skus:
                group_key = member_skus[0]
                if group_key in seen_mesh_keys:
                    continue
                seen_mesh_keys.add(group_key)
                mesh_row = self._build_mesh_host_row(member_skus, group_key)
                if mesh_row is not None:
                    collapsed.append((f"family-mesh-{group_key}", mesh_row))
                else:
                    collapsed.append((sku, product_data))
                continue

            collapsed.append((sku, product_data))
        return collapsed

    def _mesh_group_skus(self, sku: str, product_data: dict[str, Any]) -> list[str]:
        """Return the full sorted SKU set of a product's mesh group, or [] if it isn't one.

        Each mesh member stores its siblings in `product_variants`, so the group is this SKU plus
        every referenced sibling SKU. Sorted so any member derives the same canonical key (min).
        """
        if not product_data.get("has_variants"):
            return []
        skus = {sku}
        for variant in product_data.get("product_variants") or []:
            if not isinstance(variant, dict):
                continue
            member_sku = variant.get("sku") or variant.get("source_sku")
            if member_sku:
                skus.add(member_sku)
        if len(skus) < 2:
            return []
        return sorted(skus)

    def _member_aggregates(self, members: list[dict[str, Any]]) -> dict[str, Any]:
        """Aggregate price/stock/flags across host members, computed live (never stored)."""
        prices: list[float] = []
        for member in members:
            raw_price = member.get("pa")
            if raw_price is None or raw_price == "":
                continue
            try:
                prices.append(float(raw_price))
            except (TypeError, ValueError):
                continue
        return {
            "pa": min(prices) if prices else None,
            "stock": sum(int(member.get("stock") or 0) for member in members),
            "is_dangerous": any(bool(member.get("is_dangerous")) for member in members),
            "is_dropshipping": any(bool(member.get("is_dropshipping")) for member in members),
        }

    def _member_aggregates_from_meta(self, metas: list[dict[str, str]]) -> dict[str, Any]:
        """Same as `_member_aggregates`, but from lightweight meta hashes instead of full docs.

        Meta always has a price string (missing prices are stored as "0"), so a member with no
        real price contributes 0 to the min instead of being excluded — an acceptable rounding
        for a list-page display value.
        """
        prices: list[float] = []
        for meta in metas:
            try:
                prices.append(float(meta.get("pa") or 0))
            except (TypeError, ValueError):
                continue
        return {
            "pa": min(prices) if prices else None,
            "stock": sum(int(float(meta.get("stock") or 0)) for meta in metas),
            "is_dangerous": any(meta.get("is_dangerous") == "True" for meta in metas),
            "is_dropshipping": any(meta.get("is_dropshipping") == "True" for meta in metas),
        }

    def _build_mesh_host_row(
        self,
        member_skus: list[str],
        group_key: str,
        rep_product: dict[str, Any] | None = None,
        member_metas: dict[str, dict[str, str]] | None = None,
    ) -> dict[str, Any] | None:
        """Build a product-shaped host row for a mesh group, aggregated live from its members.

        No product_families record backs this row — it's derived purely from the members' own
        docs on every call. Opening it materializes a real family via the combine endpoint.
        Display fields (title/brand/images) come from a single representative member's full doc
        — the same cost as rendering any other product row — while stock/price/flag aggregates
        are computed from the members' lightweight meta hashes (``member_metas``) rather than
        fetching every member's full JSON. Falls back to a full per-member fetch when no
        ``member_metas`` batch was preloaded (rare, non-list-page callers).
        """
        if rep_product is None:
            try:
                rep_product = self.get_product(member_skus[0])
            except NotFoundError:
                return None

        if member_metas is not None:
            metas = [member_metas[sku] for sku in member_skus if sku in member_metas]
            if not metas:
                return None
            aggregates = self._member_aggregates_from_meta(metas)
        else:
            members: list[dict[str, Any]] = []
            for member_sku in member_skus:
                try:
                    members.append(self.get_product(member_sku))
                except NotFoundError:
                    continue
            if not members:
                return None
            aggregates = self._member_aggregates(members)

        title_source = rep_product.get("title") or ""
        host_title = derive_host_title(title_source) if title_source else ""

        return {
            "sku": f"family-mesh-{group_key}",
            "title": host_title,
            "brand": rep_product.get("brand"),
            "categorie": rep_product.get("categorie"),
            "category_id": rep_product.get("category_id"),
            "ecommerce_images": rep_product.get("ecommerce_images") or [],
            "is_family": True,
            "is_mesh_family": True,
            "primary_sku": group_key,
            "family_member_skus": member_skus,
            "family_member_count": len(member_skus),
            **aggregates,
        }

    def _build_family_row(
        self,
        family_id: str,
        family: dict[str, Any] | None = None,
        member_metas: dict[str, dict[str, str]] | None = None,
        image_fallback: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Build a product-shaped row for a family, aggregated live from its current members.

        Display fields (title/brand/images) come from the family record itself — no member
        fetch needed — the same cost as rendering any other product row. Aggregates (stock/
        price/flags) are computed from the members' lightweight meta hashes (``member_metas``)
        instead of each member's full JSON, so they never drift stale without paying for a full
        per-member fetch. Pass ``family`` to reuse an already-loaded family doc (the list page
        loads them in one batch) instead of a per-row Firestore read. ``image_fallback`` is one
        member's full doc, only needed when the family record itself has no images set.
        """
        if family is None:
            try:
                family = product_family_service.get_family(family_id)
            except Exception as e:
                logger.error(f"Error loading family {family_id} for list row: {e}")
                return None
        if not family:
            return None

        member_skus = family.get("member_skus") or []
        if not member_skus:
            return None

        if member_metas is not None:
            metas = [member_metas[sku] for sku in member_skus if sku in member_metas]
            if not metas:
                return None
            aggregates = self._member_aggregates_from_meta(metas)
        else:
            members: list[dict[str, Any]] = []
            for member_sku in member_skus:
                try:
                    members.append(self.get_product(member_sku))
                except NotFoundError:
                    continue
            if not members:
                return None
            aggregates = self._member_aggregates(members)

        ecommerce_images = family.get("ecommerce_images") or (
            image_fallback.get("ecommerce_images") if image_fallback else None
        )

        return {
            "sku": f"family-{family_id}",
            "title": family.get("title") or "",
            "brand": family.get("vendor"),
            "categorie": family.get("category_path"),
            "category_id": family.get("category_id"),
            "ecommerce_images": ecommerce_images or [],
            "variant_option_name": family.get("variant_option_name"),
            "family_id": family_id,
            "is_family": True,
            "family_member_count": len(member_skus),
            **aggregates,
        }

    def sync_products_from_firebase(self) -> int:
        """Sync all products from Firebase to Redis.

        Returns:
            Number of products synced
        """
        try:
            logger.info("Starting products sync from Firebase to Redis")
            products = self.firebase._get_all_products_from_firebase()

            if not products:
                logger.warning("No products found in Firebase to sync")
                return 0

            client = self.client
            if client is None:
                return 0
            pipe = client.pipeline()

            pipe.delete(RedisConfig.PRODUCTS_KEY)

            for sku, product_data in products.items():
                product_key = RedisConfig.PRODUCT_KEY.format(sku=sku)
                meta_key = RedisConfig.PRODUCT_META_KEY.format(sku=sku)
                product_json = json.dumps(product_data, default=str)
                pipe.set(product_key, product_json, ex=RedisConfig.EXPIRATION_LARGE)
                # Meta is persistent (no TTL): it backs the RediSearch index.
                pipe.hset(meta_key, mapping=self._build_meta(sku, product_data))
                pipe.persist(meta_key)
                stock = product_data.get("stock") or 0
                pipe.zadd(RedisConfig.PRODUCTS_KEY, {sku: float(stock)})

            pipe.expire(RedisConfig.PRODUCTS_KEY, RedisConfig.EXPIRATION_LARGE)
            pipe.execute()

            logger.info(f"Successfully synced {len(products)} products to Redis")
            return len(products)

        except Exception as e:
            logger.error(f"Error syncing products from Firebase: {e}")
            raise RedisError(
                message="Failed to sync products from Firebase",
                operation="sync_products",
                details={"error": str(e)},
            )

    def get_product(self, sku: str) -> dict[str, Any]:
        """Get a single product by SKU from cache.

        Args:
            sku: Product SKU

        Returns:
            Product data dictionary

        Raises:
            NotFoundError: If product not found in cache
        """
        try:
            if not self.client:
                product_data = self.firebase.get_product(sku)
                if product_data:
                    return product_data
                raise NotFoundError(resource_type="Product", resource_id=sku)

            client = self.client
            assert client is not None  # narrowed above
            product_key = RedisConfig.PRODUCT_KEY.format(sku=sku)
            product_json = client.get(product_key)

            if product_json is None:
                from_firebase = self.firebase.get_product(sku)
                if from_firebase:
                    self.set_product(sku, from_firebase)
                    return from_firebase
                raise NotFoundError(resource_type="Product", resource_id=sku)

            result = json.loads(product_json)
            return cast(dict[str, Any], result)

        except NotFoundError:
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Error decoding product JSON for {sku}: {e}")
            raise RedisError(
                message=f"Invalid JSON data for product {sku}",
                operation="get_product",
                details={"sku": sku},
            )
        except Exception as e:
            logger.error(f"Error getting product {sku} from Redis: {e}")
            fallback = self.firebase.get_product(sku)
            if fallback:
                return fallback
            raise RedisError(
                message=f"Failed to get product {sku}",
                operation="get_product",
                details={"sku": sku, "error": str(e)},
            )

    def set_product(self, sku: str, data: dict[str, Any]) -> bool:
        """Store a product in Redis cache.

        Args:
            sku: Product SKU
            data: Product data dictionary

        Returns:
            True if successful
        """
        try:
            client = self.client
            if client is None:
                logger.warning(f"Redis unavailable, skipping cache set for product {sku}")
                return False

            product_key = RedisConfig.PRODUCT_KEY.format(sku=sku)
            meta_key = RedisConfig.PRODUCT_META_KEY.format(sku=sku)
            product_json = json.dumps(data, default=str)

            pipe = client.pipeline()
            pipe.set(product_key, product_json, ex=RedisConfig.EXPIRATION_LARGE)
            # Meta is persistent (no TTL): it backs the RediSearch index, so it must outlive
            # the product-JSON TTL. persist() clears any TTL left on a pre-existing hash (HSET
            # keeps it). Cleaned up explicitly on delete_product.
            pipe.hset(meta_key, mapping=self._build_meta(sku, data))
            pipe.persist(meta_key)
            stock = data.get("stock") or 0
            pipe.zadd(RedisConfig.PRODUCTS_KEY, {sku: float(stock)})
            pipe.execute()

            logger.debug(f"Cached product {sku}")
            return True

        except Exception as e:
            logger.error(f"Error caching product {sku}: {e}")
            raise RedisError(
                message=f"Failed to cache product {sku}",
                operation="set_product",
                details={"sku": sku, "error": str(e)},
            )

    async def update_product(self, sku: str, data: dict[str, Any]) -> dict[str, bool]:
        """Persist a product in Firebase and refresh its Redis projection."""
        try:
            success = await asyncio.to_thread(self.firebase.update_product, sku, data)
        except Exception as firebase_error:
            logger.error(f"Error updating product {sku} in Firebase: {firebase_error}")
            return {"success": False, "cache_degraded": False}

        if not success:
            return {"success": False, "cache_degraded": False}

        if self.client is None:
            logger.warning(
                f"Product {sku} updated in Firebase while Redis is unavailable; "
                "cache projection is degraded"
            )
            return {"success": True, "cache_degraded": True}

        last_cache_error: Exception | None = None
        for attempt in range(1, 4):
            try:
                # Write-through only this product's entry (value + meta + index). Firebase is the
                # source of truth, so merge the update onto the current doc; never flush the whole
                # products cache for one update.
                try:
                    current_data = self.get_product(sku)
                    current_data.update(data)
                except NotFoundError:
                    current_data = data
                if not await asyncio.to_thread(self.set_product, sku, current_data):
                    raise RuntimeError("Redis product cache write returned False")

                logger.info(f"Updated product {sku} in Firebase and Redis")
                return {"success": True, "cache_degraded": False}
            except Exception as cache_error:
                last_cache_error = cache_error
                logger.warning(
                    f"Redis cache refresh attempt {attempt}/3 failed for product {sku}: "
                    f"{cache_error}"
                )
                if attempt < 3:
                    await asyncio.sleep(1)

        logger.critical(
            f"[METRIC-ALERT] Product {sku} updated in Firebase, but Redis cache refresh "
            f"failed after 3 attempts: {last_cache_error}"
        )
        # Refresh failed repeatedly — drop the stale entry so the next read re-fetches from
        # Firebase rather than serving stale data.
        await asyncio.to_thread(self._invalidate_product, sku)
        return {"success": True, "cache_degraded": True}

    def _invalidate_product(self, sku: str) -> None:
        """Drop a single product's cached value + meta so the next read re-fetches from Firebase.

        Leaves the SKU in the sorted-set index; `get_product` re-caches on the next miss. Used
        when a write-through refresh fails, to avoid serving stale data without flushing the
        whole products cache.
        """
        client = self.client
        if client is None:
            return
        try:
            pipe = client.pipeline()
            pipe.delete(RedisConfig.PRODUCT_KEY.format(sku=sku))
            pipe.delete(RedisConfig.PRODUCT_META_KEY.format(sku=sku))
            pipe.execute()
        except Exception as e:
            logger.error("Failed to invalidate stale cache entry for %s: %s", sku, e)

    def refresh_product(self, sku: str) -> None:
        """Re-read one product from Firebase and refresh its cache entry (value + meta + index).

        Targeted alternative to `invalidate_products_cache()` for single-product mutations — keeps
        the product's meta populated so the list fast-path isn't degraded, without flushing the
        whole products cache.
        """
        if self.client is None:
            return
        try:
            fresh = self.firebase.get_product(sku)
            if fresh:
                self.set_product(sku, fresh)
        except NotFoundError:
            self._invalidate_product(sku)
        except Exception as e:
            logger.warning("Failed to refresh cache for product %s: %s", sku, e)

    async def delete_product(self, sku: str) -> dict[str, bool]:
        """Delete a product from Firebase and its Redis projection."""
        try:
            success = await asyncio.to_thread(self.firebase.delete_product, sku)
        except Exception as firebase_error:
            logger.error(f"Error deleting product {sku} from Firebase: {firebase_error}")
            return {"success": False, "cache_degraded": False}

        if not success:
            return {"success": False, "cache_degraded": False}

        client = self.client
        if client is None:
            logger.warning(
                f"Product {sku} deleted from Firebase while Redis is unavailable; "
                "cache projection is degraded"
            )
            return {"success": True, "cache_degraded": True}

        last_cache_error: Exception | None = None
        for attempt in range(1, 4):
            try:
                product_key = RedisConfig.PRODUCT_KEY.format(sku=sku)
                meta_key = RedisConfig.PRODUCT_META_KEY.format(sku=sku)
                pipe = client.pipeline()
                pipe.delete(product_key)
                pipe.delete(meta_key)
                pipe.zrem(RedisConfig.PRODUCTS_KEY, sku)
                await asyncio.to_thread(pipe.execute)

                logger.info(f"Deleted product {sku} from Firebase and Redis")
                return {"success": True, "cache_degraded": False}
            except Exception as cache_error:
                last_cache_error = cache_error
                logger.warning(
                    f"Redis cache cleanup attempt {attempt}/3 failed for product {sku}: "
                    f"{cache_error}"
                )
                if attempt < 3:
                    await asyncio.sleep(1)

        logger.critical(
            f"[METRIC-ALERT] Product {sku} deleted from Firebase, but Redis cache cleanup "
            f"failed after 3 attempts: {last_cache_error}"
        )
        try:
            pipe = client.pipeline()
            pipe.delete(RedisConfig.PRODUCT_KEY.format(sku=sku))
            pipe.delete(RedisConfig.PRODUCT_META_KEY.format(sku=sku))
            pipe.zrem(RedisConfig.PRODUCTS_KEY, sku)
            await asyncio.to_thread(pipe.execute)
        except Exception as repair_error:
            logger.warning(f"Redis repair failed after deleting product {sku}: {repair_error}")

        return {"success": True, "cache_degraded": True}

    def add_product(self, data: dict[str, Any]) -> bool:
        """Add a new product to both Redis and Firebase.

        Args:
            data: Product data dictionary (must include 'sku' field)

        Returns:
            True if successful
        """
        try:
            success = self.firebase.add_product(data)
            if not success:
                return False

            sku = data.get("sku") or data.get("id")
            if sku and self.client:
                try:
                    self.set_product(sku, data)
                except Exception as cache_error:
                    logger.warning(
                        f"Product {sku} added to Firebase, but Redis cache set failed: "
                        f"{cache_error}"
                    )

            logger.info(f"Added product {sku} to Redis and Firebase")
            return True

        except Exception as e:
            logger.error(f"Error adding product: {e}")
            raise RedisError(
                message="Failed to add product",
                operation="add_product",
                details={"error": str(e)},
            )

    def _build_meta(self, sku: str, data: dict[str, Any]) -> dict[str, str]:
        """Build a lightweight metadata hash for a product used in filter/sort phase.

        Stores only the fields needed to filter and sort, avoiding full JSON
        deserialisation on every paginated request.

        Args:
            sku: Product SKU
            data: Full product data dictionary

        Returns:
            Flat string-valued dict suitable for Redis HSET
        """
        channels_raw = data.get("channels") or {}
        channel_flags: dict[str, bool] = {}
        for ch_name, ch_val in channels_raw.items():
            if isinstance(ch_val, bool):
                channel_flags[ch_name] = ch_val
            elif isinstance(ch_val, dict):
                channel_flags[ch_name] = bool(ch_val.get("enabled", False))
        # Flat, index-friendly list of enabled channels ("|"-separated so channel names
        # containing commas don't break the RediSearch TAG separator).
        channels_enabled = "|".join(name for name, enabled in channel_flags.items() if enabled)

        checklist = data.get("checklist") or {}

        barcodes = data.get("barcode") or []
        barcode_str = " ".join(str(b) for b in barcodes)
        metafields_str = str(data.get("metafields") or "")

        search_blob = " ".join(
            filter(
                None,
                [
                    sku.lower(),
                    str(data.get("title") or "").lower(),
                    str(data.get("brand") or "").lower(),
                    str(data.get("categorie") or "").lower(),
                    str(data.get("batchcode") or "").lower(),
                    barcode_str.lower(),
                    metafields_str.lower(),
                ],
            )
        )

        family_id = data.get("family_id")
        if family_id:
            family_group_key = f"family-{family_id}"
        else:
            mesh_skus = self._mesh_group_skus(sku, data)
            family_group_key = f"family-mesh-{mesh_skus[0]}" if mesh_skus else ""
        # RediSearch GROUPBY key for the collapsed list: family_group_key is shared (and empty)
        # across every standalone product, which would collapse them all into one group — fall
        # back to the product's own sku so standalones stay distinct groups of one.
        collapse_key = family_group_key or sku

        return {
            "sku": sku,
            "family_group_key": family_group_key,
            "collapse_key": collapse_key,
            "brand": str(data.get("brand") or ""),
            "categorie": str(data.get("categorie") or ""),
            "stock": str(data.get("stock") or 0),
            "is_dangerous": str(bool(data.get("is_dangerous", False))),
            "is_dropshipping": str(bool(data.get("is_dropshipping", False))),
            "is_clearance": str(bool(data.get("is_clearance", False))),
            "title": str(data.get("title") or ""),
            "pa": str(data.get("pa") or 0),
            "weight": str(data.get("weight") or 0),
            "search_blob": search_blob,
            "channels": json.dumps(channel_flags),
            "channels_enabled": channels_enabled,
            "checklist": json.dumps(checklist, default=str),
            "logistics_status": self._completion_status(
                checklist, ProductChecklistGroup.LOGISTICS_FIELDS
            ),
            "seo_status": self._completion_status(checklist, ProductChecklistGroup.SEO_FIELDS),
            "others_status": self._completion_status(checklist, ProductChecklistGroup.OTHER_FIELDS),
        }

    @staticmethod
    def _completion_status(checklist: dict[str, Any], fields: list[str]) -> str:
        """Classify a checklist field group for RediSearch as complete/incomplete/unknown.

        Mirrors the tri-state logic in `_apply_meta_filters`: a `completed=True` filter matches
        "complete" (every field True), `completed=False` matches "incomplete" (any field False,
        or an empty checklist), and anything else ("unknown") matches neither.
        """
        if not checklist:
            return "incomplete"
        if all(checklist.get(field) is True for field in fields):
            return "complete"
        if any(checklist.get(field) is False for field in fields):
            return "incomplete"
        return "unknown"

    def _apply_meta_filters(self, meta: dict[str, str], filters: dict[str, Any] | None) -> bool:
        """Apply filters using only the lightweight meta hash fields.

        Args:
            meta: Product metadata hash (string-valued dict from Redis HGETALL)
            filters: Filter criteria

        Returns:
            True if product matches all filters
        """
        if filters is None:
            return True
        try:
            search_filter = filters.get("search")
            if isinstance(search_filter, str):
                if search_filter.lower() not in meta.get("search_blob", ""):
                    return False

            if filters.get("brand") and filters["brand"] != meta.get("brand"):
                return False

            if filters.get("categorie") and filters["categorie"] != meta.get("categorie"):
                return False

            if filters.get("is_dangerous") is not None:
                if str(bool(filters["is_dangerous"])) != meta.get("is_dangerous", "False"):
                    return False

            if filters.get("is_dropshipping") is not None:
                if str(bool(filters["is_dropshipping"])) != meta.get("is_dropshipping", "False"):
                    return False

            if filters.get("channels") and isinstance(filters["channels"], dict):
                try:
                    channel_flags: dict[str, bool] = json.loads(meta.get("channels", "{}"))
                    for ch_name, ch_value in filters["channels"].items():
                        if channel_flags.get(ch_name) != ch_value:
                            return False
                except (json.JSONDecodeError, Exception):
                    return False

            if filters.get("stock_level") is not None:
                try:
                    stock = int(float(meta.get("stock", "0")))
                    stock_level: str = filters["stock_level"]
                    if stock_level == "in_stock" and stock < 10:
                        return False
                    elif stock_level == "low_stock" and not (1 <= stock <= 10):
                        return False
                    elif stock_level == "out_of_stock" and stock != 0:
                        return False
                except (ValueError, TypeError):
                    return False

            if filters.get("completed_products") is not None:
                try:
                    checklist: dict[str, Any] = json.loads(meta.get("checklist", "{}"))
                    for field_type, value in filters["completed_products"].items():
                        if field_type == "logistics_completed" and value is not None:
                            if not (
                                value
                                and all(
                                    checklist.get(f) == value
                                    for f in ProductChecklistGroup.LOGISTICS_FIELDS
                                )
                                or (not value)
                                and any(
                                    checklist.get(f) == value
                                    for f in ProductChecklistGroup.LOGISTICS_FIELDS
                                )
                                or (not value)
                                and not checklist
                            ):
                                return False
                        elif field_type == "seo_completed" and value is not None:
                            if not (
                                value
                                and all(
                                    checklist.get(f) == value
                                    for f in ProductChecklistGroup.SEO_FIELDS
                                )
                                or (not value)
                                and any(
                                    checklist.get(f) == value
                                    for f in ProductChecklistGroup.SEO_FIELDS
                                )
                                or (not value)
                                and not checklist
                            ):
                                return False
                        elif field_type == "others_completed" and value is not None:
                            if not (
                                value
                                and all(
                                    checklist.get(f) == value
                                    for f in ProductChecklistGroup.OTHER_FIELDS
                                )
                                or (not value)
                                and any(
                                    checklist.get(f) == value
                                    for f in ProductChecklistGroup.OTHER_FIELDS
                                )
                                or (not value)
                                and not checklist
                            ):
                                return False
                except (json.JSONDecodeError, Exception):
                    return False

            return True
        except Exception as e:
            logger.error(f"Error applying meta filters: {e}")
            return False

    def _sort_meta(
        self,
        candidates: list[tuple[str, dict[str, str]]],
        sort_field: str,
        reverse: bool,
    ) -> list[tuple[str, dict[str, str]]]:
        """Sort candidate (sku, meta) tuples using meta fields.

        Args:
            candidates: List of (sku, meta) tuples
            sort_field: Field to sort by
            reverse: True for descending order

        Returns:
            Sorted list of (sku, meta) tuples
        """
        try:
            if sort_field == "sku":
                return sorted(candidates, key=lambda x: x[0].lower(), reverse=reverse)
            elif sort_field in ("brand", "categorie", "title"):
                return sorted(
                    candidates,
                    key=lambda x: x[1].get(sort_field, "").lower(),
                    reverse=reverse,
                )
            elif sort_field in ("pa", "weight", "stock"):
                return sorted(
                    candidates,
                    key=lambda x: float(x[1].get(sort_field, 0) or 0),
                    reverse=reverse,
                )
            elif sort_field == "is_dangerous":
                return sorted(
                    candidates,
                    key=lambda x: x[1].get("is_dangerous", "False"),
                    reverse=reverse,
                )
            return sorted(candidates, key=lambda x: x[0].lower(), reverse=reverse)
        except Exception as e:
            logger.error(f"Error sorting meta by {sort_field}: {e}")
            return candidates

    def _get_all_products_pipeline(
        self,
        page: int,
        per_page: int,
        sort_field: str | None,
        sort_direction: str | None,
        filters: dict[str, Any] | None,
        all_skus: list[str],
        client: redis.Redis,  # type: ignore[type-arg]
    ) -> tuple[list[tuple[str, dict[str, Any]]], int]:
        """Fallback: fetch, filter and family-collapse all product JSON via pipeline.

        Used when meta hashes can't be populated at all (e.g. Firebase unavailable during
        backfill). Slower than the meta scan but always correct, and it family-collapses so this
        fallback returns the same host rows as the primary path.

        Args:
            page: Page number (1-based)
            per_page: Items per page
            sort_field: Field to sort by
            sort_direction: 'asc' or 'desc'
            filters: Filter criteria
            all_skus: Full list of SKUs from sorted set
            client: Active Redis client

        Returns:
            Tuple of (page products list, total filtered count)
        """
        product_keys = [RedisConfig.PRODUCT_KEY.format(sku=sku) for sku in all_skus]
        pipe = client.pipeline()
        for key in product_keys:
            pipe.get(key)
        raw_values = pipe.execute()

        products: list[tuple[str, dict[str, Any]]] = []
        for sku, raw in zip(all_skus, raw_values):
            if raw is None:
                try:
                    product_data = self.firebase.get_product(sku)
                    self.set_product(sku, product_data)
                except NotFoundError:
                    logger.warning(f"Product {sku} in index but not found in Firebase")
                    continue
                except Exception:
                    continue
            else:
                try:
                    product_data = cast(dict[str, Any], json.loads(raw))
                except json.JSONDecodeError:
                    logger.warning(f"Invalid JSON for product {sku}, skipping")
                    continue
            if filters is None or self._apply_filters(product_data, filters):
                products.append((sku, product_data))

        products = self._collapse_family_members(products)

        reverse = sort_direction == "desc"
        products = self._sort_products(products, sort_field or "sku", reverse)
        start = (page - 1) * per_page
        return products[start : start + per_page], len(products)

    def _backfill_missing_meta(
        self,
        all_skus: list[str],
        raw_metas: list[dict[str, str]],
        client: redis.Redis,  # type: ignore[type-arg]
    ) -> list[dict[str, str]]:
        """Repopulate meta hashes missing from cache, returning the updated list.

        The list fast-path needs a meta hash for every indexed SKU. Entries can go missing
        (e.g. a meta hash expired while its SKU stayed in the index), which would otherwise
        force a full-JSON scan on every subsequent request. Rebuild only the missing meta
        hashes from their cached product JSON, reading Firebase only for the few whose value
        is also gone. If a large share of values is missing (cold cache), run a single bulk
        sync instead of many Firebase round-trips.

        Args:
            all_skus: Full ordered list of SKUs from the index
            raw_metas: Meta hashes aligned to all_skus (empty dict where missing)
            client: Active Redis client

        Returns:
            Meta list aligned to all_skus; a SKU still empty afterwards is absent from Firebase
        """
        missing_idx = [i for i, m in enumerate(raw_metas) if not m]
        if not missing_idx:
            return raw_metas

        missing_skus = [all_skus[i] for i in missing_idx]

        pipe = client.pipeline()
        for sku in missing_skus:
            pipe.get(RedisConfig.PRODUCT_KEY.format(sku=sku))
        raw_values = pipe.execute()

        value_missing = sum(1 for raw in raw_values if raw is None)
        if value_missing > RedisConfig.META_BACKFILL_FIREBASE_LIMIT:
            logger.info(
                "%d/%d products missing cached value; running full Firebase sync",
                value_missing,
                len(all_skus),
            )
            self.sync_products_from_firebase()
            pipe = client.pipeline()
            for sku in all_skus:
                pipe.hgetall(RedisConfig.PRODUCT_META_KEY.format(sku=sku))
            return cast(list[dict[str, str]], pipe.execute())

        logger.info("Backfilling meta for %d/%d products", len(missing_skus), len(all_skus))

        write_pipe = client.pipeline()
        wrote_any = False
        for idx, sku, raw in zip(missing_idx, missing_skus, raw_values):
            if raw is not None:
                try:
                    product_data = cast(dict[str, Any], json.loads(raw))
                except json.JSONDecodeError:
                    continue
            else:
                try:
                    product_data = self.firebase.get_product(sku)
                except NotFoundError:
                    logger.warning(f"Product {sku} in index but not found in Firebase")
                    continue
                except Exception:
                    continue
                write_pipe.set(
                    RedisConfig.PRODUCT_KEY.format(sku=sku),
                    json.dumps(product_data, default=str),
                    ex=RedisConfig.EXPIRATION_LARGE,
                )
            meta = self._build_meta(sku, product_data)
            meta_key = RedisConfig.PRODUCT_META_KEY.format(sku=sku)
            write_pipe.hset(meta_key, mapping=meta)
            raw_metas[idx] = meta
            wrote_any = True

        if wrote_any:
            write_pipe.execute()
        return raw_metas

    def _ensure_meta_schema(self) -> None:
        """Rebuild product meta hashes when their schema version changed.

        The list fast path filters/sorts/collapses over the ``pim:meta:*`` hashes; when
        ``_build_meta`` gains or changes a field (e.g. ``family_group_key``), existing hashes are
        stale until rebuilt. Unlike the RediSearch index this runs even without the search module,
        so a plain redis:7 stays correct. Idempotent: does one full Firebase sync only when the
        stored version differs, then stamps the current version. Called from the app lifespan.
        """
        client = self.client
        if client is None:
            return
        try:
            current = str(RedisConfig.PRODUCT_META_SCHEMA_VERSION)
            if client.get(RedisConfig.PRODUCT_META_VERSION_KEY) == current:
                return
            self.sync_products_from_firebase()
            client.set(RedisConfig.PRODUCT_META_VERSION_KEY, current)
            logger.info("Rebuilt product meta hashes for schema v%s", current)
        except Exception as e:
            logger.warning("Meta schema rebuild skipped: %s", e)

    def _ensure_search_index(self) -> None:
        """Create the RediSearch product index if missing, or rebuild it on a schema change.

        Safe to call on every startup: returns early when the index already exists at the
        current schema version. Requires redis-stack (the search module); if it is unavailable
        this logs a warning and leaves `get_all_products` on the meta-scan fallback. On first
        creation (or a version bump) it triggers a full Firebase sync so every product has a
        persistent meta hash for the index to cover.
        """
        client = self.client
        if client is None:
            return
        try:
            ft = client.ft(RedisConfig.PRODUCT_INDEX)
            current = str(RedisConfig.PRODUCT_INDEX_SCHEMA_VERSION)
            try:
                ft.info()
                if client.get(RedisConfig.PRODUCT_INDEX_VERSION_KEY) == current:
                    return
                # Schema changed — drop the index but keep the meta hashes, then recreate.
                ft.dropindex(delete_documents=False)
            except redis.ResponseError:
                pass  # index does not exist yet

            schema = (
                TextField("sku", sortable=True),
                TextField("title", sortable=True),
                TextField("search_blob", withsuffixtrie=True),
                TagField("brand", sortable=True),
                TagField("categorie", sortable=True),
                TagField("is_dangerous", sortable=True),
                TagField("is_dropshipping"),
                TagField("is_clearance"),
                TagField("channels_enabled", separator="|"),
                TagField("logistics_status"),
                TagField("seo_status"),
                TagField("others_status"),
                NumericField("stock", sortable=True),
                NumericField("pa", sortable=True),
                NumericField("weight", sortable=True),
                TagField("family_group_key"),
                TagField("collapse_key"),
            )
            definition = IndexDefinition(
                prefix=[RedisConfig.PRODUCT_META_PREFIX], index_type=IndexType.HASH
            )
            ft.create_index(schema, definition=definition)
            logger.info(
                "Created RediSearch index %s (schema v%s)", RedisConfig.PRODUCT_INDEX, current
            )
            # Guarantee every product has a persistent meta hash the new index can cover, then
            # mark the schema version only once that succeeds (a failed sync retries next boot).
            self.sync_products_from_firebase()
            client.set(RedisConfig.PRODUCT_INDEX_VERSION_KEY, current)
        except Exception as e:
            logger.warning(
                "RediSearch index unavailable (%s); get_all_products uses the meta-scan fallback",
                e,
            )

    _FT_SPECIAL = set(",.<>{}[]\"':;!@#$%^&()-+=~| /\\*")

    @classmethod
    def _escape_ft(cls, value: str) -> str:
        """Backslash-escape RediSearch special characters in a free-text token."""
        return "".join(f"\\{ch}" if ch in cls._FT_SPECIAL else ch for ch in value)

    def _build_ft_query(self, filters: dict[str, Any] | None) -> tuple[str, dict[str, str]]:
        """Translate the list `filters` dict into a RediSearch query string + params (DIALECT 2).

        TAG values that may contain spaces/special chars (brand, categorie, channel names) are
        passed as query params to avoid manual escaping; enum-like values are inlined. Free-text
        search becomes an AND of infix (contains) matches, mirroring the old substring behaviour.
        """
        if not filters:
            return "*", {}
        parts: list[str] = []
        params: dict[str, str] = {}
        pi = 0

        search = filters.get("search")
        if isinstance(search, str) and search.strip():
            for token in search.lower().split():
                parts.append(f"@search_blob:*{self._escape_ft(token)}*")

        for field in ("brand", "categorie"):
            value = filters.get(field)
            if isinstance(value, str) and value:
                params[f"p{pi}"] = value
                parts.append(f"@{field}:{{$p{pi}}}")
                pi += 1

        for field in ("is_dangerous", "is_dropshipping", "is_clearance"):
            if filters.get(field) is not None:
                parts.append(f"@{field}:{{{bool(filters[field])}}}")

        channels = filters.get("channels")
        if isinstance(channels, dict):
            for ch_name, ch_value in channels.items():
                params[f"p{pi}"] = str(ch_name)
                clause = f"@channels_enabled:{{$p{pi}}}"
                parts.append(clause if ch_value else f"-{clause}")
                pi += 1

        stock_level = filters.get("stock_level")
        if stock_level == "in_stock":
            parts.append("@stock:[10 +inf]")
        elif stock_level == "low_stock":
            parts.append("@stock:[1 10]")
        elif stock_level == "out_of_stock":
            parts.append("@stock:[0 0]")

        completed = filters.get("completed_products")
        if isinstance(completed, dict):
            status_map = {
                "logistics_completed": "logistics_status",
                "seo_completed": "seo_status",
                "others_completed": "others_status",
            }
            for field_type, value in completed.items():
                status_field = status_map.get(field_type)
                if status_field is None or value is None:
                    continue
                parts.append(f"@{status_field}:{{{'complete' if value else 'incomplete'}}}")

        return (" ".join(parts) if parts else "*"), params

    def _ft_sort(self, sort_field: str | None, sort_direction: str | None) -> tuple[str, bool]:
        """Map an API sort field to a sortable index field, defaulting to sku ascending."""
        sortable = {"sku", "title", "brand", "categorie", "pa", "stock", "weight", "is_dangerous"}
        field = sort_field if sort_field in sortable else "sku"
        return field, sort_direction != "desc"

    def _fetch_products_json(
        self,
        page_skus: list[str],
        client: "redis.Redis",  # type: ignore[type-arg]
    ) -> list[tuple[str, dict[str, Any]]]:
        """Fetch full product JSON for a page of SKUs, re-caching from Firebase on a miss."""
        product_keys = [RedisConfig.PRODUCT_KEY.format(sku=sku) for sku in page_skus]
        pipe = client.pipeline()
        for key in product_keys:
            pipe.get(key)
        raw_products = pipe.execute()

        products: list[tuple[str, dict[str, Any]]] = []
        for sku, raw in zip(page_skus, raw_products):
            if raw is None:
                try:
                    product_data = self.firebase.get_product(sku)
                    self.set_product(sku, product_data)
                except NotFoundError:
                    logger.warning(f"Product {sku} in index but not found in Firebase")
                    continue
                except Exception:
                    continue
            else:
                try:
                    product_data = cast(dict[str, Any], json.loads(raw))
                except json.JSONDecodeError:
                    logger.warning(f"Invalid JSON for product {sku}, skipping")
                    continue
            products.append((sku, product_data))
        return products

    def _fetch_products_meta(
        self,
        skus: list[str],
        client: "redis.Redis",  # type: ignore[type-arg]
    ) -> dict[str, dict[str, str]]:
        """Batch-fetch lightweight meta hashes (not full JSON) for a set of SKUs."""
        if not skus:
            return {}
        meta_keys = [RedisConfig.PRODUCT_META_KEY.format(sku=sku) for sku in skus]
        pipe = client.pipeline()
        for key in meta_keys:
            pipe.hgetall(key)
        raw_metas = pipe.execute()
        return {sku: meta for sku, meta in zip(skus, raw_metas) if meta}

    def _aggregate_products(
        self,
        page: int,
        per_page: int,
        sort_field: str | None,
        sort_direction: str | None,
        filters: dict[str, Any] | None,
        client: "redis.Redis",  # type: ignore[type-arg]
    ) -> tuple[list[tuple[str, dict[str, str]]], int] | None:
        """Server-side collapse/filter/sort/paginate via RediSearch FT.AGGREGATE.

        Groups meta hashes by `collapse_key` (a family/mesh group's shared key, or the product's
        own sku when standalone) so pagination and the total count operate on display rows
        instead of raw members — the gap plain FT.SEARCH can't close, since it pages before any
        grouping happens. Host-row aggregates (min price / summed stock) are computed by
        RediSearch itself via MIN/SUM reducers; other sortable fields use one representative
        member's value (FIRST_VALUE), same tradeoff the meta-scan collapse already documents.

        Returns (page candidates, filtered total) in the shape `_build_collapsed_page` expects —
        each candidate is `(collapse_key, {"family_group_key": ..., "_rep_sku": ...})` — or None
        to signal the caller to fall back to the meta scan (search module/index unavailable).
        """
        try:
            query_str, params = self._build_ft_query(filters)
            sort_field_name, asc = self._ft_sort(sort_field, sort_direction)
            sort_target = "@rep_sku" if sort_field_name == "sku" else f"@{sort_field_name}"

            ft = client.ft(RedisConfig.PRODUCT_INDEX)

            # Total distinct display rows: group by collapse_key, then count the resulting
            # groups — the standard RediSearch pattern for a distinct-count aggregate.
            total_req = (
                AggregateRequest(query_str)
                .group_by("@collapse_key", reducers.count())
                .group_by([], reducers.count().alias("total"))
                .dialect(2)
            )
            total_res = ft.aggregate(total_req, query_params=params)
            total = int(total_res.rows[0][1]) if total_res.rows else 0
            if total == 0:
                return [], 0

            offset = (page - 1) * per_page
            page_req = (
                AggregateRequest(query_str)
                .group_by(
                    "@collapse_key",
                    reducers.first_value("@sku").alias("rep_sku"),
                    reducers.first_value("@family_group_key").alias("family_group_key"),
                    reducers.first_value("@title").alias("title"),
                    reducers.first_value("@brand").alias("brand"),
                    reducers.first_value("@categorie").alias("categorie"),
                    reducers.first_value("@weight").alias("weight"),
                    reducers.first_value("@is_dangerous").alias("is_dangerous"),
                    reducers.min("@pa").alias("pa"),
                    reducers.sum("@stock").alias("stock"),
                )
                .sort_by(Asc(sort_target) if asc else Desc(sort_target))
                .limit(offset, per_page)
                .dialect(2)
            )
            page_res = ft.aggregate(page_req, query_params=params)

            page_candidates: list[tuple[str, dict[str, str]]] = []
            for row in page_res.rows:
                fields: dict[str, str] = {str(k): str(v) for k, v in zip(row[::2], row[1::2])}
                collapse_key = fields["collapse_key"]
                page_candidates.append(
                    (
                        collapse_key,
                        {
                            "family_group_key": fields.get("family_group_key", ""),
                            "_rep_sku": fields.get("rep_sku", collapse_key),
                        },
                    )
                )
            return page_candidates, total
        except redis.ResponseError as e:
            logger.warning("RediSearch aggregate failed, falling back to meta scan: %s", e)
            return None
        except Exception as e:
            logger.warning("RediSearch aggregate unavailable, falling back to meta scan: %s", e)
            return None

    def get_all_products(
        self,
        page: int = 1,
        per_page: int = 50,
        sort_field: str | None = "sku",
        sort_direction: str | None = "asc",
        filters: dict[str, Any] | None = None,
    ) -> tuple[list[tuple[str, dict[str, Any]]], int]:
        """Get paginated products from cache.

        Args:
            page: Page number (1-based)
            per_page: Items per page
            sort_field: Field to sort by (default: 'sku')
            sort_direction: Sort direction ('asc' or 'desc', default: 'asc')
            filters: Filters to apply to the products
        Returns:
            Tuple of (products list, total count)
        """
        try:
            client = self.client
            if client is None:
                return self.firebase.get_all_products(
                    page, per_page, sort_field, sort_direction, filters, collapse_families=True
                )

            # Fast path: server-side collapse/filter/sort/paginate via FT.AGGREGATE (see
            # _aggregate_products) — groups meta hashes by collapse_key before paging, so a
            # family/mesh group counts and pages as one row. Falls through to the meta scan below
            # (still no full-JSON parse for non-page rows) when the search module, index, or the
            # collapse_key field is unavailable.
            aggregate_result = self._aggregate_products(
                page, per_page, sort_field, sort_direction, filters, client
            )
            if aggregate_result is not None:
                page_candidates, filtered_total = aggregate_result
                if not page_candidates:
                    return [], filtered_total
                return self._build_collapsed_page(page_candidates, client), filtered_total

            if client.zcard(RedisConfig.PRODUCTS_KEY) == 0:
                self.sync_products_from_firebase()

            all_skus = client.zrange(RedisConfig.PRODUCTS_KEY, 0, -1)
            if not all_skus:
                return [], 0

            # Phase 1 — batch-fetch lightweight meta hashes (filter/sort/group fields only)
            meta_keys = [RedisConfig.PRODUCT_META_KEY.format(sku=sku) for sku in all_skus]
            pipe = client.pipeline()
            for key in meta_keys:
                pipe.hgetall(key)
            raw_metas: list[dict[str, str]] = pipe.execute()

            missing = sum(1 for m in raw_metas if not m)
            if missing:
                # Repopulate only the missing meta hashes so the fast path stays hot on the
                # next request, instead of full-scanning every time a meta entry expires.
                raw_metas = self._backfill_missing_meta(all_skus, raw_metas, client)
                still_missing = sum(1 for m in raw_metas if not m)
                if still_missing == len(all_skus):
                    # Backfill repaired nothing (e.g. Firebase unavailable) — last-resort scan.
                    return self._get_all_products_pipeline(
                        page, per_page, sort_field, sort_direction, filters, all_skus, client
                    )
                if still_missing:
                    # A few SKUs are indexed but gone from Firebase — drop them.
                    paired = [(sku, m) for sku, m in zip(all_skus, raw_metas) if m]
                    all_skus = [sku for sku, _ in paired]
                    raw_metas = [m for _, m in paired]

            # Phase 2 — filter using only the lightweight meta fields (no full JSON parse)
            candidates: list[tuple[str, dict[str, str]]] = []
            for sku, meta in zip(all_skus, raw_metas):
                if filters is None or self._apply_meta_filters(meta, filters):
                    candidates.append((sku, meta))

            # Collapse variant families/mesh groups into one representative candidate each,
            # before sort/paginate, so the count and paging match the collapsed host-row list.
            candidates = self._collapse_meta_candidates(candidates)

            reverse = sort_direction == "desc"
            candidates = self._sort_meta(candidates, sort_field or "sku", reverse)
            filtered_total = len(candidates)

            start = (page - 1) * per_page
            page_candidates = candidates[start : start + per_page]
            if not page_candidates:
                return [], filtered_total

            # Phase 3 — materialise only this page: host rows for grouped entries, full JSON
            # for standalone ones.
            return self._build_collapsed_page(page_candidates, client), filtered_total

        except Exception as e:
            logger.error(f"Error getting all products from Redis: {e}")
            return self.firebase.get_all_products(
                page, per_page, sort_field, sort_direction, filters, collapse_families=True
            )

    def _collapse_meta_candidates(
        self, candidates: list[tuple[str, dict[str, str]]]
    ) -> list[tuple[str, dict[str, str]]]:
        """Dedupe family/mesh members to one representative candidate per group, pre-pagination.

        The group key is the meta hash's precomputed ``family_group_key`` (empty for a standalone
        product). The first member seen represents its group; the returned tuple's sku is the
        synthetic host sku (so it sorts/paginates and displays as the collapsed row) and the real
        member sku is stashed in the meta copy under ``_rep_sku`` for the page builder. Host
        aggregates (min price / summed stock) aren't known until the row is built, so the
        representative member's meta stands in for sorting on those fields.
        """
        collapsed: list[tuple[str, dict[str, str]]] = []
        seen_groups: set[str] = set()
        for sku, meta in candidates:
            group_key = meta.get("family_group_key") or ""
            if not group_key:
                collapsed.append((sku, meta))
                continue
            if group_key in seen_groups:
                continue
            seen_groups.add(group_key)
            collapsed.append((group_key, {**meta, "_rep_sku": sku}))
        return collapsed

    def _build_collapsed_page(
        self,
        page_candidates: list[tuple[str, dict[str, str]]],
        client: "redis.Redis",  # type: ignore[type-arg]
    ) -> list[tuple[str, dict[str, Any]]]:
        """Materialise a page of (sku, product) rows, collapsing grouped entries into host rows.

        A family/mesh row costs about the same as any standalone row: one full-JSON fetch for
        its display fields (the family doc itself, or one mesh representative), plus lightweight
        meta-hash reads (not full JSON) for every other member to compute stock/price/flag
        aggregates. The rest of a group's members are only fully loaded when the row is actually
        opened (family-fetch / combine endpoints), not on every list page. Standalone entries and
        mesh representatives are still fetched in one pipelined batch each, not per row. Order of
        ``page_candidates`` is preserved.
        """
        normal_skus = [
            sku for sku, meta in page_candidates if not (meta.get("family_group_key") or "")
        ]

        # Load every product-family doc once if any family-model row is on this page, so
        # _build_family_row doesn't hit Firestore per row.
        families_by_id: dict[str, dict[str, Any]] = {}
        if any(
            (meta.get("family_group_key") or "").startswith("family-")
            and not (meta.get("family_group_key") or "").startswith("family-mesh-")
            for _, meta in page_candidates
        ):
            try:
                all_families, _ = product_family_service.list_families()
                families_by_id = {f["family_id"]: f for f in all_families if f.get("family_id")}
            except Exception as e:
                logger.error(f"Error loading product families for list page: {e}")

        # Mesh membership lives on the representative's own doc (product_variants), so each
        # representative must be read individually to discover its group before it can be
        # batched — but that's one read per mesh group on the page, not per member. This same
        # doc also supplies the mesh row's display fields, so no other member needs a full fetch.
        mesh_reps: dict[str, dict[str, Any]] = {}
        for _, meta in page_candidates:
            group_key = meta.get("family_group_key") or ""
            if group_key.startswith("family-mesh-"):
                rep_sku = meta.get("_rep_sku", "")
                if rep_sku and rep_sku not in mesh_reps:
                    try:
                        mesh_reps[rep_sku] = self.get_product(rep_sku)
                    except NotFoundError:
                        continue

        # Family rows display the family doc's own fields; a member's full doc is only needed
        # as an image fallback when the family record itself has none set. Keyed by each
        # candidate's own _rep_sku (not just any member) so the row-builder lookup below finds it.
        family_image_fallback_skus: set[str] = set()
        for _, meta in page_candidates:
            group_key = meta.get("family_group_key") or ""
            if group_key.startswith("family-") and not group_key.startswith("family-mesh-"):
                family_id = group_key[len("family-") :]
                family = families_by_id.get(family_id)
                rep_sku = meta.get("_rep_sku", "")
                if family and rep_sku and not family.get("ecommerce_images"):
                    family_image_fallback_skus.add(rep_sku)

        member_metas_needed: set[str] = set()
        for family in families_by_id.values():
            member_metas_needed.update(family.get("member_skus") or [])
        for rep_sku, mesh_rep in mesh_reps.items():
            member_metas_needed.update(self._mesh_group_skus(rep_sku, mesh_rep))

        fetch_skus = list({*normal_skus, *family_image_fallback_skus})
        fetched = dict(self._fetch_products_json(fetch_skus, client)) if fetch_skus else {}
        members_by_sku = {**fetched, **mesh_reps}
        member_metas = (
            self._fetch_products_meta(list(member_metas_needed), client)
            if member_metas_needed
            else {}
        )

        rows: list[tuple[str, dict[str, Any]]] = []
        for display_sku, meta in page_candidates:
            group_key = meta.get("family_group_key") or ""
            if not group_key:
                product = members_by_sku.get(display_sku)
                if product is not None:
                    rows.append((display_sku, product))
                continue
            rep_sku = meta.get("_rep_sku", "")
            if group_key.startswith("family-mesh-"):
                rep = mesh_reps.get(rep_sku)
                if rep is None:
                    # Representative fetch failed (e.g. deleted since meta was built) — fall back
                    # to this candidate's own doc rather than dropping it from the page.
                    self._append_standalone_fallback(rows, rep_sku)
                    continue
                member_skus = self._mesh_group_skus(rep_sku, rep)
                if not member_skus:
                    # No longer a mesh group (data changed since meta build) — show as standalone.
                    rows.append((rep_sku, rep))
                    continue
                host = self._build_mesh_host_row(member_skus, member_skus[0], rep, member_metas)
                if host is not None:
                    rows.append((host["sku"], host))
                else:
                    self._append_standalone_fallback(rows, rep_sku)
            else:
                family_id = group_key[len("family-") :]
                host = self._build_family_row(
                    family_id,
                    families_by_id.get(family_id),
                    member_metas,
                    members_by_sku.get(rep_sku),
                )
                if host is not None:
                    rows.append((host["sku"], host))
                else:
                    # Cached family_group_key no longer resolves (e.g. the family was just
                    # deleted and this product's cache hasn't been refreshed yet) — show it
                    # standalone rather than silently dropping it from the page.
                    self._append_standalone_fallback(rows, rep_sku)
        return rows

    def _append_standalone_fallback(
        self, rows: list[tuple[str, dict[str, Any]]], sku: str
    ) -> None:
        """Best-effort single fetch for a candidate whose group resolution failed, so a stale
        grouping key degrades to showing the product standalone instead of vanishing from the
        page. Rare path (group resolution normally succeeds), so a per-call fetch here is fine.
        """
        if not sku:
            return
        try:
            rows.append((sku, self.get_product(sku)))
        except NotFoundError:
            pass

    def get_products_by_stock_range(self, min_stock: int = 0, max_stock: int = 10000) -> list[str]:
        """Get product SKUs within a stock range.

        Args:
            min_stock: Minimum stock value
            max_stock: Maximum stock value

        Returns:
            List of SKUs
        """
        try:
            client = self.client
            if client is None:
                return []
            return list(
                client.zrangebyscore(
                    RedisConfig.PRODUCTS_KEY,
                    min_stock,
                    max_stock,
                )
            )
        except Exception as e:
            logger.error(f"Error getting products by stock range: {e}")
            return []

    def get_out_of_stock_products(self) -> list[str]:
        """Get all out-of-stock product SKUs."""
        return self.get_products_by_stock_range(0, 0)

    def get_low_stock_products(self, threshold: int = 10) -> list[str]:
        """Get all low-stock product SKUs."""
        return self.get_products_by_stock_range(1, threshold)

    def get_product_count(self) -> int:
        """Get total number of cached products."""
        try:
            client = self.client
            if client is None:
                return self.firebase.get_product_count()
            count: int = client.zcard(RedisConfig.PRODUCTS_KEY)
            if count == 0:
                return self.firebase.get_product_count()
            return count
        except Exception as e:
            logger.error(f"Error getting product count: {e}")
            return 0

    def _sort_products(
        self, products: list[tuple[str, dict[str, Any]]], sort_field: str, reverse: bool
    ) -> list[tuple[str, dict[str, Any]]]:
        """Sort products list by field."""
        try:
            if sort_field == "sku":
                return sorted(products, key=lambda x: x[0].lower(), reverse=reverse)
            elif sort_field in ["title", "brand", "categorie"]:
                return sorted(
                    products,
                    key=lambda x: str(x[1].get(sort_field, "")).lower(),
                    reverse=reverse,
                )
            elif sort_field in ["pa", "weight", "stock"]:
                return sorted(
                    products,
                    key=lambda x: float(x[1].get(sort_field, 0) or 0),
                    reverse=reverse,
                )
            return products
        except Exception as e:
            logger.error(f"Error sorting products: {e}")
            return products

    # ==================== DASHBOARD ====================

    def sync_dashboard_from_firebase(self) -> dict:
        """Sync dashboard from Firebase to Redis.

        Returns:
            Dashboard data
        """
        try:
            client = self.client
            if client is None:
                return {}
            logger.info("Starting dashboard sync from Firebase to Redis")
            updated_dashboard = self.firebase.get_products_dashboard()

            if not updated_dashboard:
                logger.warning("Failed to get updated dashboard from Firebase")
                return {}

            dashboard_json = json.dumps(updated_dashboard, default=str)
            client.set(RedisConfig.DASHBOARD_KEY, dashboard_json, ex=RedisConfig.EXPIRATION_SMALL)

            logger.info("Successfully synced dashboard to Redis")
            return updated_dashboard

        except Exception as e:
            logger.error(f"Error syncing dashboard from Firebase: {e}")
            raise RedisError(
                message="Failed to sync dashboard from Firebase",
                operation="sync_dashboard",
                details={"error": str(e)},
            )

    def get_dashboard(self) -> dict[str, Any]:
        """Get dashboard from cache.

        Returns:
            Dashboard data
        """
        try:
            client = self.client
            if client is None:
                return self.firebase.get_products_dashboard()
            dashboard_json = client.get(RedisConfig.DASHBOARD_KEY)
            if dashboard_json is None:
                synced = self.sync_dashboard_from_firebase()
                if synced:
                    return synced
                return {}
            dashboard = json.loads(dashboard_json)
            if isinstance(dashboard, dict):
                return dashboard
            return {}

        except Exception as e:
            logger.error(f"Error getting dashboard from Redis: {e}")
            return self.firebase.get_products_dashboard()

    def invalidate_dashboard_cache(self) -> bool:
        """Invalidate dashboard cache to force refresh."""
        try:
            client = self.client
            if client is None:
                return True
            client.delete(RedisConfig.DASHBOARD_KEY)
            return True
        except Exception as e:
            logger.error(f"Error invalidating dashboard cache: {e}")
            return False

    # ==================== BRANDS ====================

    def sync_brands_from_firebase(self) -> int:
        """Sync all brands from Firebase to Redis.

        Returns:
            Number of brands synced
        """
        try:
            client = self.client
            if client is None:
                return 0
            logger.info("Starting brands sync from Firebase to Redis")
            brands, count = self.firebase.get_brands()

            if not brands:
                logger.warning("No brands found in Firebase to sync")
                return 0

            brands_json = json.dumps(brands, default=str)
            client.set(RedisConfig.BRANDS_KEY, brands_json, ex=RedisConfig.EXPIRATION_MEDIUM)

            logger.info(f"Successfully synced {len(brands)} brands to Redis")
            return len(brands)

        except Exception as e:
            logger.error(f"Error syncing brands from Firebase: {e}")
            raise RedisError(
                message="Failed to sync brands from Firebase",
                operation="sync_brands",
                details={"error": str(e)},
            )

    def get_brands(self) -> tuple[list[dict[str, Any]], int]:
        """Get all brands from cache.

        Returns:
            Tuple of (brands list, total count)
        """
        try:
            client = self.client
            if client is None:
                return self.firebase.get_brands()
            brands_json = client.get(RedisConfig.BRANDS_KEY)

            if brands_json is None:
                brands, count = self.firebase.get_brands()
                if brands:
                    client.set(
                        RedisConfig.BRANDS_KEY,
                        json.dumps(brands, default=str),
                        ex=RedisConfig.EXPIRATION_MEDIUM,
                    )
                return brands, count

            brands = json.loads(brands_json)
            return brands, len(brands)

        except Exception as e:
            logger.error(f"Error getting brands from Redis: {e}")
            return self.firebase.get_brands()

    def invalidate_brands_cache(self) -> bool:
        """Invalidate brands cache to force refresh."""
        try:
            client = self.client
            if client is None:
                return True
            client.delete(RedisConfig.BRANDS_KEY)
            return True
        except Exception as e:
            logger.error(f"Error invalidating brands cache: {e}")
            return False

    # ==================== CATEGORIES ====================

    def sync_categories_from_firebase(self) -> int:
        """Sync all categories from Firebase to Redis.

        Returns:
            Number of categories synced
        """
        try:
            client = self.client
            if client is None:
                return 0
            logger.info("Starting categories sync from Firebase to Redis")
            categories, count = self.firebase.get_categories()

            if not categories:
                logger.warning("No categories found in Firebase to sync")
                return 0

            categories_json = json.dumps(categories, default=str)
            client.set(
                RedisConfig.CATEGORIES_KEY, categories_json, ex=RedisConfig.EXPIRATION_MEDIUM
            )

            logger.info(f"Successfully synced {len(categories)} categories to Redis")
            return len(categories)

        except Exception as e:
            logger.error(f"Error syncing categories from Firebase: {e}")
            raise RedisError(
                message="Failed to sync categories from Firebase",
                operation="sync_categories",
                details={"error": str(e)},
            )

    def get_categories(self) -> tuple[list[Category], int]:
        """Get all categories from cache.

        Returns:
            Tuple of (categories list, total count)
        """
        try:
            client = self.client
            if client is None:
                categories_dict, total = self.firebase.get_categories()
                categories = _prepare_categories_for_tree(
                    [Category(**category) for category in categories_dict]
                )
                categories_by_name = {category.name: category for category in categories}
                roots = []
                for category in categories:
                    if " > " in category.name:
                        parent_name = " > ".join(category.name.split(" > ")[:-1])
                        parent = categories_by_name.get(parent_name)
                        if parent:
                            parent.children.append(category)
                        else:
                            roots.append(category)
                    else:
                        roots.append(category)
                return roots, len(categories)
            categories_json = client.get(RedisConfig.CATEGORIES_KEY)

            if categories_json is None:
                categories_dict, total = self.firebase.get_categories()
                if categories_dict:
                    client.set(
                        RedisConfig.CATEGORIES_KEY,
                        json.dumps(categories_dict, default=str),
                        ex=RedisConfig.EXPIRATION_MEDIUM,
                    )
                categories = [Category(**c) for c in categories_dict]
                categories_by_name = {c.name: c for c in categories}
                roots = []
                for cat in categories:
                    if " > " in cat.name:
                        parent_name = " > ".join(cat.name.split(" > ")[:-1])
                        parent = categories_by_name.get(parent_name)
                        if parent:
                            parent.children.append(cat)
                        else:
                            roots.append(cat)
                    else:
                        roots.append(cat)
                return roots, total

            if categories_json:
                categories_dict = json.loads(categories_json)
                categories = _prepare_categories_for_tree(
                    [Category(**category) for category in categories_dict]
                )
                categories_by_name = {category.name: category for category in categories}
                roots = []
                for category in categories:
                    if " > " in category.name:
                        parent_name = " > ".join(category.name.split(" > ")[:-1])
                        parent = categories_by_name.get(parent_name)
                        if parent:
                            parent.children.append(category)
                        else:
                            roots.append(category)
                    else:
                        roots.append(category)
                return roots, len(categories)
            return [], 0

        except Exception as e:
            logger.error(f"Error getting categories from Redis: {e}")
            categories_dict, total = self.firebase.get_categories()
            roots = _prepare_categories_for_tree(
                [Category(**category) for category in categories_dict]
            )
            return roots, total

    def invalidate_categories_cache(self) -> bool:
        """Invalidate categories cache to force refresh."""
        try:
            client = self.client
            if client is None:
                return True
            client.delete(RedisConfig.CATEGORIES_KEY)
            return True
        except Exception as e:
            logger.error(f"Error invalidating categories cache: {e}")
            return False

    def propagate_category_metafields_to_products(self, category_id: str) -> None:
        """Propagate a category's metafields to its products, then refresh their cache.

        Runs the Firebase product-metafield sync and drops the Redis cache entry for each
        touched product so the next read repopulates from Firebase. Intended to run as a
        background task, so it never raises.

        Args:
            category_id: Category ID
        """
        try:
            touched_skus = self.firebase.update_category_product_metafields(category_id)
            client = self.client
            if client is None or not touched_skus:
                return
            pipe = client.pipeline()
            for sku in touched_skus:
                pipe.delete(RedisConfig.PRODUCT_KEY.format(sku=sku))
            pipe.execute()
        except Exception as e:
            logger.error(f"Error propagating category metafields for {category_id}: {e}")

    # ==================== METAFIELDS ====================

    def sync_metafields_from_firebase(self) -> int:
        """Sync all metafields from Firebase to Redis.

        Returns:
            Number of metafields synced
        """
        try:
            client = self.client
            if client is None:
                return 0
            logger.info("Starting metafields sync from Firebase to Redis")
            metafields, count = self.firebase.get_metafields()

            if not metafields:
                logger.warning("No metafields found in Firebase to sync")
                return 0

            metafields_json = json.dumps(metafields, default=str)
            client.set(
                RedisConfig.METAFIELDS_KEY, metafields_json, ex=RedisConfig.EXPIRATION_MEDIUM
            )

            logger.info(f"Successfully synced {len(metafields)} metafields to Redis")
            return len(metafields)

        except Exception as e:
            logger.error(f"Error syncing metafields from Firebase: {e}")
            raise RedisError(
                message="Failed to sync metafields from Firebase",
                operation="sync_metafields",
                details={"error": str(e)},
            )

    def get_metafields(self) -> tuple[list[dict[str, Any]], int]:
        """Get all metafields from cache.

        Returns:
            Tuple of (metafields list, total count)
        """
        try:
            client = self.client
            if client is None:
                return self.firebase.get_metafields()
            metafields_json = client.get(RedisConfig.METAFIELDS_KEY)

            if metafields_json is None:
                metafields, count = self.firebase.get_metafields()
                if metafields:
                    client.set(
                        RedisConfig.METAFIELDS_KEY,
                        json.dumps(metafields, default=str),
                        ex=RedisConfig.EXPIRATION_MEDIUM,
                    )
                return metafields, count

            metafields = json.loads(metafields_json)
            return metafields, len(metafields)

        except Exception as e:
            logger.error(f"Error getting metafields from Redis: {e}")
            return self.firebase.get_metafields()

    def invalidate_metafields_cache(self) -> bool:
        """Invalidate metafields cache to force refresh."""
        try:
            client = self.client
            if client is None:
                return True
            client.delete(RedisConfig.METAFIELDS_KEY)
            return True
        except Exception as e:
            logger.error(f"Error invalidating metafields cache: {e}")
            return False

    # ==================== CHANNELS ====================

    def sync_channels_from_firebase(self) -> int:
        """Sync all channels from Firebase to Redis.

        Returns:
            Number of channels synced
        """
        try:
            client = self.client
            if client is None:
                return 0
            logger.info("Starting channels sync from Firebase to Redis")
            channels, count = self.firebase.get_channels()

            if not channels:
                logger.warning("No channels found in Firebase to sync")
                return 0

            channels_json = json.dumps(channels, default=str)
            client.set(
                RedisConfig.CHANNELS_KEY,
                channels_json,
                ex=RedisConfig.EXPIRATION_MEDIUM,
            )

            logger.info(f"Successfully synced {len(channels)} channels to Redis")
            return len(channels)

        except Exception as e:
            logger.error(f"Error syncing channels from Firebase: {e}")
            raise RedisError(
                message="Failed to sync channels from Firebase",
                operation="sync_channels",
                details={"error": str(e)},
            )

    def get_channel_formulas(self, channel_name: str) -> dict[str, str] | None:
        """Get channel formulas from cache."""
        try:
            channels, _ = self.get_channels()
            channel = [channel for channel in channels if channel["name"] == channel_name]
            if not channel:
                return None
            return {
                "min_price_formula": channel[0].get("min_price_formula", ""),
                "max_price_formula": channel[0].get("max_price_formula", ""),
            }
        except Exception:
            return None

    def get_channels(self) -> tuple[list[dict[str, Any]], int]:
        """Get all channels from cache.

        Returns:
            Tuple of (channels list, total count)
        """
        try:
            client = self.client
            if client is None:
                return self.firebase.get_channels()
            channels_json = client.get(RedisConfig.CHANNELS_KEY)

            if channels_json is None:
                self.sync_channels_from_firebase()
                channels_json = client.get(RedisConfig.CHANNELS_KEY)

            if channels_json:
                channels = json.loads(channels_json)
                return channels, len(channels)

            return [], 0

        except Exception as e:
            logger.error(f"Error getting channels from Redis: {e}")
            return self.firebase.get_channels()

    def invalidate_channels_cache(self) -> bool:
        """Invalidate channels cache to force refresh."""
        try:
            client = self.client
            if client is None:
                return True
            client.delete(RedisConfig.CHANNELS_KEY)
            return True
        except Exception as e:
            logger.error(f"Error invalidating channels cache: {e}")
            return False

    # ==================== USERS ====================

    def set_user(self, user_id: str, user_data: dict[str, Any]) -> bool:
        """Cache user data.

        Args:
            user_id: User identifier
            user_data: User data dictionary

        Returns:
            True if successful
        """
        try:
            client = self.client
            if client is None:
                return False
            user_key = f"{RedisConfig.USERS_KEY}:{user_id}"
            user_json = json.dumps(user_data, default=str)
            client.set(user_key, user_json, ex=RedisConfig.EXPIRATION_SMALL)
            return True
        except Exception as e:
            logger.error(f"Error caching user {user_id}: {e}")
            return False

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        """Get cached user data.

        Args:
            user_id: User identifier

        Returns:
            User data dictionary or None if not found
        """
        try:
            client = self.client
            if client is None:
                return None
            user_key = f"{RedisConfig.USERS_KEY}:{user_id}"
            user_json = client.get(user_key)
            if user_json:
                user_data: dict = json.loads(user_json)
                return user_data
            return None
        except Exception as e:
            logger.error(f"Error getting user {user_id} from cache: {e}")
            return None

    def delete_user(self, user_id: str) -> bool:
        """Delete user from cache.

        Args:
            user_id: User identifier

        Returns:
            True if successful
        """
        try:
            client = self.client
            if client is None:
                return True
            user_key = f"{RedisConfig.USERS_KEY}:{user_id}"
            client.delete(user_key)
            return True
        except Exception as e:
            logger.error(f"Error deleting user {user_id} from cache: {e}")
            return False

    # ==================== IMAGES ====================

    def sync_images_from_firebase(self) -> int:
        """Sync all gallery images from Firebase to Redis as per-item keys + a set index.

        Rebuilds the cache from scratch: drops the old index and any stale per-item keys, then
        writes one persistent `IMAGE_KEY` per image and rebuilds `IMAGES_INDEX_KEY`.

        Returns:
            Number of images synced
        """
        try:
            client = self.client
            if client is None:
                return 0
            logger.info("Starting images sync from Firebase to Redis")
            images, _ = self.firebase.get_images()
            if not images:
                logger.warning("No images found in Firebase to sync")
                return 0

            pipe = client.pipeline()
            # Drop stale per-item keys + the old index before rebuilding.
            old_ids = client.smembers(RedisConfig.IMAGES_INDEX_KEY)
            for old_id in old_ids:
                pipe.delete(RedisConfig.IMAGE_KEY.format(image_id=old_id))
            pipe.delete(RedisConfig.IMAGES_INDEX_KEY)
            pipe.delete(RedisConfig.IMAGES_KEY)  # legacy blob

            index_ids: list[str] = []
            for image in images:
                image_id = image.get("id")
                if not image_id:
                    continue
                pipe.set(
                    RedisConfig.IMAGE_KEY.format(image_id=image_id),
                    json.dumps(image, default=str),
                )
                index_ids.append(str(image_id))
            if index_ids:
                pipe.sadd(RedisConfig.IMAGES_INDEX_KEY, *index_ids)
            pipe.execute()

            logger.info(f"Successfully synced {len(index_ids)} images to Redis")
            return len(index_ids)

        except Exception as e:
            logger.error(f"Error syncing images from Firebase: {e}")
            raise RedisError(
                message="Failed to sync images from Firebase",
                operation="sync_images",
                details={"error": str(e)},
            )

    def get_images(self) -> tuple[list[dict[str, Any]], int]:
        """Get all images from cache (per-item keys assembled via the set index).

        Returns:
            Tuple of (images list, total count)
        """
        try:
            client = self.client
            if client is None:
                return self.firebase.get_images()

            image_ids = client.smembers(RedisConfig.IMAGES_INDEX_KEY)
            if not image_ids:
                self.sync_images_from_firebase()
                image_ids = client.smembers(RedisConfig.IMAGES_INDEX_KEY)
            if not image_ids:
                return [], 0

            ids = list(image_ids)
            pipe = client.pipeline()
            for image_id in ids:
                pipe.get(RedisConfig.IMAGE_KEY.format(image_id=image_id))
            raw_images = pipe.execute()

            images: list[dict[str, Any]] = []
            for raw in raw_images:
                if raw is None:
                    continue
                try:
                    images.append(cast(dict[str, Any], json.loads(raw)))
                except json.JSONDecodeError:
                    continue
            return images, len(images)

        except Exception as e:
            logger.error(f"Error getting images from Redis: {e}")
            return self.firebase.get_images()

    def set_image(self, image_id: str, data: dict[str, Any]) -> bool:
        """Write-through a single image into the cache (persistent key + index membership)."""
        try:
            client = self.client
            if client is None:
                return False
            pipe = client.pipeline()
            pipe.set(RedisConfig.IMAGE_KEY.format(image_id=image_id), json.dumps(data, default=str))
            pipe.sadd(RedisConfig.IMAGES_INDEX_KEY, str(image_id))
            pipe.execute()
            return True
        except Exception as e:
            logger.error(f"Error caching image {image_id}: {e}")
            return False

    def set_images(self, images: list[dict[str, Any]]) -> int:
        """Write-through many images in one pipeline (for bulk copies). Returns count cached."""
        try:
            client = self.client
            if client is None:
                return 0
            pipe = client.pipeline()
            ids: list[str] = []
            for image in images:
                image_id = image.get("id")
                if not image_id:
                    continue
                pipe.set(
                    RedisConfig.IMAGE_KEY.format(image_id=image_id),
                    json.dumps(image, default=str),
                )
                ids.append(str(image_id))
            if ids:
                pipe.sadd(RedisConfig.IMAGES_INDEX_KEY, *ids)
                pipe.execute()
            return len(ids)
        except Exception as e:
            logger.error(f"Error caching {len(images)} images: {e}")
            return 0

    def delete_image_from_cache(self, image_id: str) -> bool:
        """Drop a single image from the cache (per-item key + index membership)."""
        try:
            client = self.client
            if client is None:
                return True
            pipe = client.pipeline()
            pipe.delete(RedisConfig.IMAGE_KEY.format(image_id=image_id))
            pipe.srem(RedisConfig.IMAGES_INDEX_KEY, str(image_id))
            pipe.execute()
            return True
        except Exception as e:
            logger.error(f"Error deleting image {image_id} from cache: {e}")
            return False

    def invalidate_images_cache(self) -> bool:
        """Full flush of the images cache (per-item keys + index + legacy blob).

        Retained for bulk/rebuild callers; single-image mutations should use the targeted
        `set_image`/`set_images`/`delete_image_from_cache` write-through instead.
        """
        try:
            client = self.client
            if client is None:
                return True
            pipe = client.pipeline()
            for image_id in client.smembers(RedisConfig.IMAGES_INDEX_KEY):
                pipe.delete(RedisConfig.IMAGE_KEY.format(image_id=image_id))
            pipe.delete(RedisConfig.IMAGES_INDEX_KEY)
            pipe.delete(RedisConfig.IMAGES_KEY)
            pipe.execute()
            return True
        except Exception as e:
            logger.error(f"Error invalidating images cache: {e}")
            return False

    # ==================== SHOPIFY producTS ====================

    def sync_shopify_products(self) -> int:
        """Sync all products from Shopify to Redis.

        Returns:
            Number of products synced
        """
        try:
            client = self.client
            if client is None:
                return 0

            logger.info("Starting products sync from Shopify to Redis")
            products = self.shopify_service.get_products()
            if not products:
                logger.warning("No products found in Shopify to sync")
                return 0

            products_json = json.dumps(products, default=str)
            client.set(
                RedisConfig.SHOPIFY_PRODUCTS_KEY,
                products_json,
                ex=RedisConfig.EXPIRATION_LARGE,
            )
            logger.info(f"Successfully synced {len(products)} products to Redis")
            return len(products)

        except Exception as e:
            logger.error(f"Error syncing products from Shopify: {e}")
            raise RedisError(
                message="Failed to sync Shopify products",
                operation="sync_products",
                details={"error": str(e)},
            )

    def get_shopify_products(self) -> tuple[dict[str, dict[str, Any]], int]:
        """Get all shopify products dictionary from cache.

        Returns:
            Tuple of (shopify products dictionary, total count)
        """
        try:
            client = self.client
            if client is None:
                products = self.shopify_service.get_products()
                return products, len(products)

            products_json = client.get(RedisConfig.SHOPIFY_PRODUCTS_KEY)
            if products_json is None:
                self.sync_shopify_products()
                products_json = client.get(RedisConfig.SHOPIFY_PRODUCTS_KEY)

            if products_json:
                products = json.loads(products_json)
                return cast(dict[str, dict[str, Any]], products), len(products)

            return {}, 0

        except Exception as e:
            logger.error(f"Error getting shopify products from Redis: {e}")
            products = self.shopify_service.get_products()
            return products, len(products)

    def invalidate_shopify_products_cache(self) -> bool:
        """Invalidate shopify products cache to force refresh."""
        try:
            client = self.client
            if client is None:
                return True
            client.delete(RedisConfig.SHOPIFY_PRODUCTS_KEY)
            return True
        except Exception as e:
            logger.error(f"Error invalidating shopify products cache: {e}")
            return False

    # ==================== PACKS ====================

    def sync_packs_from_firebase(self) -> int:
        """Sync all packs from Firebase to Redis.

        Returns:
            Number of packs synced
        """
        try:
            client = self.client
            if client is None:
                return 0
            logger.info("Starting packs sync from Firebase to Redis")
            packs, count = self.firebase.get_packs()

            if not packs:
                logger.warning("No packs found in Firebase to sync")
                return 0

            packs_json = json.dumps(packs, default=str)
            client.set(RedisConfig.PACKS_KEY, packs_json, ex=RedisConfig.EXPIRATION_MEDIUM)

            logger.info(f"Successfully synced {len(packs)} packs to Redis")
            return len(packs)

        except Exception as e:
            logger.error(f"Error syncing packs from Firebase: {e}")
            raise RedisError(
                message="Failed to sync packs from Firebase",
                operation="sync_packs",
                details={"error": str(e)},
            )

    def get_packs(self) -> tuple[list[dict[str, Any]], int]:
        """Get all packs from cache.

        Returns:
            Tuple of (packs list, total count)
        """
        try:
            client = self.client
            if client is None:
                return self.firebase.get_packs()
            packs_json = client.get(RedisConfig.PACKS_KEY)

            if packs_json is None:
                self.sync_packs_from_firebase()
                packs_json = client.get(RedisConfig.PACKS_KEY)

            if packs_json:
                packs = json.loads(packs_json)
                return packs, len(packs)

            return [], 0

        except Exception as e:
            logger.error(f"Error getting packs from Redis: {e}")
            return self.firebase.get_packs()

    def invalidate_products_cache(self) -> bool:
        """Invalidate products cache to force refresh."""
        try:
            client = self.client
            if client is None:
                return True
            pipe = client.pipeline()
            pipe.delete(RedisConfig.PRODUCTS_KEY)
            for pattern in (
                RedisConfig.PRODUCT_KEY.format(sku="*"),
                RedisConfig.PRODUCT_META_KEY.format(sku="*"),
            ):
                for key in client.scan_iter(match=pattern, count=100):
                    pipe.delete(key)
            pipe.execute()
            return True
        except Exception as e:
            logger.error(f"Error invalidating products cache: {e}")
            return False

    def invalidate_packs_cache(self) -> bool:
        """Invalidate packs cache to force refresh."""
        try:
            client = self.client
            if client is None:
                return True
            client.delete(RedisConfig.PACKS_KEY)
            return True
        except Exception as e:
            logger.error(f"Error invalidating packs cache: {e}")
            return False

    # ==================== GENERAL CACHE OPERATIONS ====================

    def sync_all_from_firebase(self) -> dict[str, Any]:
        """Sync all data from Firebase to Redis in parallel.

        All 8 collection syncs are independent and run concurrently via
        ThreadPoolExecutor, reducing total sync time to the slowest single sync
        instead of the sum of all syncs.

        Returns:
            Dictionary with counts of synced items by type
        """
        result: dict[str, Any] = {
            "products": 0,
            "brands": 0,
            "channels": 0,
            "packs": 0,
            "dashboard": {},
            "categories": 0,
            "metafields": 0,
            "images": 0,
        }

        tasks: dict[str, Any] = {
            "products": self.sync_products_from_firebase,
            "packs": self.sync_packs_from_firebase,
            "brands": self.sync_brands_from_firebase,
            "channels": self.sync_channels_from_firebase,
            "images": self.sync_images_from_firebase,
            "dashboard": self.sync_dashboard_from_firebase,
            "categories": self.sync_categories_from_firebase,
            "metafields": self.sync_metafields_from_firebase,
        }

        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = {executor.submit(fn): key for key, fn in tasks.items()}
            for future in as_completed(futures):
                key = futures[future]
                try:
                    result[key] = future.result()
                except Exception as e:
                    logger.error(f"Error syncing {key}: {e}")

        logger.info(f"Sync completed: {result}")
        return result

    def clear_all_cache(self) -> bool:
        """Clear all cached data.

        Returns:
            True if successful
        """
        try:
            client = self.client
            if client is None:
                return True
            pattern = f"{RedisConfig.REDIS_PREFIX}:*"
            cursor = 0
            while True:
                cursor, keys = client.scan(cursor, match=pattern, count=100)
                if keys:
                    client.delete(*keys)
                if cursor == 0:
                    break

            logger.info("Cleared all Redis cache")
            return True

        except Exception as e:
            logger.error(f"Error clearing cache: {e}")
            return False

    def _count_json_string_cache(self, client: redis.Redis, key: str) -> int:
        """Count entries in a Redis STRING whose value is JSON list or dict."""
        try:
            raw = client.get(key)
            if raw is None:
                return 0
            parsed: Any = json.loads(raw)
            if isinstance(parsed, list):
                return len(parsed)
            if isinstance(parsed, dict):
                return len(parsed)
            return 0
        except (json.JSONDecodeError, TypeError) as e:
            logger.warning(f"Could not count JSON cache entries for {key}: {e}")
            return 0

    def get_cache_stats(self) -> dict[str, Any]:
        """Get cache statistics.

        Returns:
            Dictionary with cache statistics. Aggregate STRING caches report
            entry counts (list length or dict size); products use sorted-set cardinality.
        """
        try:
            client = self.client
            if client is None:
                return {"connected": False, "error": "Redis not connected"}
            info = client.info()
            dashboard_exists = bool(client.exists(RedisConfig.DASHBOARD_KEY))
            products_count = int(client.zcard(RedisConfig.PRODUCTS_KEY) or 0)
            brands_count = self._count_json_string_cache(client, RedisConfig.BRANDS_KEY)
            channels_count = self._count_json_string_cache(client, RedisConfig.CHANNELS_KEY)
            packs_count = self._count_json_string_cache(client, RedisConfig.PACKS_KEY)
            images_count = int(client.scard(RedisConfig.IMAGES_INDEX_KEY) or 0)
            categories_count = self._count_json_string_cache(client, RedisConfig.CATEGORIES_KEY)
            metafields_count = self._count_json_string_cache(client, RedisConfig.METAFIELDS_KEY)
            return {
                "connected": True,
                "used_memory": info.get("used_memory_human", "N/A"),
                "total_keys": (info.get("db0", {}).get("keys", 0) if "db0" in info else 0),
                "products_cached": products_count,
                "brands_cached": brands_count,
                "channels_cached": channels_count,
                "images_cached": images_count,
                "packs_cached": packs_count,
                "categories_cached": categories_count,
                "metafields_cached": metafields_count,
                "uptime": info.get("uptime_in_seconds", 0),
                "dashboard_cached": dashboard_exists,
            }
        except Exception as e:
            logger.error(f"Error getting cache stats: {e}")
            return {"connected": False, "error": str(e)}

    def set_with_expiration(
        self, key: str, value: Any, expiration: int = RedisConfig.EXPIRATION_SMALL
    ) -> bool:
        """Set a generic key-value pair with expiration.

        Args:
            key: Cache key
            value: Value to cache (will be JSON serialized)
            expiration: Expiration time in seconds

        Returns:
            True if successful
        """
        try:
            client = self.client
            if client is None:
                return False
            full_key = f"{RedisConfig.REDIS_PREFIX}:{key}"
            value_json = json.dumps(value, default=str)
            client.set(full_key, value_json, ex=expiration)
            return True
        except Exception as e:
            logger.error(f"Error setting key {key}: {e}")
            return False

    def get_cached(self, key: str) -> Any | None:
        """Get a generic cached value.

        Args:
            key: Cache key

        Returns:
            Cached value or None if not found
        """
        try:
            client = self.client
            if client is None:
                return None
            full_key = f"{RedisConfig.REDIS_PREFIX}:{key}"
            value_json = client.get(full_key)
            if value_json:
                return json.loads(value_json)
            return None
        except Exception as e:
            logger.error(f"Error getting key {key}: {e}")
            return None

    def delete_cached(self, key: str) -> bool:
        """Delete a generic cached value.

        Args:
            key: Cache key

        Returns:
            True if successful
        """
        try:
            client = self.client
            if client is None:
                return True
            full_key = f"{RedisConfig.REDIS_PREFIX}:{key}"
            client.delete(full_key)
            return True
        except Exception as e:
            logger.error(f"Error deleting key {key}: {e}")
            return False

    def exists(self, key: str) -> bool:
        """Check if a key exists in cache.

        Args:
            key: Cache key

        Returns:
            True if key exists
        """
        try:
            client = self.client
            if client is None:
                return False
            full_key = f"{RedisConfig.REDIS_PREFIX}:{key}"
            return bool(client.exists(full_key))
        except Exception as e:
            logger.error(f"Error checking key {key}: {e}")
            return False

    def get_ttl(self, key: str) -> int:
        """Get remaining TTL for a key.

        Args:
            key: Cache key

        Returns:
            TTL in seconds, -1 if no expiration, -2 if key doesn't exist
        """
        try:
            client = self.client
            if client is None:
                return -2
            full_key = f"{RedisConfig.REDIS_PREFIX}:{key}"
            return int(client.ttl(full_key))
        except Exception as e:
            logger.error(f"Error getting TTL for key {key}: {e}")
            return -2

    def refresh_expiration(self, key: str, expiration: int = RedisConfig.EXPIRATION_SMALL) -> bool:
        """Refresh expiration time for a key.

        Args:
            key: Cache key
            expiration: New expiration time in seconds

        Returns:
            True if successful
        """
        try:
            client = self.client
            if client is None:
                return False
            full_key = f"{RedisConfig.REDIS_PREFIX}:{key}"
            return bool(client.expire(full_key, expiration))
        except Exception as e:
            logger.error(f"Error refreshing TTL for key {key}: {e}")
            return False
