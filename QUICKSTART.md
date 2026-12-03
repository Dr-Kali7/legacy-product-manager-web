# 🚀 Quick Start Guide

Get the Product Manager Web Application running in 5 minutes!

## Prerequisites

- Python 3.8+ installed
- Git installed
- A modern web browser

## Step 1: Clone and Setup

```bash
# Clone the repository
git clone <repository-url>
cd product-manager-web

# Navigate to backend
cd backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

## Step 2: Basic Configuration

```bash
# Copy environment template
cp env.example .env

# Edit .env file (minimal setup for development)
```

**Minimal `.env` file for development:**

```env
ENVIRONMENT=development
DEBUG=true
SECRET_KEY=dev-secret-key-change-in-production-min-32-characters-long
ACCESS_TOKEN_EXPIRE_MINUTES=30
LOG_LEVEL=INFO

# Firebase (required for file uploads)
FIREBASE_CREDENTIALS_PATH=credentials/firebase-adminsdk.json
FIREBASE_STORAGE_BUCKET=brand-images-bucket
FIREBASE_PRODUCT_IMAGES_BUCKET=product-images-bucket
FIREBASE_COLLECTION_NAME=product_beta

# Database
DATABASE_PATH=data/product_manager.db

# Optional: Add for AI features
# DEEPSEEK_API_KEY=your-deepseek-api-key
# OPENAI_API_KEY=your-openai-api-key
```

**⚠️ Important**: The `SECRET_KEY` must be at least 32 characters long!

## Step 3: Run the Application

```bash
# Start the server
python -m app.main
# Or use the startup script:
python start.py
```

## Step 4: Access the Application

Open your browser and go to: **http://localhost:8000**

### Default Login Credentials:
- **Email**: `admin@example.com`
- **Password**: `change-me`

## 🎯 What You Can Do Now

1. **Login** with the default admin credentials
2. **View Dashboard** with product statistics
3. **Add Products** using the "Add Product" button
4. **Upload Product Images** - Primary and gallery images with validation
5. **Enhance Product Descriptions** with AI (if API key is configured)
6. **Search Products** using the search functionality
7. **Edit/Delete Products** using the action buttons
8. **Manage Users** (admin only) - create, edit, delete users
9. **Manage Brands** - Create and manage product brands
10. **Manage Channels** - Create and manage sales channels
11. **Configure Settings** - customize your preferences
12. **Update Profile** - manage your account settings

## 📚 Next Steps

- **API Documentation**: Visit http://localhost:8000/docs
- **Full Configuration**: See README.md for Firebase setup
- **Production Deployment**: See README.md deployment section
- **Project Structure**: See PROJECT_STRUCTURE.md for detailed architecture

## 🆘 Troubleshooting

### Common Issues:

**Port already in use:**
```bash
# Use a different port
uvicorn app.main:app --port 8001
```

**Configuration validation errors:**
```bash
# Check that SECRET_KEY is at least 32 characters
# Verify Firebase credentials path exists
# Ensure all required environment variables are set
```

**SECRET_KEY too short:**
```bash
# Generate a secure key (32+ characters)
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

**Module not found errors:**
```bash
# Make sure virtual environment is activated
# Reinstall dependencies
pip install -r requirements.txt
```

**Permission errors:**
```bash
# On Linux/macOS, you might need:
chmod +x venv/bin/activate
```

## 🔧 Development Commands

```bash
# Run with auto-reload (development)
uvicorn app.main:app --reload

# Run tests
pytest

# Check API health
curl http://localhost:8000/health

# View logs
tail -f logs/product_manager_$(date +%Y%m%d).log
```

## 📱 Features Overview

- ✅ **Authentication** - Secure JWT-based login system with role-based access
- ✅ **Product Management** - Full CRUD operations with advanced features
- ✅ **Image Upload** - Secure file uploads with validation (size, type, dimensions)
- ✅ **AI Enhancement** - AI-powered product descriptions and translations
- ✅ **User Management** - Complete user administration with roles
- ✅ **Brand Management** - Create and manage product brands
- ✅ **Channel Management** - Create and manage sales channels
- ✅ **Settings & Preferences** - Theme, language, and display preferences
- ✅ **Search & Filter** - Advanced search and filtering capabilities
- ✅ **Dashboard** - Real-time statistics and overview
- ✅ **Database Storage** - Persistent SQLite database
- ✅ **Multi-Bucket Storage** - Firebase Storage with separate buckets for different file types
- ✅ **Error Handling** - Comprehensive error handling with request tracing
- ✅ **Responsive Design** - Modern React UI that works on all devices
- ✅ **API Documentation** - Interactive docs at /docs
- ✅ **React Frontend** - Modern single-page application

---

**Need help?** Check the full [README.md](README.md) for detailed documentation!

