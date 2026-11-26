# EKIP API Reference Specification

## 1. Overview & Authentication Protocol

The **Enterprise Knowledge Intelligence Platform (EKIP)** REST and SSE APIs follow strict multi-tenant boundaries.

### Authentication & Tenant Headers
All protected API endpoints require:
1. `Authorization: Bearer <access_token>` — Cryptographically verified HS256 JWT containing the authenticated `user_id` and global role.
2. `X-Organization-ID: <org_id>` — Tenant organization identifier scoping all reads, writes, vector queries, and audit events.

```http
GET /api/v1/knowledge-bases HTTP/1.1
Host: api.ekip.enterprise.internal
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
X-Organization-ID: org_12345abc
Content-Type: application/json
```

---

## 2. Standard API Response Shapes

### 2.1 Success Response (`ApiResponse[T]`)
```json
{
  "success": true,
  "data": { ... },
  "error": null,
  "timestamp": "2026-11-26T03:30:00Z"
}
```

### 2.2 Error Response (`ApiErrorResponse`)
```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "RATE_LIMIT_EXCEEDED",
    "message": "Rate limit exceeded: maximum 60 requests per 60 seconds.",
    "status_code": 429,
    "details": {},
    "correlation_id": "req-9876543210"
  },
  "timestamp": "2026-11-26T03:30:00Z"
}
```

---

## 3. Endpoints Directory by Module

### 3.1 Authentication (`/api/v1/auth`)
| Method | Path | Summary | Permission Required |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | Register new user account | Public |
| `POST` | `/api/v1/auth/login` | Authenticate with email/password; returns JWT access + refresh pair | Public |
| `POST` | `/api/v1/auth/refresh` | Rotate refresh token and obtain fresh access token | Public |
| `POST` | `/api/v1/auth/logout` | Invalidate active refresh token | Authenticated |
| `GET` | `/api/v1/auth/me` | Return authenticated user profile and memberships | Authenticated |

### 3.2 Organizations (`/api/v1/organizations`)
| Method | Path | Summary | Permission Required |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/organizations` | Create tenant organization | Authenticated |
| `GET` | `/api/v1/organizations` | List organizations the user belongs to | Authenticated |
| `GET` | `/api/v1/organizations/{org_id}` | Get organization metadata | `VIEW_ORGANIZATION` |
| `POST` | `/api/v1/organizations/{org_id}/members` | Add user to organization with role | `MANAGE_MEMBERS` |
| `GET` | `/api/v1/organizations/{org_id}/members` | List organization members | `VIEW_MEMBERS` |

### 3.3 Knowledge Bases (`/api/v1/knowledge-bases`)
| Method | Path | Summary | Permission Required |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/knowledge-bases` | Create new knowledge base and Qdrant collection | `CREATE_KNOWLEDGE_BASE` |
| `GET` | `/api/v1/knowledge-bases` | List organization knowledge bases | `VIEW_KNOWLEDGE_BASE` |
| `GET` | `/api/v1/knowledge-bases/{kb_id}` | Get knowledge base details and tuning parameters | `VIEW_KNOWLEDGE_BASE` |
| `DELETE` | `/api/v1/knowledge-bases/{kb_id}` | Delete knowledge base and wipe vector index | `DELETE_KNOWLEDGE_BASE` |

### 3.4 Documents & Ingestion (`/api/v1/documents`)
| Method | Path | Summary | Permission Required |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/documents/upload` | Upload PDF, DOCX, TXT, CSV, or MD file (up to 50MB) | `UPLOAD_DOCUMENT` |
| `GET` | `/api/v1/documents` | List indexed documents for a knowledge base | `VIEW_DOCUMENT` |
| `GET` | `/api/v1/documents/{doc_id}` | Get document parsing status and chunk statistics | `VIEW_DOCUMENT` |
| `DELETE` | `/api/v1/documents/{doc_id}` | Soft-delete document and purge from vector search | `DELETE_DOCUMENT` |

### 3.5 Retrieval (`/api/v1/retrieval`)
| Method | Path | Summary | Permission Required |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/retrieval` | Execute hybrid search (Dense + BM25 + RRF) with reranking | `QUERY_KNOWLEDGE_BASE` |
| `POST` | `/api/v1/retrieval/playground` | Diagnostic query comparing Dense, Sparse, and Hybrid scores | `USE_RETRIEVAL_PLAYGROUND` |

