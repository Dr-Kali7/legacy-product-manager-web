"""
Redis Configuration - configuration for Redis.

This module contains all configuration constants and settings used throughout
the application, including Redis configuration.
"""

import logging
import os

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class RedisConfig:
    """
    Redis configuration class containing all settings and constants.

    This class centralizes all configuration values used throughout the
    application for easy maintenance and modification.
    """

    REDIS_HOST = os.getenv("REDIS_HOST")
    REDIS_PORT = os.getenv("REDIS_PORT")
    REDIS_PASSWORD = os.getenv("REDIS_PASSWORD")
    REDIS_DB = os.getenv("REDIS_DB")

    REDIS_PREFIX = "pim"

    EXPIRATION_SMALL = 60 * 60 * 3  # 3 hours
    EXPIRATION_MEDIUM = 60 * 60 * 24 * 1  # 1 day
    EXPIRATION_LARGE = 60 * 60 * 24 * 3  # 3 days

    # ZSet. Sort by sku, title, price, stock
    PRODUCTS_KEY = REDIS_PREFIX + ":products"
    SHOPIFY_PRODUCTS_KEY = REDIS_PREFIX + ":shopify_products"

    # single product data
    PRODUCT_KEY = REDIS_PREFIX + ":product:{sku}"

    # lightweight meta hash for filter/sort without full JSON parse
    PRODUCT_META_KEY = REDIS_PREFIX + ":meta:{sku}"
    PRODUCT_META_PREFIX = REDIS_PREFIX + ":meta:"

    # Meta-hash schema version, independent of the RediSearch index so a plain redis:7 (no search
    # module) still rebuilds meta when _build_meta's fields change. Bump when those fields change;
    # startup runs one sync_products_from_firebase() to repopulate every hash.
    PRODUCT_META_SCHEMA_VERSION = 1
    PRODUCT_META_VERSION_KEY = REDIS_PREFIX + ":meta:schema_version"

    # If more than this many meta hashes are missing on a list request, do a single bulk
    # sync_products_from_firebase() instead of per-SKU Firebase reads (cold-cache repair).
    META_BACKFILL_FIREBASE_LIMIT = 100

    # RediSearch (redis-stack) secondary index over the product meta hashes. Powers
    # server-side filter/sort/paginate in get_all_products; falls back to the meta scan when
    # the module or index is unavailable. Bump PRODUCT_INDEX_SCHEMA_VERSION when the indexed
    # fields change so the index is dropped and rebuilt on next startup.
    PRODUCT_INDEX = REDIS_PREFIX + ":idx:products"
    PRODUCT_INDEX_VERSION_KEY = REDIS_PREFIX + ":idx:products:schema_version"
    PRODUCT_INDEX_SCHEMA_VERSION = 2

    # all data lists
    USERS_KEY = REDIS_PREFIX + ":users"
    BRANDS_KEY = REDIS_PREFIX + ":brands"
    CHANNELS_KEY = REDIS_PREFIX + ":channels"
    IMAGES_KEY = REDIS_PREFIX + ":images"  # legacy single-blob cache (superseded by per-item below)
    # Gallery images cached per-item (write-through) + a set index of ids, so a single image
    # mutation no longer flushes the whole list and forces a full-collection Firestore re-read.
    IMAGE_KEY = REDIS_PREFIX + ":image:{image_id}"
    IMAGES_INDEX_KEY = REDIS_PREFIX + ":images:index"
    PACKS_KEY = REDIS_PREFIX + ":packs"
    DASHBOARD_KEY = REDIS_PREFIX + ":dashboard"
    CATEGORIES_KEY = REDIS_PREFIX + ":categories"
    METAFIELDS_KEY = REDIS_PREFIX + ":metafields"
    AI_TEXT_EXTRACT_KEY = REDIS_PREFIX + ":ai_text_extract:{sku}"
