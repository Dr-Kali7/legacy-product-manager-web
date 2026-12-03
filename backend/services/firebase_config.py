"""
Application Configuration - Central configuration for the Product Manager.

This module contains all configuration constants and settings used throughout
the application, including Firebase configuration.
"""

import logging
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class AppConfig:
    """
    Application configuration class containing all settings and constants.

    This class centralizes all configuration values used throughout the
    application for easy maintenance and modification.
    """

    WINDOW_WIDTH_RATIO = 0.9
    WINDOW_HEIGHT_RATIO = 0.9
    MIN_WIDTH = 1000
    MIN_HEIGHT = 700

    DB_SECONDARY = "secondary"

    COLLECTION_NAME = "product_beta"
    EXTERNAL_ACCESS_COLLECTION_NAME = "product_beta"
    CREDENTIALS_PATH = "credentials/firebase-adminsdk.json"
    STORAGE_BUCKET = "brand-images-bucket"
    PRODUCT_IMAGES_BUCKET = "product-images-bucket"
    CERTIFICATES_BUCKET = "pim-certificates"
    BRANDS_COLLECTION_NAME = "brands"
    CATEGORIES_COLLECTION_NAME = "categories"
    METAFIELDS_COLLECTION_NAME = "metafields"
    BLOGS_COLLECTION_NAME = "blogs"
    FIREBASE_GALLERY_BUCKET = "images_data"
    CHANNELS_COLLECTION_NAME = "channels"
    PACKS_COLLECTION_NAME = "product_packs"
    PRODUCT_FAMILIES_COLLECTION_NAME = "product_families"

    PRODUCTS_PER_PAGE = 50
    MAX_PRODUCTS_PER_PAGE = 100

    TITLE_MANAGER_COUNTRIES: list[str] = ["Default", "DE", "ES", "FR", "IT", "UK"]

    DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
    USE_DOTENV = True

    CREDENTIALS_DIR = "credentials"
    DOCUMENTS_DIR = "documents"
    META_DIR = "meta"

    MAX_TITLE_LENGTH = 200
    MAX_DESCRIPTION_LENGTH = 2000
    MAX_SKU_LENGTH = 50
    MAX_BARCODE_LENGTH = 50

    MAX_PRODUCTS_PER_QUERY = 1000

    DEFAULT_FONT_FAMILY = "Segoe UI"
    DEFAULT_FONT_SIZE = 11
    TITLE_FONT_SIZE = 24
    HEADER_FONT_SIZE = 13
    BUTTON_FONT_SIZE = 11
    STATUS_FONT_SIZE = 10
    MENU_FONT_SIZE = 14

    @classmethod
    def get_credentials_path(cls) -> str:
        """
        Get the full path to the credentials file.

        Returns:
            Full path to the credentials file
        """
        return os.path.join(os.getcwd(), cls.CREDENTIALS_PATH)

    @classmethod
    def get_meta_path(cls) -> str:
        """
        Get the full path to the meta directory.

        Returns:
            Full path to the meta directory
        """
        return os.path.join(os.getcwd(), cls.META_DIR)

    @classmethod
    def get_documents_path(cls) -> str:
        """
        Get the full path to the documents directory.

        Returns:
            Full path to the documents directory
        """
        return os.path.join(os.getcwd(), cls.DOCUMENTS_DIR)


def get_firebase_credentials() -> dict:
    """Get Firebase credentials from the credentials file."""
    try:
        import json

        credentials_path = AppConfig.get_credentials_path()

        if not os.path.exists(credentials_path):
            logger.error(f"Firebase credentials file not found: {credentials_path}")
            return {}

        with open(credentials_path) as f:
            credentials: dict[str, Any] = json.load(f)

        logger.info("Firebase credentials loaded successfully")
        return credentials

    except Exception as e:
        logger.error(f"Error loading Firebase credentials: {e}")
        return {}


def validate_firebase_config() -> bool:
    """Validate that Firebase configuration is present."""
    try:
        credentials_path = AppConfig.get_credentials_path()

        if not os.path.exists(credentials_path):
            logger.error(f"Firebase credentials file not found: {credentials_path}")
            return False

        import json

        with open(credentials_path) as f:
            credentials = json.load(f)

        required_fields = [
            "project_id",
            "private_key_id",
            "private_key",
            "client_email",
            "client_id",
        ]
        missing_fields = [field for field in required_fields if field not in credentials]

        if missing_fields:
            logger.error(f"Missing Firebase configuration fields: {missing_fields}")
            return False

        logger.info("Firebase configuration validated successfully")
        return True

    except Exception as e:
        logger.error(f"Error validating Firebase configuration: {e}")
        return False
