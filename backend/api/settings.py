"""
Settings API Routes

This module contains user settings and preferences API endpoints.
"""

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from auth.jwt import get_current_super_admin_user, get_current_user
from models.user import User
from services.redis_service import RedisService
from services.settings_service import settings_service
from utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter()
redis_service = RedisService()


class UserSettings(BaseModel):
    """User settings model."""

    general: dict[str, Any] = Field(default_factory=dict, description="General user settings")
    display: dict[str, Any] = Field(default_factory=dict, description="Display preferences")
    system: dict[str, Any] = Field(default_factory=dict, description="System settings")


class UserPreferences(BaseModel):
    """User preferences model."""

    language: str = Field(default="en", description="User language preference")
    theme: str = Field(default="light", description="UI theme preference")
    itemsPerPage: int = Field(default=25, ge=1, le=1000, description="Number of items per page")
    compactView: bool = Field(default=False, description="Enable compact view")
    showImages: bool = Field(default=True, description="Show product images")


class LanguageChange(BaseModel):
    """Language change request model."""

    language: str = Field(..., min_length=2, max_length=5, description="Language code")


class SupportedLanguagesUpdate(BaseModel):
    """Supported languages update request model."""

    languages: list[str] = Field(..., min_items=1, description="List of supported language codes")
    language_names: dict[str, str] = Field(
        default_factory=dict, description="Mapping of language codes to display names"
    )
    default: str = Field(..., min_length=2, max_length=5, description="Default language code")


class SettingsResponse(BaseModel):
    """Settings response model."""

    settings: UserSettings
    message: str = "Settings retrieved successfully"


DEFAULT_USER_SETTINGS: dict[str, Any] = {
    "general": {"language": "en", "cameraIp": ""},
    "display": {
        "theme": "light",
        "itemsPerPage": 25,
        "compactView": False,
        "showImages": True,
    },
    "system": {"sessionTimeout": 120, "maintenanceMode": False, "debugMode": False},
}

DEFAULT_USER_PREFERENCES: dict[str, Any] = {
    "language": "en",
    "theme": "light",
    "itemsPerPage": 25,
    "compactView": False,
    "showImages": True,
}

DEFAULT_SUPPORTED_LANGUAGES = ["en", "fr", "es", "de", "it"]
DEFAULT_LANGUAGE_NAMES = {
    "en": "English",
    "fr": "Français",
    "es": "Español",
    "de": "Deutsch",
    "it": "Italiano",
}


def get_supported_languages() -> tuple[list[str], dict[str, str], str]:
    """Get supported languages from database or return defaults."""
    try:
        system_settings = settings_service.get_system_settings("languages")
        if system_settings:
            languages = system_settings.get("languages", DEFAULT_SUPPORTED_LANGUAGES)
            language_names = system_settings.get("language_names", DEFAULT_LANGUAGE_NAMES)
            default = system_settings.get("default", "en")
            return languages, language_names, default
        return DEFAULT_SUPPORTED_LANGUAGES, DEFAULT_LANGUAGE_NAMES, "en"
    except Exception as e:
        logger.warning(f"Error getting supported languages from database: {e}")
        return DEFAULT_SUPPORTED_LANGUAGES, DEFAULT_LANGUAGE_NAMES, "en"


@router.get("/", response_model=UserSettings)
async def get_user_settings(current_user: User = Depends(get_current_user)) -> UserSettings:
    """Get user settings."""
    try:
        logger.info(f"Getting settings for user: {current_user.username}")

        all_settings = await run_in_threadpool(
            settings_service.get_all_user_settings, current_user.id
        )

        general = {**DEFAULT_USER_SETTINGS["general"], **(all_settings.get("general") or {})}
        settings = {
            "general": general,
            "display": all_settings.get("display", DEFAULT_USER_SETTINGS["display"]),
            "system": all_settings.get("system", DEFAULT_USER_SETTINGS["system"]),
        }

        return UserSettings(**settings)
    except Exception as e:
        logger.error(f"Error getting user settings: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user settings",
        )


