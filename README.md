# Product Manager Web Application

A modern, full-stack web application for product management with authentication, real-time search, and a beautiful responsive interface.

## 🚀 Features

- **🔐 Secure Authentication**: JWT-based authentication with role-based access control
- **📦 Product Management**: Create, read, update, and delete products with rich metadata
- **🤖 AI-Powered Descriptions**: AI-enhanced product descriptions using DeepSeek API
- **🔍 Advanced Search**: Search products by title, brand, category, and price range
- **📊 Dashboard**: Real-time statistics and overview of your product inventory
- **👥 User Management**: Complete user administration system with role-based permissions
- **⚙️ Settings & Preferences**: User settings management and profile customization
- **📱 Responsive Design**: Modern UI built with Bootstrap 5, works on all devices
- **☁️ Cloud Storage**: Firebase integration for file storage and user management
- **🗄️ Persistent Database**: SQLite database for reliable data storage
- **🔒 Role-Based Access**: Multiple user roles (Super Admin, Editor, Contributor, Viewer) with different permissions
- **🛡️ Security**: Comprehensive input validation, secure file uploads, request tracing
- **📝 Standardized APIs**: Consistent response formats with proper error handling

## 🏗️ Architecture

- **Backend**: FastAPI (Python) with async/await support
- **Frontend**: React.js with React Router and Bootstrap 5
- **Authentication**: JWT tokens with role-based access control
- **Database**: SQLite for persistent data storage
- **AI Integration**: DeepSeek/OpenAI API for content enhancement
- **Storage**: Firebase Firestore + Google Cloud Storage (multi-bucket support)
- **Error Handling**: Centralized exception handling with request tracing
- **Configuration**: Environment-based settings with validation
- **Styling**: Bootstrap 5 + Custom CSS
- **Build Tool**: Vite for fast development and optimized production builds

## 📋 Prerequisites

- Python 3.8+
- Node.js (optional, for development)
- DeepSeek and OpenAI API key (for AI features)
- Firebase project (for cloud features)
- Google Cloud Storage bucket (for file uploads)

## 🚀 Quick Start

### 1. Clone the Repository

```bash
git clone <repository-url>
cd product-manager-web
```

### 2. Backend Setup

```bash
# Navigate to backend directory
cd backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy environment file
cp env.example .env

# Edit .env file with your configuration
# (See Configuration section below)

# Run the application
python -m app.main
# Or use the startup script:
python start.py
```

### 3. Frontend Setup

The frontend is built with React and served by the FastAPI backend. For development:

```bash
# Navigate to frontend directory
cd frontend

# Install dependencies
npm install

# Start development server (optional, for hot reload)
npm run dev
```

For production, the frontend is built and served by the backend automatically. Simply open your browser and navigate to:

```
http://localhost:8000
```

## ⚙️ Configuration

### Environment Variables

Create a `.env` file in the `backend` directory with the following variables:

```env
# Application Configuration
ENVIRONMENT=development
DEBUG=true

# Security (Required - minimum 32 characters)
SECRET_KEY=your-super-secret-key-change-in-production-min-32-chars
ACCESS_TOKEN_EXPIRE_MINUTES=30

# AI Integration (Optional)
DEEPSEEK_API_KEY=your-deepseek-api-key
OPENAI_API_KEY=your-openai-api-key

# Firebase Configuration
FIREBASE_CREDENTIALS_PATH=credentials/firebase-adminsdk.json
FIREBASE_STORAGE_BUCKET=brand-images-bucket
FIREBASE_PRODUCT_IMAGES_BUCKET=product-images-bucket
FIREBASE_COLLECTION_NAME=product_beta
FIREBASE_BRANDS_COLLECTION=brands
FIREBASE_CHANNELS_COLLECTION=channels

# Database
DATABASE_PATH=data/product_manager.db

# Logging
LOG_LEVEL=INFO
LOG_DIR=logs
```

### Firebase Setup

