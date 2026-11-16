// App-wide toast notifications.
//
// Any screen calls useToast() for a showToast(message, variant) function
// -- variant is "success" (default) or "error". Toasts stack in the
// bottom-right corner, auto-dismiss after a few seconds, and can also be
// dismissed by clicking them. State lives here instead of per-page so a
// toast from any screen (closet edit/delete, outfit rating/creation,
// removal, unsave) renders the same way with no per-page setup beyond
// calling the hook.

import { createContext, useCallback, useContext, useRef, useState } from "react";

const ToastContext = createContext(null);

const AUTO_DISMISS_MS = 3500;

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const nextId = useRef(0);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback(
    (message, variant = "success") => {
      const id = nextId.current++;
      setToasts((prev) => [...prev, { id, message, variant }]);
      setTimeout(() => dismissToast(id), AUTO_DISMISS_MS);
    },
    [dismissToast]
  );

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      <div className="toast-stack" role="status" aria-live="polite">
        {toasts.map((t) => (
          <button
            type="button"
            key={t.id}
            className={`toast toast-${t.variant}`}
            onClick={() => dismissToast(t.id)}
          >
            {t.message}
          </button>
        ))}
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
