# =============================================================================
# Document Worker Dockerfile
# Runs: workers/document_worker/main.py
# =============================================================================
FROM python:3.11-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ libffi-dev libssl-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# --- Runtime -----------------------------------------------------------------
FROM python:3.11-slim AS runtime

RUN groupadd --gid 1001 ekip \
    && useradd --uid 1001 --gid ekip --no-create-home ekip

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends libssl3 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy shared app code (infrastructure clients, core, shared utilities)
COPY app/ ./app/
# Copy the specific worker
COPY workers/document_worker/ ./workers/document_worker/

RUN chown -R ekip:ekip /app
USER ekip

CMD ["python", "-m", "workers.document_worker.main"]
