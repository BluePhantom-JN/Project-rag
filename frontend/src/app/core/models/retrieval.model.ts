export interface ScoredChunk {
  chunk_id: string;
  doc_id: string;
  kb_id: string;
  text: string;
  score: number;
  rank?: number;
  metadata?: {
    filename?: string;
    page_number?: number;
    section_heading?: string;
    content_type?: string;
    chunk_index?: number;
    [key: string]: any;
  };
}

export interface RetrieveResponse {
  query: string;
  strategy: string;
  results: ScoredChunk[];
  total_results: number;
  latency_ms: number;
}

export interface RetrievalPlaygroundRequest {
  kb_id: string;
  query: string;
  top_k?: number;
  retrieval_strategy?: 'dense' | 'sparse' | 'hybrid';
  dense_weight?: number;
  sparse_weight?: number;
  use_reranker?: boolean;
}
