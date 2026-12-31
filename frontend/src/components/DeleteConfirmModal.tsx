import { AlertTriangle, X } from "lucide-react";
import type { DocumentRecord } from "../types";

interface DeleteConfirmModalProps {
  document: DocumentRecord | null;
  deleting: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export function DeleteConfirmModal({
  document,
  deleting,
  onCancel,
  onConfirm,
}: DeleteConfirmModalProps) {
  if (!document) return null;

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="delete-modal-title">
      <div className="modal-card modal-card-sm">
        <div className="modal-header">
          <div className="modal-title-with-icon">
            <AlertTriangle size={20} className="danger-text" aria-hidden="true" />
            <h2 id="delete-modal-title" className="modal-title">Delete Document</h2>
          </div>
          <button type="button" className="icon-button" onClick={onCancel} disabled={deleting} aria-label="Close delete confirmation">
            <X size={18} />
          </button>
        </div>
        <div className="modal-body">
          <p className="body-text">
            Are you sure you want to delete <strong>{document.filename}</strong>? Its original file
            and all indexed vector records will be permanently removed and it will no longer be
            searchable.
          </p>
        </div>
        <div className="modal-footer">
          <button type="button" className="btn btn-secondary" onClick={onCancel} disabled={deleting}>
            Cancel
          </button>
          <button type="button" className="btn btn-danger" onClick={onConfirm} disabled={deleting}>
            {deleting ? "Deleting..." : "Delete Document"}
          </button>
        </div>
      </div>
    </div>
  );
}
