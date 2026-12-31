from __future__ import annotations

import uuid
from pathlib import Path

from app.config import Settings
from app.schemas import DocumentRecord, DocumentStatus
from app.services.document_store import DocumentStore
from app.services.embeddings import EmbeddingError, EmbeddingProvider
from app.services.extractor import (
    DocumentExtractionError,
    chunk_pages,
    extract_pages,
)
from app.services.vector_store import VectorStore, VectorStoreError
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class DocumentPipeline:
    """Coordinates safe file persistence, extraction, chunking, embedding, and indexing."""

    def __init__(
        self,
        settings: Settings,
        document_store: DocumentStore,
        embedding_provider: EmbeddingProvider,
        vector_store: VectorStore,
    ) -> None:
        self._settings = settings
        self._store = document_store
        self._embeddings = embedding_provider
        self._vector_store = vector_store

    def _safe_file_path(self, stored_filename: str) -> Path:
        base = self._settings.upload_path.resolve()
        candidate = (base / stored_filename).resolve()
        if base not in candidate.parents:
            raise ValueError("Invalid storage path detected.")
        return candidate

    def create_and_process(
        self,
        filename: str,
        file_type: str,
        content: bytes,
    ) -> DocumentRecord:
        document_id = f"doc_{uuid.uuid4().hex[:12]}"
        stored_filename = f"{document_id}.{file_type.lower().lstrip('.')}"
        file_path = self._safe_file_path(stored_filename)

        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(content)

        record = self._store.create(
            document_id=document_id,
            filename=filename,
            file_type=file_type.lower(),
            file_size=len(content),
            stored_filename=stored_filename,
            status=DocumentStatus.UPLOADED,
        )
        logger.info("Document accepted: id=%s type=%s size=%d", document_id, file_type, len(content))
        return self.process_document(record.document_id)

    def process_document(self, document_id: str) -> DocumentRecord:
        record = self._store.get(document_id)
        if not record:
            raise KeyError(f"Document '{document_id}' not found.")

        stored_filename = self._store.get_stored_filename(document_id)
        if not stored_filename:
            return self._mark_failed(document_id, "Stored file reference is missing.")

        file_path = self._safe_file_path(stored_filename)
        if not file_path.exists():
            return self._mark_failed(document_id, "Original uploaded file could not be located.")

        self._store.update(document_id, status=DocumentStatus.PROCESSING, clear_error=True)

        try:
            pages = extract_pages(file_path, record.file_type)
            chunks = chunk_pages(
                pages,
                document_id=document_id,
                filename=record.filename,
                chunk_size=self._settings.chunk_size,
                chunk_overlap=self._settings.chunk_overlap,
            )
            if not chunks:
                raise DocumentExtractionError(
                    "Document produced no searchable text chunks after extraction."
                )

            vectors = self._embeddings.embed_documents([c.text for c in chunks])
            self._vector_store.add_chunks(
                chunks,
                vectors,
                model_id=self._embeddings.model_id,
            )

            updated = self._store.update(
                document_id,
                status=DocumentStatus.READY,
                chunk_count=len(chunks),
                clear_error=True,
            )
            logger.info("Document indexed: id=%s chunks=%d", document_id, len(chunks))
            return updated or record

        except DocumentExtractionError as exc:
            logger.warning("Extraction failed for id=%s: %s", document_id, exc)
            return self._mark_failed(document_id, str(exc))
        except EmbeddingError as exc:
            logger.error("Embedding failed for id=%s: %s", document_id, exc)
            return self._mark_failed(document_id, str(exc))
        except VectorStoreError as exc:
            logger.error("Vector store failed for id=%s: %s", document_id, exc)
            return self._mark_failed(document_id, str(exc))
        except Exception as exc:
            logger.exception("Unexpected processing failure for id=%s: %s", document_id, type(exc).__name__)
            return self._mark_failed(
                document_id,
                "An unexpected error occurred while processing this document.",
            )

    def _mark_failed(self, document_id: str, reason: str) -> DocumentRecord:
        updated = self._store.update(
            document_id,
            status=DocumentStatus.FAILED,
            chunk_count=0,
            error_message=reason,
        )
        if not updated:
            raise KeyError(f"Document '{document_id}' not found.")
        return updated

    def delete_document(self, document_id: str) -> bool:
        record = self._store.get(document_id)
        if not record:
            return False

        stored_filename = self._store.get_stored_filename(document_id)
        if stored_filename:
            try:
                file_path = self._safe_file_path(stored_filename)
                if file_path.exists():
                    file_path.unlink(missing_ok=True)
            except Exception as exc:
                logger.warning("Failed to remove stored file for id=%s: %s", document_id, exc)

        self._vector_store.delete_document(document_id)
        deleted = self._store.delete(document_id)
        logger.info("Document deleted: id=%s removed=%s", document_id, deleted)
        return deleted
