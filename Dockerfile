# ---------- Stage 1: Build React frontend ----------
FROM node:20-alpine AS frontend-builder
WORKDIR /fe

# Copy package manifests first for better caching
COPY frontend/package.json frontend/package-lock.json* ./

# Install deps (dev deps are needed to build)
RUN npm ci

# Copy source and build
COPY frontend/ .
# If you use CRA, this will produce 'build/'; if Vite, 'dist/'.
# We'll handle both with an ARG in the final stage.
RUN npm run build


# ---------- Stage 2: Build Python backend ----------
FROM python:3.11-slim AS py-builder
WORKDIR /app

# Build deps for any wheels
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ \
    && rm -rf /var/lib/apt/lists/*

# Install backend deps into venv
COPY backend/requirements.txt .
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt


# ---------- Stage 3: Runtime ----------
FROM python:3.11-slim

# Minimal runtime tools (curl for healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app" \
    ENVIRONMENT=production \
    DEBUG=false

# Create app user
RUN groupadd -r appuser -g 1001 && \
    useradd  -r -g appuser -u 1001 -d /app -s /bin/bash appuser

WORKDIR /app

# Bring in virtualenv from builder
COPY --from=py-builder /opt/venv /opt/venv

# Copy backend code (owned by appuser)
COPY --chown=appuser:appuser backend/ .

# Frontend: support CRA (build/) or Vite (dist/)
# Set which one you use at build time: --build-arg FRONTEND_BUILD_DIR=dist or build
ARG FRONTEND_BUILD_DIR=dist
# Copy ONLY the built static bundle into runtime image
COPY --from=frontend-builder --chown=appuser:appuser /fe/${FRONTEND_BUILD_DIR}/ /app/frontend/${FRONTEND_BUILD_DIR}/

# Create writable dirs used by the app (optional if you log to files or use data folder)
RUN mkdir -p /app/logs /app/credentials /app/data && \
    chown -R appuser:appuser /app && \
    chmod -R 755 /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/health/ || exit 1

LABEL maintainer="Product Manager Team" \
    org.opencontainers.image.title="Product Manager Web" \
    org.opencontainers.image.version="1.0.0"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
