"""
Database Initialization Script

This script initializes the SQLite database with required tables and default data.
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

from services.database import db_manager
from services.user_service import user_service
from utils.logging_config import get_logger, setup_logging


def initialize_database() -> bool:
    """Initialize the database with tables and default data."""
    setup_logging()
    logger = get_logger(__name__)

    try:
        logger.info("Starting database initialization...")

        db_manager.initialize_database()
        logger.info("Database tables created successfully")

        try:
            admin_user = user_service.create_default_super_admin()
            logger.info(f"Default super admin created: {admin_user.username}")
        except Exception as e:
            logger.warning(f"Could not create default super admin: {e}")

        if db_manager.check_database_exists():
            size = db_manager.get_database_size()
            logger.info(f"Database created successfully. Size: {size} bytes")
        else:
            logger.error("Database file was not created")
            return False

        logger.info("Database initialization completed successfully")
        return True

    except Exception as e:
        logger.error(f"Error during database initialization: {e}")
        return False


def main() -> None:
    """Main function to run the initialization script."""
    print("🚀 Initializing Product Manager Database...")

    if initialize_database():
        print("✅ Database initialized successfully!")
        print("\n📋 Default credentials:")
        print("   Username: superadmin")
        print("   Password: change-me")
        print("   Role: Super Admin")
        print("\n⚠️  Please change the default password after first login!")
    else:
        print("❌ Database initialization failed!")
        sys.exit(1)


if __name__ == "__main__":
    main()
