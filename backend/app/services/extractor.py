from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader
from pypdf.errors import FileNotDecryptedError, PdfReadError


class DocumentExtractionError(Exception):
    """Raised when a document cannot be extracted into searchable text."""


@dataclass(frozen=True)
class ExtractedPage:
    text: str
    page: int | None


@dataclass(frozen=True)
class DocumentChunk:
    document_id: str
    filename: str
    text: str
    chunk_index: int
    page: int | None = None


_HORIZONTAL_WS = re.compile(r"[ \t]+")
_EXCESS_NEWLINES = re.compile(r"\n{3,}")


def normalize_text(raw: str) -> str:
    """Conservatively normalize extracted text while preserving paragraph breaks."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    lines = [_HORIZONTAL_WS.sub(" ", line).strip() for line in text.split("\n")]
    normalized = "\n".join(lines)
    normalized = _EXCESS_NEWLINES.sub("\n\n", normalized)
    return normalized.strip()


def extract_pages(file_path: Path, file_type: str) -> list[ExtractedPage]:
    ext = file_type.lower().lstrip(".")
    if ext == "pdf":
        return _extract_pdf(file_path)
    if ext == "docx":
        return _extract_docx(file_path)
    if ext == "txt":
        return _extract_txt(file_path)
    raise DocumentExtractionError(f"Unsupported file format: {ext.upper()}.")


def _extract_pdf(file_path: Path) -> list[ExtractedPage]:
    try:
        reader = PdfReader(str(file_path))
    except PdfReadError as exc:
        raise DocumentExtractionError(
            "Unable to read PDF file. It may be corrupted or unsupported."
        ) from exc
    except Exception as exc:
        raise DocumentExtractionError(
            "Unexpected error while opening the PDF file."
        ) from exc

    if reader.is_encrypted:
        try:
            decrypted = reader.decrypt("")
            if not decrypted:
                raise DocumentExtractionError(
                    "Password-protected PDF files are not supported."
                )
        except DocumentExtractionError:
            raise
        except Exception as exc:
            raise DocumentExtractionError(
                "Password-protected PDF files are not supported."
            ) from exc

    pages: list[ExtractedPage] = []
    try:
        for idx, page in enumerate(reader.pages, start=1):
            raw_text = page.extract_text() or ""
            cleaned = normalize_text(raw_text)
            if cleaned:
                pages.append(ExtractedPage(text=cleaned, page=idx))
    except FileNotDecryptedError as exc:
        raise DocumentExtractionError(
            "Password-protected PDF files are not supported."
        ) from exc
    except PdfReadError as exc:
        raise DocumentExtractionError(
            "Unable to extract text from PDF due to file corruption."
        ) from exc

    if not pages:
        raise DocumentExtractionError(
            "No extractable text was found in this PDF. Scanned/image-only PDFs are not supported yet."
        )
    return pages


def _extract_docx(file_path: Path) -> list[ExtractedPage]:
    try:
        doc = DocxDocument(str(file_path))
    except Exception as exc:
        raise DocumentExtractionError(
            "Unable to read DOCX file. It may be corrupted or unsupported."
        ) from exc

    blocks: list[str] = []
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            blocks.append(text)

    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                blocks.append(" | ".join(cells))

    combined = normalize_text("\n\n".join(blocks))
    if not combined:
        raise DocumentExtractionError(
            "No extractable text was found in this DOCX document."
        )
    return [ExtractedPage(text=combined, page=None)]


def _extract_txt(file_path: Path) -> list[ExtractedPage]:
    try:
        raw_bytes = file_path.read_bytes()
    except OSError as exc:
        raise DocumentExtractionError("Unable to read the uploaded text file.") from exc

    try:
        decoded = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        decoded = raw_bytes.decode("latin-1", errors="replace")

    cleaned = normalize_text(decoded)
    if not cleaned:
        raise DocumentExtractionError(
            "No extractable text was found in this TXT file."
        )
    return [ExtractedPage(text=cleaned, page=None)]


def chunk_pages(
    pages: list[ExtractedPage],
    *,
    document_id: str,
    filename: str,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> list[DocumentChunk]:
    """Split extracted pages into overlapping chunks while preserving page metadata."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size.")

    chunks: list[DocumentChunk] = []
    chunk_index = 0

    for page_item in pages:
        text = page_item.text.strip()
        if not text:
            continue

        for piece in _split_text_with_overlap(text, chunk_size, chunk_overlap):
            cleaned_piece = piece.strip()
            if not cleaned_piece:
                continue
            chunks.append(
                DocumentChunk(
                    document_id=document_id,
                    filename=filename,
                    text=cleaned_piece,
                    chunk_index=chunk_index,
                    page=page_item.page,
                )
            )
            chunk_index += 1

    return chunks


def _split_text_with_overlap(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    if len(text) <= chunk_size:
        return [text]

    pieces: list[str] = []
    start = 0
    text_len = len(text)
    separators = ("\n\n", "\n", ". ", " ")

    while start < text_len:
        end = min(start + chunk_size, text_len)
        if end < text_len:
            # Prefer snapping the split boundary to a natural paragraph/sentence/word break.
            window_start = start + int(chunk_size * 0.55)
            split_pos = -1
            for sep in separators:
                candidate = text.rfind(sep, window_start, end)
                if candidate != -1:
                    split_pos = candidate + len(sep)
                    break
            if split_pos != -1 and split_pos > start:
                end = split_pos

        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)

        if end >= text_len:
            break

        next_start = max(end - chunk_overlap, start + 1)
        start = next_start

    return pieces
