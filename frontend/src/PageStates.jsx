// Shared loading / error / empty pieces so every page handles those three
// states the same way:
//   <LoadingState message="Loading…" />      spinner + text
//   <ErrorState message="…" onRetry={fn} />  error text + Retry button
//   <EmptyState title text>…actions…</EmptyState>  friendly message + next steps
//   <DemoLoadButton onLoaded={fn} />         one-click "Load the demo closet"

import { useState } from "react";
import apiClient from "./api/client";
import { useToast } from "./ToastContext";

export function LoadingState({ message }) {
  return (
    <div className="upload-progress" role="status" aria-live="polite">
      <span className="upload-spinner" aria-hidden="true" />
      <span>{message}</span>
    </div>
  );
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="page-error" role="alert">
      <p className="closet-status closet-status-error">{message}</p>
      {onRetry && (
        <button type="button" className="upload-secondary-btn" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

// `stacked` puts the actions in a centered column instead of a row.
export function EmptyState({ title, text, stacked, children }) {
  return (
    <div className="closet-empty">
      {title && <p className="closet-empty-title">{title}</p>}
      {text && <p className="closet-empty-text">{text}</p>}
      {children && <div className={`closet-empty-actions${stacked ? " closet-empty-actions-stacked" : ""}`}>{children}</div>}
    </div>
  );
}

// POST /closet/items/demo/load/ answers { message: "Successfully loaded N demo items." }
// (N is 0 when the demo closet was already loaded).
export function DemoLoadButton({ onLoaded, label = "Load the demo closet" }) {
  const { showToast } = useToast();
  const [busy, setBusy] = useState(false);

  async function load() {
    setBusy(true);
    try {
      const res = await apiClient.post("/closet/items/demo/load/");
      const count = Number(/(\d+)/.exec(res.data?.message ?? "")?.[1] ?? 0);
      showToast(count > 0 ? `${count} demo items added` : "The demo closet is already loaded.", "success");
      onLoaded?.();
    } catch (err) {
      console.error("Failed to load demo closet:", err);
      showToast("Couldn't load the demo closet.", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <button type="button" className="upload-secondary-btn" onClick={load} disabled={busy}>
      {busy ? "Loading demo closet…" : label}
    </button>
  );
}
