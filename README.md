# Enterprise Knowledge Intelligence Platform (EKIP)

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com)
[![Angular 19+](https://img.shields.io/badge/Angular-21.2+-DD0031.svg)](https://angular.dev)
[![Qdrant](https://img.shields.io/badge/Qdrant-Vector%20Search-red.svg)](https://qdrant.tech/)
[![Google Gemini](https://img.shields.io/badge/LLM-Gemini%202.0%20Flash-4285F4.svg)](https://ai.google.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Test Coverage](https://img.shields.io/badge/Coverage-80.47%25-brightgreen.svg)]()

**EKIP** is a production-grade, multi-tenant Retrieval-Augmented Generation (RAG) and Agentic intelligence platform built for modern enterprise document discovery, contextual question answering, and operational knowledge governance.

---

## Key Platform Capabilities

1. **Multi-Tenant Isolation & Hierarchical RBAC:**
   - 5-tier role hierarchy: `super_admin`, `org_admin`, `kb_admin`, `editor`, and `viewer`.
   - Strict tenant boundary enforcement via JWT claims, `X-Organization-ID` header validation, and scoped storage keys.
   - Refresh Token Rotation (RTR) with cryptographic reuse detection.

2. **Multi-Format Ingestion Pipeline:**
   - Asynchronous streaming parsers for PDF, DOCX, TXT, CSV, and Markdown.
   - Dual chunking engines: Fixed-size with overlap and Recursive Token Chunker.
   - Kafka event-driven ingestion pipeline with retry topics, dead-letter queues (DLQ), and MinIO object storage.

3. **Hybrid Vector & Lexical Retrieval with RRF:**
   - Dense vector embeddings via Google Gemini (`text-embedding-004`, 768 dimensions).
   - Lexical sparse embeddings using BM25 (`BM25SparseProvider`).
   - Unified reciprocal rank fusion (`rrf.py`, $k=60$) blending lexical keyword recall and semantic vector precision.
   - Second-stage cross-encoder reranking (`GeminiReranker`).

4. **Zero-Hallucination Generation & Strict Citation Provenance:**
   - Context window compilation with token budget constraints.
   - Real-time Server-Sent Events (SSE) token streaming from `gemini-2.0-flash`.
   - Provenance citation engine mapping claims directly to source chunk IDs, document metadata, page numbers, and preview snippets.

5. **Agentic RAG Extensions (Phase 10):**
   - **Adaptive Query Router:** Heuristic fast path for greetings/tools + structured JSON intent classification (`knowledge_retrieval`, `direct_conversation`, `summarization`, `tool_execution`).
   - **Self-RAG Document Relevance Grader:** Filters noisy chunks into `RELEVANT`, `AMBIGUOUS`, or `IRRELEVANT`.
   - **Corrective RAG (CRAG) Pipeline:** Automatically detects retrieval failure, reformulates queries, executes secondary search passes, and falls back to safe zero-hallucination notices.
   - **Enterprise Tools Framework:** Dynamic tool execution for knowledge base operational statistics and evaluation benchmark reporting.

6. **Automated Evaluation & Observability (Phase 9):**
   - Automated scoring of the **RAG Triad**: Faithfulness, Answer Relevance, Context Precision, Context Recall, Citation Fidelity, and Semantic Similarity.
   - Dual evaluators: LLM-as-a-Judge (`gemini-2.0-flash`) and deterministic rule-based evaluator.
   - Prometheus metrics endpoint (`/metrics`) and OpenTelemetry distributed tracing spans.

7. **Security, Governance & Threat Defense (Phase 11):**
   - **Prompt Injection & Jailbreak Guard:** Heuristic defense against system prompt overrides, DAN personas, and delimiter injections.
   - **PII & Sensitive Data Redactor:** Masks SSNs, credit cards (validated via **Luhn algorithm mod 10**), API keys, emails, phone numbers, and IP addresses.
   - **Redis Sliding-Window Rate Limiter:** High-precision token throttling per user/tenant.
   - **Structured Audit Logging:** MongoDB-backed audit trail for compliance and forensic analysis.
   - **Retention Policies & Automated Purging:** Deterministic data lifecycle and soft-delete cleanups.

8. **Enterprise Angular 19+ Client (Phase 8):**
   - Built on Angular 21.2 with Standalone Components and Angular Signals.
   - Reactive forms, dark mode UI theme, verified citation drawer, drag-and-drop file uploader, and diagnostic retrieval playground.
   - Lightweight bundle transfer size (85.91 kB) with 100% passing Vitest test suite.

---

## High-Level Architecture

```mermaid
flowchart TD
    Client["Angular 19+ Frontend SPA"] --> Nginx["Hardened Nginx Reverse Proxy\n(Rate Limiting, SSL, SSE Buffering Off)"]
    
    Nginx --> Gateway["FastAPI REST & SSE Gateway"]
    
    subgraph SecuritySubsystem ["Security & Governance Perimeter"]
        Gateway --> RateLimit["Redis Sliding-Window Rate Limiter"]
        RateLimit --> Guard["PromptInjectionGuard & PIIRedactor"]
        RateLimit --> Audit["AuditService (audit_events)"]
        RateLimit --> Gov["GovernanceService (Retention & Purge)"]
    end
    
    subgraph CoreRAG ["Agentic RAG Pipeline"]
        Guard --> Router["QueryRouter"]
        Router -->|Direct| DirectChat["Direct Gemini Generation"]
        Router -->|Tool| Tools["ToolRegistry (document_stats, eval_stats)"]
        Router -->|Retrieval| HybridSearch["Hybrid Retriever (Dense + BM25 + RRF + Reranker)"]
        
        HybridSearch --> SelfRAG["Self-RAG Relevance Grader"]
        SelfRAG --> CRAG["CRAG Pipeline (Query Reformulation & Fallback)"]
        CRAG --> Context["Token Budgeted ContextBuilder"]
        Context --> SSEStream["Grounded Gemini 2.0 Flash Streamer"]
        SSEStream --> Citations["Provenance Citation Resolver"]
    end
    
    subgraph DataTier ["Distributed Data Infrastructure"]
        HybridSearch --> Qdrant[("Qdrant Vector DB")]
        Gateway --> MongoDB[("MongoDB Replica Set")]
        RateLimit --> Redis[("Redis In-Memory Cache")]
        Gateway --> MinIO[("MinIO / AWS S3")]
        Gateway --> Kafka[("Apache Kafka Message Bus")]
    end
```

---

## Directory Layout

```
projects rag/
├── backend/
│   ├── app/
│   │   ├── api/v1/             # REST & SSE API Routers, Schemas, Dependencies
│   │   ├── core/               # Configuration, Security, Logging, Exceptions
│   │   ├── infrastructure/     # MongoDB, Redis, Qdrant, Kafka, S3, Observability
│   │   ├── modules/
│   │   │   ├── agents/         # QueryRouter, Self-RAG Grader, CRAG, ToolRegistry
│   │   │   ├── audit/          # Structured Audit Logging & Forensics
│   │   │   ├── authentication/ # JWT, Password Hashing, Refresh Token Rotation
│   │   │   ├── conversations/  # Chat History & Message Persistence
│   │   │   ├── documents/      # Ingestion & Chunk Repositories
│   │   │   ├── evaluation/     # RAG Triad Metrics & Evaluator Engines
│   │   │   ├── governance/     # Retention Policies & Automated Purging
│   │   │   ├── knowledge_bases/# Knowledge Base Domain & Service
│   │   │   ├── organizations/  # Multi-Tenant Organizations & Membership
│   │   │   ├── parsing/        # PDF, DOCX, TXT, CSV, MD Parsers & Chunkers
│   │   │   ├── rag/            # Orchestrator, ContextBuilder, Citations, Generator
│   │   │   ├── reranking/      # Cross-Encoder Gemini & Mock Rerankers
│   │   │   ├── retrieval/      # Dense, Sparse, and Hybrid RRF Search
│   │   │   └── security/       # Prompt Injection Guard & PII Redactor
│   │   └── main.py             # FastAPI App Factory & Middleware Pipeline
│   └── tests/                  # 221 Unit & Integration Tests (80.47% Coverage)
├── frontend/                   # Angular 19+ (21.2) Standalone SPA Client
├── infrastructure/
│   ├── docker/                 # Production Docker Compose, Nginx Config, Dockerfiles
│   ├── monitoring/             # Prometheus scrape configs & OpenTelemetry collectors
│   └── scripts/                # Database seeders, deployment & smoke test scripts
└── docs/                       # Complete API Reference, Runbooks, Developer Guide
```

---

## Quickstart & Local Development

### Prerequisites
- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (recommended for fast Python environment management)
- Node.js 20+ & npm
- Docker & Docker Compose

### 1. Clone & Configure Environment
```bash
git clone https://github.com/organization/ekip.git
cd ekip

# Create environment configuration
cp .env.example .env
# Edit .env and supply your GEMINI_API_KEY and JWT_SECRET_KEY
```

### 2. Launch Local Infrastructure with Docker Compose
```bash
docker compose -f infrastructure/docker/docker-compose.yml up -d
```
This spins up:
- MongoDB (`localhost:27017`)
- Redis (`localhost:6379`)
- Qdrant (`localhost:6333`)
- MinIO (`localhost:9000` / Console: `localhost:9001`)
- Kafka & Zookeeper (`localhost:9092`)
- Prometheus (`localhost:9090`)
- OpenTelemetry Collector (`localhost:4317`)

### 3. Run Backend API
```bash
cd backend
uv venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
uv pip install -r pyproject.toml

# Start the development server
uvicorn app.main:create_app --factory --reload --port 8000
```
Interactive OpenAPI documentation will be accessible at: `http://localhost:8000/api/v1/docs`

### 4. Run Angular Frontend
```bash
cd frontend
npm install
npm start
```
The Angular web application will launch at: `http://localhost:4200`

---

## Running Automated Tests

### Backend Test Suite (Pytest + Asyncio + Coverage)
```bash
cd backend
uv run pytest
```
Output:
```
================= 221 passed, 12 warnings in 92.62s =================
Required test coverage of 25% reached. Total coverage: 80.47%
```

### Frontend Test Suite (Vitest)
```bash
cd frontend
npm test -- --watch=false
```
Output:
```
Test Files  7 passed (7)
     Tests  23 passed (23)
```

---

## Production Deployment

To launch the fully-orchestrated production stack with hardened Nginx reverse proxy, multi-stage containers, non-root users, rate-limiting, and unbuffered SSE streaming:

```bash
docker compose -f infrastructure/docker/docker-compose.prod.yml up -d --build
```

---

## Documentation Index

- **[API Reference](docs/API_REFERENCE.md):** Complete specifications for all 11 API modules, SSE contracts, and RBAC permissions.
- **[Operations Runbook](docs/OPERATIONS_RUNBOOK.md):** High availability, disaster recovery, database backups, index tuning, and monitoring alert rules.
- **[Developer Guide](docs/DEVELOPER_GUIDE.md):** Coding conventions, pre-commit checks, architecture patterns, and contribution guide.

---

## License
MIT License. Built with ❤️ for enterprise-grade knowledge intelligence.
