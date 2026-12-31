from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.schemas import DocumentRecord, DocumentStatus
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class DocumentStore:
    """Thread-safe JSON-backed metadata repository for uploaded documents."""

    def __init__(self, metadata_path: Path) -> None:
        self._path = metadata_path
        self._lock = threading.RLock()
        self._records: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        with self._lock:
            if not self._path.exists():
                self._records = {}
                return
            try:
                raw = self._path.read_text(encoding="utf-8")
                data = json.loads(raw) if raw.strip() else {}
                if isinstance(data, dict):
                    self._records = data
                else:
                    self._records = {}
            except (OSError, json.JSONDecodeError) as exc:
                logger.warning("Failed to load metadata store; starting empty: %s", exc)
                self._records = {}

    def _save(self) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self._path.with_suffix(".tmp")
            tmp_path.write_text(
                json.dumps(self._records, indent=2, default=str),
                encoding="utf-8",
            )
            tmp_path.replace(self._path)

    def create(
        self,
        document_id: str,
        filename: str,
        file_type: str,
        file_size: int,
        stored_filename: str,
        status: DocumentStatus = DocumentStatus.UPLOADED,
    ) -> DocumentRecord:
        with self._lock:
            now = datetime.now(timezone.utc).isoformat()
            entry = {
                "document_id": document_id,
                "filename": filename,
                "file_type": file_type,
                "file_size": file_size,
                "stored_filename": stored_filename,
                "upload_timestamp": now,
                "status": status.value,
                "chunk_count": 0,
                "error_message": None,
            }
            self._records[document_id] = entry
            self._save()
            return self._to_record(entry)

    def update(
        self,
        document_id: str,
        *,
        status: DocumentStatus | None = None,
        chunk_count: int | None = None,
        error_message: str | None = None,
        clear_error: bool = False,
    ) -> DocumentRecord | None:
        with self._lock:
            entry = self._records.get(document_id)
            if not entry:
                return None
            if status is not None:
                entry["status"] = status.value
            if chunk_count is not None:
                entry["chunk_count"] = chunk_count
            if clear_error:
                entry["error_message"] = None
            elif error_message is not None:
                entry["error_message"] = error_message
            self._save()
            return self._to_record(entry)

    def get(self, document_id: str) -> DocumentRecord | None:
        with self._lock:
            entry = self._records.get(document_id)
            return self._to_record(entry) if entry else None

    def get_stored_filename(self, document_id: str) -> str | None:
        with self._lock:
            entry = self._records.get(document_id)
            return entry.get("stored_filename") if entry else None

    def list_all(self) -> list[DocumentRecord]:
        with self._lock:
            records = [self._to_record(entry) for entry in self._records.values()]
            records.sort(key=lambda r: r.upload_timestamp, reverse=True)
            return records

    def delete(self, document_id: str) -> bool:
        with self._lock:
            if document_id not in self._records:
                return False
            del self._records[document_id]
            self._save()
            return True

    def ready_ids(self) -> set[str]:
        with self._lock:
            return {
                doc_id
                for doc_id, entry in self._records.items()
                if entry.get("status") == DocumentStatus.READY.value
            }

    @staticmethod
    def _to_record(entry: dict[str, Any]) -> DocumentRecord:
        return DocumentRecord(
            document_id=entry["document_id"],
            filename=entry["filename"],
            file_type=entry["file_type"],
            file_size=int(entry.get("file_size", 0)),
            upload_timestamp=datetime.fromisoformat(entry["upload_timestamp"]),
            status=DocumentStatus(entry.get("status", DocumentStatus.UPLOADED.value)),
            chunk_count=int(entry.get("chunk_count", 0)),
            error_message=entry.get("error_message"),
        )
