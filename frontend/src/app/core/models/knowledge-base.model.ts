export interface ChunkingConfig {
  chunk_size: number;
  chunk_overlap: number;
  strategy: 'fixed' | 'recursive';
}

export interface HybridWeights {
  dense_weight: number;
  sparse_weight: number;
}

export interface RetrievalConfig {
  top_k: number;
  similarity_threshold: number;
  retrieval_strategy: 'dense' | 'sparse' | 'hybrid';
  hybrid_weights: HybridWeights;
  reranker_type: 'none' | 'gemini' | 'mock';
  rerank_top_n: number;
}

export interface KnowledgeBase {
  kb_id: string;
  org_id: string;
  name: string;
  description?: string;
  embedding_model: string;
  embedding_dimension: number;
  chunking_config: ChunkingConfig;
  retrieval_config: RetrievalConfig;
  document_count?: number;
  chunk_count?: number;
  status: 'ready' | 'indexing' | 'error';
  created_at: string;
  updated_at: string;
}

export interface CreateKBRequest {
  name: string;
  description?: string;
  embedding_model?: string;
  chunk_size?: number;
  chunk_overlap?: number;
  chunking_strategy?: 'fixed' | 'recursive';
  top_k?: number;
  similarity_threshold?: number;
  retrieval_strategy?: 'dense' | 'sparse' | 'hybrid';
  dense_weight?: number;
  sparse_weight?: number;
  reranker_type?: 'none' | 'gemini' | 'mock';
}

export interface UpdateKBRequest {
  name?: string;
  description?: string;
  chunk_size?: number;
  chunk_overlap?: number;
  top_k?: number;
  similarity_threshold?: number;
  retrieval_strategy?: 'dense' | 'sparse' | 'hybrid';
  dense_weight?: number;
  sparse_weight?: number;
  reranker_type?: 'none' | 'gemini' | 'mock';
}
