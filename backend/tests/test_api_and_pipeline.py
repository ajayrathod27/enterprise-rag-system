from __future__ import annotations

import io
from pathlib import Path

import pytest
from docx import Document as DocxDocument
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.extractor import ExtractedPage, chunk_pages


def _make_docx_bytes(paragraphs: list[str]) -> bytes:
    doc = DocxDocument()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_minimal_pdf_bytes(text: str) -> bytes:
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content_stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET"
    objects = [
        "1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        "2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            "3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            "/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
        ),
        "4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        (
            f"5 0 obj << /Length {len(content_stream)} >> stream\n"
            f"{content_stream}\nendstream endobj\n"
        ),
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj.encode("latin-1"))
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        (
            f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(out)


@pytest.fixture
def test_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        data_dir=str(tmp_path / "data"),
        upload_dir=str(tmp_path / "data" / "uploads"),
        vector_store_dir=str(tmp_path / "data" / "vector_store"),
        metadata_file=str(tmp_path / "data" / "documents.json"),
        embedding_provider="local",
        llm_provider="local",
        chunk_size=300,
        chunk_overlap=50,
        max_upload_size_mb=1,
        relevance_threshold=0.1,
    )
    app = create_app(settings)
    return TestClient(app)


def test_health_endpoint(test_client: TestClient) -> None:
    res = test_client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["vector_store_ready"] is True
    assert "pdf" in body["allowed_extensions"]
    assert "docx" in body["allowed_extensions"]
    assert "txt" in body["allowed_extensions"]
    assert "openai_api_key" not in str(body).lower()
    assert "X-Request-ID" in res.headers


def test_upload_txt_docx_pdf_and_list(test_client: TestClient) -> None:
    txt_content = (
        "Annual Leave Policy: Full-time employees receive 22 days of paid annual leave "
        "each calendar year. Up to 5 unused days may be carried over into Q1."
    ).encode("utf-8")
    r_txt = test_client.post(
        "/api/v1/documents",
        files={"file": ("leave_policy.txt", txt_content, "text/plain")},
    )
    assert r_txt.status_code == 201
    txt_doc = r_txt.json()
    assert txt_doc["status"] == "ready"
    assert txt_doc["file_type"] == "txt"
    assert txt_doc["chunk_count"] >= 1

    docx_bytes = _make_docx_bytes(
        [
            "Expense Reimbursement Policy",
            "Business travel meals are reimbursed up to $75 per day with valid itemized receipts.",
        ]
    )
    r_docx = test_client.post(
        "/api/v1/documents",
        files={
            "file": (
                "expense_policy.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert r_docx.status_code == 201
    assert r_docx.json()["status"] == "ready"

    pdf_bytes = _make_minimal_pdf_bytes(
        "Remote Work Policy allows employees to work remotely up to three days per week."
    )
    r_pdf = test_client.post(
        "/api/v1/documents",
        files={"file": ("remote_work.pdf", pdf_bytes, "application/pdf")},
    )
    assert r_pdf.status_code == 201
    pdf_doc = r_pdf.json()
    assert pdf_doc["status"] == "ready"
    assert pdf_doc["file_type"] == "pdf"

    list_res = test_client.get("/api/v1/documents")
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 3


def test_validation_rejects_invalid_uploads(test_client: TestClient) -> None:
    # Unsupported extension
    r1 = test_client.post(
        "/api/v1/documents",
        files={"file": ("script.exe", b"MZbinary", "application/octet-stream")},
    )
    assert r1.status_code == 415

    # Empty file
    r2 = test_client.post(
        "/api/v1/documents",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert r2.status_code == 400

    # Fake PDF magic bytes
    r3 = test_client.post(
        "/api/v1/documents",
        files={"file": ("fake.pdf", b"not a real pdf", "application/pdf")},
    )
    assert r3.status_code == 400

    # Oversized file (> 1 MB configured in fixture)
    r4 = test_client.post(
        "/api/v1/documents",
        files={"file": ("big.txt", b"a" * (1024 * 1024 + 10), "text/plain")},
    )
    assert r4.status_code == 413


def test_ask_question_grounded_and_no_answer(test_client: TestClient) -> None:
    doc_bytes = (
        "Annual Leave Policy: Full-time employees receive 22 days of paid annual leave per year. "
        "Requests should be submitted at least two weeks in advance through the HR portal."
    ).encode("utf-8")
    up = test_client.post(
        "/api/v1/documents",
        files={"file": ("employee_handbook.txt", doc_bytes, "text/plain")},
    )
    assert up.status_code == 201
    doc_id = up.json()["document_id"]

    # Grounded question
    q_res = test_client.post(
        "/api/v1/questions",
        json={"question": "What is the annual leave policy for full-time employees?"},
    )
    assert q_res.status_code == 200
    body = q_res.json()
    assert body["found_answer"] is True
    assert "22 days" in body["answer"]
    assert len(body["sources"]) >= 1
    assert body["sources"][0]["document_id"] == doc_id
    assert body["sources"][0]["filename"] == "employee_handbook.txt"

    # Unrelated question -> no answer
    no_ans = test_client.post(
        "/api/v1/questions",
        json={"question": "What is the spacecraft launch trajectory to Mars?"},
    )
    assert no_ans.status_code == 200
    assert no_ans.json()["found_answer"] is False
    assert no_ans.json()["sources"] == []

    # Blank question rejected
    blank = test_client.post("/api/v1/questions", json={"question": "   "})
    assert blank.status_code == 422


def test_document_filter_and_delete_removes_from_retrieval(test_client: TestClient) -> None:
    r1 = test_client.post(
        "/api/v1/documents",
        files={
            "file": (
                "doc_a.txt",
                b"Security Policy: All laptops must use full-disk encryption and rotate passwords every 90 days.",
                "text/plain",
            )
        },
    )
    doc_a = r1.json()["document_id"]

    r2 = test_client.post(
        "/api/v1/documents",
        files={
            "file": (
                "doc_b.txt",
                b"Onboarding Guide: New hires attend orientation on Monday at 9 AM in Conference Room B.",
                "text/plain",
            )
        },
    )
    doc_b = r2.json()["document_id"]

    # Filtered to doc_b should not return doc_a security policy
    filtered = test_client.post(
        "/api/v1/questions",
        json={
            "question": "What is the laptop disk encryption policy?",
            "document_ids": [doc_b],
        },
    )
    assert filtered.status_code == 200
    assert filtered.json()["found_answer"] is False

    # Delete doc_a
    del_res = test_client.delete(f"/api/v1/documents/{doc_a}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True

    # Unknown document returns 404
    assert test_client.get(f"/api/v1/documents/{doc_a}").status_code == 404
    assert test_client.delete(f"/api/v1/documents/{doc_a}").status_code == 404

    # Deleted content must no longer be retrieved
    after_del = test_client.post(
        "/api/v1/questions",
        json={"question": "What is the laptop disk encryption policy?"},
    )
    assert after_del.status_code == 200
    assert after_del.json()["found_answer"] is False


def test_chunk_pages_overlap_and_metadata() -> None:
    long_text = " ".join(f"Sentence number {i} discusses enterprise policy." for i in range(40))
    chunks = chunk_pages(
        [ExtractedPage(text=long_text, page=3)],
        document_id="doc_test",
        filename="manual.pdf",
        chunk_size=200,
        chunk_overlap=40,
    )
    assert len(chunks) > 1
    assert all(c.document_id == "doc_test" for c in chunks)
    assert all(c.filename == "manual.pdf" for c in chunks)
    assert all(c.page == 3 for c in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
