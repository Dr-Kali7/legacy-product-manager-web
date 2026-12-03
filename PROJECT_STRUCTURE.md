# Project Structure Documentation

## Overview

The Product Manager Web Application is a full-stack web application with a FastAPI backend and React.js frontend. The project follows a modular structure with clear separation of concerns and includes comprehensive error handling, validation, and configuration management.

## Directory Structure

```
product-manager-web/
├── backend/                    # FastAPI backend application
│   ├── api/                   # API route modules
│   │   ├── __init__.py
│   │   ├── ai_service.py      # AI service for product descriptions
│   │   ├── auth.py           # Authentication endpoints
│   │   ├── brands.py         # Brand management endpoints
│   │   ├── channels.py       # Channel management endpoints
│   │   ├── channels_service.py # Channel service layer
│   │   ├── config.py         # Configuration endpoints
│   │   ├── database.py       # SQLite database management
│   │   ├── firebase_config.py # Firebase configuration
│   │   ├── firebase_manager.py # Firebase connection management
│   │   ├── firebase_service.py # Firebase operations service
│   │   ├── products.py       # Product management endpoints
│   │   ├── settings.py       # User settings endpoints
│   │   ├── settings_service.py # Settings service layer
│   │   ├── user_service.py   # User service layer
│   │   └── users.py          # User management endpoints
│   ├── app/                  # Main application package
│   │   ├── __init__.py
│   │   └── main.py          # FastAPI application entry point
│   ├── auth/                 # Authentication utilities
│   │   ├── __init__.py
│   │   └── jwt.py           # JWT token handling
│   ├── config/               # Configuration management
│   │   ├── __init__.py
│   │   ├── constants.py     # Application constants
│   │   └── settings.py      # Environment-based settings
│   ├── credentials/          # Credential files (gitignored)
│   │   ├── cle_secrete.txt   # Secret key file
│   │   ├── credentials.yml   # Credentials configuration
│   │   ├── gcs-service-account.json # Google Cloud Storage key
│   │   └── firebase-adminsdk.json # Firebase admin key
│   ├── logs/                 # Application logs
│   │   └── product_manager_*.log # Daily log files
│   ├── models/               # Data models and schemas
│   │   ├── __init__.py
│   │   ├── brand.py         # Brand data models
│   │   ├── channel.py       # Channel data models
│   │   ├── product.py       # Product data models
│   │   ├── responses.py     # Standardized response models
│   │   └── user.py          # User data models
│   ├── scripts/              # Utility scripts
│   │   └── init_database.py # Database initialization script
│   ├── tests/                # Test suite
│   │   ├── __init__.py
│   │   ├── conftest.py      # Test configuration
│   │   ├── test_api_*.py    # API endpoint tests
│   │   ├── test_*.py        # Unit and integration tests
│   │   └── README.md        # Testing documentation
│   ├── utils/                # Utility modules
│   │   ├── __init__.py
│   │   ├── error_handlers.py # Global exception handlers
│   │   ├── exceptions.py    # Custom exception classes
│   │   ├── file_validation.py # File upload validation
│   │   ├── logging_config.py # Logging configuration
│   │   └── request_context.py # Request ID middleware
│   ├── data/                 # Data directory
│   │   └── product_manager.db # SQLite database file
│   ├── pytest.ini          # Pytest configuration
│   ├── start.py             # Startup script with error handling
│   ├── requirements.txt     # Python dependencies
│   ├── env.example          # Environment variables template
│   └── DATABASE_README.md   # Database documentation
├── frontend/                 # React frontend application
│   ├── src/                 # React source code
│   │   ├── components/      # React components
│   │   │   ├── common/     # Shared components
│   │   │   ├── products/  # Product components
│   │   │   └── modals/    # Modal components
│   │   ├── contexts/       # React Context providers
│   │   ├── hooks/          # Custom React hooks
│   │   ├── pages/          # Page components
│   │   ├── services/       # API services
│   │   ├── utils/          # Utility functions
│   │   ├── App.jsx         # Main app with routing
│   │   └── main.jsx        # Entry point
│   ├── css/                # Stylesheets
│   │   └── styles.css      # Custom styles
│   ├── dist/               # Production build (generated)
│   ├── package.json        # Node.js dependencies
│   └── vite.config.js      # Vite configuration
│   ├── pages/              # Old HTML pages (kept for reference)
│   └── js/                 # Old JavaScript files (kept for reference)
├── README.md               # Comprehensive project documentation
├── QUICKSTART.md           # Quick start guide
├── PROJECT_STRUCTURE.md    # This file
├── Dockerfile              # Docker container configuration
└── docker-compose.yml      # Docker Compose configuration
```

## Import Structure

### Backend Imports

