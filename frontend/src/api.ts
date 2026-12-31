import type {
  DocumentDeleteResponse,
  DocumentListResponse,
  DocumentRecord,
  HealthResponse,
  QuestionResponse,
} from "./types";

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const data = await response.json();
    if (typeof data?.detail === "string" && data.detail.trim()) {
      return data.detail;
    }
    if (typeof data?.message === "string" && data.message.trim()) {
      return data.message;
    }
  } catch {
    // ignore json parse failure
  }
  return `Request failed with status ${response.status}.`;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
  });
  if (!response.ok) {
    const message = await parseErrorMessage(response);
    throw new ApiError(message, response.status);
  }
  return (await response.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health");
}

export function fetchDocuments(): Promise<DocumentListResponse> {
  return requestJson<DocumentListResponse>("/api/v1/documents");
}

export function fetchDocumentDetails(documentId: string): Promise<DocumentRecord> {
  return requestJson<DocumentRecord>(`/api/v1/documents/${encodeURIComponent(documentId)}`);
}

export function retryDocument(documentId: string): Promise<DocumentRecord> {
  return requestJson<DocumentRecord>(
    `/api/v1/documents/${encodeURIComponent(documentId)}/retry`,
    { method: "POST" }
  );
}

export function deleteDocument(documentId: string): Promise<DocumentDeleteResponse> {
  return requestJson<DocumentDeleteResponse>(
    `/api/v1/documents/${encodeURIComponent(documentId)}`,
    { method: "DELETE" }
  );
}

export function uploadDocument(
  file: File,
  onProgress?: (percent: number) => void
): Promise<DocumentRecord> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${BASE_URL}/api/v1/documents`);

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as DocumentRecord);
        } catch {
          reject(new ApiError("Unexpected response from server.", xhr.status));
        }
      } else {
        let message = `Upload failed with status ${xhr.status}.`;
        try {
          const parsed = JSON.parse(xhr.responseText);
          if (typeof parsed?.detail === "string") message = parsed.detail;
        } catch {
          // keep default
        }
        reject(new ApiError(message, xhr.status));
      }
    };

    xhr.onerror = () => {
      reject(new ApiError("Network error while uploading the document. Check that the backend server is running.", 0));
    };

    xhr.ontimeout = () => {
      reject(new ApiError("Upload timed out. Please try again with a smaller file or check your connection.", 0));
    };

    xhr.timeout = 120000;
    const formData = new FormData();
    formData.append("file", file);
    xhr.send(formData);
  });
}

export function askQuestion(
  question: string,
  documentIds?: string[]
): Promise<QuestionResponse> {
  const payload: { question: string; document_ids?: string[] } = { question };
  if (documentIds && documentIds.length > 0) {
    payload.document_ids = documentIds;
  }
  return requestJson<QuestionResponse>("/api/v1/questions", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
