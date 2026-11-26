"""
Application-wide constants, enumerations, and permission definitions.

DESIGN DECISION: Why enums and not plain strings?
==================================================
Using Python Enum classes instead of raw strings prevents typos like
"supar_admin" silently passing through the system.  IDEs can autocomplete
enum values, and Python raises AttributeError immediately if you reference
a non-existent member.

The Permission enum defines the full permission space for RBAC.  The
ROLE_PERMISSIONS mapping is the single source of truth for what each role
can do.  Authorization checks in the dependency layer compare the
authenticated user's role against this mapping.
"""

from __future__ import annotations

from enum import StrEnum


# =============================================================================
# User & Organization
# =============================================================================

class UserRole(StrEnum):
    """
    Five-tier role hierarchy.

    SUPER_ADMIN   — Platform-level administration (rarely used in normal flow)
    ORG_ADMIN     — Manages an entire organization and its members
    KB_ADMIN      — Manages knowledge bases and their configurations
    EDITOR        — Can upload and manage documents
    VIEWER        — Read-only: can query knowledge bases, cannot change data
    """
    SUPER_ADMIN = "super_admin"
    ORG_ADMIN   = "org_admin"
    KB_ADMIN    = "kb_admin"
    EDITOR      = "editor"
    VIEWER      = "viewer"


class Permission(StrEnum):
    """Granular permission identifiers used in authorization checks."""

    # Platform
    MANAGE_PLATFORM         = "manage_platform"

    # Organizations
    MANAGE_ORGANIZATION     = "manage_organization"
    VIEW_ORGANIZATION       = "view_organization"
    MANAGE_MEMBERS          = "manage_members"
    VIEW_MEMBERS            = "view_members"

    # Knowledge Bases
    CREATE_KNOWLEDGE_BASE   = "create_knowledge_base"
    UPDATE_KNOWLEDGE_BASE   = "update_knowledge_base"
    DELETE_KNOWLEDGE_BASE   = "delete_knowledge_base"
    VIEW_KNOWLEDGE_BASE     = "view_knowledge_base"

    # Documents
    UPLOAD_DOCUMENT         = "upload_document"
    DELETE_DOCUMENT         = "delete_document"
    REPROCESS_DOCUMENT      = "reprocess_document"
    VIEW_DOCUMENT           = "view_document"

    # Querying
    QUERY_KNOWLEDGE_BASE    = "query_knowledge_base"
    USE_RETRIEVAL_PLAYGROUND = "use_retrieval_playground"

    # Evaluation
    RUN_EVALUATION          = "run_evaluation"
    VIEW_EVALUATION         = "view_evaluation"

    # Administration
    VIEW_AUDIT_LOGS         = "view_audit_logs"
    VIEW_USAGE              = "view_usage"
    MANAGE_GOVERNANCE       = "manage_governance"
    VIEW_GOVERNANCE         = "view_governance"


# =============================================================================
# RBAC — single source of truth
# =============================================================================

ROLE_PERMISSIONS: dict[UserRole, frozenset[Permission]] = {
    UserRole.SUPER_ADMIN: frozenset(Permission),  # All permissions

    UserRole.ORG_ADMIN: frozenset([
        Permission.MANAGE_ORGANIZATION,
        Permission.VIEW_ORGANIZATION,
        Permission.MANAGE_MEMBERS,
        Permission.VIEW_MEMBERS,
        Permission.CREATE_KNOWLEDGE_BASE,
        Permission.UPDATE_KNOWLEDGE_BASE,
        Permission.DELETE_KNOWLEDGE_BASE,
        Permission.VIEW_KNOWLEDGE_BASE,
        Permission.UPLOAD_DOCUMENT,
        Permission.DELETE_DOCUMENT,
        Permission.REPROCESS_DOCUMENT,
        Permission.VIEW_DOCUMENT,
        Permission.QUERY_KNOWLEDGE_BASE,
        Permission.USE_RETRIEVAL_PLAYGROUND,
        Permission.RUN_EVALUATION,
        Permission.VIEW_EVALUATION,
        Permission.VIEW_AUDIT_LOGS,
        Permission.VIEW_USAGE,
        Permission.MANAGE_GOVERNANCE,
        Permission.VIEW_GOVERNANCE,
    ]),

    UserRole.KB_ADMIN: frozenset([
        Permission.VIEW_ORGANIZATION,
        Permission.VIEW_MEMBERS,
        Permission.CREATE_KNOWLEDGE_BASE,
        Permission.UPDATE_KNOWLEDGE_BASE,
        Permission.DELETE_KNOWLEDGE_BASE,
        Permission.VIEW_KNOWLEDGE_BASE,
        Permission.UPLOAD_DOCUMENT,
        Permission.DELETE_DOCUMENT,
        Permission.REPROCESS_DOCUMENT,
        Permission.VIEW_DOCUMENT,
        Permission.QUERY_KNOWLEDGE_BASE,
        Permission.USE_RETRIEVAL_PLAYGROUND,
        Permission.RUN_EVALUATION,
        Permission.VIEW_EVALUATION,
    ]),

    UserRole.EDITOR: frozenset([
        Permission.VIEW_ORGANIZATION,
        Permission.VIEW_KNOWLEDGE_BASE,
        Permission.UPLOAD_DOCUMENT,
        Permission.DELETE_DOCUMENT,
        Permission.VIEW_DOCUMENT,
        Permission.QUERY_KNOWLEDGE_BASE,
    ]),

    UserRole.VIEWER: frozenset([
        Permission.VIEW_ORGANIZATION,
        Permission.VIEW_KNOWLEDGE_BASE,
        Permission.VIEW_DOCUMENT,
        Permission.QUERY_KNOWLEDGE_BASE,
    ]),
}


