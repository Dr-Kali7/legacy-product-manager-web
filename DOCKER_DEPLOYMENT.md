# Docker Deployment Guide

This guide explains how to deploy the Product Manager Web Application using Docker.

## 🚀 Quick Start

### 1. Build and Run with Docker Compose

```bash
docker compose up -d --build
docker compose logs -f
```

### 2. Build and Run with Docker

```bash
# Build the image
docker build -t product-manager-web .

# Run the container
docker run -d \
  --name product-manager \
  -p 8000:8000 \
  -e SECRET_KEY=your-secret-key-min-32-chars \
  -e ENVIRONMENT=production \
  -e DEBUG=false \
  -v $(pwd)/logs:/app/logs \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/credentials:/app/credentials \
  product-manager-web
```

## 🔧 Environment Configuration

### Required Environment Variables

Create a `.env` file in the project root with the following variables:

```env
# Application Configuration
ENVIRONMENT=production
DEBUG=false
SECRET_KEY=your-super-secret-production-key-min-32-characters
ACCESS_TOKEN_EXPIRE_MINUTES=30
LOG_LEVEL=INFO

# Firebase Configuration (Required)
FIREBASE_CREDENTIALS_PATH=credentials/firebase-adminsdk.json
FIREBASE_STORAGE_BUCKET=brand-images-bucket
FIREBASE_PRODUCT_IMAGES_BUCKET=product-images-bucket
FIREBASE_COLLECTION_NAME=product_beta
FIREBASE_BRANDS_COLLECTION=brands
FIREBASE_CHANNELS_COLLECTION=channels

# Database
DATABASE_PATH=data/product_manager.db

# Logging
LOG_DIR=logs

# AI Integration (Optional)
DEEPSEEK_API_KEY=your-deepseek-api-key
OPENAI_API_KEY=your-openai-api-key
```

### Volume Mounts

For persistent data, mount these volumes:

- `/app/logs` - Application logs
- `/app/data` - SQLite database file
- `/app/credentials` - Firebase credentials

### Logs
Logs are stored in the `/app/logs` directory and can be accessed via:
```bash
# View logs
docker-compose logs -f product-manager

# Or if running with docker run
docker logs -f product-manager

# View log files
docker exec product-manager tail -f /app/logs/product_manager_$(date +%Y%m%d).log
```

### Container Status
```bash
# Check container status
docker-compose ps

# Check health status
docker inspect product-manager-web --format='{{.State.Health.Status}}'

# Check application health endpoint
curl http://localhost:8000/health
```

## 🔄 Updates and Maintenance

### Updating the Application
```bash
# Pull latest changes
git pull origin main

# Rebuild and restart
docker-compose down
docker-compose up -d --build
```

### Database Backups
The application uses SQLite by default. To backup:
```bash
# Copy the database file
docker cp product-manager-web:/app/data/product_manager.db ./backup-$(date +%Y%m%d).db

# Or if using volume mount
cp data/product_manager.db backup-$(date +%Y%m%d).db
```

### Credentials Management
Ensure Firebase credentials are properly mounted:
```bash
# Verify credentials are accessible
docker exec product-manager ls -la /app/credentials/

# Check Firebase configuration
docker exec product-manager python -c "from config.settings import settings; print(settings.FIREBASE_CREDENTIALS_PATH)"
```

## 🐛 Troubleshooting

### Container won't start
```bash
# Check logs
docker-compose logs product-manager

# Verify environment variables
docker exec product-manager env | grep -E 'SECRET_KEY|ENVIRONMENT|FIREBASE'

# Check configuration validation
docker exec product-manager python -c "from config.settings import settings; settings.validate()"
```

### Database issues
```bash
# Check database file permissions
docker exec product-manager ls -la /app/data/

# Verify database path
docker exec product-manager python -c "from config.settings import settings; print(settings.get_database_path())"
```

### Firebase connection issues
```bash
# Verify credentials file exists
docker exec product-manager test -f /app/credentials/firebase-adminsdk.json && echo "OK" || echo "Missing"

# Check Firebase initialization
docker exec product-manager python -c "from api.firebase_manager import FirebaseManager; fb = FirebaseManager(); print('Firebase initialized')"
```
