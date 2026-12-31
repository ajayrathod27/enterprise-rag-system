from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class DocumentStatus(str, Enum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class DocumentRecord(BaseModel):
    document_id: str
    filename: str
    file_type: str
    file_size: int
    upload_timestamp: datetime
    status: DocumentStatus
    chunk_count: int = 0
    error_message: str | None = None


class DocumentListResponse(BaseModel):
    documents: list[DocumentRecord]
    total: int


class DocumentDeleteResponse(BaseModel):
    document_id: str
    deleted: bool
    message: str


class QuestionRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    document_ids: list[str] | None = Field(default=None)
    top_k: int | None = Field(default=None, ge=1, le=20)

    @field_validator("question")
    @classmethod
    def strip_and_validate(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question must not be empty or whitespace only.")
        return cleaned


class SourceReference(BaseModel):
    document_id: str
    filename: str
    page: int | None = None
    chunk_index: int | None = None
    score: float | None = None
    snippet: str | None = None


class QuestionResponse(BaseModel):
    answer: str
    found_answer: bool
    sources: list[SourceReference]
    mode: str | None = None


class HealthResponse(BaseModel):
    status: str
    app_name: str
    vector_store_backend: str
    vector_store_ready: bool
    embedding_provider: str
    llm_provider: str
    max_upload_size_mb: int
    allowed_extensions: list[str]
    document_count: int
    ready_document_count: int


class ErrorResponse(BaseModel):
    error: str
    detail: str
    request_id: str | None = None
    meta: dict[str, Any] | None = None
