from __future__ import annotations

import json
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from app.services.extractor import DocumentChunk
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)

try:
    import faiss  # type: ignore

    _FAISS_AVAILABLE = True
except ImportError:  # pragma: no cover
    faiss = None
    _FAISS_AVAILABLE = False


class VectorStoreError(Exception):
    """Raised when vector store indexing, persistence, or search fails."""


@dataclass(frozen=True)
class RetrievedChunk:
    document_id: str
    filename: str
    text: str
    chunk_index: int
    score: float
    page: int | None = None


class VectorStore(ABC):
    @abstractmethod
    def is_ready(self) -> bool:
        pass

    @abstractmethod
    def add_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
        model_id: str,
    ) -> None:
        pass

    @abstractmethod
    def search(
        self,
        query_embedding: list[float],
        top_k: int,
        model_id: str,
        *,
        document_ids: set[str] | None = None,
        score_threshold: float = 0.0,
    ) -> list[RetrievedChunk]:
        pass

    @abstractmethod
    def delete_document(self, document_id: str) -> int:
        pass


class FaissVectorStore(VectorStore):
    """Persistent FAISS cosine-similarity vector store (Inner Product on L2-normalized vectors).

    Keeps a synchronized metadata file alongside the binary FAISS index so deleting a
    document cleanly rebuilds the index and deleted content can never be retrieved.
    Falls back seamlessly to exact NumPy cosine search only if faiss-cpu is unavailable.
    """

    def __init__(self, store_dir: Path) -> None:
        self._dir = store_dir
        self._index_path = store_dir / "index.faiss"
        self._meta_path = store_dir / "index_meta.json"
        self._vectors_path = store_dir / "vectors.npy"
        self._lock = threading.RLock()

        self._model_id: str | None = None
        self._dimension: int | None = None
        self._records: list[dict[str, Any]] = []
        self._vectors: np.ndarray = np.empty((0, 0), dtype=np.float32)
        self._index: Any = None
        self._load()

    def is_ready(self) -> bool:
        return True

    @property
    def backend_name(self) -> str:
        return "faiss" if _FAISS_AVAILABLE else "numpy-cosine"

    def _load(self) -> None:
        with self._lock:
            self._dir.mkdir(parents=True, exist_ok=True)
            if not self._meta_path.exists():
                return
            try:
                meta = json.loads(self._meta_path.read_text(encoding="utf-8"))
                self._model_id = meta.get("model_id")
                self._dimension = meta.get("dimension")
                self._records = meta.get("records", [])

                if self._vectors_path.exists():
                    arr = np.load(str(self._vectors_path))
                    if arr.ndim == 2:
                        self._vectors = arr.astype(np.float32, copy=False)
                elif _FAISS_AVAILABLE and self._index_path.exists() and self._dimension:
                    idx = faiss.read_index(str(self._index_path))
                    count = idx.ntotal
                    if count > 0:
                        self._vectors = np.vstack(
                            [idx.reconstruct(i) for i in range(count)]
                        ).astype(np.float32)

                if len(self._records) != self._vectors.shape[0]:
                    logger.warning(
                        "Vector store metadata/vector count mismatch (%d vs %d); resetting index.",
                        len(self._records),
                        self._vectors.shape[0],
                    )
                    self._reset_locked()
                    return

                self._rebuild_index_locked()
            except Exception as exc:
                logger.warning("Failed to load vector store; resetting empty: %s", exc)
                self._reset_locked()

    def _reset_locked(self) -> None:
        self._model_id = None
        self._dimension = None
        self._records = []
        self._vectors = np.empty((0, 0), dtype=np.float32)
        self._index = None

    def _rebuild_index_locked(self) -> None:
        if not _FAISS_AVAILABLE or not self._dimension or self._vectors.shape[0] == 0:
            self._index = None
            return
        index = faiss.IndexFlatIP(self._dimension)
        index.add(np.ascontiguousarray(self._vectors, dtype=np.float32))
        self._index = index

    def _persist_locked(self) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        meta_tmp = self._meta_path.with_suffix(".tmp")
        meta = {
            "model_id": self._model_id,
            "dimension": self._dimension,
            "backend": self.backend_name,
            "records": self._records,
        }
        meta_tmp.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        meta_tmp.replace(self._meta_path)

        if self._vectors.size > 0:
            np.save(str(self._vectors_path), self._vectors.astype(np.float32))
        elif self._vectors_path.exists():
            self._vectors_path.unlink(missing_ok=True)

        if _FAISS_AVAILABLE and self._index is not None:
            faiss.write_index(self._index, str(self._index_path))
        elif self._index_path.exists():
            self._index_path.unlink(missing_ok=True)

    def _assert_compatible_model(self, model_id: str, dim: int) -> None:
        if self._records and self._model_id and self._model_id != model_id:
            raise VectorStoreError(
                f"Embedding model mismatch: index uses '{self._model_id}' "
                f"but received '{model_id}'. Clear or rebuild the index before mixing models."
            )
        if self._records and self._dimension and self._dimension != dim:
            raise VectorStoreError(
                f"Embedding dimension mismatch: index uses {self._dimension} "
                f"but received {dim}."
            )

    def add_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]],
        model_id: str,
    ) -> None:
        if not chunks:
            return
        if len(chunks) != len(embeddings):
            raise VectorStoreError("Chunk count and embedding count must match.")

        new_vecs = np.asarray(embeddings, dtype=np.float32)
        if new_vecs.ndim != 2 or new_vecs.shape[1] == 0:
            raise VectorStoreError("Invalid embedding matrix shape.")

        # Ensure L2 normalization for cosine similarity via inner product.
        norms = np.linalg.norm(new_vecs, axis=1, keepdims=True)
        norms = np.where(norms == 0.0, 1.0, norms)
        new_vecs = new_vecs / norms

        dim = int(new_vecs.shape[1])

        with self._lock:
            self._assert_compatible_model(model_id, dim)

            # Idempotency: replace any prior chunks for the same document IDs.
            incoming_doc_ids = {c.document_id for c in chunks}
            if any(r["document_id"] in incoming_doc_ids for r in self._records):
                self._remove_docs_locked(incoming_doc_ids)

            if not self._records:
                self._model_id = model_id
                self._dimension = dim
                self._vectors = new_vecs
            else:
                self._vectors = np.vstack([self._vectors, new_vecs]).astype(np.float32)

            for chunk in chunks:
                self._records.append(
                    {
                        "document_id": chunk.document_id,
                        "filename": chunk.filename,
                        "text": chunk.text,
                        "chunk_index": chunk.chunk_index,
                        "page": chunk.page,
                    }
                )

            self._rebuild_index_locked()
            self._persist_locked()

    def search(
        self,
        query_embedding: list[float],
        top_k: int,
        model_id: str,
        *,
        document_ids: set[str] | None = None,
        score_threshold: float = 0.0,
    ) -> list[RetrievedChunk]:
        with self._lock:
            if not self._records or self._vectors.shape[0] == 0:
                return []

            query = np.asarray(query_embedding, dtype=np.float32).reshape(1, -1)
            self._assert_compatible_model(model_id, int(query.shape[1]))

            norm = float(np.linalg.norm(query))
            if norm == 0.0:
                return []
            query /= norm

            if document_ids is not None and len(document_ids) == 0:
                return []

            total = len(self._records)
            k = min(total, max(top_k, 1))

            if _FAISS_AVAILABLE and self._index is not None and document_ids is None:
                scores, indices = self._index.search(
                    np.ascontiguousarray(query, dtype=np.float32), k
                )
                candidates = [
                    (float(scores[0][i]), int(indices[0][i]))
                    for i in range(len(indices[0]))
                    if indices[0][i] >= 0
                ]
            elif _FAISS_AVAILABLE and self._index is not None and document_ids is not None:
                # Search broadly then filter by document IDs to avoid missing allowed docs.
                scores, indices = self._index.search(
                    np.ascontiguousarray(query, dtype=np.float32), total
                )
                candidates = [
                    (float(scores[0][i]), int(indices[0][i]))
                    for i in range(len(indices[0]))
                    if indices[0][i] >= 0
                    and self._records[int(indices[0][i])]["document_id"] in document_ids
                ][:k]
            else:
                sims = (self._vectors @ query.T).reshape(-1)
                order = np.argsort(-sims)
                candidates = []
                for idx in order:
                    i = int(idx)
                    if document_ids is not None and self._records[i]["document_id"] not in document_ids:
                        continue
                    candidates.append((float(sims[i]), i))
                    if len(candidates) >= k:
                        break

            results: list[RetrievedChunk] = []
            for score, idx in candidates:
                if score < score_threshold:
                    continue
                rec = self._records[idx]
                text = str(rec.get("text", "")).strip()
                if not text:
                    continue
                results.append(
                    RetrievedChunk(
                        document_id=rec["document_id"],
                        filename=rec["filename"],
                        text=text,
                        chunk_index=int(rec.get("chunk_index", 0)),
                        score=round(score, 4),
                        page=rec.get("page"),
                    )
                )
            return results

    def _remove_docs_locked(self, document_ids: set[str]) -> int:
        keep_indices = [
            i for i, rec in enumerate(self._records) if rec["document_id"] not in document_ids
        ]
        removed = len(self._records) - len(keep_indices)
        if removed == 0:
            return 0

        self._records = [self._records[i] for i in keep_indices]
        if keep_indices:
            self._vectors = self._vectors[keep_indices].astype(np.float32, copy=True)
        else:
            self._reset_locked()
        return removed

    def delete_document(self, document_id: str) -> int:
        with self._lock:
            removed = self._remove_docs_locked({document_id})
            if removed > 0:
                self._rebuild_index_locked()
                self._persist_locked()
            return removed
