import { AlertCircle, CheckCircle2, Clock, Loader2 } from "lucide-react";
import type { DocumentStatus } from "../types";

interface StatusBadgeProps {
  status: DocumentStatus;
}

const STATUS_META: Record<
  DocumentStatus,
  { label: string; className: string }
> = {
  uploaded: { label: "Uploaded", className: "badge badge-uploaded" },
  processing: { label: "Processing", className: "badge badge-processing" },
  ready: { label: "Ready", className: "badge badge-ready" },
  failed: { label: "Failed", className: "badge badge-failed" },
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const meta = STATUS_META[status];
  return (
    <span className={meta.className} role="status" aria-label={`Status: ${meta.label}`}>
      {status === "uploaded" && <Clock size={14} aria-hidden="true" />}
      {status === "processing" && <Loader2 size={14} className="spin" aria-hidden="true" />}
      {status === "ready" && <CheckCircle2 size={14} aria-hidden="true" />}
      {status === "failed" && <AlertCircle size={14} aria-hidden="true" />}
      <span>{meta.label}</span>
    </span>
  );
}
