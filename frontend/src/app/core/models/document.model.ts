export type DocumentProcessingStatus =
  | 'pending'
  | 'parsing'
  | 'chunking'
  | 'embedding'
  | 'indexed'
  | 'failed';

export interface Document {
  doc_id: string;
  org_id: string;
  kb_id: string;
  filename: string;
  content_type: string;
  file_size: number;
  status: DocumentProcessingStatus;
  chunk_count: number;
  checksum?: string;
  storage_path?: string;
  error_message?: string;
  created_at: string;
  updated_at: string;
}

export interface DocumentUploadResponse {
  doc_id: string;
  filename: string;
  status: DocumentProcessingStatus;
  message: string;
}
