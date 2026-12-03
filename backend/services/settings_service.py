"""
Settings Service - SQLite-based user settings management operations

This module provides user settings management functionality using SQLite database.
"""

import json
import uuid
from datetime import UTC, datetime
from sqlite3 import IntegrityError
from typing import Any

from services.database import db_manager
from utils.logging_config import get_logger

logger = get_logger(__name__)


class SettingsService:
    """Service class for user settings management operations."""

    def __init__(self) -> None:
        self.db_manager = db_manager

    def get_user_settings(
        self, user_id: str, settings_type: str = "general"
    ) -> dict[str, Any] | None:
        """Get user settings by type."""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT settings_data FROM user_settings 
                    WHERE user_id = ? AND settings_type = ?
                """,
                    (user_id, settings_type),
                )

                row = cursor.fetchone()
                if row:
                    settings_data: dict = json.loads(row[0])
                    return settings_data
                return None

        except Exception as e:
            logger.error(
                f"Error getting user settings for user {user_id}, type {settings_type}: {e}"
            )
            raise

    def save_user_settings(
        self,
        user_id: str,
        settings_data: dict[str, Any],
        settings_type: str = "general",
    ) -> bool:
        """Save or update user settings."""
        try:
            settings_json = json.dumps(settings_data)

            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()

                cursor.execute(
                    """
                    SELECT id FROM user_settings 
                    WHERE user_id = ? AND settings_type = ?
                """,
                    (user_id, settings_type),
                )

                existing = cursor.fetchone()

                if existing:
                    cursor.execute(
                        """
                        UPDATE user_settings 
                        SET settings_data = ?, updated_at = ?
                        WHERE user_id = ? AND settings_type = ?
                    """,
                        (settings_json, datetime.now(UTC), user_id, settings_type),
                    )
                else:
                    settings_id = str(uuid.uuid4())
                    cursor.execute(
                        """
                        INSERT INTO user_settings (
                            id, user_id, settings_type, settings_data, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                        (
                            settings_id,
                            user_id,
                            settings_type,
                            settings_json,
                            datetime.now(UTC),
                            datetime.now(UTC),
                        ),
                    )

                conn.commit()
                logger.info(f"Settings saved for user {user_id}, type {settings_type}")
                return True

        except IntegrityError as e:
            logger.error(f"Database constraint violation saving settings: {e}")
            raise ValueError("Database constraint violation")
        except Exception as e:
            logger.error(
                f"Error saving user settings for user {user_id}, type {settings_type}: {e}"
            )
            raise

    def get_all_user_settings(self, user_id: str) -> dict[str, dict[str, Any]]:
        """Get all settings for a user."""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT settings_type, settings_data FROM user_settings 
                    WHERE user_id = ?
                """,
                    (user_id,),
                )

                rows = cursor.fetchall()
                settings = {}
                for row in rows:
                    settings[row[0]] = json.loads(row[1])

                return settings

        except Exception as e:
            logger.error(f"Error getting all user settings for user {user_id}: {e}")
            raise

    def delete_user_settings(self, user_id: str, settings_type: str) -> bool:
        """Delete specific settings for a user."""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    DELETE FROM user_settings 
                    WHERE user_id = ? AND settings_type = ?
                """,
                    (user_id, settings_type),
                )
                conn.commit()

                deleted = cursor.rowcount > 0
                if deleted:
                    logger.info(f"Settings deleted for user {user_id}, type {settings_type}")
                return deleted

        except Exception as e:
            logger.error(
                f"Error deleting user settings for user {user_id}, type {settings_type}: {e}"
            )
            raise

    def delete_all_user_settings(self, user_id: str) -> bool:
        """Delete all settings for a user."""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM user_settings WHERE user_id = ?", (user_id,))
                conn.commit()

                deleted = cursor.rowcount > 0
                if deleted:
                    logger.info(f"All settings deleted for user {user_id}")
                return deleted

        except Exception as e:
            logger.error(f"Error deleting all user settings for user {user_id}: {e}")
            raise

    def get_system_settings(self, settings_type: str = "system") -> dict[str, Any] | None:
        """Get system-wide settings."""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT settings_data FROM system_settings 
                    WHERE settings_type = ?
                """,
                    (settings_type,),
                )

                row = cursor.fetchone()
                if row:
                    settings_data: dict = json.loads(row[0])
                    return settings_data
                return None

        except Exception as e:
            logger.error(f"Error getting system settings for type {settings_type}: {e}")
            raise

    def save_system_settings(
        self, settings_data: dict[str, Any], settings_type: str = "system"
    ) -> bool:
        """Save or update system-wide settings."""
        try:
            settings_json = json.dumps(settings_data)

            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()

                cursor.execute(
                    """
                    SELECT id FROM system_settings 
                    WHERE settings_type = ?
                """,
                    (settings_type,),
                )

                existing = cursor.fetchone()

                if existing:
                    cursor.execute(
                        """
                        UPDATE system_settings 
                        SET settings_data = ?, updated_at = ?
                        WHERE settings_type = ?
                    """,
                        (settings_json, datetime.now(UTC), settings_type),
                    )
                else:
                    settings_id = str(uuid.uuid4())
                    cursor.execute(
                        """
                        INSERT INTO system_settings (
                            id, settings_type, settings_data, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?)
                    """,
                        (
                            settings_id,
                            settings_type,
                            settings_json,
                            datetime.now(UTC),
                            datetime.now(UTC),
                        ),
                    )

                conn.commit()
                logger.info(f"System settings saved for type {settings_type}")
                return True

        except IntegrityError as e:
            logger.error(f"Database constraint violation saving system settings: {e}")
            raise ValueError("Database constraint violation")
        except Exception as e:
            logger.error(f"Error saving system settings for type {settings_type}: {e}")
            raise


settings_service = SettingsService()
