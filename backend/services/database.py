"""
Database Configuration and Connection Management

This module handles SQLite database setup, connection management, and initialization.
"""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from threading import Lock
from typing import Optional

from config.settings import Settings
from utils.logging_config import get_logger

logger = get_logger(__name__)

DATABASE_URL: str = "sqlite:///./data/product_manager.db"
DATABASE_PATH: str = "data/product_manager.db"


def adapt_datetime_iso(val: datetime) -> str:
    """Adapt datetime.datetime to ISO 8601 date."""
    return val.isoformat()


def convert_datetime(val: bytes | str) -> datetime:
    """Convert ISO 8601 date to datetime.datetime object."""
    if isinstance(val, bytes):
        val = val.decode()
    return datetime.fromisoformat(val)


sqlite3.register_adapter(datetime, adapt_datetime_iso)
sqlite3.register_converter("timestamp", convert_datetime)
sqlite3.register_converter("TIMESTAMP", convert_datetime)


class DatabaseManager:
    """SQLite database manager for connection and initialization.

    Thread-safe singleton implementation for database operations.
    Manages SQLite connections and schema initialization.
    """

    _instance: Optional["DatabaseManager"] = None
    _initialized: bool = False
    _lock: Lock = Lock()

    def __new__(cls) -> "DatabaseManager":
        """Create or return existing singleton instance (thread-safe)."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        """Initialize DatabaseManager instance (thread-safe)."""
        if self._initialized:
            return

        with self._lock:
            if self._initialized:
                return

            self.database_path: str = DATABASE_PATH
            data_dir = os.path.dirname(self.database_path)
            if data_dir and not os.path.exists(data_dir):
                os.makedirs(data_dir, exist_ok=True)
                logger.info(f"Created data directory: {data_dir}")
            self._initialized = True
            logger.info(f"Database manager initialized with path: {self.database_path}")

    @contextmanager
    def get_connection(self) -> Iterator[sqlite3.Connection]:
        """Get a database connection with automatic cleanup.

        Yields:
            sqlite3.Connection: Database connection object

        Raises:
            sqlite3.Error: If connection fails
        """
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(
                self.database_path,
                detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
            )
            conn.row_factory = sqlite3.Row  # Enable dict-like access to rows
            yield conn
        except Exception as e:
            logger.error(f"Database connection error: {e}")
            if conn:
                conn.rollback()
            raise
        finally:
            if conn:
                conn.close()

    def initialize_database(self) -> None:
        """Initialize the database with required tables.

        Creates tables for users, user_settings, and system_settings if they
        don't exist. Also creates indexes and runs migrations.

        Raises:
            sqlite3.Error: If database initialization fails
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id TEXT PRIMARY KEY,
                        email TEXT UNIQUE,
                        username TEXT UNIQUE NOT NULL,
                        full_name TEXT,
                        role TEXT NOT NULL DEFAULT 'viewer',
                        is_active BOOLEAN NOT NULL DEFAULT 1,
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        last_login TIMESTAMP
                    )
                """
                )

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS user_settings (
                        id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        settings_type TEXT NOT NULL,
                        settings_data TEXT NOT NULL,
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                        UNIQUE(user_id, settings_type)
                    )
                """
                )

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS system_settings (
                        id TEXT PRIMARY KEY,
                        settings_type TEXT UNIQUE NOT NULL,
                        settings_data TEXT NOT NULL,
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                """
                )

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS categories (
                        id TEXT PRIMARY KEY,
                        name TEXT NOT NULL,
                        metafields TEXT NOT NULL DEFAULT '{}',
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                """
                )

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS ai_image_jobs (
                        id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        username TEXT NOT NULL,
                        product_sku TEXT,
                        image_source TEXT NOT NULL,
                        source_image_base64 TEXT NOT NULL,
                        source_image_filename TEXT,
                        status TEXT NOT NULL DEFAULT 'pending',
                        selected_result_id TEXT,
                        openai_batch_id TEXT,
                        openai_batch_status TEXT,
                        openai_batch_input_file_id TEXT,
                        openai_batch_output_file_id TEXT,
                        gemini_batch_id TEXT,
                        gemini_batch_status TEXT,
                        scheduled_for TIMESTAMP NOT NULL,
                        submitted_at TIMESTAMP,
                        completed_at TIMESTAMP,
                        last_error TEXT,
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                """
                )

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS ai_image_prompts (
                        id TEXT PRIMARY KEY,
                        job_id TEXT NOT NULL,
                        prompt_text TEXT NOT NULL,
                        sort_order INTEGER NOT NULL DEFAULT 0,
                        status TEXT NOT NULL DEFAULT 'pending',
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (job_id) REFERENCES ai_image_jobs(id) ON DELETE CASCADE
                    )
                """
                )

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS ai_image_results (
                        id TEXT PRIMARY KEY,
                        job_id TEXT NOT NULL,
                        prompt_id TEXT NOT NULL,
                        provider TEXT NOT NULL,
                        model_key TEXT NOT NULL,
                        model_name TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'pending',
                        storage_url TEXT,
                        storage_path TEXT,
                        source_content_type TEXT,
                        external_batch_id TEXT,
                        external_request_id TEXT,
                        width INTEGER,
                        height INTEGER,
                        selected_at TIMESTAMP,
                        error_message TEXT,
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        completed_at TIMESTAMP,
                        FOREIGN KEY (job_id) REFERENCES ai_image_jobs(id) ON DELETE CASCADE,
                        FOREIGN KEY (prompt_id) REFERENCES ai_image_prompts(id) ON DELETE CASCADE
                    )
                """
                )

                cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)")
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_role ON users(role)")
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_active ON users(is_active)")
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_user_settings_user_id ON user_settings(user_id)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_user_settings_type "
                    "ON user_settings(settings_type)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_system_settings_type "
                    "ON system_settings(settings_type)"
                )
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_categories_id ON categories(id)")
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_categories_name ON categories(name)")
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_ai_image_jobs_user_id ON ai_image_jobs(user_id)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_ai_image_jobs_user_product_created "
                    "ON ai_image_jobs(user_id, product_sku, created_at)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_ai_image_jobs_status ON ai_image_jobs(status)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_ai_image_jobs_scheduled_for "
                    "ON ai_image_jobs(scheduled_for)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_ai_image_prompts_job_id "
                    "ON ai_image_prompts(job_id)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_ai_image_prompts_job_sort_created "
                    "ON ai_image_prompts(job_id, sort_order, created_at)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_ai_image_results_job_id "
                    "ON ai_image_results(job_id)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_ai_image_results_job_created "
                    "ON ai_image_results(job_id, created_at)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_ai_image_results_prompt_id "
                    "ON ai_image_results(prompt_id)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_ai_image_results_status "
                    "ON ai_image_results(status)"
                )

                conn.commit()
                logger.info("Database initialized successfully")

                self._run_migrations()
                self._load_taxonomy_data()

        except Exception as e:
            logger.error(f"Error initializing database: {e}")
            raise

    def check_database_exists(self) -> bool:
        """Check if the database file exists.

        Returns:
            True if database file exists, False otherwise
        """
        return os.path.exists(self.database_path)

    def get_database_size(self) -> int | None:
        """Get the database file size in bytes.

        Returns:
            Database file size in bytes, or None if file doesn't exist or error occurs
        """
        try:
            if self.check_database_exists():
                return os.path.getsize(self.database_path)
            return None
        except Exception as e:
            logger.error(f"Error getting database size: {e}")
            return None

    def _run_migrations(self) -> None:
        """Run database migrations for schema updates.

        Performs schema migrations to update existing database structures.
        Currently handles making email column optional in users table.

        Raises:
            sqlite3.Error: If migration fails
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()

                cursor.execute("PRAGMA table_info(users)")
                columns = cursor.fetchall()
                email_column = next((col for col in columns if col[1] == "email"), None)

                if email_column and email_column[3] == 1:
                    logger.info("Running migration: Making email column optional")

                    cursor.execute(
                        """
                        CREATE TABLE users_new (
                            id TEXT PRIMARY KEY,
                            email TEXT UNIQUE,
                            username TEXT UNIQUE,
                            full_name TEXT,
                            role TEXT NOT NULL DEFAULT 'viewer',
                            is_active BOOLEAN NOT NULL DEFAULT 1,
                            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                            updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                            last_login TIMESTAMP
                        )
                    """
                    )

                    cursor.execute(
                        """
                        INSERT INTO users_new 
                        SELECT * FROM users
                    """
                    )

                    cursor.execute("DROP TABLE users")
                    cursor.execute("ALTER TABLE users_new RENAME TO users")

                    cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")
                    cursor.execute(
                        "CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)"
                    )
                    cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_role ON users(role)")
                    cursor.execute(
                        "CREATE INDEX IF NOT EXISTS idx_users_active ON users(is_active)"
                    )

                    conn.commit()
                    logger.info("Migration completed successfully")

                self._ensure_columns(
                    cursor,
                    "ai_image_jobs",
                    {
                        "openai_batch_id": "TEXT",
                        "openai_batch_status": "TEXT",
                        "openai_batch_input_file_id": "TEXT",
                        "openai_batch_output_file_id": "TEXT",
                        "gemini_batch_id": "TEXT",
                        "gemini_batch_status": "TEXT",
                    },
                )
                self._ensure_columns(
                    cursor,
                    "ai_image_results",
                    {
                        "external_batch_id": "TEXT",
                        "external_request_id": "TEXT",
                    },
                )
                conn.commit()

        except Exception as e:
            logger.error(f"Error running migrations: {e}")
            raise

    def _ensure_columns(
        self,
        cursor: sqlite3.Cursor,
        table_name: str,
        columns: dict[str, str],
    ) -> None:
        """Add missing columns to an existing table."""
        cursor.execute(f"PRAGMA table_info({table_name})")
        existing_columns = {row[1] for row in cursor.fetchall()}
        for column_name, column_type in columns.items():
            if column_name in existing_columns:
                continue
            cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")

    def _load_taxonomy_data(self) -> None:
        """Load taxonomy data from JSON file into database if file exists.

        Checks if the taxonomy file exists and loads all taxonomy items
        into the taxonomy table. Skips items that already exist.

        Raises:
            sqlite3.Error: If database operation fails
        """
        try:
            taxonomy_file_path = Settings.TAXONOMY_FILE_PATH

            if not os.path.exists(taxonomy_file_path):
                logger.info(
                    f"Taxonomy file not found at {taxonomy_file_path}, skipping taxonomy load"
                )
                return

            logger.info(f"Loading taxonomy data from {taxonomy_file_path}")

            with open(taxonomy_file_path, encoding="utf-8") as f:
                taxonomy_data = json.load(f)

            if not taxonomy_data:
                logger.warning("Taxonomy file is empty")
                return

            with self.get_connection() as conn:
                cursor = conn.cursor()

                cursor.execute("SELECT COUNT(*) FROM categories")

                inserted_count = 0
                updated_count = 0

                for taxonomy_id, taxonomy_name in taxonomy_data.items():
                    cursor.execute("SELECT id FROM categories WHERE id = ?", (str(taxonomy_id),))
                    exists = cursor.fetchone()

                    if exists:
                        cursor.execute(
                            """
                            UPDATE categories 
                            SET name = ?, updated_at = CURRENT_TIMESTAMP 
                            WHERE id = ?
                            """,
                            (taxonomy_name, str(taxonomy_id)),
                        )
                        updated_count += 1
                    else:
                        cursor.execute(
                            """
                            INSERT INTO categories (id, name, created_at, updated_at)
                            VALUES (?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                            """,
                            (str(taxonomy_id), taxonomy_name),
                        )
                        inserted_count += 1

                conn.commit()

                total_items = len(taxonomy_data)
                logger.info(
                    f"Taxonomy data loaded successfully: "
                    f"{inserted_count} inserted, {updated_count} updated, "
                    f"{total_items} total items"
                )

        except json.JSONDecodeError as e:
            logger.error(f"Error parsing taxonomy JSON file: {e}")
        except Exception as e:
            logger.error(f"Error loading taxonomy data: {e}")


db_manager = DatabaseManager()
