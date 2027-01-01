from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
_DEFAULT_DATA_ROOT = "/tmp/data" if os.getenv("VERCEL") else "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "DocuMind Enterprise RAG"
    app_env: str = "development"
    log_level: str = "INFO"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # OpenAI / LLM configuration
    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_timeout_seconds: int = Field(default=30, ge=5, le=120)
    openai_max_retries: int = Field(default=2, ge=0, le=5)

    # Provider modes
    llm_provider: Literal["auto", "openai", "local"] = "auto"
    embedding_provider: Literal["auto", "openai", "local"] = "auto"

    # Upload limits
    max_upload_size_mb: int = Field(default=25, ge=1, le=200)
    allowed_extensions: str = "pdf,docx,txt"

    # Chunking and retrieval
    chunk_size: int = Field(default=1000, ge=100, le=8000)
    chunk_overlap: int = Field(default=200, ge=0, le=4000)
    retrieval_top_k: int = Field(default=5, ge=1, le=20)
    relevance_threshold: float = Field(default=0.15, ge=0.0, le=1.0)

    # Storage paths
    data_dir: str = _DEFAULT_DATA_ROOT
    upload_dir: str = f"{_DEFAULT_DATA_ROOT}/uploads"
    vector_store_dir: str = f"{_DEFAULT_DATA_ROOT}/vector_store"
    metadata_file: str = f"{_DEFAULT_DATA_ROOT}/documents.json"
    vector_store_backend: Literal["faiss"] = "faiss"

    @field_validator("chunk_overlap")
    @classmethod
    def validate_overlap(cls, value: int, info) -> int:
        chunk_size = info.data.get("chunk_size", 1000)
        if value >= chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return value

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def allowed_extension_set(self) -> set[str]:
        return {
            ext.strip().lower().lstrip(".")
            for ext in self.allowed_extensions.split(",")
            if ext.strip()
        }

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def resolved_embedding_provider(self) -> Literal["openai", "local"]:
        if self.embedding_provider == "openai":
            return "openai"
        if self.embedding_provider == "local":
            return "local"
        return "openai" if bool(self.openai_api_key.strip()) else "local"

    @property
    def resolved_llm_provider(self) -> Literal["openai", "local"]:
        if self.llm_provider == "openai":
            return "openai"
        if self.llm_provider == "local":
            return "local"
        return "openai" if bool(self.openai_api_key.strip()) else "local"

    def resolve_path(self, raw_path: str) -> Path:
        path = Path(raw_path)
        if path.is_absolute():
            return path
        return (BASE_DIR / path).resolve()

    @property
    def upload_path(self) -> Path:
        return self.resolve_path(self.upload_dir)

    @property
    def vector_store_path(self) -> Path:
        return self.resolve_path(self.vector_store_dir)

    @property
    def metadata_path(self) -> Path:
        return self.resolve_path(self.metadata_file)

    def ensure_directories(self) -> None:
        self.resolve_path(self.data_dir).mkdir(parents=True, exist_ok=True)
        self.upload_path.mkdir(parents=True, exist_ok=True)
        self.vector_store_path.mkdir(parents=True, exist_ok=True)
        self.metadata_path.parent.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
