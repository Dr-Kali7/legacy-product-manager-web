"""
Firebase Service - Handles all Firebase operations for the Product Manager.
"""

from threading import Lock
from typing import Any, Optional

from firebase_admin import firestore
from google.cloud.firestore_v1.base_document import DocumentSnapshot
from google.cloud.firestore_v1.base_query import FieldFilter

from models.product import ProductChecklistGroup
from services.firebase_config import AppConfig
from services.firebase_manager import FirebaseManager
from utils.exceptions import FirebaseError, NotFoundError
from utils.logging_config import get_logger

logger = get_logger(__name__)


class FirebaseService:
    """Service class for Firebase operations.

    Thread-safe singleton implementation for Firebase service operations.
    Ensures only one instance exists and is properly initialized.
    """

    _instance: Optional["FirebaseService"] = None
    _initialized: bool = False
    _lock: Lock = Lock()

    def __new__(cls) -> "FirebaseService":
        """Create or return existing singleton instance (thread-safe)."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        """Initialize FirebaseService instance (thread-safe)."""
        if self._initialized:
            return

        with self._lock:
            if self._initialized:
                return

            try:
                self.fb = FirebaseManager()
                self.collection_name = AppConfig.COLLECTION_NAME
                self._initialized = True
                logger.info("FirebaseService initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize FirebaseService: {e}")
                self._initialized = False
                raise

    def get_product(self, sku: str) -> dict[str, Any]:
        """Get a single product by SKU.

        Args:
            sku: Product SKU

        Returns:
            Product data dictionary

        Raises:
            NotFoundError: If product not found
            FirebaseError: If Firebase operation fails
        """
        try:
            logger.debug(f"Fetching product with SKU: {sku}")
            product_data = self.fb.get_data(self.collection_name, False, sku)
            if product_data is None:
                raise NotFoundError(resource_type="Product", resource_id=sku)
            return product_data
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Error fetching product {sku}: {e}")
            raise FirebaseError(
                message=f"Failed to fetch product {sku}",
                operation="get_product",
                details={"sku": sku, "error": str(e)},
            ) from e

    def get_products_dashboard(self) -> dict[str, Any]:
        """Get products dashboard."""
        try:
            data = self.fb.get_dashboard(self.collection_name)
            if data is None:
                raise Exception("No data found in Firebase")
            return {
                "total": data.get("total", 0),
                "low_stock": data.get("low_stock", 0),
                "out_of_stock": data.get("out_of_stock", 0),
            }
        except Exception as e:
            logger.error(f"Error getting products dashboard: {e}")
            return {}

    def _get_all_products_from_firebase(self, collection_name: str | None = None) -> dict[str, Any]:
        """Get all products from Firebase with dynamic requests.

        Args:
            collection_name: Optional collection name to fetch from (default: self.collection_name)

        Returns:
            Dictionary mapping SKU to product data, or empty dict if error
        """
        logger.info(
            f"Fetching all products from collection '{collection_name or self.collection_name}'"
        )
        try:
            all_products = self.fb.get_data(collection_name or self.collection_name)
            n = len(all_products) if all_products else 0
            logger.debug(f"Raw data from Firebase: {type(all_products)}, length: {n}")

            if not all_products:
                logger.warning("No products found in Firebase")
                return {}

            logger.info(f"Retrieved {len(all_products)} products from Firebase")
            return all_products

        except Exception as e:
            logger.error(f"Error fetching products from Firebase: {e}")
            return {}

    def get_all_products(
        self,
        page: int = 1,
        per_page: int = AppConfig.PRODUCTS_PER_PAGE,
        sort_field: str | None = None,
        sort_direction: str | None = None,
        filters: dict[str, Any] | None = None,
        collapse_families: bool = False,
    ) -> tuple[list[tuple[str, dict[str, Any]]], int]:
        """Get paginated products with optimized filtering and pagination.

        collapse_families: when True (the product-list's Redis-down fallback), variant
        families/mesh groups collapse into one host row — the whole result must be gathered before
        paginating, so the slower post-query path is forced. Left False for callers that need every
        individual product (channel diff, brand→Shopify sync), which keep native pagination.
        """
        try:
            if collapse_families or self._needs_post_query_filtering(filters, sort_field):
                return self._get_products_with_post_query_filtering(
                    page, per_page, sort_field, sort_direction, filters, collapse_families
                )
            else:
                return self._get_products_with_firebase_pagination(
                    page, per_page, sort_field, sort_direction, filters
                )

        except Exception as e:
            logger.error(f"Error getting paginated products: {e}")
            return [], 0

    def _needs_post_query_filtering(
        self, filters: dict[str, Any] | None, sort_field: str | None = None
    ) -> bool:
        """Check if filters or sorting require post-query processing."""
        if filters:
            post_query_filter_keys = {
                "search",
                "brand",
                "stock_level",
                "completed_products",
                "is_dropshipping",
                "is_clearance",
            }
            if any(key in filters for key in post_query_filter_keys):
                return True

        if sort_field and sort_field not in ["title", "stock"]:
            return True

        return False

    def _get_products_with_firebase_pagination(
        self,
        page: int,
        per_page: int,
        sort_field: str | None,
        sort_direction: str | None,
        filters: dict[str, Any] | None,
    ) -> tuple[list[tuple[str, dict[str, Any]]], int]:
        """Get products using fast Firebase native pagination."""
        try:
            query = self.fb.db.collection(self.collection_name)

            if filters:
                query = self._apply_firebase_filters(query, filters)

            if sort_field in ["title", "stock"]:
                direction = (
                    firestore.Query.DESCENDING
                    if sort_direction == "desc"
                    else firestore.Query.ASCENDING
                )
                query = query.order_by(sort_field, direction=direction)

            query = query.offset((page - 1) * per_page).limit(per_page)

            docs = query.stream()
            products_list = [(doc.id, doc.to_dict()) for doc in docs]

            count_query = self.fb.db.collection(self.collection_name)
            if filters:
                count_query = self._apply_firebase_filters(count_query, filters)
            total_count = count_query.count().get()[0][0].value

            logger.debug(
                f"Firebase native pagination: {len(products_list)} products for page {page}, "
                f"total: {total_count}"
            )

            return products_list, total_count

        except Exception as e:
            logger.error(f"Error in Firebase native pagination: {e}")
            return [], 0

    def _get_products_with_post_query_filtering(
        self,
        page: int,
        per_page: int,
        sort_field: str | None,
        sort_direction: str | None,
        filters: dict[str, Any] | None,
        collapse_families: bool = False,
    ) -> tuple[list[tuple[str, dict[str, Any]]], int]:
        """Get products using post-query filtering (slower but complete)."""
        try:
            search_term = None
            if filters and filters.get("search"):
                search_term = filters["search"]
                filters = {k: v for k, v in filters.items() if k != "search"}

            query = self.fb.db.collection(self.collection_name)

            if filters:
                query = self._apply_firebase_filters(query, filters)

            docs = query.stream()
            products_list = [(doc.id, doc.to_dict()) for doc in docs]

            if search_term:
                products_list = self._apply_search_filter(products_list, search_term)

            if filters:
                products_list = self._apply_post_query_filters(products_list, filters)

            if collapse_families:
                products_list = self._collapse_family_members(products_list)

            if sort_field:
                products_list = self._sort_products(
                    products_list, sort_field, sort_direction or "asc"
                )

            total_count = len(products_list)

            start_index = (page - 1) * per_page
            end_index = start_index + per_page
            paginated_products = products_list[start_index:end_index]

            logger.debug(
                f"Post-query filtering: {len(paginated_products)} products for page {page}, "
                f"total filtered: {total_count}"
            )

            return paginated_products, total_count

        except Exception as e:
            logger.error(f"Error in post-query filtering: {e}")
            return [], 0

    def _collapse_family_members(
        self, products: list[tuple[str, dict[str, Any]]]
    ) -> list[tuple[str, dict[str, Any]]]:
        """Replace family-member rows with one synthetic row per matched family.

        Mirrors RedisService._collapse_family_members for the Redis-down fallback path.
        """
        collapsed: list[tuple[str, dict[str, Any]]] = []
        seen_family_ids: set[str] = set()
        for sku, product_data in products:
            family_id = product_data.get("family_id")
            if not family_id:
                collapsed.append((sku, product_data))
                continue
            if family_id in seen_family_ids:
                continue
            seen_family_ids.add(family_id)
            family_row = self._build_family_row(family_id)
            if family_row is not None:
                collapsed.append((f"family-{family_id}", family_row))
        return collapsed

    def _build_family_row(self, family_id: str) -> dict[str, Any] | None:
        """Build a product-shaped row for a family, aggregated live from its current members."""
        family = self.get_family(family_id)
        if not family:
            return None

        members: list[dict[str, Any]] = []
        for member_sku in family.get("member_skus") or []:
            try:
                members.append(self.get_product(member_sku))
            except NotFoundError:
                continue
        if not members:
            return None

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
            "sku": f"family-{family_id}",
            "title": family.get("title") or "",
            "brand": family.get("vendor"),
            "categorie": family.get("category_path"),
            "category_id": family.get("category_id"),
            "pa": min(prices) if prices else None,
            "stock": sum(int(member.get("stock") or 0) for member in members),
            "is_dangerous": any(bool(member.get("is_dangerous")) for member in members),
            "is_dropshipping": any(bool(member.get("is_dropshipping")) for member in members),
            "ecommerce_images": family.get("ecommerce_images")
            or members[0].get("ecommerce_images")
            or [],
            "variant_option_name": family.get("variant_option_name"),
            "family_id": family_id,
            "is_family": True,
            "family_member_count": len(members),
        }

    def get_channel_products(self, channel: str | None = None) -> list[tuple[str, dict[str, Any]]]:
        """Get products for a specific channel.

        Args:
            channel: Optional channel name to filter by

        Returns:
            List of (sku, product_data) tuples for products in the channel
        """
        try:
            logger.debug(f"Fetching products for channel: {channel}")
            query = self.fb.db.collection(self.collection_name)
            if channel:
                query = query.where(
                    filter=FieldFilter(
                        "channels", "array_contains", {"name": channel, "value": True}
                    )
                )
            docs = query.stream()
            products_list = [(doc.id, doc.to_dict()) for doc in docs]
            return products_list
        except Exception as e:
            logger.error(f"Error fetching channel products for {channel}: {e}")
            return []

    def get_category_products(self, category: str | None = None) -> list[DocumentSnapshot]:
        """Get products for a specific category.

        Args:
            category: Optional category id to filter by

        Returns:
            List of product documents for products in the category
        """
        try:
            logger.debug(f"Fetching products for category: {category}")
            query = self.fb.db.collection(self.collection_name)
            if category:
                category = str(category).strip()
                if "-" in category:
                    query = query.where(filter=FieldFilter("category_id", "==", category))
                    docs = query.stream()
                    return list(docs)

                docs = query.stream()
                matching_docs = []
                synthetic_prefix = f"{category}-"
                for document in docs:
                    document_category = str(document.to_dict().get("category_id") or "").strip()
                    if document_category == category or document_category.startswith(
                        synthetic_prefix
                    ):
                        matching_docs.append(document)
                return matching_docs

            docs = query.stream()
            return list(docs)
        except Exception as e:
            logger.error(f"Error fetching category products for {category}: {e}")
            return []

    def update_category_product_metafields(
        self,
        category_id: str,
    ) -> list[str]:
        """Sync category metafields to products in that category.

        Args:
            category_id: Category ID

        Returns:
            List of product ids (SKUs) whose metafields map was changed
        """
        try:
            category_products: list[DocumentSnapshot] = self.get_category_products(
                category=category_id
            )
            category_metafields = self.get_category(category_id).get("metafields", [])
            if not isinstance(category_metafields, list):
                category_metafields = []
            category_metafields_dict: dict[str, Any] = {}
            valid_ids = [str(mf_id).strip() for mf_id in category_metafields if str(mf_id).strip()]
            if valid_ids:
                mf_collection = self.fb.db_secondary.collection(AppConfig.METAFIELDS_COLLECTION_NAME)
                refs = [mf_collection.document(kid) for kid in valid_ids]
                for snap in self.fb.db_secondary.get_all(refs):
                    if snap.exists:
                        category_metafields_dict[snap.id] = snap.to_dict()
            batch = self.fb.db.batch()
            touched_ids: list[str] = []
            for document in category_products:
                doc_data = document.to_dict()
                existing_metafields = doc_data.get("metafields")
                if not isinstance(existing_metafields, dict):
                    existing_metafields = {}

                new_map = dict(existing_metafields)
                changed = False
                for k in list(new_map.keys()):
                    if k not in category_metafields_dict:
                        new_map.pop(k, None)
                        changed = True
                for mf_id, mf_data in category_metafields_dict.items():
                    if mf_id not in new_map:
                        dv = mf_data.get("default_value")
                        new_map[mf_id] = "" if dv is None else str(dv)
                        changed = True

                if changed:
                    batch.update(document.reference, {"metafields": new_map})
                    touched_ids.append(document.id)

            if touched_ids:
                batch.commit()
            return touched_ids
        except Exception as e:
            logger.error(f"Error updating category product metafields for {category_id}: {e}")
            return []

    def merge_attribute_values_into_product_dict(
        self, _sku: str, product_data: dict[str, Any]
    ) -> dict[str, Any]:
        """Normalize ``product.metafields`` to string values for API responses.

        Definitions live in ``AppConfig.METAFIELDS_COLLECTION_NAME``; values are on the product doc.
        """
        out = dict(product_data)
        mf = out.get("metafields")
        if not isinstance(mf, dict):
            out["metafields"] = {}
            mf = {}
        flat: dict[str, str] = {}
        for k, v in mf.items():
            kid = str(k)
            if isinstance(v, dict):
                flat[kid] = str(v.get("default_value", v.get("value", "")) or "")
            else:
                flat[kid] = str(v or "")
        out["metafields"] = flat
        return out

    def _apply_firebase_filters(self, query: Any, filters: dict[str, Any]) -> Any:
        """Apply Firebase-native filters to query.

        Args:
            query: Firestore query object
            filters: Dictionary of filter criteria

        Returns:
            Filtered Firestore query object
        """
        try:
            if isinstance(filters.get("categorie"), str):
                query = query.where(filter=FieldFilter("categorie", "==", filters["categorie"]))

            if filters.get("is_dangerous") is not None:
                query = query.where(
                    filter=FieldFilter("is_dangerous", "==", filters["is_dangerous"])
                )

            if isinstance(filters.get("channels"), dict):
                for channel_name, channel_value in filters["channels"].items():
                    query = query.where(
                        filter=FieldFilter(
                            f"channels.`{channel_name}`.enabled", "==", channel_value
                        )
                    )

            logger.debug(f"Applied Firebase filters: {filters}")
            return query

        except Exception as e:
            logger.error(f"Error applying Firebase filters: {e}")
            return query

    def _apply_post_query_filters(
        self, products_list: list[tuple[str, dict[str, Any]]], filters: dict[str, Any]
    ) -> list[tuple[str, dict[str, Any]]]:
        """Apply filters that can't be done in Firebase query.

        Filters applied: stock_level, completion status, dropshipping, and clearance.

        Args:
            products_list: List of (sku, product_data) tuples
            filters: Dictionary of filter criteria

        Returns:
            Filtered list of (sku, product_data) tuples
        """
        filtered_products = products_list

        try:
            brand_filter = filters.get("brand")
            if isinstance(brand_filter, str) and brand_filter:
                brand_filter_normalized = brand_filter.strip().lower()
                filtered_products = [
                    (sku, data)
                    for sku, data in filtered_products
                    if str(data.get("brand") or "").strip().lower() == brand_filter_normalized
                ]

            if filters.get("is_dropshipping") is not None:
                is_dropshipping = filters["is_dropshipping"]
                filtered_products = [
                    (sku, data)
                    for sku, data in filtered_products
                    if bool(data.get("is_dropshipping")) == is_dropshipping
                ]

            if filters.get("is_clearance") is not None:
                is_clearance = filters["is_clearance"]
                filtered_products = [
                    (sku, data)
                    for sku, data in filtered_products
                    if bool(data.get("is_clearance")) == is_clearance
                ]

            if filters.get("stock_level") is not None:
                stock_level = filters["stock_level"]
                if stock_level == "in_stock":
                    filtered_products = [
                        (sku, data)
                        for sku, data in filtered_products
                        if data.get("stock") is not None and int(data["stock"]) > 10
                    ]
                elif stock_level == "low_stock":
                    filtered_products = [
                        (sku, data)
                        for sku, data in filtered_products
                        if data.get("stock") is not None
                        and int(data["stock"]) <= 10
                        and int(data["stock"]) > 0
                    ]
                elif stock_level == "out_of_stock":
                    filtered_products = [
                        (sku, data)
                        for sku, data in filtered_products
                        if data.get("stock") is not None and int(data["stock"]) == 0
                    ]
            if filters.get("completed_products") is not None:
                for field_type, value in filters["completed_products"].items():
                    if field_type == "logistics_completed" and value is not None:
                        filtered_products = [
                            (sku, data)
                            for sku, data in filtered_products
                            if value
                            and all(
                                data.get("checklist", {}).get(field) == value
                                for field in ProductChecklistGroup.LOGISTICS_FIELDS
                            )
                            or (not value)
                            and any(
                                data.get("checklist", {}).get(field) == value
                                for field in ProductChecklistGroup.LOGISTICS_FIELDS
                            )
                            or (not value)
                            and not data.get("checklist")
                        ]
                    elif field_type == "seo_completed" and value is not None:
                        filtered_products = [
                            (sku, data)
                            for sku, data in filtered_products
                            if value
                            and all(
                                data.get("checklist", {}).get(field) == value
                                for field in ProductChecklistGroup.SEO_FIELDS
                            )
                            or (not value)
                            and any(
                                data.get("checklist", {}).get(field) == value
                                for field in ProductChecklistGroup.SEO_FIELDS
                            )
                            or (not value)
                            and not data.get("checklist")
                        ]
                    elif field_type == "others_completed" and value is not None:
                        filtered_products = [
                            (sku, data)
                            for sku, data in filtered_products
                            if value
                            and all(
                                data.get("checklist", {}).get(field) == value
                                for field in ProductChecklistGroup.OTHER_FIELDS
                            )
                            or (not value)
                            and any(
                                data.get("checklist", {}).get(field) == value
                                for field in ProductChecklistGroup.OTHER_FIELDS
                            )
                            or (not value)
                            and not data.get("checklist")
                        ]

            logger.debug(
                f"Applied post-query filters: {len(products_list)} -> {len(filtered_products)}"
            )
            return filtered_products

        except Exception as e:
            logger.error(f"Error applying post-query filters: {e}")
            return products_list

    def _get_filtered_count(self, filters: dict[str, Any] | None) -> int:
        """Get count of filtered results."""
        try:
            query = self.fb.db.collection(self.collection_name)

            if filters:
                query = self._apply_firebase_filters(query, filters)

            count = int(query.count().get()[0][0].value)

            logger.debug(f"Filtered count: {count}")
            return count

        except Exception as e:
            logger.error(f"Error getting filtered count: {e}")
            return 0

    def _apply_search_filter(
        self, products_list: list[tuple[str, dict[str, Any]]], search_term: str
    ) -> list[tuple[str, dict[str, Any]]]:
        """Apply search filter to products list.

        Args:
            products_list: List of (sku, product_data) tuples
            search_term: Search term to match against SKU, title, brand, category, etc.

        Returns:
            Filtered list of (sku, product_data) tuples matching search term
        """
        search_term_lower = search_term.lower()
        filtered_products = []

        for sku, product_data in products_list:
            if search_term_lower in sku.lower():
                filtered_products.append((sku, product_data))
                continue

            title = str(product_data.get("title")).lower()
            if search_term_lower in title:
                filtered_products.append((sku, product_data))
                continue

            brand = str(product_data.get("brand")).lower()
            if search_term_lower in brand:
                filtered_products.append((sku, product_data))
                continue

            categorie = str(product_data.get("categorie")).lower()
            if search_term_lower in categorie:
                filtered_products.append((sku, product_data))
                continue

            batchcode = str(product_data.get("batchcode"))
            if batchcode and search_term_lower in batchcode:
                filtered_products.append((sku, product_data))
                continue

            metafields = product_data.get("metafields", {})
            if metafields and search_term_lower in str(metafields).lower():
                filtered_products.append((sku, product_data))
                continue

            barcodes = product_data.get("barcode", [])
            for barcode in barcodes:
                if search_term_lower in str(barcode).lower():
                    filtered_products.append((sku, product_data))
                    break

        logger.debug(
            f"Applied search filter '{search_term}', {len(filtered_products)}/{len(products_list)}"
        )
        return filtered_products

    def _sort_products(
        self,
        products_list: list[tuple[str, dict[str, Any]]],
        sort_field: str,
        sort_direction: str,
    ) -> list[tuple[str, dict[str, Any]]]:
        """Sort products based on field and direction.

        Args:
            products_list: List of (sku, product_data) tuples
            sort_field: Field name to sort by
            sort_direction: Sort direction ("asc" or "desc")

        Returns:
            Sorted list of (sku, product_data) tuples
        """
        reverse: bool = sort_direction == "desc"

        try:
            if sort_field == "sku":
                return sorted(products_list, key=lambda x: x[0].lower(), reverse=reverse)
            elif sort_field == "categorie":
                return sorted(
                    products_list,
                    key=lambda x: str(x[1].get("categorie", "")).lower(),
                    reverse=reverse,
                )
            elif sort_field == "brand":
                return sorted(
                    products_list,
                    key=lambda x: str(x[1].get("brand", "")).lower(),
                    reverse=reverse,
                )
            elif sort_field == "pa":
                return sorted(
                    products_list,
                    key=lambda x: float(x[1].get("pa", 0) or 0),
                    reverse=reverse,
                )
            elif sort_field == "weight":
                return sorted(
                    products_list,
                    key=lambda x: int(x[1].get("weight", 0) or 0),
                    reverse=reverse,
                )
            elif sort_field == "stock":
                return sorted(
                    products_list,
                    key=lambda x: int(x[1].get("stock", 0) or 0),
                    reverse=reverse,
                )
            elif sort_field == "title":
                return sorted(
                    products_list,
                    key=lambda x: str(x[1].get("title", "")).lower(),
                    reverse=reverse,
                )
            elif sort_field == "is_dangerous":
                return sorted(
                    products_list,
                    key=lambda x: bool(x[1].get("is_dangerous", False)),
                    reverse=reverse,
                )
            elif sort_field == "barcode":
                return sorted(
                    products_list,
                    key=lambda x: str(x[1].get("barcode", [])),
                    reverse=reverse,
                )
            else:
                return sorted(products_list, key=lambda x: x[0].lower(), reverse=reverse)
        except Exception as e:
            logger.error(f"Error sorting products by {sort_field}: {e}")
            return products_list

    def refresh_products(self) -> dict[str, Any]:
        """Force refresh of products data.

        Returns:
            Dictionary mapping SKU to product data
        """
        return self._get_all_products_from_firebase()

    def get_all_products_from_collection(self, collection_name: str) -> dict[str, Any]:
        """Get all products from a specific Firebase collection."""
        return self._get_all_products_from_firebase(collection_name)

    def get_product_from_collection(
        self,
        collection_name: str,
        sku: str,
    ) -> dict[str, Any] | None:
        """Get a single product from a specific Firebase collection."""
        try:
            return self.fb.get_data(collection_name, False, sku)
        except Exception as e:
            logger.error(f"Error fetching product {sku} from collection {collection_name}: {e}")
            return None

    def search_by_barcode(self, barcode: str) -> dict[str, Any]:
        """Search products by barcode.

        Args:
            barcode: Barcode string to search for

        Returns:
            Dictionary mapping SKU to product data for matching products
        """
        try:
            logger.debug(f"Searching for barcode: {barcode}")
            return self.fb.query_by_barcode(self.collection_name, barcode)
        except Exception as e:
            logger.error(f"Error searching by barcode {barcode}: {e}")
            return {}

    def update_product(self, sku: str, data: dict[str, Any], mode: str = "set") -> bool:
        """Update product data with mode "set" or "merge".

        Args:
            sku: Product SKU
            data: Dictionary of fields to update

        Returns:
            True if update successful, False otherwise
        """
        try:
            logger.info(f"Updating product {sku}")
            success = self.fb.update_data(data, self.collection_name, mode, False, sku)
            return success
        except Exception as e:
            logger.error(f"Error updating product {sku}: {e}")
            return False

    def add_product(self, data: dict[str, Any]) -> bool:
        """Add a new product.

        Args:
            data: Product data dictionary (must include 'sku' or 'id' field)

        Returns:
            True if product added successfully, False otherwise
        """
        try:
            logger.info("Adding new product")
            success = self.fb.add_document(data, self.collection_name)
            return success
        except Exception as e:
            logger.error(f"Error adding product: {e}")
            return False

    def delete_product(self, sku: str) -> bool:
        """Delete a product.

        Args:
            sku: Product SKU to delete

        Returns:
            True if deletion successful, False otherwise
        """
        try:
            logger.info(f"Deleting product {sku}")
            success = self.fb.delete_document(self.collection_name, sku)
            return success
        except Exception as e:
            logger.error(f"Error deleting product {sku}: {e}")
            return False

    def get_product_count(self) -> int:
        """Get total number of products using efficient count query.

        Returns:
            Total number of products in collection
        """
        try:
            docs = self.fb.db.collection(self.collection_name).count()
            count = int(docs.get()[0][0].value)
            logger.debug(f"Total product count: {count}")
            return count
        except Exception as e:
            logger.error(f"Error getting product count: {e}")
            return 0

    def get_brands(self) -> tuple[list[dict[str, Any]], int]:
        """Get all brands from Firebase.

        Returns:
            Tuple of (brands list, total count)
        """
        try:
            query = self.fb.db.collection(AppConfig.BRANDS_COLLECTION_NAME)
            docs = query.stream()
            brands = [doc.to_dict() for doc in docs]
            return brands, len(brands)
        except Exception as e:
            logger.error(f"Error getting paginated brands: {e}")
            return [], 0

    def get_brand(self, brand_id: str) -> dict[str, Any]:
        """Get a brand by ID.

        Args:
            brand_id: Brand identifier

        Returns:
            Brand data dictionary, or empty dict if not found
        """
        try:
            logger.debug(f"Fetching brand with ID: {brand_id}")
            return self.fb.get_data(AppConfig.BRANDS_COLLECTION_NAME, False, brand_id)
        except Exception as e:
            logger.error(f"Error fetching brand {brand_id}: {e}")
            return {}

    def add_brand(self, data: dict[str, Any]) -> bool:
        """Add a new brand.

        Args:
            data: Brand data dictionary

        Returns:
            True if brand added successfully, False otherwise
        """
        try:
            logger.info("Adding new brand")
            if data.get("eu_responsible"):
                data["eu_responsible"] = data["eu_responsible"].model_dump()

            success = self.fb.add_document(data, AppConfig.BRANDS_COLLECTION_NAME)
            return success
        except Exception as e:
            logger.error(f"Error adding brand: {e}")
            return False

    def update_brand(self, brand_id: str, data: dict[str, Any]) -> bool:
        """Update a brand.

        Args:
            brand_id: Brand identifier
            data: Dictionary of fields to update

        Returns:
            True if update successful, False otherwise
        """
        try:
            logger.info(f"Updating brand {brand_id}")
            success = self.fb.update_data(
                data, AppConfig.BRANDS_COLLECTION_NAME, "set", False, brand_id
            )
            return success
        except Exception as e:
            logger.error(f"Error updating brand {brand_id}: {e}")
            return False

    def delete_brand(self, brand_id: str) -> bool:
        """Delete a brand.

        Args:
            brand_id: Brand identifier to delete

        Returns:
            True if deletion successful, False otherwise
        """
        try:
            logger.info(f"Deleting brand {brand_id}")
            success = self.fb.delete_document(AppConfig.BRANDS_COLLECTION_NAME, brand_id)
            return success
        except Exception as e:
            logger.error(f"Error deleting brand {brand_id}: {e}")
            return False

    def get_families(self) -> tuple[list[dict[str, Any]], int]:
        """Get all product families from Firebase.

        Returns:
            Tuple of (families list, total count)
        """
        try:
            query = self.fb.db.collection(AppConfig.PRODUCT_FAMILIES_COLLECTION_NAME)
            docs = query.stream()
            # Inject the doc id so family_id resolves even for docs lacking a stored "id" field.
            families = [{**doc.to_dict(), "id": doc.id} for doc in docs]
            return families, len(families)
        except Exception as e:
            logger.error(f"Error getting paginated product families: {e}")
            return [], 0

    def get_family(self, family_id: str) -> dict[str, Any]:
        """Get a product family by ID.

        Args:
            family_id: Product family identifier

        Returns:
            Product family data dictionary, or empty dict if not found
        """
        try:
            logger.debug(f"Fetching product family with ID: {family_id}")
            data = self.fb.get_data(AppConfig.PRODUCT_FAMILIES_COLLECTION_NAME, False, family_id)
            # get_data returns doc.to_dict() without the doc id; families created by scripts may
            # not carry an "id" field, so inject the known id so family_id always resolves.
            if data:
                data["id"] = family_id
            return data
        except Exception as e:
            logger.error(f"Error fetching product family {family_id}: {e}")
            return {}

    def add_family(self, data: dict[str, Any]) -> bool:
        """Add a new product family.

        Args:
            data: Product family data dictionary

        Returns:
            True if product family added successfully, False otherwise
        """
        try:
            logger.info("Adding new product family")
            success = self.fb.add_document(data, AppConfig.PRODUCT_FAMILIES_COLLECTION_NAME)
            return success
        except Exception as e:
            logger.error(f"Error adding product family: {e}")
            return False

    def update_family(self, family_id: str, data: dict[str, Any]) -> bool:
        """Update a product family.

        Args:
            family_id: Product family identifier
            data: Dictionary of fields to update — merged into the existing document, so
                partial updates (e.g. just member_skus) never clobber other fields

        Returns:
            True if update successful, False otherwise
        """
        try:
            logger.info(f"Updating product family {family_id}")
            success = self.fb.update_data(
                data, AppConfig.PRODUCT_FAMILIES_COLLECTION_NAME, "merge", False, family_id
            )
            return success
        except Exception as e:
            logger.error(f"Error updating product family {family_id}: {e}")
            return False

    def delete_family(self, family_id: str) -> bool:
        """Delete a product family.

        Args:
            family_id: Product family identifier to delete

        Returns:
            True if deletion successful, False otherwise
        """
        try:
            logger.info(f"Deleting product family {family_id}")
            success = self.fb.delete_document(AppConfig.PRODUCT_FAMILIES_COLLECTION_NAME, family_id)
            return success
        except Exception as e:
            logger.error(f"Error deleting product family {family_id}: {e}")
            return False

    def get_categories(self) -> tuple[list[dict[str, Any]], int]:
        """Get all categories from Firebase.

        Returns:
            Tuple of (categories list, total count)
        """
        try:
            query = self.fb.db_secondary.collection(AppConfig.CATEGORIES_COLLECTION_NAME)
            docs = query.stream()
            categories = [doc.to_dict() for doc in docs]
            return categories, len(categories)
        except Exception as e:
            logger.error(f"Error getting paginated categories: {e}")
            return [], 0

    def get_category(self, category_id: str) -> dict[str, Any]:
        """Get a category by ID.

        Args:
            category_id: Category identifier

        Returns:
            Category data dictionary, or empty dict if not found
        """
        try:
            logger.debug(f"Fetching category with ID: {category_id}")
            return self.fb.get_data(AppConfig.CATEGORIES_COLLECTION_NAME, True, category_id)
        except Exception as e:
            logger.error(f"Error fetching category {category_id}: {e}")
            return {}

    def add_category(self, data: dict[str, Any]) -> bool:
        """Add a new category.

        Args:
            data: Category data dictionary

        Returns:
            True if category added successfully, False otherwise
        """
        try:
            logger.info("Adding new category")
            success = self.fb.add_document(
                data, AppConfig.CATEGORIES_COLLECTION_NAME, use_secondary_db=True
            )
            return success
        except Exception as e:
            logger.error(f"Error adding category: {e}")
            return False

    def update_category(self, category_id: str, data: dict[str, Any]) -> bool:
        """Update a category.

        Args:
            category_id: Category identifier
            data: Dictionary of fields to update

        Returns:
            True if update successful, False otherwise
        """
        try:
            logger.info(f"Updating category {category_id}")
            success = self.fb.update_data(
                data, AppConfig.CATEGORIES_COLLECTION_NAME, "set", True, category_id
            )
            return success
        except Exception as e:
            logger.error(f"Error updating category {category_id}: {e}")
            return False

    def delete_category(self, category_id: str) -> bool:
        """Delete a category.

        Args:
            category_id: Category identifier to delete

        Returns:
            True if deletion successful, False otherwise
        """
        try:
            logger.info(f"Deleting category {category_id}")
            success = self.fb.delete_document(
                AppConfig.CATEGORIES_COLLECTION_NAME, category_id, use_secondary_db=True
            )
            return success
        except Exception as e:
            logger.error(f"Error deleting category {category_id}: {e}")
            return False

    def get_metafields(self) -> tuple[list[dict[str, Any]], int]:
        """Get all metafields from Firebase.

        Returns:
            Tuple of (metafields list, total count)
        """
        try:
            query = self.fb.db_secondary.collection(AppConfig.METAFIELDS_COLLECTION_NAME)
            docs = query.stream()
            metafields = [doc.to_dict() for doc in docs]
            return metafields, len(metafields)
        except Exception as e:
            logger.error(f"Error getting paginated metafields: {e}")
            return [], 0

    def get_metafield(self, metafield_id: str) -> dict[str, Any]:
        """Get a metafield by ID.

        Args:
            metafield_id: Metafield identifier

        Returns:
            Metafield data dictionary, or empty dict if not found
        """
        try:
            logger.debug(f"Fetching metafield with ID: {metafield_id}")
            return self.fb.get_data(AppConfig.METAFIELDS_COLLECTION_NAME, True, metafield_id)
        except Exception as e:
            logger.error(f"Error fetching metafield {metafield_id}: {e}")
            return {}

    def add_metafield(self, data: dict[str, Any]) -> bool:
        """Add a new metafield.

        Args:
            data: Metafield data dictionary

        Returns:
            True if metafield added successfully, False otherwise
        """
        try:
            logger.info("Adding new metafield")
            success = self.fb.add_document(
                data, AppConfig.METAFIELDS_COLLECTION_NAME, use_secondary_db=True
            )
            return success
        except Exception as e:
            logger.error(f"Error adding metafield: {e}")
            return False

    def update_metafield(self, metafield_id: str, data: dict[str, Any]) -> bool:
        """Update a metafield.

        Args:
            metafield_id: Metafield identifier
            data: Dictionary of fields to update

        Returns:
            True if update successful, False otherwise
        """
        try:
            logger.info(f"Updating metafield {metafield_id}")
            success = self.fb.update_data(
                data, AppConfig.METAFIELDS_COLLECTION_NAME, "set", True, metafield_id
            )
            return success
        except Exception as e:
            logger.error(f"Error updating metafield {metafield_id}: {e}")
            return False

    def delete_metafield(self, metafield_id: str) -> bool:
        """Delete a metafield.

        Args:
            metafield_id: Metafield identifier to delete

        Returns:
            True if deletion successful, False otherwise
        """
        try:
            logger.info(f"Deleting metafield {metafield_id}")
            success = self.fb.delete_document(
                AppConfig.METAFIELDS_COLLECTION_NAME, metafield_id, use_secondary_db=True
            )
            return success
        except Exception as e:
            logger.error(f"Error deleting metafield {metafield_id}: {e}")
            return False

    def get_channels(
        self,
        page: int = 1,
        per_page: int = 500,  # TODO: Implement pagination for redis
        search: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        """Get paginated channels with optimized filtering and pagination.

        Args:
            page: Page number (1-based)
            per_page: Number of items per page
            search: Optional search term (currently not implemented)

        Returns:
            Tuple of (channels list, total count)
        """
        try:
            query = self.fb.db.collection(AppConfig.CHANNELS_COLLECTION_NAME)
            query = query.offset((page - 1) * per_page).limit(per_page)
            docs = query.stream()
            channels = [doc.to_dict() for doc in docs]
            return channels, len(channels)
        except Exception as e:
            logger.error(f"Error getting paginated channels: {e}")
            return [], 0

    def get_channel(self, channel_id: str) -> dict[str, Any]:
        """Get a channel by ID.

        Args:
            channel_id: Channel identifier

        Returns:
            Channel data dictionary, or empty dict if not found
        """
        try:
            logger.debug(f"Fetching channel with ID: {channel_id}")
            return self.fb.get_data(AppConfig.CHANNELS_COLLECTION_NAME, False, channel_id)
        except Exception as e:
            logger.error(f"Error fetching channel {channel_id}: {e}")
            return {}

    def add_channel(self, data: dict[str, Any]) -> bool:
        """Add a new channel.

        Args:
            data: Channel data dictionary

        Returns:
            True if channel added successfully, False otherwise
        """
        try:
            logger.info("Adding new channel")
            success = self.fb.add_document(data, AppConfig.CHANNELS_COLLECTION_NAME)
            return success
        except Exception as e:
            logger.error(f"Error adding channel: {e}")
            return False

    def update_channel(self, channel_id: str, data: dict[str, Any]) -> bool:
        """Update a channel.

        Args:
            channel_id: Channel identifier
            data: Dictionary of fields to update

        Returns:
            True if update successful, False otherwise
        """
        try:
            logger.info(f"Updating channel {channel_id}")
            success = self.fb.update_data(
                data, AppConfig.CHANNELS_COLLECTION_NAME, "set", False, channel_id
            )
            return success
        except Exception as e:
            logger.error(f"Error updating channel {channel_id}: {e}")
            return False

    def delete_channel(self, channel_id: str) -> bool:
        """Delete a channel.

        Args:
            channel_id: Channel identifier to delete

        Returns:
            True if deletion successful, False otherwise
        """
        try:
            logger.info(f"Deleting channel {channel_id}")
            success = self.fb.delete_document(AppConfig.CHANNELS_COLLECTION_NAME, channel_id)
            return success
        except Exception as e:
            logger.error(f"Error deleting channel {channel_id}: {e}")
            return False

    def get_images(self) -> tuple[list[dict[str, Any]], int]:
        """Get all images from Firebase.

        Returns:
            Tuple of (images list, total count)
        """
        try:
            query = self.fb.db_secondary.collection(AppConfig.FIREBASE_GALLERY_BUCKET)
            docs = query.stream()
            images = [doc.to_dict() for doc in docs]
            return images, len(images)
        except Exception as e:
            logger.error(f"Error getting paginated images: {e}")
            return [], 0

    def get_image(self, image_id: str) -> dict[str, Any]:
        """Get a image by ID.

        Args:
            image_id: Image identifier

        Returns:
            Image data dictionary, or empty dict if not found
        """
        try:
            logger.debug(f"Fetching image with ID: {image_id}")
            return self.fb.get_data(AppConfig.FIREBASE_GALLERY_BUCKET, True, image_id)
        except Exception as e:
            logger.error(f"Error fetching image {image_id}: {e}")
            return {}

    def add_image(self, data: dict[str, Any]) -> bool:
        """Add a new image.

        Args:
            data: Image data dictionary

        Returns:
            True if image added successfully, False otherwise
        """
        try:
            logger.info("Adding new image")
            success = self.fb.add_document(
                data,
                collection_name=AppConfig.FIREBASE_GALLERY_BUCKET,
                use_secondary_db=True,
            )
            return success
        except Exception as e:
            logger.error(f"Error adding image: {e}")
            return False

    def update_image(self, image_id: str, data: dict[str, Any]) -> bool:
        """Update a image.

        Args:
            image_id: Image identifier
            data: Dictionary of fields to update

        Returns:
            True if update successful, False otherwise
        """
        try:
            logger.info(f"Updating image {image_id}")
            success = self.fb.update_data(
                data,
                AppConfig.FIREBASE_GALLERY_BUCKET,
                "set",
                True,
                image_id,
            )
            return success
        except Exception as e:
            logger.error(f"Error updating image {image_id}: {e}")
            return False

    def delete_image(self, image_id: str) -> bool:
        """Delete an image.

        Args:
            image_id: Image identifier to delete

        Returns:
            True if deletion successful, False otherwise
        """
        try:
            logger.info(f"Deleting image {image_id}")
            success = self.fb.delete_document(
                collection_name=AppConfig.FIREBASE_GALLERY_BUCKET,
                document_id=image_id,
                use_secondary_db=True,
            )
            return success
        except Exception as e:
            logger.error(f"Error deleting image {image_id}: {e}")
            return False

    def get_packs(self) -> tuple[list[dict[str, Any]], int]:
        """Get all packs from Firebase.

        Returns:
            Tuple of (packs list, total count)
        """
        try:
            query = self.fb.db.collection(AppConfig.PACKS_COLLECTION_NAME)
            docs = query.stream()
            packs = [doc.to_dict() for doc in docs]
            return packs, len(packs)
        except Exception as e:
            logger.error(f"Error getting paginated packs: {e}")
            return [], 0

    def get_pack(self, pack_id: str) -> dict[str, Any]:
        """Get a pack by ID.

        Args:
            pack_id: Pack identifier

        Returns:
            Pack data dictionary, or empty dict if not found
        """
        try:
            logger.debug(f"Fetching pack with ID: {pack_id}")
            return self.fb.get_data(AppConfig.PACKS_COLLECTION_NAME, False, pack_id)
        except Exception as e:
            logger.error(f"Error fetching pack {pack_id}: {e}")
            return {}

    def add_pack(self, data: dict[str, Any]) -> bool:
        """Add a new pack.

        Args:
            data: Pack data dictionary

        Returns:
            True if pack added successfully, False otherwise
        """
        try:
            logger.info("Adding new pack")
            success = self.fb.add_document(data, AppConfig.PACKS_COLLECTION_NAME)
            return success
        except Exception as e:
            logger.error(f"Error adding pack: {e}")
            return False

    def update_pack(self, pack_id: str, data: dict[str, Any]) -> bool:
        """Update a pack.

        Args:
            pack_id: Pack identifier
            data: Dictionary of fields to update

        Returns:
            True if update successful, False otherwise
        """
        try:
            logger.info(f"Updating pack {pack_id}")
            success = self.fb.update_data(
                data, AppConfig.PACKS_COLLECTION_NAME, "set", False, pack_id
            )
            return success
        except Exception as e:
            logger.error(f"Error updating pack {pack_id}: {e}")
            return False

    def delete_pack(self, pack_id: str) -> bool:
        """Delete a pack.

        Args:
            pack_id: Pack identifier to delete

        Returns:
            True if deletion successful, False otherwise
        """
        try:
            logger.info(f"Deleting pack {pack_id}")
            success = self.fb.delete_document(AppConfig.PACKS_COLLECTION_NAME, pack_id)
            return success
        except Exception as e:
            logger.error(f"Error deleting pack {pack_id}: {e}")
            return False
