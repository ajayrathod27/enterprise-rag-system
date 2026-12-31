import { useRef, useState } from "react";
import { AlertCircle, CheckCircle2, FileText, UploadCloud, X } from "lucide-react";
import { uploadDocument } from "../api";
import type { DocumentRecord } from "../types";
import { formatFileSize } from "../utils/format";
import { StatusBadge } from "./StatusBadge";

interface UploadModalProps {
  isOpen: boolean;
  allowedExtensions: string[];
  maxUploadSizeMb: number;
  onClose: () => void;
  onUploaded: (doc: DocumentRecord) => void;
}

export function UploadModal({
  isOpen,
  allowedExtensions,
  maxUploadSizeMb,
  onClose,
  onUploaded,
}: UploadModalProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DocumentRecord | null>(null);

  if (!isOpen) return null;

  const allowedUpper = allowedExtensions.map((e) => e.toUpperCase()).join(", ");
  const acceptAttr = allowedExtensions.map((e) => `.${e.toLowerCase()}`).join(",");
  const maxBytes = maxUploadSizeMb * 1024 * 1024;

  const resetState = () => {
    setSelectedFile(null);
    setProgress(0);
    setError(null);
    setResult(null);
    setUploading(false);
    if (inputRef.current) inputRef.current.value = "";
  };

  const handleClose = () => {
    if (uploading) return;
    resetState();
    onClose();
  };

  const validateAndSelect = (file: File | undefined) => {
    setError(null);
    setResult(null);
    if (!file) return;

    const ext = file.name.split(".").pop()?.toLowerCase() || "";
    if (!allowedExtensions.map((e) => e.toLowerCase()).includes(ext)) {
      setSelectedFile(null);
      setError(`Unsupported file type ".${ext || "unknown"}". Please choose a ${allowedUpper} file.`);
      return;
    }
    if (file.size === 0) {
      setSelectedFile(null);
      setError("The selected file is empty. Please choose a document containing readable text.");
      return;
    }
    if (file.size > maxBytes) {
      setSelectedFile(null);
      setError(`File exceeds the maximum allowed size of ${maxUploadSizeMb} MB.`);
      return;
    }
    setSelectedFile(file);
  };

  const handleUpload = async () => {
    if (!selectedFile || uploading) return;
    setUploading(true);
    setError(null);
    setProgress(0);

    try {
      const record = await uploadDocument(selectedFile, (pct) => setProgress(pct));
      setResult(record);
      onUploaded(record);
      setSelectedFile(null);
      if (inputRef.current) inputRef.current.value = "";
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed. Please try again.");
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="upload-modal-title">
      <div className="modal-card">
        <div className="modal-header">
          <div>
            <h2 id="upload-modal-title" className="modal-title">Upload Document</h2>
            <p className="modal-subtitle">
              Supported formats: {allowedUpper} · Max size: {maxUploadSizeMb} MB
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={handleClose}
            disabled={uploading}
            aria-label="Close upload dialog"
          >
            <X size={18} />
          </button>
        </div>

        <div className="modal-body">
          <div
            className={`dropzone ${isDragging ? "dropzone-active" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setIsDragging(false);
              validateAndSelect(e.dataTransfer.files?.[0]);
            }}
          >
            <UploadCloud size={32} className="dropzone-icon" aria-hidden="true" />
            <p className="dropzone-text">Drag and drop your document here, or</p>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => inputRef.current?.click()}
              disabled={uploading}
            >
              Browse files
            </button>
            <input
              ref={inputRef}
              type="file"
              accept={acceptAttr}
              className="sr-only"
              onChange={(e) => validateAndSelect(e.target.files?.[0])}
              aria-label="Select document file"
            />
          </div>

          {selectedFile && (
            <div className="selected-file-card">
              <FileText size={18} className="accent-text" aria-hidden="true" />
              <div className="selected-file-meta">
                <div className="selected-file-name">{selectedFile.name}</div>
                <div className="selected-file-size">{formatFileSize(selectedFile.size)}</div>
              </div>
              {!uploading && (
                <button
                  type="button"
                  className="icon-button"
                  onClick={() => {
                    setSelectedFile(null);
                    if (inputRef.current) inputRef.current.value = "";
                  }}
                  aria-label="Remove selected file"
                >
                  <X size={16} />
                </button>
              )}
            </div>
          )}

          {uploading && (
            <div className="progress-wrap" aria-live="polite">
              <div className="progress-label">
                <span>{progress < 100 ? "Uploading document..." : "Extracting & indexing chunks..."}</span>
                <span>{progress}%</span>
              </div>
              <div className="progress-track">
                <div className="progress-bar" style={{ width: `${progress}%` }} />
              </div>
            </div>
          )}

          {error && (
            <div className="alert alert-error" role="alert">
              <AlertCircle size={16} aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}

          {result && (
            <div
              className={`alert ${result.status === "failed" ? "alert-error" : "alert-success"}`}
              role="status"
            >
              {result.status === "failed" ? (
                <AlertCircle size={16} aria-hidden="true" />
              ) : (
                <CheckCircle2 size={16} aria-hidden="true" />
              )}
              <div className="alert-content">
                <div className="alert-title-row">
                  <strong>{result.filename}</strong>
                  <StatusBadge status={result.status} />
                </div>
                {result.status === "ready" && (
                  <span>Indexed into {result.chunk_count} searchable chunks. Ready for questions.</span>
                )}
                {result.status === "failed" && (
                  <span>{result.error_message || "Document processing failed."}</span>
                )}
              </div>
            </div>
          )}
        </div>

        <div className="modal-footer">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleClose}
            disabled={uploading}
          >
            {result ? "Done" : "Cancel"}
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleUpload}
            disabled={!selectedFile || uploading}
          >
            {uploading ? "Processing..." : "Upload Document"}
          </button>
        </div>
      </div>
    </div>
  );
}
