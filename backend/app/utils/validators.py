from __future__ import annotations

import io
import os
import re
import zipfile
from pathlib import Path

from fastapi import HTTPException, status


class FileValidationError(HTTPException):
    def __init__(self, detail: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        super().__init__(status_code=status_code, detail=detail)


_UNSAFE_FILENAME_CHARS = re.compile(r"[^\w.\- ()]")


def sanitize_display_filename(filename: str | None) -> str:
    if not filename:
        return "document"
    # Strip any path components to prevent traversal in displayed metadata.
    base = os.path.basename(filename.replace("\\", "/")).strip()
    base = _UNSAFE_FILENAME_CHARS.sub("_", base)
    return base[:255] if base else "document"


def extract_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower().lstrip(".")
    return ext


def validate_upload_file(
    filename: str | None,
    content: bytes,
    allowed_extensions: set[str],
    max_size_bytes: int,
) -> tuple[str, str]:
    """Validate file extension, size, emptiness, and magic bytes / structure.

    Returns (sanitized_filename, file_type).
    """
    safe_name = sanitize_display_filename(filename)
    ext = extract_extension(safe_name)

    if not ext or ext not in allowed_extensions:
        allowed_label = ", ".join(sorted(e.upper() for e in allowed_extensions))
        raise FileValidationError(
            f"Unsupported file type '.{ext or 'unknown'}'. Allowed formats: {allowed_label}.",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )

    if not content or len(content) == 0:
        raise FileValidationError(
            "Uploaded file is empty. Please upload a document containing readable text.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if len(content) > max_size_bytes:
        max_mb = max_size_bytes // (1024 * 1024)
        raise FileValidationError(
            f"File exceeds the maximum allowed size of {max_mb} MB.",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        )

    # Validate actual file content rather than trusting filename extension alone.
    if ext == "pdf":
        if not content.lstrip()[:5].startswith(b"%PDF-"):
            raise FileValidationError(
                "Invalid PDF file content. The file header does not match a valid PDF document."
            )
    elif ext == "docx":
        if not zipfile.is_zipfile(io.BytesIO(content)):
            raise FileValidationError(
                "Invalid DOCX file content. The file is corrupted or not a valid Word document."
            )
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                names = zf.namelist()
                if "word/document.xml" not in names:
                    raise FileValidationError(
                        "Invalid DOCX file structure. Missing required Word document content."
                    )
        except zipfile.BadZipFile as exc:
            raise FileValidationError(
                "Corrupted DOCX file. Unable to read archive contents."
            ) from exc
    elif ext == "txt":
        # Reject clearly binary content containing null bytes.
        if b"\x00" in content[:4096]:
            raise FileValidationError(
                "Invalid TXT file content. Binary files are not supported."
            )
        try:
            decoded = content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                decoded = content.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise FileValidationError(
                    "Unable to decode TXT file as readable text."
                ) from exc
        if not decoded.strip():
            raise FileValidationError(
                "Uploaded TXT file contains no readable text."
            )

    return safe_name, ext