### 3.6 Chat & Conversations (`/api/v1/chat`)
| Method | Path | Summary | Permission Required |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/chat/conversations` | Initialize conversation thread | `QUERY_KNOWLEDGE_BASE` |
| `GET` | `/api/v1/chat/conversations` | List conversation threads | `QUERY_KNOWLEDGE_BASE` |
| `GET` | `/api/v1/chat/conversations/{conv_id}` | Retrieve message history and provenance citations | `QUERY_KNOWLEDGE_BASE` |
| `DELETE` | `/api/v1/chat/conversations/{conv_id}` | Delete conversation thread | `QUERY_KNOWLEDGE_BASE` |
| `POST` | `/api/v1/chat/stream` | Stream grounded generation via Server-Sent Events | `QUERY_KNOWLEDGE_BASE` |
| `POST` | `/api/v1/chat/messages/{msg_id}/feedback`| Submit user rating and feedback on generated answer | `QUERY_KNOWLEDGE_BASE` |

### 3.7 Agentic RAG Extensions (`/api/v1/agents`)
| Method | Path | Summary | Permission Required |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/agents/route` | Classify user intent and determine agent routing | `QUERY_KNOWLEDGE_BASE` |
| `GET` | `/api/v1/agents/tools` | List registered enterprise agent tools | `QUERY_KNOWLEDGE_BASE` |
| `POST` | `/api/v1/agents/tools/{name}/execute` | Invoke enterprise agent tool (`document_stats`, etc.) | `QUERY_KNOWLEDGE_BASE` |
| `POST` | `/api/v1/agents/chat` | Agentic RAG chat with Self-RAG grading and CRAG self-correction | `QUERY_KNOWLEDGE_BASE` |

### 3.8 Evaluation & Quality (`/api/v1/evaluation`)
| Method | Path | Summary | Permission Required |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/evaluation/runs` | Launch RAG Triad quality benchmark across dataset | `RUN_EVALUATION` |
| `GET` | `/api/v1/evaluation/runs` | List evaluation benchmark run histories | `VIEW_EVALUATION` |
| `GET` | `/api/v1/evaluation/runs/{run_id}` | Get detailed evaluation scores and judge rationales | `VIEW_EVALUATION` |
| `POST` | `/api/v1/evaluation/benchmark` | Benchmark a single query/response/context on-the-fly | `RUN_EVALUATION` |

### 3.9 Security, Audit & Governance
| Method | Path | Summary | Permission Required |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/security/inspect` | Inspect text for prompt injection and PII | Authenticated |
| `GET` | `/api/v1/audit/logs` | Query compliance audit trail | `VIEW_AUDIT_LOGS` |
| `GET` | `/api/v1/governance/policies` | Get organization data retention policy | `VIEW_GOVERNANCE` |
| `PUT` | `/api/v1/governance/policies` | Update data retention and compliance policies | `MANAGE_GOVERNANCE` |
| `POST` | `/api/v1/governance/purge` | Execute retention purge of expired soft-deletes | `MANAGE_GOVERNANCE` |

---

## 4. Real-Time Server-Sent Events (SSE) Protocol

When calling `POST /api/v1/chat/stream` or `POST /api/v1/agents/chat` with `{"stream": true}`, the server streams real-time events over HTTP:

```http
HTTP/1.1 200 OK
Content-Type: text/event-stream
Cache-Control: no-cache
Connection: keep-alive
X-Accel-Buffering: no
```

### Event Lifecycle:
1. `routing_start`: Routing initiated with user query.
2. `routing_decision`: Intent classified (`intent`, `confidence`, `reasoning`).
3. `crag_start` / `crag_result`: Self-RAG grading outcomes and query reformulation status.
4. `token`: Chunks of streamed response text: `{"content": "..."}`.
5. `citations`: Verified sources list with page numbers, document names, and chunk IDs.
6. `metadata`: Total latency, chunk counts, token metrics.
7. `done`: Terminal event signaling completion of the stream.
