/**
 * Translate between backend API shapes and the frontend models.
 *
 * The backend returns `id`, `processing_status`, `total_chunks`, nested
 * chunking/retrieval configs, etc.; the UI models use `doc_id`, `status`,
 * `chunk_count`, flat request fields, etc.  Keeping the mapping here means
 * components don't need to know the wire format.
 */
import { Document, DocumentUploadResponse } from '../models/document.model';
import { KnowledgeBase, CreateKBRequest, UpdateKBRequest } from '../models/knowledge-base.model';
import { Conversation, Message, Citation } from '../models/chat.model';
import { RetrieveResponse, ScoredChunk } from '../models/retrieval.model';

const MIME: Record<string, string> = {
  pdf: 'application/pdf',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  txt: 'text/plain',
  csv: 'text/csv',
  md: 'text/markdown'
};

// ---------------------------------------------------------------- documents
export function toDocument(d: any): Document {
  return {
    ...d,
    doc_id: d.doc_id ?? d.id,
    status: d.status ?? d.processing_status,
    chunk_count: d.chunk_count ?? d.total_chunks ?? 0,
    file_size: d.file_size ?? d.file_size_bytes ?? 0,
    content_type: d.content_type ?? MIME[d.file_type] ?? d.file_type,
    checksum: d.checksum ?? d.content_checksum
  };
}

export function toUploadResponse(data: any): DocumentUploadResponse {
  const doc = toDocument(data?.document ?? data);
  return {
    doc_id: doc.doc_id,
    filename: doc.filename,
    status: doc.status,
    message: data?.message ?? 'Upload accepted; processing started.'
  };
}

// ----------------------------------------------------------- knowledge bases
export function toKnowledgeBase(k: any): KnowledgeBase {
  const rc = k.retrieval_config ?? {};
  return {
    ...k,
    kb_id: k.kb_id ?? k.id,
    embedding_dimension: k.embedding_dimension ?? k.embedding_dimensions,
    chunk_count: k.chunk_count ?? k.total_chunks ?? 0,
    status: k.status ?? (k.is_active === false ? 'error' : 'ready'),
    retrieval_config: {
      ...rc,
      top_k: rc.top_k,
      similarity_threshold: rc.similarity_threshold ?? rc.score_threshold,
      retrieval_strategy: rc.retrieval_strategy ?? rc.strategy,
      hybrid_weights: rc.hybrid_weights ?? {
        dense_weight: rc.hybrid_dense_weight,
        sparse_weight: rc.hybrid_sparse_weight
      },
      reranker_type: rc.reranker_type ?? (rc.rerank_enabled ? 'gemini' : 'none'),
      rerank_top_n: rc.rerank_top_n ?? rc.top_k
    }
  };
}

/** Flat UI request -> backend body with nested chunking_config / retrieval_config. */
export function toKBRequestBody(p: CreateKBRequest | UpdateKBRequest): any {
  const body: any = {};
  if (p.name !== undefined) body.name = p.name;
  if (p.description !== undefined) body.description = p.description;
  if ((p as CreateKBRequest).embedding_model) body.embedding_model = (p as CreateKBRequest).embedding_model;

  const chunking: any = {};
  if (p.chunk_size !== undefined) chunking.chunk_size = p.chunk_size;
  if (p.chunk_overlap !== undefined) chunking.chunk_overlap = p.chunk_overlap;
  const strategy = (p as CreateKBRequest).chunking_strategy;
  if (strategy) chunking.strategy = strategy;
  if (Object.keys(chunking).length) body.chunking_config = chunking;

  const retrieval: any = {};
  if (p.top_k !== undefined) retrieval.top_k = p.top_k;
  if (p.similarity_threshold !== undefined) retrieval.score_threshold = p.similarity_threshold;
  if (p.retrieval_strategy) retrieval.strategy = p.retrieval_strategy;
  if (p.dense_weight !== undefined) retrieval.hybrid_dense_weight = p.dense_weight;
  if (p.sparse_weight !== undefined) retrieval.hybrid_sparse_weight = p.sparse_weight;
  if (p.reranker_type) retrieval.rerank_enabled = p.reranker_type !== 'none';
  if (Object.keys(retrieval).length) body.retrieval_config = retrieval;
  return body;
}

// --------------------------------------------------------------------- chat
export function toCitation(c: any): Citation {
  return {
    ...c,
    citation_id: c.citation_id ?? c.chunk_id,
    source_index: c.source_index ?? c.citation_index,
    document_id: c.document_id ?? c.doc_id,
    filename: c.filename ?? c.file_name
  };
}

export function toMessage(m: any): Message {
  const rating = m.feedback?.rating;
  return {
    ...m,
    message_id: m.message_id ?? m.id,
    citations: (m.citations ?? []).map(toCitation),
    latency_ms: m.latency_ms ?? m.retrieval_metadata?.total_ms ?? m.retrieval_metadata?.generation_ms,
    feedback: m.feedback
      ? { ...m.feedback, rating: typeof rating === 'number' ? (rating > 0 ? 'positive' : 'negative') : rating }
      : undefined
  };
}

export function toConversation(c: any): Conversation {
  // GET /conversations/{id} returns { conversation, messages }
  const conv = c?.conversation ?? c;
  const messages = c?.messages ?? conv.messages;
  return {
    ...conv,
    conversation_id: conv.conversation_id ?? conv.id,
    messages: messages ? messages.map(toMessage) : undefined
  };
}

export function toFeedbackRating(rating: 'positive' | 'negative'): number {
  return rating === 'positive' ? 1 : -1;
}

// ---------------------------------------------------------------- retrieval
export function toRetrieveResponse(r: any, startedAt?: number): RetrieveResponse {
  return {
    ...r,
    latency_ms: r.latency_ms ?? (startedAt ? Math.round(performance.now() - startedAt) : 0),
    results: (r.results ?? []).map(
      (x: any, i: number): ScoredChunk => ({
        ...x,
        text: x.text ?? x.content,
        rank: x.rank ?? i + 1,
        metadata: {
          ...(x.metadata ?? {}),
          page_number: x.page_number,
          section_heading: x.section_heading,
          chunk_index: x.chunk_index
        }
      })
    )
  };
}
