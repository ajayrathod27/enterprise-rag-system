import { useCallback, useEffect, useState } from "react";
import {
  FileText,
  Menu,
  MessageSquare,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  askQuestion,
  deleteDocument,
  fetchDocuments,
  fetchHealth,
  retryDocument,
} from "./api";
import { ChatView } from "./components/ChatView";
import { DeleteConfirmModal } from "./components/DeleteConfirmModal";
import { DocumentDetailsModal } from "./components/DocumentDetailsModal";
import { DocumentsView } from "./components/DocumentsView";
import { UploadModal } from "./components/UploadModal";
import type { ChatMessage, DocumentRecord, HealthResponse } from "./types";

type ActiveTab = "chat" | "documents";

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("chat");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);

  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [docsLoading, setDocsLoading] = useState(true);
  const [docsError, setDocsError] = useState<string | null>(null);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [sending, setSending] = useState(false);

  const [uploadOpen, setUploadOpen] = useState(false);
  const [detailsDoc, setDetailsDoc] = useState<DocumentRecord | null>(null);
  const [retrying, setRetrying] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<DocumentRecord | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const showToast = (msg: string) => {
    setToast(msg);
    window.setTimeout(() => {
      setToast((curr) => (curr === msg ? null : curr));
    }, 3500);
  };

  const loadHealth = useCallback(async () => {
    try {
      const data = await fetchHealth();
      setHealth(data);
      setBackendOnline(true);
    } catch {
      setBackendOnline(false);
    }
  }, []);

  const loadDocuments = useCallback(async () => {
    setDocsLoading(true);
    setDocsError(null);
    try {
      const data = await fetchDocuments();
      setDocuments(data.documents);
      // Drop any selected document IDs that no longer exist or aren't ready
      const readySet = new Set(
        data.documents.filter((d) => d.status === "ready").map((d) => d.document_id)
      );
      setSelectedDocIds((prev) => prev.filter((id) => readySet.has(id)));
    } catch (err) {
      setDocsError(
        err instanceof Error ? err.message : "Unable to load uploaded documents."
      );
    } finally {
      setDocsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadHealth();
    loadDocuments();
  }, [loadHealth, loadDocuments]);

  const readyDocuments = documents.filter((d) => d.status === "ready");
  const allowedExtensions = health?.allowed_extensions || ["pdf", "docx", "txt"];
  const maxUploadSizeMb = health?.max_upload_size_mb || 25;

  const handleUploaded = (doc: DocumentRecord) => {
    setDocuments((prev) => [doc, ...prev.filter((d) => d.document_id !== doc.document_id)]);
    loadHealth();
    if (doc.status === "ready") {
      showToast(`"${doc.filename}" is indexed and ready for questions.`);
    }
  };

  const handleRetry = async (documentId: string) => {
    setRetrying(true);
    try {
      const updated = await retryDocument(documentId);
      setDocuments((prev) =>
        prev.map((d) => (d.document_id === documentId ? updated : d))
      );
      setDetailsDoc(updated);
      loadHealth();
      if (updated.status === "ready") {
        showToast(`"${updated.filename}" was successfully re-indexed.`);
      }
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Retry failed.");
    } finally {
      setRetrying(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await deleteDocument(deleteTarget.document_id);
      setDocuments((prev) =>
        prev.filter((d) => d.document_id !== deleteTarget.document_id)
      );
      setSelectedDocIds((prev) =>
        prev.filter((id) => id !== deleteTarget.document_id)
      );
      if (detailsDoc?.document_id === deleteTarget.document_id) {
        setDetailsDoc(null);
      }
      showToast(`Deleted "${deleteTarget.filename}".`);
      setDeleteTarget(null);
      loadHealth();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Failed to delete document.");
    } finally {
      setDeleting(false);
    }
  };

  const handleSendQuestion = async (question: string) => {
    const userMsg: ChatMessage = {
      id: `u_${Date.now()}`,
      role: "user",
      content: question,
      timestamp: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setSending(true);

    try {
      const res = await askQuestion(question, selectedDocIds);
      const assistantMsg: ChatMessage = {
        id: `a_${Date.now()}`,
        role: "assistant",
        content: res.answer,
        timestamp: new Date().toISOString(),
        foundAnswer: res.found_answer,
        sources: res.sources,
        mode: res.mode,
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err) {
      const errorMsg: ChatMessage = {
        id: `e_${Date.now()}`,
        role: "assistant",
        content:
          err instanceof Error
            ? err.message
            : "Something went wrong while generating the answer.",
        timestamp: new Date().toISOString(),
        isError: true,
      };
      setMessages((prev) => [...prev, errorMsg]);
    } finally {
      setSending(false);
    }
  };

  const handleToggleDocFilter = (documentId: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(documentId)
        ? prev.filter((id) => id !== documentId)
        : [...prev, documentId]
    );
  };

  const switchTab = (tab: ActiveTab) => {
    setActiveTab(tab);
    setMobileNavOpen(false);
  };

  return (
    <div className="app-shell">
      <header className="top-header">
        <div className="header-left">
          <button
            type="button"
            className="icon-button mobile-menu-btn"
            onClick={() => setMobileNavOpen((prev) => !prev)}
            aria-label="Toggle navigation menu"
            aria-expanded={mobileNavOpen}
          >
            {mobileNavOpen ? <X size={20} /> : <Menu size={20} />}
          </button>

          <div className="brand">
            <div className="brand-mark" aria-hidden="true">
              <ShieldCheck size={18} />
            </div>
            <div>
              <span className="brand-name">DocuMind</span>
              <span className="brand-tag">Enterprise RAG</span>
            </div>
          </div>

          <nav className={`header-nav ${mobileNavOpen ? "header-nav-open" : ""}`} aria-label="Primary navigation">
            <button
              type="button"
              className={`nav-link ${activeTab === "chat" ? "nav-link-active" : ""}`}
              onClick={() => switchTab("chat")}
            >
              <MessageSquare size={16} aria-hidden="true" />
              <span>Ask Questions</span>
            </button>
            <button
              type="button"
              className={`nav-link ${activeTab === "documents" ? "nav-link-active" : ""}`}
              onClick={() => switchTab("documents")}
            >
              <FileText size={16} aria-hidden="true" />
              <span>Documents</span>
              <span className="nav-count">{documents.length}</span>
            </button>
          </nav>
        </div>

        <div className="header-right">
          <span
            className={`service-pill ${
              backendOnline === true
                ? "service-online"
                : backendOnline === false
                ? "service-offline"
                : ""
            }`}
            title={
              health
                ? `Vector store: ${health.vector_store_backend} · LLM: ${health.llm_provider}`
                : "Checking backend status"
            }
          >
            <span className="service-dot" aria-hidden="true" />
            <span>
              {backendOnline === true
                ? "Service online"
                : backendOnline === false
                ? "Backend offline"
                : "Connecting..."}
            </span>
          </span>
        </div>
      </header>

      <main className="main-workspace">
        {activeTab === "chat" ? (
          <ChatView
            messages={messages}
            readyDocuments={readyDocuments}
            selectedDocIds={selectedDocIds}
            sending={sending}
            onToggleDocFilter={handleToggleDocFilter}
            onClearDocFilter={() => setSelectedDocIds([])}
            onSendQuestion={handleSendQuestion}
            onClearChat={() => setMessages([])}
            onOpenUpload={() => setUploadOpen(true)}
          />
        ) : (
          <DocumentsView
            documents={documents}
            loading={docsLoading}
            error={docsError}
            onRefresh={loadDocuments}
            onOpenUpload={() => setUploadOpen(true)}
            onViewDetails={(doc) => setDetailsDoc(doc)}
            onRequestDelete={(doc) => setDeleteTarget(doc)}
          />
        )}
      </main>

      <UploadModal
        isOpen={uploadOpen}
        allowedExtensions={allowedExtensions}
        maxUploadSizeMb={maxUploadSizeMb}
        onClose={() => setUploadOpen(false)}
        onUploaded={handleUploaded}
      />

      <DocumentDetailsModal
        document={detailsDoc}
        retrying={retrying}
        onClose={() => setDetailsDoc(null)}
        onRetry={handleRetry}
      />

      <DeleteConfirmModal
        document={deleteTarget}
        deleting={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
      />

      {toast && (
        <div className="toast" role="status" aria-live="polite">
          {toast}
        </div>
      )}
    </div>
  );
}
