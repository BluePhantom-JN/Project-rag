# =============================================================================
# Embedding Worker Dockerfile
# Runs: workers/embedding_worker/main.py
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

COPY app/ ./app/
COPY workers/embedding_worker/ ./workers/embedding_worker/

RUN chown -R ekip:ekip /app
USER ekip

CMD ["python", "-m", "workers.embedding_worker.main"]
