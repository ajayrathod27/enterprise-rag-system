import { RefreshCw, X } from "lucide-react";
import type { DocumentRecord } from "../types";
import { formatFileSize, formatTimestamp } from "../utils/format";
import { StatusBadge } from "./StatusBadge";

interface DocumentDetailsModalProps {
  document: DocumentRecord | null;
  retrying: boolean;
  onClose: () => void;
  onRetry: (documentId: string) => void;
}

export function DocumentDetailsModal({
  document,
  retrying,
  onClose,
  onRetry,
}: DocumentDetailsModalProps) {
  if (!document) return null;

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="details-modal-title">
      <div className="modal-card">
        <div className="modal-header">
          <div>
            <h2 id="details-modal-title" className="modal-title">Document Details</h2>
            <p className="modal-subtitle">{document.filename}</p>
          </div>
          <button type="button" className="icon-button" onClick={onClose} aria-label="Close details dialog">
            <X size={18} />
          </button>
        </div>

        <div className="modal-body">
          <dl className="details-grid">
            <div className="details-item">
              <dt>Status</dt>
              <dd><StatusBadge status={document.status} /></dd>
            </div>
            <div className="details-item">
              <dt>Document ID</dt>
              <dd className="mono">{document.document_id}</dd>
            </div>
            <div className="details-item">
              <dt>File type</dt>
              <dd>{document.file_type.toUpperCase()}</dd>
            </div>
            <div className="details-item">
              <dt>File size</dt>
              <dd>{formatFileSize(document.file_size)}</dd>
            </div>
            <div className="details-item">
              <dt>Uploaded</dt>
              <dd>{formatTimestamp(document.upload_timestamp)}</dd>
            </div>
            <div className="details-item">
              <dt>Indexed chunks</dt>
              <dd>{document.chunk_count}</dd>
            </div>
          </dl>

          {document.error_message && (
            <div className="alert alert-error" role="alert">
              <div className="alert-content">
                <strong>Processing Error</strong>
                <span>{document.error_message}</span>
              </div>
            </div>
          )}
        </div>

        <div className="modal-footer">
          {document.status === "failed" && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => onRetry(document.document_id)}
              disabled={retrying}
            >
              <RefreshCw size={15} className={retrying ? "spin" : ""} aria-hidden="true" />
              <span>{retrying ? "Retrying..." : "Retry Processing"}</span>
            </button>
          )}
          <button type="button" className="btn btn-primary" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
