export type DocumentStatus = "uploaded" | "processing" | "ready" | "failed";

export interface DocumentRecord {
  document_id: string;
  filename: string;
  file_type: string;
  file_size: number;
  upload_timestamp: string;
  status: DocumentStatus;
  chunk_count: number;
  error_message: string | null;
}

export interface DocumentListResponse {
  documents: DocumentRecord[];
  total: number;
}

export interface DocumentDeleteResponse {
  document_id: string;
  deleted: boolean;
  message: string;
}

export interface SourceReference {
  document_id: string;
  filename: string;
  page: number | null;
  chunk_index: number | null;
  score: number | null;
  snippet: string | null;
}

export interface QuestionResponse {
  answer: string;
  found_answer: boolean;
  sources: SourceReference[];
  mode: string | null;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  vector_store_backend: string;
  vector_store_ready: boolean;
  embedding_provider: string;
  llm_provider: string;
  max_upload_size_mb: number;
  allowed_extensions: string[];
  document_count: number;
  ready_document_count: number;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  foundAnswer?: boolean;
  sources?: SourceReference[];
  mode?: string | null;
  isError?: boolean;
}
