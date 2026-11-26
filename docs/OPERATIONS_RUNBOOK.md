# EKIP Operations & Runbook Guide

## 1. Production Architecture Overview

The **Enterprise Knowledge Intelligence Platform (EKIP)** runs as a containerized micro-service cluster behind an Nginx reverse proxy.

### System Dependencies:
- **FastAPI Backend (4 workers):** Stateless application processes handling REST and SSE streams.
- **MongoDB Replica Set (v7.0):** Document metadata, users, chat histories, evaluation benchmarks, and audit logs.
- **Qdrant Vector Engine (v1.12+):** HNSW dense vector index and sparse inverted index.
- **Redis (v7.2+):** Sliding window rate limiting, token rotation blacklists, and caching.
- **MinIO / AWS S3:** Raw document storage and intermediate parsed asset storage.
- **Apache Kafka + Zookeeper:** Asynchronous document ingestion event streaming.
- **Prometheus & OpenTelemetry:** Real-time metrics collection and distributed span tracing.

---

## 2. Health Monitoring & Alerting

### Health Endpoint
`GET /api/v1/health`
Checks active socket connectivity and latency to MongoDB, Redis, Qdrant, MinIO, and Kafka.

### Prometheus Metric Targets (`/metrics`)
- `rag_query_duration_seconds`: Overall RAG query latency.
- `rag_retrieval_duration_seconds`: Search and reranking latency.
- `rag_generation_duration_seconds`: LLM first-token and total generation latency.
- `rag_tokens_total`: Token consumption counters broken down by model and organization.
- `rag_eval_metric_score`: Real-time RAG Triad scores (Faithfulness, Relevance).

### Recommended Prometheus Alert Rules
```yaml
groups:
  - name: ekip_alerts
    rules:
      - alert: RAGHighLatency
        expr: histogram_quantile(0.95, sum(rate(rag_query_duration_seconds_bucket[5m])) by (le)) > 4.0
        for: 2m
        labels:
          severity: warning
        annotations:
          summary: "95th percentile RAG query latency exceeds 4 seconds"

      - alert: RAGLowFaithfulness
        expr: avg_over_time(rag_eval_metric_score{metric="faithfulness"}[15m]) < 0.70
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "Average faithfulness evaluation dropped below 70%"

      - alert: RedisRateLimitSpike
        expr: sum(rate(http_requests_total{status="429"}[5m])) > 20
        for: 1m
        labels:
          severity: warning
        annotations:
          summary: "Elevated 429 RateLimit rejections detected"
```

---

## 3. Database Maintenance & Backup Procedures

### 3.1 MongoDB Backups & Restores
Execute automated daily backups using `mongodump`:

```bash
# Backup all databases with gzip compression
docker exec ekip-mongodb mongodump --out /data/backup/$(date +%F) --gzip

# Restore backup snapshot
docker exec ekip-mongodb mongorestore --gzip /data/backup/2026-11-26
```

### 3.2 Qdrant Vector Storage Snapshots
Qdrant supports point-in-time collection snapshots:

```bash
# Create snapshot for specific knowledge base collection
curl -X POST "http://localhost:6333/collections/kb_kb12345/snapshots"

# Download snapshot
curl -O "http://localhost:6333/collections/kb_kb12345/snapshots/{snapshot_name}"
```

### 3.3 Redis Key Eviction
The rate limiter uses TTLs automatically. Verify maxmemory configuration:
```redis
CONFIG SET maxmemory 2gb
CONFIG SET maxmemory-policy volatile-lru
```

---

## 4. Disaster Recovery & Troubleshooting

### Problem: Document Ingestion Stalled
1. Check Kafka consumer group lag:
   ```bash
   kafka-consumer-groups.sh --bootstrap-server localhost:9092 --describe --group ekip-ingestion-workers
   ```
2. Verify worker pod logs:
   ```bash
   docker logs ekip-backend | grep "ingestion_worker"
   ```
3. Check dead-letter topic: `ekip-document-ingestion-dlq`.

### Problem: High Hallucination Rate Alert Triggered
1. Inspect recent evaluation runs via `GET /api/v1/evaluation/runs?limit=5`.
2. Check Self-RAG relevance grader threshold (`min_score` in `grader.py`).
3. Verify hybrid retrieval weights in the target Knowledge Base (`hybrid_dense_weight` vs `hybrid_sparse_weight`).
4. Re-run benchmark on sample test cases using `POST /api/v1/evaluation/benchmark`.