1. Create a Firebase project at [Firebase Console](https://console.firebase.google.com/)
2. Enable Authentication and Firestore Database
3. Create a service account and download the JSON key file
4. Place the key file in the `credentials` directory
5. Update the Firebase configuration in your `.env` file

### AI Setup (Optional)

1. Sign up for a DeepSeek API account at [DeepSeek](https://platform.deepseek.com/)
2. Generate an API key
3. Add the API key to your `.env` file as `DEEPSEEK_API_KEY`
4. The AI service will automatically enhance product descriptions when available

## 📁 Project Structure

```
product-manager-web/
├── backend/                 # FastAPI backend
│   ├── api/                # API routes
│   ├── app/                # Main application
│   ├── auth/               # Authentication logic
│   ├── config/             # Configuration management
│   ├── models/             # Data models
│   ├── utils/              # Utilities (error handling, validation, logging)
│   ├── requirements.txt    # Python dependencies (pinned versions)
│   └── env.example         # Environment template
├── frontend/               # React frontend
│   ├── src/               # React source code
│   │   ├── components/    # React components
│   │   ├── contexts/     # React Context providers
│   │   ├── hooks/        # Custom React hooks
│   │   ├── pages/         # Page components
│   │   ├── services/     # API services
│   │   └── utils/        # Utility functions
│   ├── css/              # Stylesheets
│   ├── dist/             # Production build (generated)
│   └── package.json      # Node.js dependencies
└── credentials/           # Credential files (gitignored)
```

## 🔧 Development

### Running in Development Mode

```bash
# Backend with auto-reload
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Or using the built-in runner
python -m app.main

# Or use the startup script
python start.py
```

### API Documentation

Once the server is running, you can access:

- **Interactive API Docs**: http://localhost:8000/docs
- **ReDoc Documentation**: http://localhost:8000/redoc
- **Health Check**: http://localhost:8000/health

### Testing

```bash
# Run tests
cd backend
pytest

# Run with coverage
pytest --cov=app
```

## 🚀 Deployment

### Production Deployment

1. **Environment Setup**:
   ```bash
   ENVIRONMENT=production
   DEBUG=false
   SECRET_KEY=your-production-secret-key-min-32-chars
   ```

2. **Using Gunicorn**:
   ```bash
   pip install gunicorn
   gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker
   ```

3. **Using Docker**:
   ```bash
   # Build and run with Docker
   docker build -t product-manager .
   docker run -p 8000:8000 product-manager
   
   # Or use Docker Compose
   docker-compose up -d
   ```

### Environment Variables for Production

- Set `ENVIRONMENT=production`
- Use a strong `SECRET_KEY` (minimum 32 characters)
- Configure proper CORS origins
- Set up proper logging
- Use production Firebase project
- Configure all required Firebase buckets

## 🔒 Security Features

- JWT token-based authentication
- Password hashing with bcrypt
- Role-based access control (Super Admin, Editor, Contributor, Viewer)
- CORS protection
- Input validation with Pydantic
- Secure file upload handling (size limits, content validation, dimension checks)
- Request ID tracking for security auditing
- Environment-aware error messages
- SQL injection prevention with parameterized queries
- File upload validation (base64, image types, dimensions)

## 📊 API Endpoints

### Authentication
- `POST /api/auth/login` - User login
- `GET /api/auth/me` - Get current user info

### Products
- `GET /api/products/` - List products (with pagination/filtering)
- `POST /api/products/` - Create new product
- `GET /api/products/{sku}` - Get product details
- `PUT /api/products/{sku}` - Update product
- `DELETE /api/products/{sku}` - Delete product
- `POST /api/products/{sku}/enhance` - AI enhance product description
- `POST /api/products/{sku}/translate` - Translate product
- `POST /api/products/{sku}/images/primary/upload/` - Upload primary image
- `POST /api/products/{sku}/images/gallery/upload/` - Upload gallery images
- `DELETE /api/products/{sku}/images/` - Delete product images

### Brands
- `GET /api/brands/` - List brands
- `POST /api/brands/` - Create brand
- `GET /api/brands/{brand_id}` - Get brand details
- `PUT /api/brands/{brand_id}` - Update brand
- `DELETE /api/brands/{brand_id}` - Delete brand

### Channels
- `GET /api/channels/` - List channels
- `POST /api/channels/` - Create channel
- `GET /api/channels/{channel_id}` - Get channel details
- `PUT /api/channels/{channel_id}` - Update channel
- `DELETE /api/channels/{channel_id}` - Delete channel

### Users
- `GET /api/users/` - List users (admin only)
- `POST /api/users/` - Create user (admin only)
- `GET /api/users/{id}` - Get user details (admin only)
- `PUT /api/users/{id}` - Update user (admin only)
- `DELETE /api/users/{id}` - Delete user (admin only)
- `GET /api/users/stats` - Get user statistics (admin only)

### Settings
- `GET /api/settings/` - Get user settings
- `PUT /api/settings/` - Update user settings
- `GET /api/settings/preferences` - Get user preferences
- `PUT /api/settings/preferences` - Update user preferences
- `POST /api/settings/language` - Change application language

### Configuration
- `GET /api/config/` - Get application configuration

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## 📝 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🆘 Support

If you encounter any issues:

1. Check the [Issues](https://github.com/your-repo/issues) page
2. Create a new issue with detailed information
3. Include your environment details and error logs

## 🔄 Changelog

### v3.1.0 (Latest)
- **Code Quality Improvements**: Comprehensive code cleanup and refactoring
- **Multi-Bucket Support**: Firebase Storage now supports multiple buckets (default + product images)
- **Standardized Error Handling**: Custom exceptions with consistent error responses and request IDs
- **Request Tracing**: Request ID middleware for better debugging and auditing
- **Configuration Management**: Centralized settings with environment validation
- **Type Safety**: Complete type hints coverage throughout codebase
- **Documentation**: Comprehensive docstrings following Google/PEP 257 style
- **Input Validation**: Enhanced file upload validation (size, content type, dimensions)
- **Response Standardization**: All API endpoints use standardized Pydantic response models
- **Performance**: Streaming for large datasets, improved pagination
- **Security**: Fixed authentication dependencies, environment-aware error details
- **Code Cleanup**: Removed duplicate code, unused imports, and magic numbers
- **Constants Management**: Centralized application constants for maintainability

### v3.0.0
- **Migrated frontend to React.js** - Modern React architecture with hooks and context
- **React Router** - Single Page Application (SPA) with client-side routing
- **Vite build system** - Fast development and optimized production builds
- **Improved state management** - React Context API for global state
- **Code splitting** - Lazy loading for better performance
- **Enhanced settings** - Simplified settings with theme, language, and items per page
- Added AI-powered product description enhancement
- Implemented comprehensive user management system
- Integrated SQLite database for persistent storage
- Enhanced Firebase integration
- Added profile management functionality
- Improved security and role-based access control

### v2.0.0
- Added AI-powered product description enhancement
- Implemented comprehensive user management system
- Added user settings and preferences
- Enhanced Firebase integration
- Added profile management functionality
- Improved security and role-based access control
- Added comprehensive testing suite
- Enhanced API documentation and endpoints

### v1.0.0
- Initial release
- Basic product management
- User authentication
- Dashboard with statistics
- Advanced search functionality

