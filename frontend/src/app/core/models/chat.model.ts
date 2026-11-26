export interface Citation {
  citation_id: string;
  source_index: number;
  document_id: string;
  chunk_id: string;
  filename: string;
  page_number?: number;
  section_heading?: string;
  snippet: string;
  score: number;
}

export interface Feedback {
  rating: 'positive' | 'negative';
  comment?: string;
  submitted_at: string;
}

export interface Message {
  message_id: string;
  conversation_id: string;
  role: 'user' | 'assistant';
  content: string;
  citations?: Citation[];
  tokens_used?: number;
  latency_ms?: number;
  feedback?: Feedback;
  created_at: string;
}

export interface Conversation {
  conversation_id: string;
  org_id: string;
  kb_id: string;
  user_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages?: Message[];
}

export interface CreateConversationRequest {
  kb_id: string;
  title?: string;
}

export interface SendMessageRequest {
  content: string;
}

export interface TokenStreamEvent {
  content: string;
}

export interface CitationsStreamEvent {
  citations: Citation[];
}

export interface MetadataStreamEvent {
  tokens_used?: number;
  latency_ms?: number;
  retrieval_strategy?: string;
  chunks_retrieved?: number;
}
