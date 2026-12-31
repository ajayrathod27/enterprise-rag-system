import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  FileText,
  Filter,
  Loader2,
  Send,
  Sparkles,
  Trash2,
  UploadCloud,
} from "lucide-react";
import type { ChatMessage, DocumentRecord } from "../types";

interface ChatViewProps {
  messages: ChatMessage[];
  readyDocuments: DocumentRecord[];
  selectedDocIds: string[];
  sending: boolean;
  onToggleDocFilter: (documentId: string) => void;
  onClearDocFilter: () => void;
  onSendQuestion: (question: string) => void;
  onClearChat: () => void;
  onOpenUpload: () => void;
}

const EXAMPLE_QUESTIONS = [
  "What is the company's annual leave policy?",
  "Summarize the key eligibility rules and deadlines.",
  "What are the expense reimbursement limits?",
];

export function ChatView({
  messages,
  readyDocuments,
  selectedDocIds,
  sending,
  onToggleDocFilter,
  onClearDocFilter,
  onSendQuestion,
  onClearChat,
  onOpenUpload,
}: ChatViewProps) {
  const [input, setInput] = useState("");
  const [filterOpen, setFilterOpen] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const filterRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (filterRef.current && !filterRef.current.contains(event.target as Node)) {
        setFilterOpen(false);
      }
    };
    if (filterOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [filterOpen]);

  const trimmed = input.trim();
  const canSubmit = trimmed.length > 0 && !sending;

  const handleSubmit = (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!canSubmit) return;
    onSendQuestion(trimmed);
    setInput("");
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <section className="chat-layout" aria-label="Ask questions workspace">
      <div className="chat-toolbar">
        <div className="chat-toolbar-left">
          <div className="filter-popover-wrap" ref={filterRef}>
            <button
              type="button"
              className={`btn btn-secondary btn-sm ${selectedDocIds.length > 0 ? "btn-filter-active" : ""}`}
              onClick={() => setFilterOpen((prev) => !prev)}
              aria-expanded={filterOpen}
              aria-label="Filter documents for search"
            >
              <Filter size={14} aria-hidden="true" />
              <span>
                {selectedDocIds.length === 0
                  ? `All documents (${readyDocuments.length})`
                  : `${selectedDocIds.length} selected`}
              </span>
            </button>

            {filterOpen && (
              <div className="filter-popover" role="group" aria-label="Select documents to query">
                <div className="filter-popover-header">
                  <span>Scope search to documents</span>
                  {selectedDocIds.length > 0 && (
                    <button
                      type="button"
                      className="link-button"
                      onClick={onClearDocFilter}
                    >
                      Clear
                    </button>
                  )}
                </div>
                {readyDocuments.length === 0 ? (
                  <p className="filter-empty">No indexed documents available yet.</p>
                ) : (
                  <div className="filter-list">
                    {readyDocuments.map((doc) => {
                      const checked = selectedDocIds.includes(doc.document_id);
                      return (
                        <label key={doc.document_id} className="filter-option">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => onToggleDocFilter(doc.document_id)}
                          />
                          <span className="filter-option-name">{doc.filename}</span>
                        </label>
                      );
                    })}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        <div className="chat-toolbar-right">
          {messages.length > 0 && (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={onClearChat}
              disabled={sending}
            >
              <Trash2 size={14} aria-hidden="true" />
              <span>Clear conversation</span>
            </button>
          )}
        </div>
      </div>

      <div className="chat-scroll-area">
        <div className="chat-inner">
          {messages.length === 0 ? (
            <div className="welcome-card">
              <div className="welcome-icon">
                <Sparkles size={26} aria-hidden="true" />
              </div>
              <h1 className="welcome-title">Welcome to your Document Assistant</h1>
              <p className="welcome-subtitle">
                Upload your business documents, then ask questions in natural language to get
                grounded answers with verifiable source references.
              </p>

              {readyDocuments.length === 0 && (
                <button type="button" className="btn btn-primary" onClick={onOpenUpload}>
                  <UploadCloud size={16} aria-hidden="true" />
                  <span>Upload your first document</span>
                </button>
              )}

              <div className="example-questions">
                <span className="example-label">Try asking</span>
                <div className="example-grid">
                  {EXAMPLE_QUESTIONS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      className="example-chip"
                      onClick={() => setInput(q)}
                    >
                      “{q}”
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="message-list" aria-live="polite">
              {messages.map((msg) => (
                <article
                  key={msg.id}
                  className={`message-row ${msg.role === "user" ? "message-row-user" : "message-row-assistant"}`}
                >
                  <div
                    className={`message-bubble ${
                      msg.role === "user"
                        ? "bubble-user"
                        : msg.isError
                        ? "bubble-error"
                        : msg.foundAnswer === false
                        ? "bubble-no-answer"
                        : "bubble-assistant"
                    }`}
                  >
                    <div className="bubble-header">
                      <span className="bubble-role">
                        {msg.role === "user" ? "You" : "Document Assistant"}
                      </span>
                      {msg.role === "assistant" && msg.mode && !msg.isError && (
                        <span className="mode-tag">
                          {msg.mode === "openai" ? "OpenAI RAG" : "Local Extractive RAG"}
                        </span>
                      )}
                    </div>

                    <div className="bubble-content">
                      {msg.isError && <AlertCircle size={16} className="inline-icon" aria-hidden="true" />}
                      {msg.content}
                    </div>

                    {msg.role === "assistant" && msg.sources && msg.sources.length > 0 && (
                      <div className="sources-panel">
                        <div className="sources-header">
                          <BookOpen size={14} aria-hidden="true" />
                          <span>Sources ({msg.sources.length})</span>
                        </div>
                        <ul className="sources-list">
                          {msg.sources.map((src, idx) => (
                            <li key={`${src.document_id}-${src.chunk_index ?? idx}`} className="source-item">
                              <div className="source-top">
                                <span className="source-name">
                                  <FileText size={13} aria-hidden="true" />
                                  {src.filename}
                                </span>
                                <span className="source-meta">
                                  {src.page !== null ? `Page ${src.page}` : `Chunk ${(src.chunk_index ?? 0) + 1}`}
                                  {src.score !== null ? ` · ${(src.score * 100).toFixed(0)}% match` : ""}
                                </span>
                              </div>
                              {src.snippet && <p className="source-snippet">{src.snippet}</p>}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </article>
              ))}

              {sending && (
                <div className="message-row message-row-assistant">
                  <div className="message-bubble bubble-assistant loading-bubble" role="status">
                    <Loader2 size={16} className="spin accent-text" aria-hidden="true" />
                    <span>Searching uploaded documents and generating a grounded answer...</span>
                  </div>
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          )}
        </div>
      </div>

      <form className="composer-wrap" onSubmit={handleSubmit}>
        <div className="composer-inner">
          <label htmlFor="question-input" className="sr-only">
            Ask a question about your uploaded documents
          </label>
          <textarea
            id="question-input"
            className="composer-textarea"
            rows={2}
            placeholder="Ask a question about your uploaded documents... (Ctrl+Enter to send)"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={sending}
          />
          <button
            type="submit"
            className="btn btn-primary composer-send-btn"
            disabled={!canSubmit}
            aria-label="Send question"
          >
            <Send size={16} aria-hidden="true" />
            <span>Send</span>
          </button>
        </div>
      </form>
    </section>
  );
}
