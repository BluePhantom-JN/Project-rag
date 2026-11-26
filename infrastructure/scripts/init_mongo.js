// MongoDB initialization script
// Runs on first container startup via docker-entrypoint-initdb.d/

// Create the EKIP database and apply collection-level JSON Schema validation
// for the most critical collections.

db = db.getSiblingDB("ekip");

// ============================================================================
// organizations
// ============================================================================
db.createCollection("organizations", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["_id", "name", "slug", "owner_user_id", "status", "created_at"],
      properties: {
        _id: { bsonType: "string" },
        name: { bsonType: "string", minLength: 3, maxLength: 100 },
        slug: { bsonType: "string", pattern: "^[a-z0-9-]+$" },
        status: { enum: ["active", "suspended", "deleted"] }
      }
    }
  }
});

db.organizations.createIndex({ slug: 1 }, { unique: true });
db.organizations.createIndex({ owner_user_id: 1 });
db.organizations.createIndex({ status: 1 });

// ============================================================================
// users
// ============================================================================
db.createCollection("users", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["_id", "email", "display_name", "password_hash", "created_at"],
      properties: {
        _id: { bsonType: "string" },
        email: { bsonType: "string" },
        is_active: { bsonType: "bool" }
      }
    }
  }
});

db.users.createIndex({ email: 1 }, { unique: true });
db.users.createIndex({ is_active: 1 });

// ============================================================================
// memberships
// ============================================================================
db.createCollection("memberships");
db.memberships.createIndex({ user_id: 1, org_id: 1 }, { unique: true });
db.memberships.createIndex({ org_id: 1 });
db.memberships.createIndex({ user_id: 1 });
db.memberships.createIndex({ org_id: 1, role: 1 });

// ============================================================================
// knowledge_bases
// ============================================================================
db.createCollection("knowledge_bases");
db.knowledge_bases.createIndex({ org_id: 1 });
db.knowledge_bases.createIndex({ org_id: 1, status: 1 });

// ============================================================================
// documents
// ============================================================================
db.createCollection("documents");
db.documents.createIndex({ org_id: 1, kb_id: 1 });
db.documents.createIndex({ org_id: 1, processing_status: 1 });
db.documents.createIndex({ content_checksum: 1 });
db.documents.createIndex({ kb_id: 1, processing_status: 1 });

// ============================================================================
// ingestion_jobs
// ============================================================================
db.createCollection("ingestion_jobs");
db.ingestion_jobs.createIndex({ doc_id: 1 });
db.ingestion_jobs.createIndex({ org_id: 1, created_at: -1 });
db.ingestion_jobs.createIndex({ correlation_id: 1 });

// ============================================================================
// conversations
// ============================================================================
db.createCollection("conversations");
db.conversations.createIndex({ user_id: 1, org_id: 1 });
db.conversations.createIndex({ org_id: 1, kb_id: 1 });
db.conversations.createIndex({ user_id: 1, org_id: 1, status: 1, updated_at: -1 });

// ============================================================================
// messages
// ============================================================================
db.createCollection("messages");
db.messages.createIndex({ conversation_id: 1 });
db.messages.createIndex({ conversation_id: 1, created_at: 1 });
db.messages.createIndex({ org_id: 1, user_id: 1 });

// ============================================================================
// feedback
// ============================================================================
db.createCollection("feedback");
db.feedback.createIndex({ org_id: 1, message_id: 1 });
db.feedback.createIndex({ org_id: 1, feedback_type: 1 });

// ============================================================================
// audit_logs (90-day TTL for free tier)
// ============================================================================
db.createCollection("audit_logs");
db.audit_logs.createIndex({ org_id: 1, created_at: -1 });
db.audit_logs.createIndex({ org_id: 1, user_id: 1 });
db.audit_logs.createIndex({ org_id: 1, action: 1 });
db.audit_logs.createIndex(
  { created_at: 1 },
  { expireAfterSeconds: 7776000 }  // 90 days
);

// ============================================================================
// refresh_tokens (TTL index on expires_at for automatic expiration cleanup)
// ============================================================================
db.createCollection("refresh_tokens");
db.refresh_tokens.createIndex({ user_id: 1 });
db.refresh_tokens.createIndex({ expires_at: 1 }, { expireAfterSeconds: 0 });

// ============================================================================
// outbox_events (for transactional outbox pattern)
// ============================================================================
db.createCollection("outbox_events");
db.outbox_events.createIndex(
  { published: 1, created_at: 1 },
  { partialFilterExpression: { published: false } }
);

print("EKIP MongoDB initialization complete.");
