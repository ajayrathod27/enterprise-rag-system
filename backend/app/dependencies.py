from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from app.config import Settings
from app.services.document_store import DocumentStore
from app.services.embeddings import EmbeddingProvider, build_embedding_provider
from app.services.pipeline import DocumentPipeline
from app.services.rag_service import RagService
from app.services.vector_store import FaissVectorStore, VectorStore


@dataclass
class AppContainer:
    settings: Settings
    document_store: DocumentStore
    embedding_provider: EmbeddingProvider
    vector_store: VectorStore
    pipeline: DocumentPipeline
    rag_service: RagService


def build_container(settings: Settings) -> AppContainer:
    settings.ensure_directories()
    document_store = DocumentStore(settings.metadata_path)
    embedding_provider = build_embedding_provider(settings)
    vector_store = FaissVectorStore(settings.vector_store_path)
    pipeline = DocumentPipeline(
        settings=settings,
        document_store=document_store,
        embedding_provider=embedding_provider,
        vector_store=vector_store,
    )
    rag_service = RagService(
        settings=settings,
        embedding_provider=embedding_provider,
        vector_store=vector_store,
    )
    return AppContainer(
        settings=settings,
        document_store=document_store,
        embedding_provider=embedding_provider,
        vector_store=vector_store,
        pipeline=pipeline,
        rag_service=rag_service,
    )


def get_container(request: Request) -> AppContainer:
    return request.app.state.container
