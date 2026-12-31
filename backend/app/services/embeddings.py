from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod

import numpy as np

from app.config import Settings
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)

_TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9]+")
_STOPWORDS = frozenset(
    {
        "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
        "in", "on", "at", "to", "for", "of", "with", "by", "from", "as",
        "and", "or", "but", "not", "this", "that", "these", "those", "it",
        "its", "what", "which", "who", "whom", "whose", "where", "when",
        "why", "how", "do", "does", "did", "can", "could", "will", "would",
        "should", "may", "might", "shall", "have", "has", "had", "about",
        "into", "than", "then", "there", "their", "them", "they", "our",
        "your", "my", "me", "we", "us", "you", "he", "she", "him", "her",
    }
)


class EmbeddingError(Exception):
    """Raised when embedding generation fails."""


class EmbeddingProvider(ABC):
    @property
    @abstractmethod
    def model_id(self) -> str:
        """Stable identifier combining provider and model name."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Vector dimensionality."""

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Generate normalized embedding vectors for document chunks."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Generate normalized embedding vector for a search query."""


class LocalHashingEmbeddingProvider(EmbeddingProvider):
    """Deterministic, zero-dependency local embedding provider using signed feature hashing.

    Uses unigrams, bigrams, and character n-grams projected to a fixed-size normalized vector
    so lexical similarity works reliably without external API keys or model downloads.
    """

    def __init__(self, dim: int = 512) -> None:
        self._dim = dim

    @property
    def model_id(self) -> str:
        return f"local:hashing-v1-{self._dim}"

    @property
    def dimension(self) -> int:
        return self._dim

    def _tokenize(self, text: str) -> list[str]:
        tokens = [t.lower() for t in _TOKEN_PATTERN.findall(text)]
        filtered = [t for t in tokens if len(t) > 1 and t not in _STOPWORDS]
        return filtered if filtered else tokens

    def _hash_feature(self, feature: str, weight: float, vec: np.ndarray) -> None:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "little", signed=False)
        idx = val % self._dim
        sign = 1.0 if ((val >> 63) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    def _embed_single(self, text: str) -> list[float]:
        vec = np.zeros(self._dim, dtype=np.float32)
        tokens = self._tokenize(text)
        if not tokens:
            return vec.tolist()

        # Count unigrams with sublinear TF weighting
        counts: dict[str, int] = {}
        for tok in tokens:
            counts[tok] = counts.get(tok, 0) + 1

        for tok, count in counts.items():
            tf = 1.0 + math.log(count)
            self._hash_feature(f"u:{tok}", tf * 1.4, vec)
            # Lightweight stem prefix for better recall (e.g., policy/policies, leave/leaves)
            if len(tok) >= 5:
                self._hash_feature(f"s:{tok[:4]}", tf * 0.6, vec)

        # Bigrams for phrase matching
        for i in range(len(tokens) - 1):
            self._hash_feature(f"b:{tokens[i]}_{tokens[i + 1]}", 1.0, vec)

        norm = float(np.linalg.norm(vec))
        if norm > 0.0:
            vec /= norm
        return vec.tolist()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_single(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_single(text)


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """OpenAI embedding provider powered by LangChain OpenAIEmbeddings."""

    def __init__(
        self,
        api_key: str,
        model_name: str,
        timeout_seconds: int = 30,
        max_retries: int = 2,
    ) -> None:
        if not api_key or not api_key.strip():
            raise EmbeddingError(
                "OPENAI_API_KEY is required when embedding provider is set to 'openai'."
            )
        from langchain_openai import OpenAIEmbeddings

        self._model_name = model_name
        self._client = OpenAIEmbeddings(
            api_key=api_key,
            model=model_name,
            request_timeout=timeout_seconds,
            max_retries=max_retries,
        )
        self._dim = 1536 if "3-small" in model_name or "ada-002" in model_name else 3072

    @property
    def model_id(self) -> str:
        return f"openai:{self._model_name}"

    @property
    def dimension(self) -> int:
        return self._dim

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            vectors = self._client.embed_documents(texts)
            if vectors:
                self._dim = len(vectors[0])
            return [self._normalize(v) for v in vectors]
        except Exception as exc:
            logger.error("OpenAI document embedding failed: %s", type(exc).__name__)
            raise EmbeddingError(
                "Failed to generate document embeddings from the configured embedding provider."
            ) from exc

    def embed_query(self, text: str) -> list[float]:
        try:
            vector = self._client.embed_query(text)
            self._dim = len(vector)
            return self._normalize(vector)
        except Exception as exc:
            logger.error("OpenAI query embedding failed: %s", type(exc).__name__)
            raise EmbeddingError(
                "Failed to generate query embedding from the configured embedding provider."
            ) from exc

    @staticmethod
    def _normalize(vector: list[float]) -> list[float]:
        arr = np.asarray(vector, dtype=np.float32)
        norm = float(np.linalg.norm(arr))
        if norm > 0.0:
            arr /= norm
        return arr.tolist()


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    mode = settings.resolved_embedding_provider
    if mode == "openai":
        return OpenAIEmbeddingProvider(
            api_key=settings.openai_api_key,
            model_name=settings.openai_embedding_model,
            timeout_seconds=settings.openai_timeout_seconds,
            max_retries=settings.openai_max_retries,
        )
    return LocalHashingEmbeddingProvider(dim=512)
