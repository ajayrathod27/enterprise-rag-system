from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.dependencies import AppContainer, get_container
from app.schemas import DocumentDeleteResponse, DocumentListResponse, DocumentRecord
from app.utils.validators import validate_upload_file

router = APIRouter(prefix="/api/v1/documents", tags=["Documents"])


@router.post(
    "",
    response_model=DocumentRecord,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and index a document",
)
async def upload_document(
    file: UploadFile = File(...),
    container: AppContainer = Depends(get_container),
) -> DocumentRecord:
    content = await file.read()
    safe_name, file_type = validate_upload_file(
        filename=file.filename,
        content=content,
        allowed_extensions=container.settings.allowed_extension_set,
        max_size_bytes=container.settings.max_upload_size_bytes,
    )
    return container.pipeline.create_and_process(
        filename=safe_name,
        file_type=file_type,
        content=content,
    )


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List uploaded documents",
)
def list_documents(
    container: AppContainer = Depends(get_container),
) -> DocumentListResponse:
    docs = container.document_store.list_all()
    return DocumentListResponse(documents=docs, total=len(docs))


@router.get(
    "/{document_id}",
    response_model=DocumentRecord,
    summary="Get document details and processing status",
)
def get_document(
    document_id: str,
    container: AppContainer = Depends(get_container),
) -> DocumentRecord:
    record = container.document_store.get(document_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' was not found.",
        )
    return record


@router.post(
    "/{document_id}/retry",
    response_model=DocumentRecord,
    summary="Retry processing for an existing document",
)
def retry_document(
    document_id: str,
    container: AppContainer = Depends(get_container),
) -> DocumentRecord:
    try:
        return container.pipeline.process_document(document_id)
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' was not found.",
        ) from exc


@router.delete(
    "/{document_id}",
    response_model=DocumentDeleteResponse,
    summary="Delete a document and its vector index entries",
)
def delete_document(
    document_id: str,
    container: AppContainer = Depends(get_container),
) -> DocumentDeleteResponse:
    deleted = container.pipeline.delete_document(document_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' was not found.",
        )
    return DocumentDeleteResponse(
        document_id=document_id,
        deleted=True,
        message="Document and its indexed content were deleted.",
    )