@router.put("/", response_model=UserSettings)
async def update_user_settings(
    settings: UserSettings, current_user: User = Depends(get_current_user)
) -> UserSettings:
    """Update user settings."""
    try:
        logger.info(f"Updating settings for user: {current_user.email}")

        settings_dict = settings.model_dump()

        for settings_type, settings_data in settings_dict.items():
            if not settings_data:
                continue
            settings_service.save_user_settings(current_user.id, settings_data, settings_type)

        logger.info(f"Settings updated successfully for user: {current_user.email}")
        return settings
    except ValueError as e:
        logger.error(f"Validation error updating user settings: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error updating user settings: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update user settings",
        )


@router.get("/preferences/", response_model=UserPreferences)
async def get_user_preferences(current_user: User = Depends(get_current_user)) -> UserPreferences:
    """Get user preferences."""
    try:
        logger.info(f"Getting preferences for user: {current_user.email}")

        display_settings = await run_in_threadpool(
            settings_service.get_user_settings, current_user.id, "display"
        )

        if display_settings:
            preferences = {
                "language": display_settings.get("language", DEFAULT_USER_PREFERENCES["language"]),
                "theme": display_settings.get("theme", DEFAULT_USER_PREFERENCES["theme"]),
                "itemsPerPage": display_settings.get(
                    "itemsPerPage", DEFAULT_USER_PREFERENCES["itemsPerPage"]
                ),
                "compactView": display_settings.get(
                    "compactView", DEFAULT_USER_PREFERENCES["compactView"]
                ),
                "showImages": display_settings.get(
                    "showImages", DEFAULT_USER_PREFERENCES["showImages"]
                ),
            }
        else:
            preferences = DEFAULT_USER_PREFERENCES.copy()

        return UserPreferences(**preferences)
    except Exception as e:
        logger.error(f"Error getting user preferences: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user preferences",
        )


@router.put("/preferences/", response_model=UserPreferences)
async def update_user_preferences(
    preferences: UserPreferences, current_user: User = Depends(get_current_user)
) -> UserPreferences:
    """Update user preferences."""
    try:
        logger.info(f"Updating preferences for user: {current_user.email}")

        display_settings = {
            "language": preferences.language,
            "theme": preferences.theme,
            "itemsPerPage": preferences.itemsPerPage,
            "compactView": preferences.compactView,
            "showImages": preferences.showImages,
        }

        settings_service.save_user_settings(current_user.id, display_settings, "display")

        logger.info(f"Preferences updated successfully for user: {current_user.email}")
        return preferences
    except ValueError as e:
        logger.error(f"Validation error updating user preferences: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error updating user preferences: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update user preferences",
        )


@router.post("/language")
async def change_language(
    language_request: LanguageChange, current_user: User = Depends(get_current_user)
) -> dict:
    """Change user language preference."""
    try:
        supported_languages, _, _ = get_supported_languages()
        if language_request.language not in supported_languages:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid language. Supported languages: {', '.join(supported_languages)}",
            )

        logger.info(
            f"Changing language to {language_request.language} for user: {current_user.email}"
        )

        general_settings = settings_service.get_user_settings(current_user.id, "general")
        if not general_settings:
            general_settings = DEFAULT_USER_SETTINGS["general"].copy()

        general_settings["language"] = language_request.language
        settings_service.save_user_settings(current_user.id, general_settings, "general")

        display_settings = settings_service.get_user_settings(current_user.id, "display")
        if not display_settings:
            display_settings = DEFAULT_USER_SETTINGS["display"].copy()

        display_settings["language"] = language_request.language
        settings_service.save_user_settings(current_user.id, display_settings, "display")

        logger.info(
            f"Language changed to {language_request.language} for user: {current_user.email}"
        )

        return {
            "message": "Language changed successfully",
            "language": language_request.language,
            "user": current_user.email,
        }
    except HTTPException:
        raise
    except ValueError as e:
        logger.error(f"Validation error changing language: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error changing language: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to change language",
        )


@router.get("/supported-languages")
async def get_supported_languages_endpoint() -> dict:
    """Get list of supported languages."""
    languages, language_names, default = get_supported_languages()
    return {
        "languages": languages,
        "language_names": language_names,
        "default": default,
    }


