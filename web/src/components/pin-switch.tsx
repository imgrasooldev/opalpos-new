"use client";

import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { Icon } from "@/components/icons";
import { rememberPinSwitch } from "@/components/start-drawer";

const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "", "0", "back"];

/** Header button + 4-digit PIN pad: another person (or the admin, with their own PIN) takes over this device. */
export function PinSwitch() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="flex h-10 items-center gap-2 rounded-xl px-3 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
        title="Switch user with a PIN"
      >
        <Icon name="lock" className="h-4 w-4" />
        <span className="hidden sm:inline">Switch user</span>
      </button>
      {/* On body: the header's blur would otherwise trap a fixed dialog inside it. */}
      {open &&
        createPortal(<PinPad onClose={() => setOpen(false)} />, document.body)}
    </>
  );
}

function PinPad({ onClose }: { onClose: () => void }) {
  const [pin, setPin] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = useCallback(async (code: string) => {
    setBusy(true);
    setError(null);
    try {
      const response = await fetch("/api/auth/pin", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin: code }),
      });
      if (response.ok) {
        rememberPinSwitch();
        window.location.reload();
        return;
      }
      const json = await response.json().catch(() => null);
      setError(json?.error?.message ?? "Wrong PIN.");
    } catch {
      setError("Cannot reach the server. Check your connection.");
    }
    setPin("");
    setBusy(false);
  }, []);

  const press = useCallback(
    (key: string) => {
      if (busy) return;
      if (key === "back") {
        setPin((value) => value.slice(0, -1));
        return;
      }
      if (!/^[0-9]$/.test(key)) return;
      setPin((value) => {
        if (value.length >= 4) return value;
        const next = value + key;
        if (next.length === 4) void submit(next);
        return next;
      });
    },
    [busy, submit],
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
      else if (event.key === "Backspace") press("back");
      else press(event.key);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose, press]);

  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <div className="dialog-in relative w-full max-w-xs rounded-2xl bg-white p-6 text-center shadow-2xl">
        <h2 className="text-lg font-bold text-navy">Switch user</h2>
        <p className="mt-1 text-sm text-muted">Type your 4-digit PIN.</p>
        <div
          className="my-5 flex justify-center gap-3"
          aria-label={`${pin.length} of 4 digits`}
        >
          {[0, 1, 2, 3].map((i) => (
            <span
              key={i}
              className={`h-3.5 w-3.5 rounded-full ${i < pin.length ? "bg-accent" : "bg-slate-200"}`}
            />
          ))}
        </div>
        {error && (
          <p className="mb-4 rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-600">
            {error}
          </p>
        )}
        <div className="grid grid-cols-3 gap-2">
          {KEYS.map((key) =>
            key === "" ? (
              <span key="blank" />
            ) : (
              <button
                key={key}
                type="button"
                disabled={busy}
                onClick={() => press(key)}
                className="h-14 rounded-xl bg-slate-50 text-xl font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-100 disabled:opacity-50"
                aria-label={key === "back" ? "Delete last digit" : key}
              >
                {key === "back" ? "⌫" : key}
              </button>
            ),
          )}
        </div>
        <button
          type="button"
          onClick={onClose}
          className="mt-4 text-sm font-semibold text-muted hover:text-navy"
        >
          Cancel
        </button>
      </div>
    </div>
  );
}
