"""
API v1 router — Phase 3 update: auth and organization routes added.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.routes import (
    agents,
    audit,
    auth,
    chat,
    documents,
    evaluation,
    governance,
    health,
    knowledge_bases,
    organizations,
    retrieval,
    security,
)

api_router = APIRouter()

# Health — no auth required
api_router.include_router(health.router, tags=["Health"])

# Authentication — public endpoints (register, login) + protected (me, logout)
api_router.include_router(auth.router, tags=["Authentication"])

# Organizations — requires authentication + membership
api_router.include_router(organizations.router, tags=["Organizations"])

# Knowledge Bases — requires authentication + org membership
api_router.include_router(knowledge_bases.router, tags=["Knowledge Bases"])

# Documents — requires authentication + org membership
api_router.include_router(documents.router, tags=["Documents"])

# Retrieval — requires authentication + org membership
api_router.include_router(retrieval.router, tags=["Retrieval"])

# Chat & Conversations — requires authentication + org membership
api_router.include_router(chat.router, tags=["Chat"])

# Evaluation & Observability — requires authentication + org membership
api_router.include_router(evaluation.router, tags=["Evaluation"])

# Agentic RAG Extensions — requires authentication + org membership
api_router.include_router(agents.router, tags=["Agents"])

# Security & Threat Defense — requires authentication + org membership
api_router.include_router(security.router, tags=["Security"])

# Audit Logging — requires authentication + org membership + permission
api_router.include_router(audit.router, tags=["Audit"])

# Governance & Retention Policies — requires authentication + org membership + permission
api_router.include_router(governance.router, tags=["Governance"])
# api_router.include_router(admin.router,            prefix="/admin",           tags=["Administration"])
