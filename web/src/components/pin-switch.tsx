"use client";

import {
  useEffect,
  useEffectEvent,
  useState,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

import { Icon } from "@/components/icons";
import { FillingMark } from "@/components/logo";
import { rememberPinSwitch } from "@/components/start-drawer";
import { startClock } from "@/lib/idle-lock";

const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "Clear", "0", "Delete"];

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
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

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
        <PinKeys url="/api/auth/pin" onDone={() => window.location.reload()} />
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

/**
 * Four dots and a number pad (the keyboard works too); sends the PIN by itself after the 4th digit.
 * With `heading` it is a whole PIN screen: the logo on top fills with every digit, the heading under it.
 */
export function PinKeys({
  url,
  onDone,
  heading,
}: {
  url: string;
  onDone: () => void;
  heading?: ReactNode;
}) {
  const [pin, setPin] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(code: string) {
    setBusy(true);
    setError(null);
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin: code }),
      });
      if (response.ok) {
        rememberPinSwitch();
        startClock();
        onDone();
        return;
      }
      const json = await response.json().catch(() => null);
      setError(json?.error?.message ?? "Wrong PIN.");
    } catch {
      setError("Cannot reach the server. Check your connection.");
    }
    setPin("");
    setBusy(false);
  }

  function press(key: string) {
    if (busy) return;
    if (key === "Clear") {
      setPin("");
    } else if (key === "Delete") {
      setPin(pin.slice(0, -1));
    } else if (/^[0-9]$/.test(key) && pin.length < 4) {
      const next = pin + key;
      setPin(next);
      if (next.length === 4) void submit(next);
    }
  }

  const onKey = useEffectEvent((event: KeyboardEvent) => {
    press(event.key === "Backspace" ? "Delete" : event.key);
  });
  useEffect(() => {
    const listen = (event: KeyboardEvent) => onKey(event);
    document.addEventListener("keydown", listen);
    return () => document.removeEventListener("keydown", listen);
  }, []);

  return (
    <>
      {heading && (
        <div className="text-center">
          <FillingMark filled={pin.length} className="mx-auto h-24 w-24" />
          <div className="mt-5">{heading}</div>
        </div>
      )}
      <div
        role="status"
        className="my-6 flex justify-center gap-4"
        aria-label={`${pin.length} of 4 digits`}
      >
        {[0, 1, 2, 3].map((i) => (
          <span
            key={i}
            className={`h-[13px] w-[13px] rounded-full ring-[1.5px] ring-inset transition-colors ${i < pin.length ? "bg-accent ring-accent" : "ring-slate-300"}`}
          />
        ))}
      </div>
      {error && (
        <p
          role="alert"
          className="mb-4 rounded-xl bg-rose-50 px-3 py-2 text-center text-sm text-rose-600"
        >
          {error}
        </p>
      )}
      <div className="grid grid-cols-3 gap-3">
        {KEYS.map((key) => {
          const word = key.length > 1;
          return (
            <button
              key={key}
              type="button"
              disabled={busy}
              onClick={() => press(key)}
              className={`h-16 rounded-2xl transition disabled:opacity-50 ${
                word
                  ? "text-sm font-medium text-muted hover:text-navy"
                  : "bg-slate-50/70 text-[22px] font-medium text-navy hover:bg-slate-50 active:bg-slate-100"
              }`}
              aria-label={key === "Delete" ? "Delete last digit" : key}
            >
              {key}
            </button>
          );
        })}
      </div>
    </>
  );
}
