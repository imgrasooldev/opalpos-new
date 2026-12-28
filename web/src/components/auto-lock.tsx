"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { Icon } from "@/components/icons";
import { PinKeys } from "@/components/pin-switch";
import {
  isIdle,
  LOCK_AFTER_MS,
  markActive,
  setScreenLocked,
  startClock,
} from "@/lib/idle-lock";

/**
 * A register left alone ends its session and shows the PIN pad over the page. The same person gets
 * their page back as it was (an open sale too); anyone else starts on a fresh one.
 */
export function AutoLock({ userId }: { userId: string }) {
  const [locked, setLocked] = useState(false);
  const loggedOut = useRef(false);
  const cover = useRef<HTMLDivElement>(null);

  const check = useCallback(async () => {
    if (!isIdle()) return;
    setScreenLocked(true);
    setLocked(true);
    if (loggedOut.current) return;
    // Tried again on the next check when the server can't be reached.
    loggedOut.current = await fetch("/api/auth/logout", { method: "POST" })
      .then((response) => response.ok)
      .catch(() => false);
  }, []);

  useEffect(() => {
    const first = setTimeout(check, 0);
    const timer = setInterval(check, 10_000);
    document.addEventListener("visibilitychange", check);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, [check]);

  useEffect(() => () => setScreenLocked(false), []);

  useEffect(() => {
    if (locked) return;
    const events = ["pointerdown", "pointermove", "keydown", "wheel"] as const;
    const options = { capture: true, passive: true };
    // A touch after the time is up (the timer sleeps with the computer) must not skip the lock.
    const touched = () => {
      if (isIdle()) void check();
      else markActive();
    };
    events.forEach((name) => window.addEventListener(name, touched, options));
    return () =>
      events.forEach((name) =>
        window.removeEventListener(name, touched, options),
      );
  }, [locked, check]);

  // The page under the cover takes no keys, clicks or scans.
  useEffect(() => {
    if (!locked) return;
    (document.activeElement as HTMLElement | null)?.blur();
    const under = [...document.body.children].filter(
      (element) => element !== cover.current && !element.hasAttribute("inert"),
    );
    under.forEach((element) => element.setAttribute("inert", ""));
    return () => under.forEach((element) => element.removeAttribute("inert"));
  }, [locked]);

  async function unlocked() {
    startClock();
    const me = await fetch("/api/auth/me", { cache: "no-store" })
      .then((response) => (response.ok ? response.json() : null))
      .catch(() => null);
    if (me?.id !== userId) {
      window.location.assign("/sell");
      return;
    }
    loggedOut.current = false;
    setScreenLocked(false);
    setLocked(false);
  }

  if (!locked) return null;
  return createPortal(
    <div
      ref={cover}
      className="fixed inset-0 z-[200] flex items-center justify-center overflow-y-auto bg-white p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Locked"
    >
      <div className="w-full max-w-xs text-center">
        <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-accent/10 text-accent">
          <Icon name="lock" className="h-6 w-6" />
        </span>
        <h2 className="mt-4 text-lg font-bold text-navy">Register locked</h2>
        <p className="mt-1 text-sm text-muted">
          Nobody used it for {LOCK_AFTER_MS / 60_000} minutes. Type your 4-digit
          PIN.
        </p>
        <PinKeys url="/api/auth/device-pin" onDone={unlocked} />
        <button
          type="button"
          onClick={() => window.location.assign("/login")}
          className="mt-6 text-sm font-semibold text-accent hover:underline"
        >
          Go to the log-in page
        </button>
      </div>
    </div>,
    document.body,
  );
}
