import { Eye, FileText, RefreshCw, Trash2, UploadCloud } from "lucide-react";
import type { DocumentRecord } from "../types";
import { formatFileSize, formatTimestamp } from "../utils/format";
import { StatusBadge } from "./StatusBadge";

interface DocumentsViewProps {
  documents: DocumentRecord[];
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
  onOpenUpload: () => void;
  onViewDetails: (doc: DocumentRecord) => void;
  onRequestDelete: (doc: DocumentRecord) => void;
}

export function DocumentsView({
  documents,
  loading,
  error,
  onRefresh,
  onOpenUpload,
  onViewDetails,
  onRequestDelete,
}: DocumentsViewProps) {
  return (
    <section className="page-container" aria-label="Documents management">
      <div className="page-header">
        <div>
          <h1 className="page-title">Documents</h1>
          <p className="page-subtitle">
            Upload PDF, DOCX, or TXT files to make them searchable in your assistant.
          </p>
        </div>
        <div className="page-actions">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onRefresh}
            disabled={loading}
            aria-label="Refresh document list"
          >
            <RefreshCw size={15} className={loading ? "spin" : ""} aria-hidden="true" />
            <span>Refresh</span>
          </button>
          <button type="button" className="btn btn-primary" onClick={onOpenUpload}>
            <UploadCloud size={16} aria-hidden="true" />
            <span>Upload Document</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          <span>{error}</span>
        </div>
      )}

      {loading && documents.length === 0 ? (
        <div className="card empty-state">
          <RefreshCw size={24} className="spin muted-icon" aria-hidden="true" />
          <p className="empty-text">Loading documents...</p>
        </div>
      ) : documents.length === 0 ? (
        <div className="card empty-state">
          <div className="empty-icon-wrap">
            <FileText size={28} aria-hidden="true" />
          </div>
          <h2 className="empty-title">No documents uploaded yet</h2>
          <p className="empty-text">
            Upload your first PDF, DOCX, or TXT document to start asking grounded questions.
          </p>
          <button type="button" className="btn btn-primary" onClick={onOpenUpload}>
            <UploadCloud size={16} aria-hidden="true" />
            <span>Upload Document</span>
          </button>
        </div>
      ) : (
        <div className="card table-card">
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">File name</th>
                  <th scope="col">File type</th>
                  <th scope="col">Size</th>
                  <th scope="col">Uploaded</th>
                  <th scope="col">Status</th>
                  <th scope="col" className="col-actions">Actions</th>
                </tr>
              </thead>
              <tbody>
                {documents.map((doc) => (
                  <tr key={doc.document_id}>
                    <td>
                      <div className="file-cell">
                        <FileText size={16} className="file-cell-icon" aria-hidden="true" />
                        <div className="file-cell-info">
                          <span className="file-cell-name">{doc.filename}</span>
                          {doc.status === "failed" && doc.error_message && (
                            <span className="file-cell-error">{doc.error_message}</span>
                          )}
                        </div>
                      </div>
                    </td>
                    <td>
                      <span className="type-pill">{doc.file_type.toUpperCase()}</span>
                    </td>
                    <td className="muted-cell">{formatFileSize(doc.file_size)}</td>
                    <td className="muted-cell">{formatTimestamp(doc.upload_timestamp)}</td>
                    <td>
                      <StatusBadge status={doc.status} />
                    </td>
                    <td className="col-actions">
                      <div className="row-actions">
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          onClick={() => onViewDetails(doc)}
                          aria-label={`View details for ${doc.filename}`}
                        >
                          <Eye size={15} aria-hidden="true" />
                          <span>Details</span>
                        </button>
                        <button
                          type="button"
                          className="btn btn-ghost-danger btn-sm"
                          onClick={() => onRequestDelete(doc)}
                          aria-label={`Delete ${doc.filename}`}
                        >
                          <Trash2 size={15} aria-hidden="true" />
                          <span>Delete</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}
