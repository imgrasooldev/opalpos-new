"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

import { Icon } from "@/components/icons";

type ConfirmOptions = {
  title: string;
  message?: string;
  confirmLabel?: string;
  danger?: boolean;
};

type Toast = { id: number; message: string; tone: "success" | "error" };

type Feedback = {
  confirm: (options: ConfirmOptions) => Promise<boolean>;
  toast: (message: string, tone?: Toast["tone"]) => void;
};

const FeedbackContext = createContext<Feedback | null>(null);

/** Our own confirm dialog and toasts, instead of the browser's confirm() and alert(). */
export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [dialog, setDialog] = useState<(ConfirmOptions & { resolve: (ok: boolean) => void }) | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextId = useRef(1);

  const confirm = useCallback(
    (options: ConfirmOptions) => new Promise<boolean>((resolve) => setDialog({ ...options, resolve })),
    [],
  );

  const toast = useCallback((message: string, tone: Toast["tone"] = "success") => {
    const id = nextId.current++;
    setToasts((list) => [...list, { id, message, tone }]);
    setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), 3500);
  }, []);

  function close(ok: boolean) {
    dialog?.resolve(ok);
    setDialog(null);
  }

  return (
    <FeedbackContext.Provider value={{ confirm, toast }}>
      {children}
      {dialog && <ConfirmDialog options={dialog} onClose={close} />}
      <div className="pointer-events-none fixed inset-x-0 bottom-6 z-[60] flex flex-col items-center gap-2 px-4">
        {toasts.map((t) => (
          <div
            key={t.id}
            role="status"
            className="toast-in pointer-events-auto flex items-center gap-3 theme-dark rounded-xl bg-raised px-4 py-3 text-sm font-medium shadow-2xl ring-1 ring-slate-200"
          >
            <span
              className={`flex h-6 w-6 items-center justify-center rounded-full ${
                t.tone === "success" ? "bg-teal/20 text-teal" : "bg-rose-500/20 text-rose-300"
              }`}
            >
              <Icon name={t.tone === "success" ? "check" : "bell"} className="h-3.5 w-3.5" />
            </span>
            {t.message}
          </div>
        ))}
      </div>
    </FeedbackContext.Provider>
  );
}

export function useFeedback(): Feedback {
  const value = useContext(FeedbackContext);
  if (!value) {
    throw new Error("useFeedback must be used inside FeedbackProvider");
  }
  return value;
}

function ConfirmDialog({ options, onClose }: { options: ConfirmOptions; onClose: (ok: boolean) => void }) {
  const confirmRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    confirmRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose(false);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center p-4" role="alertdialog" aria-modal="true">
      <div className="absolute inset-0 bg-overlay backdrop-blur-sm" onClick={() => onClose(false)} />
      <div className="dialog-in relative w-full max-w-sm rounded-2xl bg-white p-6 shadow-2xl">
        <span
          className={`flex h-12 w-12 items-center justify-center rounded-2xl ${
            options.danger ? "bg-rose-50 text-rose-500" : "bg-accent/10 text-accent"
          }`}
        >
          <Icon name={options.danger ? "pause" : "check"} />
        </span>
        <h2 className="mt-4 text-lg font-bold text-navy">{options.title}</h2>
        {options.message && <p className="mt-1.5 text-sm text-muted">{options.message}</p>}
        <div className="mt-6 flex gap-3">
          <button
            onClick={() => onClose(false)}
            className="h-11 flex-1 rounded-xl text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            ref={confirmRef}
            onClick={() => onClose(true)}
            className={`h-11 flex-1 rounded-xl text-sm font-semibold text-white ${
              options.danger ? "bg-rose-500 hover:bg-rose-600" : "bg-accent hover:bg-accent/90"
            }`}
          >
            {options.confirmLabel ?? "Confirm"}
          </button>
        </div>
      </div>
    </div>
  );
}
