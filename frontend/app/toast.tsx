"use client";

import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { X } from "lucide-react";

// How long a message stays on screen.
const SHOW_MS = 6000;

const ToastContext = createContext<(text: string) => void>(() => {});

/** Shows `text` as a short message in the corner. For actions that failed. */
export function useToast() {
  return useContext(ToastContext);
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<{ id: number; text: string }[]>([]);
  const dismiss = useCallback((id: number) => setToasts((items) => items.filter((item) => item.id !== id)), []);
  const notify = useCallback((text: string) => {
    const id = Date.now() + Math.random();
    // The same message twice in a row shows once.
    setToasts((items) => (items.some((item) => item.text === text) ? items : [...items, { id, text }]));
    setTimeout(() => dismiss(id), SHOW_MS);
  }, [dismiss]);

  return <ToastContext.Provider value={notify}>
    {children}
    <div className="toasts" aria-live="assertive">
      {toasts.map((toast) => <div key={toast.id} className="toast" role="alert">
        <span>{toast.text}</span>
        <button className="toast-close" onClick={() => dismiss(toast.id)} aria-label="Dismiss"><X size={14} /></button>
      </div>)}
    </div>
  </ToastContext.Provider>;
}