The backend uses relative imports from the root of the backend directory:

```python
# In main.py
from api import auth, products, users, config, settings, brands, channels
from utils.logging_config import setup_logging, get_logger
from utils.error_handlers import (
    product_manager_exception_handler,
    http_exception_handler,
    validation_exception_handler,
    generic_exception_handler,
)
from config.settings import settings as app_settings

# In API modules
from models.user import User, UserCreate, UserLogin, Token
from models.responses import MessageResponse, ErrorResponse
from auth.jwt import create_access_token, get_password_hash, verify_password
from utils.logging_config import get_logger
from utils.file_validation import validate_base64_image, validate_sku
from utils.exceptions import NotFoundError, ValidationError
from config.constants import MAX_FILE_SIZE_BYTES, MAX_PRODUCTS_PER_PAGE
```

### Frontend Imports

The React frontend uses ES6 modules and React imports:

```javascript
// In React components
import React from 'react'
import { useAuth } from '../contexts/AuthContext'
import { useSettings } from '../contexts/SettingsContext'
import apiClient from '../services/api'
```

## Key Components

### Backend Components

1. **API Routes** (`backend/api/`)
   - `auth.py`: Authentication endpoints (login, user info)
   - `products.py`: Product CRUD operations with AI enhancement
   - `users.py`: User management (admin only)
   - `brands.py`: Brand management endpoints
   - `channels.py`: Channel management endpoints
   - `config.py`: Application configuration
   - `settings.py`: User settings and preferences endpoints

2. **Services** (`backend/api/`)
   - `ai_service.py`: AI-powered product description enhancement using DeepSeek/OpenAI API
   - `user_service.py`: SQLite-based user management operations
   - `settings_service.py`: User settings and preferences management
   - `firebase_service.py`: Firebase operations (Firestore, Storage)
   - `channels_service.py`: Channel-related service operations
   - `database.py`: SQLite database connection and management

3. **Firebase Integration** (`backend/api/`)
   - `firebase_config.py`: Firebase configuration management
   - `firebase_manager.py`: Firebase connection and initialization with multi-bucket support

4. **Authentication** (`backend/auth/`)
   - `jwt.py`: JWT token creation, validation, password hashing, and role-based dependencies

5. **Models** (`backend/models/`)
   - `product.py`: Product data schemas, validation, and request/response models
   - `user.py`: User data schemas and validation
   - `brand.py`: Brand data models
   - `channel.py`: Channel data models
   - `responses.py`: Standardized API response models

6. **Configuration** (`backend/config/`)
   - `settings.py`: Environment-based settings with validation
   - `constants.py`: Application-wide constants (file sizes, limits, thresholds)

7. **Utilities** (`backend/utils/`)
   - `logging_config.py`: Structured logging setup with request context
   - `error_handlers.py`: Global exception handlers for consistent error responses
   - `exceptions.py`: Custom exception classes
   - `file_validation.py`: File upload validation (base64, images, SKU, URLs)
   - `request_context.py`: Request ID middleware for tracing

8. **Database** (`backend/`)
   - `data/product_manager.db`: SQLite database file
   - `scripts/init_database.py`: Database initialization script

### Frontend Components (React)

1. **Context Providers** (`frontend/src/contexts/`)
   - `AppContext.jsx`: Global app state and utilities
   - `AuthContext.jsx`: Authentication state and Google OAuth
   - `SettingsContext.jsx`: User settings and preferences management

2. **Custom Hooks** (`frontend/src/hooks/`)
   - `useApi.js`: API call wrapper with loading/error states
   - `useProducts.js`: Product management logic
   - `useUsers.js`: User management logic
   - `useBrands.js`: Brand management logic
   - `useChannels.js`: Channel management logic

3. **Page Components** (`frontend/src/pages/`)
   - `Login.jsx`: Google OAuth login
   - `Dashboard.jsx`: Statistics and overview
   - `Products.jsx`: Product management with advanced features
   - `Users.jsx`: User management (admin only)
   - `Brands.jsx`: Brand management
   - `Channels.jsx`: Channel management
   - `Profile.jsx`: User profile editing
   - `Settings.jsx`: User preferences (theme, language, items per page)

4. **API Service** (`frontend/src/services/api.js`)
   - HTTP request handling
   - Authentication token management
   - Error handling
   - All API endpoints

5. **Common Components** (`frontend/src/components/common/`)
   - `Navbar.jsx`: Navigation bar
   - `ToastContainer.jsx`: Toast notifications
   - `LoadingScreen.jsx`: Global loading indicator
   - `ProtectedRoute.jsx`: Route protection
   - `AdminRoute.jsx`: Admin-only routes

## Data Flow

