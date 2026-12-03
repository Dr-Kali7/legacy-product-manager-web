
# Database Documentation

## Overview

The Product Manager Web Application uses SQLite as its primary database for persistent storage. This document provides comprehensive information about the database structure, operations, and management.

## Database Architecture

### Database File
- **Location**: `product_manager.db` (in backend root directory)
- **Type**: SQLite 3
- **Auto-initialization**: Database and tables are created automatically on first run

### Database Components

#### 1. Database Manager (`api/database.py`)
- Connection management with context managers
- Database initialization and table creation
- Connection pooling and error handling
- Datetime adapters for proper date handling

#### 2. User Service (`api/user_service.py`)
- Complete CRUD operations for users
- Authentication and authorization logic
- Password hashing and verification
- User search and filtering capabilities

#### 3. Database Initialization (`scripts/init_database.py`)
- Standalone script for database setup
- Table creation and default data insertion
- Development and testing utilities

## Database Schema

### Users Table

```sql
CREATE TABLE users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    username TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    hashed_password TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP
);
```

**Fields:**
- `id`: UUID primary key
- `email`: Unique email address
- `username`: Unique username
- `full_name`: User's full name
- `hashed_password`: Bcrypt hashed password
- `role`: User role (`super_admin`, `admin`, `user`)
- `is_active`: Account status
- `created_at`: Account creation timestamp
- `updated_at`: Last update timestamp
- `last_login`: Last login timestamp

### Settings Table

```sql
CREATE TABLE user_settings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    setting_key TEXT NOT NULL,
    setting_value TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE(user_id, setting_key)
);
```

**Fields:**
- `id`: Auto-increment primary key
- `user_id`: Foreign key to users table
- `setting_key`: Setting identifier
- `setting_value`: JSON-encoded setting value
- `created_at`: Setting creation timestamp
- `updated_at`: Last update timestamp

## Database Operations

### Connection Management

The database uses context managers for safe connection handling:

```python
from services.database import db_manager

# Using the database manager
with db_manager.get_connection() as conn:
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users")
    results = cursor.fetchall()
```

### User Operations

#### Create User
```python
from services.user_service import UserService

user_service = UserService()
user_data = UserCreate(
    email="user@example.com",
    username="user123",
    full_name="John Doe",
    password="secure_password"
)
user = user_service.create_user(user_data)
```

#### Authentication
```python
# Login verification
user = user_service.authenticate_user("user@example.com", "password")
if user:
    # User authenticated successfully
    pass
```

#### Search Users
```python
# Search with pagination
users = user_service.search_users(
    query="john",
    role="user",
    page=1,
    limit=10
)
```

## Default Data

### Super Admin User
On first initialization, a default super admin user is created:

- **Email**: `admin@example.com`
- **Username**: `admin`
- **Password**: `change-me`
- **Role**: `super_admin`
- **Full Name**: `System Administrator`

**⚠️ Security Note**: Change the default password in production!

## Database Management

### Manual Database Initialization

```bash
# Run the initialization script
cd backend
python scripts/init_database.py
```

### Database Backup

```bash
# Create backup
cp product_manager.db product_manager_backup_$(date +%Y%m%d_%H%M%S).db

# Restore from backup
cp product_manager_backup_20240101_120000.db product_manager.db
```

### Database Reset

```bash
# Remove database file (will be recreated on next startup)
rm product_manager.db
python start.py
```

## Performance Considerations

### Indexing
- Primary keys are automatically indexed
- Unique constraints create indexes
- Consider adding indexes for frequently queried fields

### Connection Pooling
- SQLite handles connection pooling internally
- Context managers ensure proper connection cleanup
- No manual connection pooling required

### Query Optimization
- Use parameterized queries to prevent SQL injection
- Limit result sets with pagination
- Use appropriate WHERE clauses for filtering

## Security Features

### Password Security
- Bcrypt hashing with salt
- Configurable hash rounds
- Password verification without storing plain text

### SQL Injection Prevention
- Parameterized queries only
- Input validation with Pydantic models
- No dynamic SQL construction

### Access Control
- Role-based permissions
- JWT token validation
- User session management

## Troubleshooting

### Common Issues

1. **Database Locked Error**
   - Ensure all connections are properly closed
   - Check for long-running transactions
   - Restart the application

2. **Migration Issues**
   - Delete database file and restart (development only)
   - Check table schema compatibility
   - Verify foreign key constraints

3. **Performance Issues**
   - Monitor query execution time
   - Add appropriate indexes
   - Use EXPLAIN QUERY PLAN for optimization

### Logging

Database operations are logged with the application logger:
- Connection events
- Query execution errors
- Authentication attempts
- User management operations

## Development vs Production

### Development
- Single SQLite file for simplicity
- Auto-initialization enabled
- Default admin user created
- Verbose logging enabled

### Production Considerations
- Regular database backups
- Monitor database size and performance
- Consider PostgreSQL for high-traffic applications
- Implement proper backup and recovery procedures

## API Integration

The database is fully integrated with the FastAPI application:

- **Authentication**: User login and JWT token generation
- **User Management**: Full CRUD operations via REST API
- **Settings**: User preferences and application configuration
- **Products**: Product data storage (Firebase/SQLite hybrid)

## Testing

Database functionality is covered by comprehensive tests:

```bash
# Run database tests
pytest tests/test_database.py
pytest tests/test_user_service.py
```

Test database is automatically created and cleaned up during testing.

## Recent Updates

### Database Location
The database file location is now configurable via `DATABASE_PATH` environment variable:
- **Default**: `data/product_manager.db` (in backend directory)
- **Configurable**: Set `DATABASE_PATH` in `.env` file

### Thread Safety
The database manager now uses thread-safe singleton pattern with proper locking mechanisms for concurrent access.

### Error Handling
Database operations now use custom exceptions for better error handling:
- `DatabaseError`: For database-related errors
- Proper error propagation to API layer
- Consistent error responses with request IDs
