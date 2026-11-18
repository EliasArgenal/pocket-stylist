// App-wide toast notifications.
//
// Any screen calls useToast() for a showToast(message, variant, options)
// function -- variant is "success" (default) or "error". Toasts stack in the
// bottom-right corner, auto-dismiss after a few seconds, and can also be
// dismissed by clicking them.
//
// options (all optional) add an action button to the toast, e.g. Undo:
//   { actionLabel: "Undo", onAction: () => {...}, duration: 8000 }
// Clicking the action dismisses the toast and then runs onAction. A toast
// with an action stays up for `duration` ms (default 8000). State lives here instead of per-page so a
// toast from any screen (closet edit/delete, outfit rating/creation,
// removal, unsave) renders the same way with no per-page setup beyond
// calling the hook.

import { createContext, useCallback, useContext, useRef, useState } from "react";

const ToastContext = createContext(null);

const AUTO_DISMISS_MS = 3500;
const ACTION_DISMISS_MS = 8000;

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const nextId = useRef(0);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback(
    (message, variant = "success", options = {}) => {
      const id = nextId.current++;
      const { actionLabel, onAction, duration } = options;
      const hasAction = Boolean(actionLabel && onAction);
      setToasts((prev) => [...prev, { id, message, variant, actionLabel, onAction: hasAction ? onAction : null }]);
      setTimeout(() => dismissToast(id), duration ?? (hasAction ? ACTION_DISMISS_MS : AUTO_DISMISS_MS));
    },
    [dismissToast]
  );

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      <div className="toast-stack" role="status" aria-live="polite">
        {toasts.map((t) =>
          t.onAction ? (
            // A toast with an action button can't itself be a <button>.
            <div key={t.id} className={`toast toast-${t.variant} toast-with-action`}>
              <span className="toast-message">{t.message}</span>
              <button
                type="button"
                className="toast-action"
                onClick={() => {
                  dismissToast(t.id);
                  t.onAction();
                }}
              >
                {t.actionLabel}
              </button>
            </div>
          ) : (
            <button
              type="button"
              key={t.id}
              className={`toast toast-${t.variant}`}
              onClick={() => dismissToast(t.id)}
            >
              {t.message}
            </button>
          )
        )}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast must be used within a ToastProvider");
  }
  return ctx;
}
