# =============================================================================
# EKIP Backend — API Dockerfile
# =============================================================================
# Multi-stage build:
#   Stage 1 (builder): Install dependencies into a virtual environment
#   Stage 2 (runtime): Copy only the venv — no build tools in production image
#
# WHY multi-stage?
# build dependencies (gcc, python-dev) add ~200MB to the image and are
# a security surface.  The final runtime image contains only the venv,
# application code, and minimal system libraries.
# =============================================================================

# --- Stage 1: Builder --------------------------------------------------------
FROM python:3.11-slim AS builder

WORKDIR /build

# Install build dependencies for packages that compile C extensions
# (bcrypt, lxml, PyMuPDF)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    libffi-dev \
    libssl-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first — Docker layer caching means this layer is only
# rebuilt when requirements.txt changes, not on every code change
COPY requirements.txt .

# Install into an isolated virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# --- Stage 2: Runtime --------------------------------------------------------
FROM python:3.11-slim AS runtime

# Non-root user — principle of least privilege
# Running as root inside a container is a security risk:
# a container escape would give attackers root on the host
RUN groupadd --gid 1001 ekip \
    && useradd --uid 1001 --gid ekip --no-create-home ekip

WORKDIR /app

# Install only runtime system libraries (not build tools)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libssl3 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy application code
COPY app/ ./app/

# Change ownership to non-root user
RUN chown -R ekip:ekip /app
USER ekip

# Expose the API port
EXPOSE 8000

# Health check used by Docker Compose and Kubernetes readiness probes
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/api/v1/health || exit 1

# Run uvicorn with:
#   --host 0.0.0.0        — listen on all interfaces (not just localhost)
#   --workers 1           — single worker (scaling via K8s replicas, not forking)
#   --no-access-log       — access logging handled by our TimingMiddleware
CMD ["uvicorn", "app.main:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--workers", "1", \
     "--no-access-log"]
