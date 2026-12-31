from __future__ import annotations

from fastapi import APIRouter, Depends

from app.dependencies import AppContainer, get_container
from app.schemas import HealthResponse
from app.services.vector_store import FaissVectorStore

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check application health and safe runtime configuration",
)
def health_check(container: AppContainer = Depends(get_container)) -> HealthResponse:
    docs = container.document_store.list_all()
    ready_count = len(container.document_store.ready_ids())
    backend = (
        container.vector_store.backend_name
        if isinstance(container.vector_store, FaissVectorStore)
        else container.settings.vector_store_backend
    )
    return HealthResponse(
        status="ok",
        app_name=container.settings.app_name,
        vector_store_backend=backend,
        vector_store_ready=container.vector_store.is_ready(),
        embedding_provider=container.settings.resolved_embedding_provider,
        llm_provider=container.settings.resolved_llm_provider,
        max_upload_size_mb=container.settings.max_upload_size_mb,
        allowed_extensions=sorted(container.settings.allowed_extension_set),
        document_count=len(docs),
        ready_document_count=ready_count,
    )
