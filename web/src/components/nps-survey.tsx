"use client";

import { useEffect, useState } from "react";

/** "How likely are you to recommend OpalPOS?" for owners and managers, now and then. */
export function NpsSurvey() {
  const [ask, setAsk] = useState(false);
  const [score, setScore] = useState<number | null>(null);
  const [comment, setComment] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    // Wait a little so it never pops up while the page is loading.
    const timer = window.setTimeout(() => {
      fetch("/api/shop/nps")
        .then((r) => (r.ok ? r.json() : null))
        .then((json) => active && setAsk(Boolean(json?.ask)))
        .catch(() => null);
    }, 4000);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, []);

  async function send(body: { score: number | null; comment?: string }) {
    setBusy(true);
    await fetch("/api/shop/nps", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).catch(() => null);
    setBusy(false);
  }

  async function later() {
    setAsk(false);
    if (score === null) await send({ score: null });
  }

  async function submit() {
    if (score === null) return;
    await send({ score, comment: comment.trim() || undefined });
    setDone(true);
    window.setTimeout(() => setAsk(false), 2500);
  }

  if (!ask) return null;
  return (
    <div
      role="dialog"
      aria-label="Quick question"
      className="dialog-in fixed bottom-4 right-4 z-40 w-[min(92vw,380px)] rounded-2xl bg-white p-5 shadow-2xl ring-1 ring-slate-200"
    >
      {done ? (
        <p className="py-4 text-center text-sm font-semibold text-navy">
          Thank you! Your answer helps us make OpalPOS better.
        </p>
      ) : (
        <>
          <div className="flex items-start justify-between gap-3">
            <p className="text-sm font-semibold text-navy">
              How likely are you to recommend OpalPOS to another shop owner?
            </p>
            <button
              type="button"
              onClick={later}
              aria-label="Not now"
              className="-mr-1 -mt-1 shrink-0 rounded-md px-2 text-lg leading-none text-slate-400 hover:text-navy"
            >
              ×
            </button>
          </div>
          <div className="mt-4 grid grid-cols-11 gap-1">
            {Array.from({ length: 11 }, (_, n) => (
              <button
                key={n}
                type="button"
                onClick={() => setScore(n)}
                aria-pressed={score === n}
                className={`h-8 rounded-lg text-xs font-semibold ${
                  score === n
                    ? "bg-accent text-white"
                    : "bg-slate-100 text-navy hover:bg-slate-200"
                }`}
              >
                {n}
              </button>
            ))}
          </div>
          <div className="mt-1.5 flex justify-between text-[11px] text-muted">
            <span>Not likely</span>
            <span>Very likely</span>
          </div>
          {score !== null && (
            <>
              <label className="mt-4 block text-xs font-semibold text-muted">
                {score >= 9
                  ? "What do you like most? (optional)"
                  : "What would make it better? (optional)"}
                <textarea
                  rows={3}
                  maxLength={1000}
                  value={comment}
                  onChange={(event) => setComment(event.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/20"
                />
              </label>
              <div className="mt-3 flex justify-end gap-3">
                <button
                  type="button"
                  onClick={submit}
                  disabled={busy}
                  className="h-9 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
                >
                  Send
                </button>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
