"""Service layer for product family operations."""

import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from models.product_family import ProductFamilyCreate, ProductFamilyUpdate
from services.firebase_config import AppConfig
from services.firebase_service import FirebaseService
from utils.logging_config import get_logger

logger = get_logger(__name__)

_MEASUREMENT_TOKEN_RE = re.compile(
    r"\b\d+([.,]\d+)?\s?(ml|millilitres?|milliliters?|l|litres?|liters?|cl|fl\.?\s?oz|oz|kg|gr?)\b",
    re.IGNORECASE,
)
_PACK_TOKEN_RE = re.compile(r"\b\d+\s?[x×]\s?\d*\b", re.IGNORECASE)

_FAMILIES_CACHE_KEY = "pim:product_families:all"
# Long TTL: correctness comes from actively patching the cache on every mutation below, not
# from expiry — this is just a safety net against the cache and Firestore ever drifting apart.
_FAMILIES_CACHE_TTL = 3600


def derive_host_title(title: str) -> str:
    """Strip measurement/pack-quantity tokens from a member title for the Shopify host title.

    The host product represents the whole family in Shopify, so its title should read as the
    general product name (brand + fragrance name) without a specific size or pack quantity
    baked in — that detail belongs on each variant instead.
    """
    cleaned = _MEASUREMENT_TOKEN_RE.sub("", title)
    cleaned = _PACK_TOKEN_RE.sub("", cleaned)
    cleaned = re.sub(r"[-–—]{2,}", "-", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -")
    return cleaned or title


class ProductFamilyService:
    """Encapsulates product family CRUD and member linking."""

    def __init__(self) -> None:
        self.firebase_service = FirebaseService()

    def _normalize(self, family: dict[str, Any]) -> dict[str, Any]:
        """Storage keys the doc id as 'id'; the response model expects 'family_id'."""
        if family and not family.get("family_id"):
            family["family_id"] = family.get("id")
        return family

    def list_families(self) -> tuple[list[dict[str, Any]], int]:
        """Get all product families, from Redis when available.

        Called on every product-list page that includes at least one family row — streaming the
        whole `product_families` collection from Firestore uncached made every such page pay that
        full-collection cost, which got materially worse as the collection grew. Cached with a
        short TTL as a safety net; every mutation below actively invalidates it, so this should
        normally serve fresh data, not stale-until-TTL.
        """
        cached = self._get_cached_families()
        if cached is not None:
            return cached, len(cached)

        families, total = self.firebase_service.get_families()
        normalized = [self._normalize(f) for f in families]
        self._set_cached_families(normalized)
        return normalized, total

    def _get_cached_families(self) -> list[dict[str, Any]] | None:
        try:
            from services.redis_service import RedisService

            client = RedisService().client
            if client is None:
                return None
            raw = client.get(_FAMILIES_CACHE_KEY)
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as exc:
            logger.warning("Failed to read product families cache: %s", exc)
            return None

    def _set_cached_families(self, families: list[dict[str, Any]]) -> None:
        try:
            from services.redis_service import RedisService

            client = RedisService().client
            if client is None:
                return
            client.set(
                _FAMILIES_CACHE_KEY, json.dumps(families, default=str), ex=_FAMILIES_CACHE_TTL
            )
        except Exception as exc:
            logger.warning("Failed to write product families cache: %s", exc)

    def _invalidate_families_cache(self) -> None:
        try:
            from services.redis_service import RedisService

            client = RedisService().client
            if client is None:
                return
            client.delete(_FAMILIES_CACHE_KEY)
        except Exception as exc:
            logger.warning("Failed to invalidate product families cache: %s", exc)

    def _patch_cached_family(self, family_id: str, family_data: dict[str, Any] | None) -> None:
        """Update (or remove) one family in the cached list in place.

        Used instead of `_invalidate_families_cache()` wherever only one family actually
        changed — a blanket invalidation forces the *next* `list_families()` call to pay the
        full multi-second Firestore stream again (hundreds of families), even though only one
        entry needs updating. If nothing is cached yet, there's nothing to patch — the next
        `list_families()` call populates it fresh from Firestore either way.
        """
        try:
            from services.redis_service import RedisService

            client = RedisService().client
            if client is None:
                return
            raw = client.get(_FAMILIES_CACHE_KEY)
            if raw is None:
                return
            families = json.loads(raw)
            families = [f for f in families if f.get("family_id") != family_id]
            if family_data is not None:
                families.append(family_data)
            client.set(
                _FAMILIES_CACHE_KEY, json.dumps(families, default=str), ex=_FAMILIES_CACHE_TTL
            )
        except Exception as exc:
            logger.warning("Failed to patch product families cache: %s", exc)

    def get_family(self, family_id: str) -> dict[str, Any]:
        """Get a single product family by id."""
        return self._normalize(self.firebase_service.get_family(family_id))

    def create_family(
        self, family: ProductFamilyCreate, created_by: str | None = None
    ) -> dict[str, Any]:
        """Create a product family and link any initial members to it."""
        family_id = str(uuid.uuid4())
        now = datetime.now(UTC)

        family_data: dict[str, Any] = family.model_dump()
        family_data["id"] = family_id
        family_data["created_at"] = now
        family_data["created_by"] = created_by

        self.firebase_service.add_family(family_data)
        family_data["family_id"] = family_id
        self._patch_cached_family(family_id, family_data)

        for sku in family.member_skus:
            self._set_member_family_id(sku, family_id)

        return family_data

    def update_family(self, family_id: str, family: ProductFamilyUpdate) -> dict[str, Any]:
        """Update a product family. Changing member_skus re-links members accordingly."""
        existing_family = self.firebase_service.get_family(family_id)
        if not existing_family:
            raise ValueError("Product family not found")

        update_data = family.model_dump(exclude_unset=True)

        if "member_skus" in update_data:
            previous_members = set(existing_family.get("member_skus") or [])
            next_members = set(update_data["member_skus"])
            for removed_sku in previous_members - next_members:
                self._clear_member_family_id(removed_sku)
            for added_sku in next_members - previous_members:
                self._set_member_family_id(added_sku, family_id)

        existing_family.update(update_data)
        self.firebase_service.update_family(family_id, existing_family)
        existing_family["family_id"] = family_id
        self._patch_cached_family(family_id, existing_family)
        return existing_family

    def add_member(self, family_id: str, sku: str) -> dict[str, Any]:
        """Attach a product to a family (dual-write: family doc + product doc)."""
        family = self.firebase_service.get_family(family_id)
        if not family:
            raise ValueError("Product family not found")

        member_skus = list(family.get("member_skus") or [])
        if sku not in member_skus:
            member_skus.append(sku)
            self.firebase_service.update_family(family_id, {"member_skus": member_skus})
            family["member_skus"] = member_skus

        self._set_member_family_id(sku, family_id)
        family["family_id"] = family_id
        self._patch_cached_family(family_id, family)
        return family

    def remove_member(self, family_id: str, sku: str) -> dict[str, Any]:
        """Detach a product from a family (dual-write: family doc + product doc)."""
        family = self.firebase_service.get_family(family_id)
        if not family:
            raise ValueError("Product family not found")

        member_skus = [s for s in (family.get("member_skus") or []) if s != sku]
        self.firebase_service.update_family(family_id, {"member_skus": member_skus})
        family["member_skus"] = member_skus

        self._clear_member_family_id(sku)
        self._clear_member_mesh_links(sku)
        family["family_id"] = family_id
        self._patch_cached_family(family_id, family)
        return family

    def get_or_create_for_members(
        self, primary_sku: str, member_skus: list[str], created_by: str | None = None
    ) -> dict[str, Any]:
        """Get the family already linked to `primary_sku`, or create one for it.

        Keeps `member_skus` in sync with the current selection (primary + given members) on
        every call, so the existing product push UI can keep calling this without needing any
        dedicated family-management screen — the host record is purely a Shopify-push detail.

        Runs entirely as one Firestore batch-get + one Firestore batch-write, regardless of how
        many members are involved — this is on the request path for opening a mesh host row in
        the product list, and doing one read/write per member made that visibly slow (multiple
        seconds) for anything past 2-3 members.
        """
        desired_members = [primary_sku] + [sku for sku in member_skus if sku != primary_sku]
        products_by_sku = self._batch_get_products(desired_members)
        primary_product = products_by_sku.get(primary_sku)
        if not primary_product:
            raise ValueError(f"Product {primary_sku} not found")

        existing_family_id = primary_product.get("family_id")
        existing_family = (
            self.firebase_service.get_family(existing_family_id) if existing_family_id else None
        )

        if existing_family:
            family_id = existing_family_id
            family_data = dict(existing_family)
            family_data["member_skus"] = desired_members
        else:
            family_id = str(uuid.uuid4())
            family_data = ProductFamilyCreate(
                title=derive_host_title(primary_product.get("title") or primary_sku),
                vendor=primary_product.get("brand"),
                category_id=primary_product.get("category_id"),
                category_path=primary_product.get("categorie"),
                member_skus=desired_members,
            ).model_dump()
            family_data["id"] = family_id
            family_data["created_at"] = datetime.now(UTC)
            family_data["created_by"] = created_by

        self._commit_membership_batch(family_id, family_data, products_by_sku, desired_members)
        self._refresh_members_cache(products_by_sku, desired_members)

        family_data["family_id"] = family_id
        return family_data

    def _batch_get_products(self, skus: list[str]) -> dict[str, dict[str, Any]]:
        """Fetch every product doc in one Firestore round trip instead of one read per SKU."""
        db = self.firebase_service.fb.db
        coll = db.collection(self.firebase_service.collection_name)
        refs = [coll.document(sku) for sku in skus]
        return {snap.id: snap.to_dict() for snap in db.get_all(refs) if snap.exists}

    def _commit_membership_batch(
        self,
        family_id: str,
        family_data: dict[str, Any],
        products_by_sku: dict[str, dict[str, Any]],
        member_skus: list[str],
    ) -> None:
        """Write the family doc + every member's family_id + any old-family detach in one commit.

        Detaching: a member already belonging to a *different* family gets removed from that
        family's `member_skus` here too, so reassigning it doesn't orphan a stale reference in
        the family it's leaving (still counted in that family's aggregates otherwise, even though
        the member itself would point elsewhere).
        """
        db = self.firebase_service.fb.db
        families_coll = db.collection(AppConfig.PRODUCT_FAMILIES_COLLECTION_NAME)
        products_coll = db.collection(self.firebase_service.collection_name)

        batch = db.batch()
        batch.set(families_coll.document(family_id), family_data, merge=True)

        other_families: dict[str, dict[str, Any]] = {}
        for sku in member_skus:
            product = products_by_sku.get(sku)
            other_family_id = product.get("family_id") if product else None
            if other_family_id and other_family_id != family_id:
                if other_family_id not in other_families:
                    other_family = dict(self.firebase_service.get_family(other_family_id))
                    other_family["family_id"] = other_family_id
                    other_families[other_family_id] = other_family
                member_list = other_families[other_family_id].setdefault("member_skus", [])
                if sku in member_list:
                    member_list.remove(sku)

            batch.set(products_coll.document(sku), {"family_id": family_id}, merge=True)
            if product is not None:
                product["family_id"] = family_id

        for other_family_id, other_family in other_families.items():
            batch.set(
                families_coll.document(other_family_id),
                {"member_skus": other_family.get("member_skus") or []},
                merge=True,
            )

        batch.commit()
        self._patch_cached_family(family_id, {**family_data, "family_id": family_id})
        for other_family_id, other_family in other_families.items():
            self._patch_cached_family(other_family_id, other_family)

    def _refresh_members_cache(
        self, products_by_sku: dict[str, dict[str, Any]], skus: list[str]
    ) -> None:
        """Push the already-known (and now family_id-updated) product data straight into Redis.

        Avoids a Firestore re-read per member — `_commit_membership_batch` already updated
        `products_by_sku` in place with the new `family_id`, so this is a pure Redis write.
        """
        try:
            from services.redis_service import RedisService

            redis_service = RedisService()
            for sku in skus:
                product = products_by_sku.get(sku)
                if product is not None:
                    redis_service.set_product(sku, product)
        except Exception as exc:
            logger.error("Failed to refresh Redis cache for members %s: %s", skus, exc)

    def delete_family(self, family_id: str) -> bool:
        """Delete a product family and clear the family_id breadcrumb off its members."""
        family = self.firebase_service.get_family(family_id)
        if not family:
            raise ValueError("Product family not found")

        for sku in family.get("member_skus") or []:
            self._clear_member_family_id(sku)
            self._clear_member_mesh_links(sku)

        success = self.firebase_service.delete_family(family_id)
        self._patch_cached_family(family_id, None)
        return success

    def _set_member_family_id(self, sku: str, family_id: str) -> None:
        try:
            self.firebase_service.update_product(sku, {"family_id": family_id}, mode="merge")
            self._refresh_member_cache(sku)
        except Exception as exc:
            logger.error("Failed to set family_id on product %s: %s", sku, exc)

    def _clear_member_family_id(self, sku: str) -> None:
        try:
            self.firebase_service.update_product(sku, {"family_id": None}, mode="merge")
            self._refresh_member_cache(sku)
        except Exception as exc:
            logger.error("Failed to clear family_id on product %s: %s", sku, exc)

    def _clear_member_mesh_links(self, sku: str) -> None:
        """Also break the older mesh (has_variants/product_variants) grouping.

        A family is commonly materialized straight from a mesh group's members (clicking a mesh
        host row), so its members can still carry the pre-existing mesh fields alongside
        `family_id`. Clearing `family_id` alone leaves those intact, and the list's mesh fallback
        (`_mesh_group_skus`) then keeps grouping the same members — so a disbanded/removed member
        would still show up combined in the product list, contradicting the "every variant
        becomes its own standalone product again" promise this is called for.
        """
        try:
            self.firebase_service.update_product(
                sku,
                {
                    "has_variants": False,
                    "product_variants": [],
                    "variant_sku_index": [],
                    "variant_barcode_index": [],
                },
                mode="merge",
            )
            self._refresh_member_cache(sku)
        except Exception as exc:
            logger.error("Failed to clear mesh links on product %s: %s", sku, exc)

    def _refresh_member_cache(self, sku: str) -> None:
        """Re-sync Redis's cached copy of a member (value + meta + search index) after a
        Firestore-only family_id write, so list/search reflects the new grouping immediately
        instead of showing stale data until something else happens to touch that product.
        """
        try:
            from services.redis_service import RedisService

            RedisService().refresh_product(sku)
        except Exception as exc:
            logger.error("Failed to refresh Redis cache for product %s: %s", sku, exc)


product_family_service = ProductFamilyService()
