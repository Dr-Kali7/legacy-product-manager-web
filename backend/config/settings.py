"""
Application Settings - Centralized Configuration

This module provides centralized configuration management using environment variables
and default values with validation.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load repo-root env first, then allow backend/.env to override it.
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BACKEND_DIR / ".env", override=True)


class Settings:
    """Application settings loaded from environment variables."""

    # Environment
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = os.getenv("DEBUG", "false").lower() in ("true", "1", "yes")

    # Security
    SECRET_KEY: str = os.getenv("SECRET_KEY", "")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
    SKU_HASH_KEY1: str = os.getenv("SKU_HASH_KEY1", "")
    SKU_HASH_KEY2: str = os.getenv("SKU_HASH_KEY2", "")

    # Firebase Configuration
    FIREBASE_CREDENTIALS_PATH: str = os.getenv(
        "FIREBASE_CREDENTIALS_PATH",
        "credentials/firebase-adminsdk.json",
    )
    FIREBASE_STORAGE_BUCKET: str = os.getenv("FIREBASE_STORAGE_BUCKET", "brand-images-bucket")
    FIREBASE_PRODUCT_IMAGES_BUCKET: str = os.getenv(
        "FIREBASE_PRODUCT_IMAGES_BUCKET", "product-images-bucket"
    )
    FIREBASE_GALLERY_BUCKET: str = os.getenv("FIREBASE_GALLERY_BUCKET", "pim-image-gallery")
    FIREBASE_CERTIFICATES_BUCKET: str = os.getenv(
        "FIREBASE_CERTIFICATES_BUCKET", "pim-certificates"
    )
    FIREBASE_COLLECTION_NAME: str = os.getenv("FIREBASE_COLLECTION_NAME", "product_beta")
    FIREBASE_BRANDS_COLLECTION: str = os.getenv("FIREBASE_BRANDS_COLLECTION", "brands")
    FIREBASE_CHANNELS_COLLECTION: str = os.getenv("FIREBASE_CHANNELS_COLLECTION", "channels")

    # Taxonomy
    TAXONOMY_FILE_PATH: str = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "taxonomy.json"
    )

    # API Keys
    DEEPSEEK_API_KEY: str | None = os.getenv("DEEPSEEK_API_KEY")
    OPENAI_API_KEY: str | None = os.getenv("OPENAI_API_KEY")
    OPENAI_IMAGE_API_KEY: str | None = os.getenv("OPENAI_IMAGE_API_KEY")
    GEMINI_IMAGE_API_KEY: str | None = os.getenv("GEMINI_IMAGE_API_KEY")
    OPENAI_IMAGE_BATCH_MODELS: str = os.getenv(
        "OPENAI_IMAGE_BATCH_MODELS", "gpt-image-2,gpt-image-1.5"
    )
    AI_IMAGE_BATCH_ENABLE_OPENAI: bool = os.getenv(
        "AI_IMAGE_BATCH_ENABLE_OPENAI", "true"
    ).lower() in ("true", "1", "yes")
    AI_IMAGE_BATCH_ENABLE_GEMINI: bool = os.getenv(
        "AI_IMAGE_BATCH_ENABLE_GEMINI", "true"
    ).lower() in ("true", "1", "yes")
    GEMINI_IMAGE_BATCH_MODELS: str = os.getenv(
        "GEMINI_IMAGE_BATCH_MODELS", "gemini-3-pro-image-preview,gemini-3.1-flash-image-preview"
    )
    AI_IMAGE_BATCH_SUBMIT_HOUR: int = int(os.getenv("AI_IMAGE_BATCH_SUBMIT_HOUR", "1"))
    AI_IMAGE_BATCH_POLL_INTERVAL_SECONDS: int = int(
        os.getenv("AI_IMAGE_BATCH_POLL_INTERVAL_SECONDS", "300")
    )
    AI_IMAGE_BATCH_AUTO_PROCESS: bool = os.getenv(
        "AI_IMAGE_BATCH_AUTO_PROCESS", "true"
    ).lower() in ("true", "1", "yes")

    # Database
    DATABASE_PATH: str = os.getenv("DATABASE_PATH", "data/product_manager.db")

    # Logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_DIR: str = os.getenv("LOG_DIR", "logs")

    @classmethod
    def _validate_optional_api_key(
        cls,
        name: str,
        value: str | None,
        min_length: int = 10,
    ) -> list[str]:
        """Validate an optional API key if it is provided."""
        if not value:
            return []
        if len(value) < min_length:
            return [f"{name} appears invalid (minimum {min_length} characters)"]
        return []

    @classmethod
    def validate(cls) -> None:
        """Validate that required settings are present."""
        errors = []

        if not cls.SECRET_KEY:
            errors.append("SECRET_KEY is not set in environment variables")
        elif len(cls.SECRET_KEY) < 32:
            errors.append(
                f"SECRET_KEY is too short (minimum 32 characters, got {len(cls.SECRET_KEY)})"
            )

        if not os.path.exists(cls.FIREBASE_CREDENTIALS_PATH):
            errors.append(f"Firebase credentials file not found: {cls.FIREBASE_CREDENTIALS_PATH}")

        errors.extend(cls._validate_optional_api_key("DEEPSEEK_API_KEY", cls.DEEPSEEK_API_KEY))
        errors.extend(cls._validate_optional_api_key("OPENAI_API_KEY", cls.OPENAI_API_KEY))
        errors.extend(
            cls._validate_optional_api_key("OPENAI_IMAGE_API_KEY", cls.OPENAI_IMAGE_API_KEY)
        )
        errors.extend(
            cls._validate_optional_api_key("GEMINI_IMAGE_API_KEY", cls.GEMINI_IMAGE_API_KEY)
        )

        if cls.AI_IMAGE_BATCH_SUBMIT_HOUR < 0 or cls.AI_IMAGE_BATCH_SUBMIT_HOUR > 23:
            errors.append("AI_IMAGE_BATCH_SUBMIT_HOUR must be between 0 and 23")

        if cls.AI_IMAGE_BATCH_POLL_INTERVAL_SECONDS < 30:
            errors.append("AI_IMAGE_BATCH_POLL_INTERVAL_SECONDS must be at least 30 seconds")

        if cls.ENVIRONMENT not in ("development", "staging", "production"):
            errors.append(
                f"Invalid ENVIRONMENT: {cls.ENVIRONMENT}. "
                "Must be one of: development, staging, production"
            )

        if errors:
            error_message = "Configuration validation failed:\n" + "\n".join(
                f"  - {error}" for error in errors
            )
            raise ValueError(error_message)

    @classmethod
    def get_firebase_credentials_path(cls) -> str:
        """Get full path to Firebase credentials file."""
        if os.path.isabs(cls.FIREBASE_CREDENTIALS_PATH):
            return cls.FIREBASE_CREDENTIALS_PATH
        return os.path.join(os.getcwd(), cls.FIREBASE_CREDENTIALS_PATH)

    @classmethod
    def get_database_path(cls) -> str:
        """Get full path to database file."""
        if os.path.isabs(cls.DATABASE_PATH):
            return cls.DATABASE_PATH
        return os.path.join(os.getcwd(), cls.DATABASE_PATH)

    @classmethod
    def get_log_dir_path(cls) -> str:
        """Get full path to log directory."""
        if os.path.isabs(cls.LOG_DIR):
            return cls.LOG_DIR
        return os.path.join(os.getcwd(), cls.LOG_DIR)


# Global settings instance
settings = Settings()
