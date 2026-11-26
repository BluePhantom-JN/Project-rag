#!/usr/bin/env bash
# =============================================================================
# EKIP Production Cluster Single-Command Bringup (Bash)
# =============================================================================
set -e

echo "=========================================================="
echo "   Enterprise Knowledge Intelligence Platform (EKIP)       "
echo "             Production Cluster Deployment                "
echo "=========================================================="

if [ ! -f ".env" ]; then
    echo "[WARNING] .env file not found. Copying .env.example..."
    cp .env.example .env
fi

echo "[1/3] Building and launching production microservices..."
docker compose -f infrastructure/docker/docker-compose.prod.yml up -d --build

echo "[2/3] Awaiting cluster health readiness..."
timeout=60
counter=0
until curl -s http://localhost:8000/api/v1/health | grep -q '"status":'; do
    sleep 2
    counter=$((counter + 2))
    if [ $counter -gt $timeout ]; then
        echo "[WARNING] Health check timeout reached. Inspecting container logs..."
        docker compose -f infrastructure/docker/docker-compose.prod.yml logs --tail=20
        break
    fi
done

echo "[3/3] Deployment complete!"
echo "  - Web Client & Proxy: http://localhost"
echo "  - API Docs:           http://localhost:8000/docs"
echo "  - Prometheus:         http://localhost:8000/metrics"
