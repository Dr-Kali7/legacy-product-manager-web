"""
User Service - SQLite-based user management operations

This module provides user management functionality using SQLite database.
"""

import uuid
from datetime import UTC, datetime
from sqlite3 import IntegrityError
from typing import Any

from models.user import User, UserCreate, UserRole, UserUpdate
from services.database import db_manager
from utils.logging_config import get_logger

logger = get_logger(__name__)


class UserService:
    """Service class for user management operations."""

    def __init__(self) -> None:
        self.db_manager = db_manager

    def create_user(self, user_data: UserCreate) -> User:
        """Create a new user in the database."""
        try:
            user_id = str(uuid.uuid4())

            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                try:  # migration to new users table with google auth
                    cursor.execute(
                        """
                        INSERT INTO users (
                            id, email, username, full_name, role, is_active, 
                            created_at, updated_at, hashed_password
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                        (
                            user_id,
                            user_data.email,
                            user_data.username,
                            user_data.full_name,
                            user_data.role.value,
                            user_data.is_active,
                            datetime.now(UTC),
                            datetime.now(UTC),
                            "N/A",
                        ),
                    )
                except Exception:
                    cursor.execute(
                        """
                        INSERT INTO users (
                            id, email, username, full_name, role, is_active, 
                            created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                        (
                            user_id,
                            user_data.email,
                            user_data.username,
                            user_data.full_name,
                            user_data.role.value,
                            user_data.is_active,
                            datetime.now(UTC),
                            datetime.now(UTC),
                        ),
                    )
                conn.commit()

                logger.info(f"User created successfully: {user_id}")
                user = self.get_user_by_id(user_id)
                if not user:
                    raise Exception(f"User with ID {user_id} not found")
                return user

        except IntegrityError as e:
            if "UNIQUE constraint failed" in str(e):
                if "email" in str(e):
                    raise ValueError("User with this email already exists")
                elif "username" in str(e):
                    raise ValueError("User with this username already exists")
            raise ValueError("Database constraint violation")
        except Exception as e:
            logger.error(f"Error creating user: {e}")
            raise

    def get_user_by_id(self, user_id: str) -> User | None:
        """Get a user by ID."""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT * FROM users WHERE id = ?
                """,
                    (user_id,),
                )

                row = cursor.fetchone()
                if row:
                    return self._row_to_user(dict(row))
                return None

        except Exception as e:
            logger.error(f"Error getting user by ID {user_id}: {e}")
            raise

    def get_user_by_email(self, email: str) -> User | None:
        """Get a user by email."""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT * FROM users WHERE email = ?
                """,
                    (email,),
                )

                row = cursor.fetchone()
                if row:
                    return self._row_to_user(dict(row))
                return None

        except Exception as e:
            logger.error(f"Error getting user by email {email}: {e}")
            raise

    def get_user_by_username(self, username: str) -> User | None:
        """Get a user by username."""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT * FROM users WHERE username = ?
                """,
                    (username,),
                )

                row = cursor.fetchone()
                if row:
                    return self._row_to_user(dict(row))
                return None

        except Exception as e:
            logger.error(f"Error getting user by username {username}: {e}")
            raise

    def get_all_users(self, skip: int = 0, limit: int = 100) -> list[User]:
        """Get all users with pagination."""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT * FROM users 
                    ORDER BY created_at DESC 
                    LIMIT ? OFFSET ?
                """,
                    (limit, skip),
                )

                rows = cursor.fetchall()
                return [self._row_to_user(dict(row)) for row in rows]

        except Exception as e:
            logger.error(f"Error getting all users: {e}")
            raise

    def get_users_count(self) -> int:
        """Get total number of users."""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM users")
                return int(cursor.fetchone()[0])

        except Exception as e:
            logger.error(f"Error getting users count: {e}")
            raise

    def update_user(self, user_id: str, user_update: UserUpdate) -> User | None:
        """Update a user in the database."""
        try:
            existing_user = self.get_user_by_id(user_id)
            if not existing_user:
                return None

            update_fields = []
            update_values = []

            if user_update.email is not None:
                update_fields.append("email = ?")
                update_values.append(user_update.email)

            if user_update.username is not None:
                update_fields.append("username = ?")
                update_values.append(user_update.username)

            if user_update.full_name is not None:
                update_fields.append("full_name = ?")
                update_values.append(user_update.full_name)

            if user_update.role is not None:
                update_fields.append("role = ?")
                update_values.append(user_update.role.value)

            if user_update.is_active is not None:
                update_fields.append("is_active = ?")
                update_values.append(user_update.is_active)

            update_fields.append("updated_at = ?")
            update_values.append(datetime.now(UTC))

            if update_fields:
                update_values.append(user_id)

                with self.db_manager.get_connection() as conn:
                    cursor = conn.cursor()
                    query = f"""
                        UPDATE users 
                        SET {", ".join(update_fields)}
                        WHERE id = ?
                    """
                    cursor.execute(query, update_values)
                    conn.commit()

                    logger.info(f"User updated successfully: {user_id}")
                    return self.get_user_by_id(user_id)

            return existing_user

        except IntegrityError as e:
            if "UNIQUE constraint failed" in str(e):
                if "email" in str(e):
                    raise ValueError("User with this email already exists")
                elif "username" in str(e):
                    raise ValueError("User with this username already exists")
            raise ValueError("Database constraint violation")
        except Exception as e:
            logger.error(f"Error updating user {user_id}: {e}")
            raise

    def delete_user(self, user_id: str) -> bool:
        """Delete a user from the database."""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
                conn.commit()

                deleted = cursor.rowcount > 0
                if deleted:
                    logger.info(f"User deleted successfully: {user_id}")
                return deleted

        except Exception as e:
            logger.error(f"Error deleting user {user_id}: {e}")
            raise

    def update_last_login(self, user_id: str) -> bool:
        """Update user's last login timestamp."""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE users 
                    SET last_login = ? 
                    WHERE id = ?
                """,
                    (datetime.now(UTC), user_id),
                )
                conn.commit()
                return cursor.rowcount > 0

        except Exception as e:
            logger.error(f"Error updating last login for user {user_id}: {e}")
            return False

    def authenticate_user(self, username: str, email: str | None = None) -> User | None:
        """Authenticate a user with username or email."""
        user = self.get_user_by_username(username)
        if not user and email is not None:
            user_by_email = self.get_user_by_email(email)
            if user_by_email:
                user = user_by_email
        if not user:
            return None
        self.update_last_login(user.id)
        return user

    def search_users(self, query: str, skip: int = 0, limit: int = 100) -> list[User]:
        """Search users by email, username, or full name."""
        try:
            search_pattern = f"%{query}%"

            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT * FROM users 
                    WHERE email LIKE ? OR username LIKE ? OR full_name LIKE ?
                    ORDER BY created_at DESC 
                    LIMIT ? OFFSET ?
                """,
                    (search_pattern, search_pattern, search_pattern, limit, skip),
                )

                rows = cursor.fetchall()
                return [self._row_to_user(dict(row)) for row in rows]

        except Exception as e:
            logger.error(f"Error searching users: {e}")
            raise

    def get_users_by_role(self, role: UserRole, skip: int = 0, limit: int = 100) -> list[User]:
        """Get users by role."""
        try:
            with self.db_manager.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT * FROM users 
                    WHERE role = ?
                    ORDER BY created_at DESC 
                    LIMIT ? OFFSET ?
                """,
                    (role.value, limit, skip),
                )

                rows = cursor.fetchall()
                return [self._row_to_user(dict(row)) for row in rows]

        except Exception as e:
            logger.error(f"Error getting users by role {role}: {e}")
            raise

    def _row_to_user(self, row: dict[str, Any]) -> User:
        """Convert database row to User model."""

        def parse_datetime(value: Any) -> datetime | None:
            """Parse datetime value, handling both string and datetime objects."""
            if value is None:
                return None
            if isinstance(value, datetime):
                return value
            if isinstance(value, str):
                return datetime.fromisoformat(value)
            return None

        return User(
            id=row["id"],
            email=row["email"],
            username=row["username"],
            full_name=row["full_name"],
            role=UserRole(row["role"]),
            is_active=bool(row["is_active"]),
            created_at=parse_datetime(row["created_at"]),
            updated_at=parse_datetime(row["updated_at"]),
            last_login=parse_datetime(row["last_login"]),
        )

    def create_default_super_admin(self) -> User:
        """Create default super admin user if it doesn't exist."""
        try:
            existing_admin = self.get_user_by_email("admin@example.com")
            if existing_admin:
                logger.info("Default super admin already exists")
                return existing_admin

            default_admin = UserCreate(
                email="admin@example.com",
                username="admin",
                full_name="Super Administrator",
                role=UserRole.SUPER_ADMIN,
                is_active=True,
            )

            admin_user = self.create_user(default_admin)
            logger.info("Default super admin created successfully")
            return admin_user

        except Exception as e:
            logger.error(f"Error creating default super admin: {e}")
            raise


user_service = UserService()
