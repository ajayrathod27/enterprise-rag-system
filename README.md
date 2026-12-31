# AI-Powered Enterprise Document Question Answering System (RAG)

A full-stack Retrieval-Augmented Generation (RAG) application that lets users upload business documents (**PDF**, **DOCX**, and **TXT**), index them into a persistent vector database (**FAISS**), and ask natural-language questions answered strictly from the retrieved passages with verifiable source references.

## Project Structure

```text
enterprise-rag-system/
├── backend/                  # FastAPI + LangChain + FAISS backend
│   ├── app/
│   │   ├── main.py           # FastAPI app, middleware, error handlers
│   │   ├── config.py         # Centralized Pydantic settings
│   │   ├── schemas.py        # Request/response schemas
│   │   ├── dependencies.py   # Service container & DI
│   │   ├── routes/           # /health, /api/v1/documents, /api/v1/questions
│   │   ├── services/         # Extraction, embeddings, FAISS store, RAG, pipeline
│   │   └── utils/            # File validators & structured logging
│   ├── tests/                # Pytest + HTTPX integration & unit tests
│   ├── requirements.txt
│   └── .env.example
└── frontend/                 # React + Vite + TypeScript UI
    ├── src/
    │   ├── App.tsx           # Shell, navigation, state coordination
    │   ├── api.ts            # API client (XHR upload progress + fetch)
    │   ├── types.ts
    │   └── components/       # ChatView, DocumentsView, Modals, StatusBadge
    ├── package.json
    ├── vite.config.ts
    └── .env.example
```

## Quick Start

### 1. Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Optional: set OPENAI_API_KEY in .env to enable OpenAI embeddings & ChatOpenAI.
# When left blank, the system runs in built-in local fallback mode (hashing embeddings + grounded extractive QA).
uvicorn app.main:app --reload --port 8000
```

Interactive API docs are available at `http://localhost:8000/docs`.

### 2. Frontend (React + Vite)

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api` and `/health` to `http://127.0.0.1:8000` automatically.

## Running Backend Tests

```powershell
cd backend
.\.venv\Scripts\pytest -v
```

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/documents` | Upload, validate, extract, chunk, and index a document |
| `GET` | `/api/v1/documents` | List all uploaded documents and processing statuses |
| `GET` | `/api/v1/documents/{document_id}` | Get document metadata, chunk count, and error reason |
| `POST` | `/api/v1/documents/{document_id}/retry` | Retry processing a failed document |
| `DELETE` | `/api/v1/documents/{document_id}` | Delete the document file and its indexed vectors |
| `POST` | `/api/v1/questions` | Ask a question (optional `document_ids` filter) |
| `GET` | `/health` | Check application health and safe configuration |

## Security & Grounding Guarantees

- File uploads validate both extension and actual content signature (PDF header, DOCX ZIP structure, TXT decoding), enforce configurable size limits, and store files under generated UUID names.
- Retrieved document text is treated strictly as untrusted data inside the LLM system prompt to resist prompt injection.
- Answers are grounded in retrieved chunks with filename and page references; insufficient context returns a clear no-answer response.
- Deleting a document removes both the original file and its vectors from the persistent FAISS index.
- Secrets are read from environment variables and excluded via `.gitignore`.