def has_permission(role: UserRole, permission: Permission) -> bool:
    """Return True if *role* includes *permission*."""
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


# =============================================================================
# Document & Processing Status
# =============================================================================

class DocumentStatus(StrEnum):
    UPLOADED    = "uploaded"
    PARSING     = "parsing"
    CHUNKED     = "chunked"
    EMBEDDING   = "embedding"
    INDEXED     = "indexed"
    FAILED      = "failed"
    DELETED     = "deleted"


class IngestionStage(StrEnum):
    PARSE   = "parse"
    CHUNK   = "chunk"
    EMBED   = "embed"
    INDEX   = "index"


class FileType(StrEnum):
    PDF     = "pdf"
    DOCX    = "docx"
    TXT     = "txt"
    CSV     = "csv"
    MD      = "md"


# =============================================================================
# Kafka Topic Names
# =============================================================================

class KafkaTopic(StrEnum):
    """
    Centralized Kafka topic registry.

    WHY centralize topic names?
    A typo in a topic name causes silent message loss — the producer publishes
    to a topic that no consumer is listening to.  Using an enum means both
    the producer and consumer import the same string, enforced by Python.
    """
    DOCUMENT_UPLOADED           = "ekip.document.uploaded"
    DOCUMENT_CHUNKED            = "ekip.document.chunked"
    DOCUMENT_INDEXING_COMPLETED = "ekip.document.indexing.completed"
    DOCUMENT_PROCESSING_FAILED  = "ekip.document.processing.failed"

    # Retry topics — delayed reprocessing after transient failures
    DOCUMENT_UPLOADED_RETRY     = "ekip.document.uploaded.retry"
    DOCUMENT_CHUNKED_RETRY      = "ekip.document.chunked.retry"

    # Dead-letter topics — messages that exhausted all retries
    DOCUMENT_UPLOADED_DLQ       = "ekip.document.uploaded.dlq"
    DOCUMENT_CHUNKED_DLQ        = "ekip.document.chunked.dlq"


# =============================================================================
# Retrieval Strategy
# =============================================================================

class RetrievalStrategy(StrEnum):
    DENSE   = "dense"   # Semantic vector search only
    SPARSE  = "sparse"  # BM25 keyword search only
    HYBRID  = "hybrid"  # Dense + sparse fused with RRF


class ChunkingStrategy(StrEnum):
    FIXED       = "fixed"
    RECURSIVE   = "recursive"
    OVERLAPPING = "overlapping"


# =============================================================================
# Feedback
# =============================================================================

class FeedbackType(StrEnum):
    LIKE            = "like"
    DISLIKE         = "dislike"
    CITATION_ERROR  = "citation_error"
    TEXT            = "text"


# =============================================================================
# Membership / Organization Status
# =============================================================================

class MembershipStatus(StrEnum):
    ACTIVE      = "active"
    SUSPENDED   = "suspended"
    REMOVED     = "removed"


class OrganizationStatus(StrEnum):
    ACTIVE      = "active"
    SUSPENDED   = "suspended"
    DELETED     = "deleted"


class OrganizationPlan(StrEnum):
    FREE            = "free"
    PROFESSIONAL    = "professional"
    ENTERPRISE      = "enterprise"


# =============================================================================
# Audit
# =============================================================================

class AuditAction(StrEnum):
    """Standard audit event identifiers written to the audit_logs collection."""
    USER_REGISTER           = "user.register"
    USER_LOGIN              = "user.login"
    USER_LOGOUT             = "user.logout"
    USER_LOGIN_FAILED       = "user.login.failed"

    ORG_CREATE              = "org.create"
    ORG_UPDATE              = "org.update"
    ORG_DELETE              = "org.delete"

    MEMBER_INVITE           = "member.invite"
    MEMBER_REMOVE           = "member.remove"
    MEMBER_ROLE_CHANGE      = "member.role_change"

    KB_CREATE               = "kb.create"
    KB_UPDATE               = "kb.update"
    KB_DELETE               = "kb.delete"

    DOCUMENT_UPLOAD         = "document.upload"
    DOCUMENT_DELETE         = "document.delete"
    DOCUMENT_REPROCESS      = "document.reprocess"

    QUERY_EXECUTE           = "query.execute"
    EVALUATION_RUN          = "evaluation.run"


class AuditOutcome(StrEnum):
    SUCCESS = "success"
    FAILURE = "failure"