1. **Authentication Flow**:
   - User submits login credentials
   - Backend validates against SQLite database
   - JWT token is generated and returned
   - Frontend stores token and updates UI
   - Token is included in subsequent API requests

2. **Product Management Flow**:
   - Frontend requests products with filters/pagination
   - Backend processes request using Firebase/SQLite
   - Frontend renders products table
   - CRUD operations update both frontend and backend
   - AI enhancement available for product descriptions

3. **User Management Flow**:
   - Admin users can create, read, update, delete users
   - User data is stored in SQLite database
   - Role-based access control enforced
   - User statistics and analytics available

4. **Settings Management Flow**:
   - User preferences: theme (light/dark/auto), language, items per page
   - Settings synchronized with backend and persisted across sessions
   - Settings automatically reloaded after login
   - Profile management with user information

5. **Firebase Integration Flow**:
   - File uploads handled through Google Cloud Storage
   - Multi-bucket support (default bucket + product images bucket)
   - Firestore used for additional data storage
   - Firebase Admin SDK for authentication

6. **Error Handling Flow**:
   - Custom exceptions raised with structured error information
   - Global exception handlers catch and format errors consistently
   - Request IDs added for tracing
   - Environment-aware error detail visibility

7. **API Communication**:
   - All API calls go through the `ApiClient` class
   - Authentication headers are automatically added
   - Error handling is centralized
   - Responses are standardized using Pydantic models

## Configuration

### Environment Variables

Key environment variables (see `backend/env.example`):

- `ENVIRONMENT`: Application environment (development/staging/production)
- `DEBUG`: Backend debug mode flag (for development)
- `SECRET_KEY`: JWT signing key (minimum 32 characters)
- `ACCESS_TOKEN_EXPIRE_MINUTES`: Token expiration time
- `LOG_LEVEL`: Logging verbosity (DEBUG/INFO/WARNING/ERROR/CRITICAL)
- `DEEPSEEK_API_KEY`: API key for AI service (DeepSeek, optional)
- `OPENAI_API_KEY`: API key for OpenAI service (optional)
- `FIREBASE_CREDENTIALS_PATH`: Path to Firebase service account key
- `FIREBASE_STORAGE_BUCKET`: Default Firebase Storage bucket
- `FIREBASE_PRODUCT_IMAGES_BUCKET`: Product images bucket
- `FIREBASE_COLLECTION_NAME`: Firestore collection name
- `DATABASE_PATH`: SQLite database file path
- `LOG_DIR`: Log directory path

### Database Configuration

The application uses SQLite for:
- User management and authentication
- Application settings and preferences
- Session management

### Firebase Integration

The application integrates with Firebase for:
- File storage (Google Cloud Storage) with multi-bucket support
- Firestore database for products, brands, and channels
- Firebase Admin SDK authentication

### AI Integration

The application includes AI features:
- DeepSeek API integration for product description enhancement
- OpenAI API support (optional)
- AI-powered content generation and translation

## Development Workflow

1. **Setup**: Use `python start.py` or manual setup
2. **Development**: Run with auto-reload using uvicorn
3. **Testing**: Use pytest for backend tests
4. **Deployment**: Use Docker or direct deployment

## Security Features

- JWT-based authentication
- Password hashing with bcrypt
- Role-based access control (Super Admin, Editor, Contributor, Viewer)
- CORS protection
- Input validation with Pydantic
- Secure file upload handling with validation
- Environment-aware error messages
- Request ID tracking for security auditing

## Performance Considerations

- SQLite database for persistent storage with proper indexing
- Firebase integration for scalable file storage with multi-bucket support
- Pagination for large datasets
- Streaming for very large datasets
- Debounced search input
- Optimized static file serving
- Docker multi-stage builds for production
- Connection pooling for database operations
- Caching strategies for frequently accessed data
- AI service integration with proper error handling and timeouts

## Recent Improvements

### Code Quality & Architecture
- ✅ Centralized configuration management (`config/settings.py`)
- ✅ Standardized error handling with custom exceptions
- ✅ Request ID middleware for request tracing
- ✅ Comprehensive type hints throughout codebase
- ✅ Complete docstring coverage
- ✅ Removed duplicate code and unused imports
- ✅ Thread-safe singleton patterns

### Security & Validation
- ✅ Input validation with Pydantic models
- ✅ File upload security (size limits, content validation, dimension checks)
- ✅ SKU and URL validation utilities
- ✅ Fixed authentication dependency logic
- ✅ Environment-aware error details

### API Improvements
- ✅ Standardized response formats using Pydantic models
- ✅ Consistent error responses with request IDs
- ✅ Multi-bucket support for Firebase Storage
- ✅ Streaming for large datasets (pagination improvements)
- ✅ Centralized constants for magic numbers