@router.put("/supported-languages")
async def update_supported_languages(
    languages_update: SupportedLanguagesUpdate,
    current_user: User = Depends(get_current_super_admin_user),
) -> dict:
    """Update supported languages (Super Admin only)."""
    try:
        logger.info(f"Updating supported languages by super admin: {current_user.email}")

        if languages_update.default not in languages_update.languages:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Default language must be included in the supported languages list",
            )

        for lang in languages_update.languages:
            if not (2 <= len(lang) <= 5 and lang.isalpha()):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(f"Invalid language code: {lang}. Use 2-5 alphabetic characters"),
                )

        missing_names = []
        for lang in languages_update.languages:
            if lang not in languages_update.language_names:
                missing_names.append(lang)

        if missing_names:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Missing language names for codes: {', '.join(missing_names)}",
            )

        empty_names = [
            lang
            for lang, name in languages_update.language_names.items()
            if not name or not name.strip()
        ]
        if empty_names:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Language names cannot be empty for codes: {', '.join(empty_names)}",
            )

        languages_data = {
            "languages": languages_update.languages,
            "language_names": languages_update.language_names,
            "default": languages_update.default,
        }

        settings_service.save_system_settings(languages_data, "languages")

        logger.info(
            f"Supported languages updated successfully by super admin: {current_user.email}"
        )
        return {
            "message": "Supported languages updated successfully",
            "languages": languages_update.languages,
            "language_names": languages_update.language_names,
            "default": languages_update.default,
            "updated_by": current_user.email,
        }

    except HTTPException:
        raise
    except ValueError as e:
        logger.error(f"Validation error updating supported languages: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error updating supported languages: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update supported languages",
        )


@router.delete("/")
async def reset_user_settings(current_user: User = Depends(get_current_user)) -> dict:
    """Reset user settings to defaults."""
    try:
        logger.info(f"Resetting settings to defaults for user: {current_user.email}")

        settings_service.delete_all_user_settings(current_user.id)

        logger.info(f"Settings reset successfully for user: {current_user.email}")
        return {
            "message": "Settings reset to defaults successfully",
            "user": current_user.email,
        }
    except Exception as e:
        logger.error(f"Error resetting user settings: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reset user settings",
        )


@router.get("/export")
async def export_user_settings(current_user: User = Depends(get_current_user)) -> dict:
    """Export user settings as JSON."""
    try:
        logger.info(f"Exporting settings for user: {current_user.email}")

        all_settings = settings_service.get_all_user_settings(current_user.id)

        export_data = {
            "user_id": current_user.id,
            "username": current_user.username,
            "exported_at": datetime.now(UTC).isoformat(),
            "settings": {
                "general": all_settings.get("general", DEFAULT_USER_SETTINGS["general"]),
                "display": all_settings.get("display", DEFAULT_USER_SETTINGS["display"]),
                "system": all_settings.get("system", DEFAULT_USER_SETTINGS["system"]),
            },
        }

        return export_data
    except Exception as e:
        logger.error(f"Error exporting user settings: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to export user settings",
        )


@router.get("/clear-cache")
async def clear_application_cache(
    current_user: User = Depends(get_current_super_admin_user),
) -> dict:
    """Clear application cache from redis."""
    try:
        logger.info(f"Clearing application cache for user: {current_user.email}")

        success = redis_service.clear_all_cache()
        if not success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to clear application cache",
            )

        return {"message": "Application cache cleared successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error clearing application cache: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to clear application cache",
        )


@router.get("/sync-all-cache")
async def sync_all_cache(current_user: User = Depends(get_current_super_admin_user)) -> dict:
    """Sync all cache from redis. Returns updated cache stats."""
    try:
        logger.info(f"Syncing all cache for user: {current_user.email}")

        stats = redis_service.sync_all_from_firebase()
        return {
            "message": "All cache synced successfully",
            "stats": stats,
            "updated_by": current_user.email,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error syncing all cache: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to sync all cache",
        )


@router.get("/cache-stats")
async def get_cache_stats(current_user: User = Depends(get_current_super_admin_user)) -> dict:
    """Get cache statistics from redis."""
    try:
        logger.info(f"Getting cache statistics for user: {current_user.email}")

        stats = redis_service.get_cache_stats()
        return stats
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting cache statistics: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get cache statistics",
        )
