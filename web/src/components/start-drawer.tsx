"use client";

import { useEffect, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { can, type Me } from "@/components/shop-shell";
import { money } from "@/lib/catalog";
import { dateTime, type Here } from "@/lib/registers";

/** Fired on window after a drawer starts, so the open page reads its register again. */
export const DRAWER_STARTED = "opalpos:drawer-started";
/** Fired on window to ask for the start screen (e.g. the "Start it" link on Sell). */
export const ASK_DRAWER = "opalpos:ask-drawer";

const FROM_PIN = "drawer-from-pin";
const NOT_NOW = "drawer-not-now";

/** Called just before the page reloads for the person whose PIN was typed. */
export function rememberPinSwitch() {
  try {
    sessionStorage.setItem(FROM_PIN, "1");
    sessionStorage.removeItem(NOT_NOW);
  } catch {
    // Private mode without storage: the Sell page still asks.
  }
}

function stored(key: string): boolean {
  try {
    return sessionStorage.getItem(key) !== null;
  } catch {
    return false;
  }
}

type Result = { error: string | null; code?: string };

async function start(body: unknown): Promise<Result> {
  try {
    const response = await fetch("/api/shop/register/drawer/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (response.ok) return { error: null };
    const json = await response.json().catch(() => null);
    return {
      code: json?.error?.code,
      error:
        json?.error?.details?.[0]?.message ??
        json?.error?.message ??
        "Something went wrong.",
    };
  } catch {
    return { error: "Cannot reach the server." };
  }
}

/**
 * The first PIN of the day starts this register's drawer: by itself when the shop has a usual
 * starting cash, otherwise it asks for the amount. Sell asks too while the drawer isn't started.
 */
export function DrawerPrompt({ me, active }: { me: Me; active: string }) {
  const feedback = useFeedback();
  const [here, setHere] = useState<Here | null>(null);
  const allowed = can(me, "drawer.use");

  useEffect(() => {
    if (!allowed) return;
    let live = true;

    async function check(asked: boolean) {
      const fromPin = stored(FROM_PIN);
      if (!asked && !fromPin && (active !== "/sell" || stored(NOT_NOW))) return;
      const response = await fetch("/api/shop/register").catch(() => null);
      if (!live) return;
      if (fromPin) sessionStorage.removeItem(FROM_PIN);
      if (!response?.ok) return; // not a register
      const place = (await response.json()) as Here;
      if (!live || place.device.drawer) return;
      if (!place.allowed_here || !place.can_use_drawer) return;
      if (fromPin && place.starting_cash !== null) {
        const result = await start({ opening_cash: place.starting_cash });
        if (!result.error) {
          feedback.toast(
            `Cash drawer started with ${money(place.starting_cash)}`,
          );
        }
        if (!result.error || result.code === "drawer_open") {
          window.dispatchEvent(new Event(DRAWER_STARTED));
          return;
        }
      }
      if (live) setHere(place);
    }

    const ask = () => void check(true);
    window.addEventListener(ASK_DRAWER, ask);
    const timer = setTimeout(() => void check(false), 0);
    return () => {
      live = false;
      clearTimeout(timer);
      window.removeEventListener(ASK_DRAWER, ask);
    };
  }, [active, allowed, feedback]);

  if (!here) return null;
  return (
    <StartDrawer
      here={here}
      onClose={() => {
        try {
          sessionStorage.setItem(NOT_NOW, "1");
        } catch {
          // Asked again next time.
        }
        setHere(null);
      }}
      onStarted={() => {
        setHere(null);
        feedback.toast("Cash drawer started");
        window.dispatchEvent(new Event(DRAWER_STARTED));
      }}
    />
  );
}

/** Starting cash, and the count of the last drawer when it ended by itself overnight. */
export function StartDrawer({
  here,
  onClose,
  onStarted,
}: {
  here: Here;
  onClose: () => void;
  onStarted: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [approval, setApproval] = useState<string | null>(null);
  const last = here.uncounted;

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    const result = await start({
      opening_cash: String(form.get("opening") ?? ""),
      last_counted: String(form.get("last") ?? "") || null,
      approver_pin: String(form.get("approver_pin") ?? "") || null,
    });
    setBusy(false);
    if (result.code === "approval_needed") setApproval(result.error);
    else if (result.error && result.code !== "drawer_open")
      setError(result.error);
    else onStarted();
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Start cash drawer"
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <form
        onSubmit={submit}
        className="dialog-in relative max-h-[90vh] w-full max-w-sm space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
      >
        <div>
          <h2 className="text-lg font-bold text-navy">Start cash drawer</h2>
          <p className="mt-1 text-sm text-muted">
            {here.device.name} · {here.device.branch_name}
          </p>
        </div>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        {last && (
          <div className="space-y-3 rounded-xl bg-amber-50 p-4">
            <p className="text-sm text-amber-800">
              The drawer from {dateTime(last.opened_at)} ended by itself and
              wasn&apos;t counted.
              {last.expected_cash !== null &&
                ` It should hold ${money(last.expected_cash)}.`}
            </p>
            <TextInput
              label="Cash left in it ($)"
              name="last"
              type="number"
              min={0}
              max={1000000}
              step="0.01"
              inputMode="decimal"
              autoFocus
              hint="Can't count it? Leave this empty; a manager can add it later."
            />
          </div>
        )}
        <TextInput
          label="Starting cash ($)"
          name="opening"
          type="number"
          min={0}
          max={1000000}
          step="0.01"
          required
          autoFocus={!last}
          inputMode="decimal"
          defaultValue={here.starting_cash ?? undefined}
          hint="What stays in the drawer to begin the day."
        />
        {approval && (
          <div className="space-y-3 rounded-xl bg-amber-50 p-4">
            <p className="text-sm font-semibold text-amber-800">{approval}</p>
            <TextInput
              label="Manager PIN"
              name="approver_pin"
              type="password"
              inputMode="numeric"
              pattern="[0-9]{4}"
              maxLength={4}
              required
              autoFocus
              autoComplete="off"
              hint="A manager types their own 4-digit PIN to approve."
            />
          </div>
        )}
        <div className="flex justify-end gap-3 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Not now
          </button>
          <SaveButton busy={busy}>
            {approval ? "Approve" : "Start drawer"}
          </SaveButton>
        </div>
      </form>
    </div>,
    document.body,
  );
}
