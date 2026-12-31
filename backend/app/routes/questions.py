from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies import AppContainer, get_container
from app.schemas import QuestionRequest, QuestionResponse
from app.services.embeddings import EmbeddingError
from app.services.rag_service import LLMGenerationError, NO_ANSWER_MESSAGE
from app.services.vector_store import VectorStoreError

router = APIRouter(prefix="/api/v1/questions", tags=["Questions"])


@router.post(
    "",
    response_model=QuestionResponse,
    summary="Ask a natural-language question across uploaded documents",
)
def ask_question(
    payload: QuestionRequest,
    container: AppContainer = Depends(get_container),
) -> QuestionResponse:
    ready_ids = container.document_store.ready_ids()

    if payload.document_ids:
        requested = set(payload.document_ids)
        allowed = requested & ready_ids
        if not allowed:
            return QuestionResponse(
                answer=NO_ANSWER_MESSAGE,
                found_answer=False,
                sources=[],
                mode=container.settings.resolved_llm_provider,
            )
    else:
        allowed = ready_ids
        if not allowed:
            return QuestionResponse(
                answer=NO_ANSWER_MESSAGE,
                found_answer=False,
                sources=[],
                mode=container.settings.resolved_llm_provider,
            )

    try:
        return container.rag_service.answer_question(
            payload.question,
            allowed_document_ids=allowed,
            top_k=payload.top_k,
        )
    except EmbeddingError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except VectorStoreError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
    except LLMGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
