"use client";

import { useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";

type Setup = { secret: string; otpauth_uri: string; qr_svg: string };

type Send = <T>(
  path: string,
  body?: unknown,
) => Promise<{ data: T | null; error: string | null }>;

/** Turn two-step login (authenticator app) on or off, and make new recovery codes.
 * Used by SaaS admins (paths under auth/2fa) and shop accounts (auth/two-step). */
export function TwoStepCard({
  on,
  codesLeft,
  send,
  base,
  note,
  fileName,
  onChanged,
}: {
  /** null while loading */
  on: boolean | null;
  codesLeft: number;
  send: Send;
  base: string;
  note: string;
  fileName: string;
  onChanged: () => Promise<unknown>;
}) {
  const feedback = useFeedback();
  const [setup, setSetup] = useState<Setup | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const [mode, setMode] = useState<"idle" | "disable" | "regenerate">("idle");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setError(null);
    const { data, error: failed } = await send<Setup>(`${base}/setup`);
    if (failed) {
      feedback.toast(failed, "error");
      return;
    }
    setSetup(data);
  }

  async function enable(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = (
      new FormData(event.currentTarget).get("code") as string
    ).trim();
    setBusy(true);
    setError(null);
    const { data, error: failed } = await send<{ codes: string[] }>(
      `${base}/enable`,
      { code },
    );
    setBusy(false);
    if (failed) {
      setError(failed);
      return;
    }
    setSetup(null);
    setCodes(data?.codes ?? []);
    await onChanged();
    feedback.toast("Two-step login is on");
  }

  async function disable(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    const { error: failed } = await send(`${base}/disable`, {
      password: form.get("password"),
      code: (form.get("code") as string).trim(),
    });
    setBusy(false);
    if (failed) {
      setError(failed);
      return;
    }
    setMode("idle");
    setCodes(null);
    await onChanged();
    feedback.toast("Two-step login is off");
  }

  async function regenerate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = (
      new FormData(event.currentTarget).get("code") as string
    ).trim();
    setBusy(true);
    setError(null);
    const { data, error: failed } = await send<{ codes: string[] }>(
      `${base}/recovery-codes`,
      { code },
    );
    setBusy(false);
    if (failed) {
      setError(failed);
      return;
    }
    setMode("idle");
    setCodes(data?.codes ?? []);
    await onChanged();
  }

  if (on === null) {
    return (
      <Card id="two-step" title="Two-step login">
        <div className="h-32 animate-pulse rounded-xl bg-slate-100" />
      </Card>
    );
  }

  return (
    <Card
      id="two-step"
      title="Two-step login"
      subtitle="A code from an authenticator app (Google Authenticator, Microsoft Authenticator, 1Password…) on every login."
      toolbar={
        <span
          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${
            on ? "bg-teal/10 text-teal" : "bg-rose-50 text-rose-600"
          }`}
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${on ? "bg-teal" : "bg-rose-500"}`}
          />
          {on ? "On" : "Off"}
        </span>
      }
    >
      {error && (
        <p className="mb-4 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
          {error}
        </p>
      )}

      {codes && (
        <RecoveryCodes
          codes={codes}
          fileName={fileName}
          onDone={() => setCodes(null)}
        />
      )}

      {!codes && !on && !setup && (
        <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm text-muted">{note}</p>
          <button
            onClick={start}
            className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white hover:bg-accent/90"
          >
            <Icon name="shield" className="h-4 w-4" />
            Turn on
          </button>
        </div>
      )}

      {!codes && setup && (
        <div className="grid gap-6 sm:grid-cols-[auto_1fr]">
          <div
            className="theme-light mx-auto h-44 w-44 rounded-xl bg-white p-1 ring-1 ring-slate-200 [&>svg]:h-full [&>svg]:w-full"
            // The QR code SVG is made by our own API from the secret; it holds no user input.
            dangerouslySetInnerHTML={{ __html: setup.qr_svg }}
          />
          <form onSubmit={enable} className="min-w-0 space-y-4">
            <ol className="list-decimal space-y-1 pl-4 text-sm text-muted">
              <li>Scan the code with your authenticator app.</li>
              <li>Enter the 6-digit code it shows.</li>
            </ol>
            <p className="text-xs text-muted">
              Can&apos;t scan? Enter this key in the app:{" "}
              <span className="break-all font-mono font-semibold text-navy">
                {setup.secret}
              </span>
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <input
                name="code"
                aria-label="6-digit code"
                required
                inputMode="numeric"
                pattern="\d{6}"
                maxLength={6}
                autoComplete="one-time-code"
                placeholder="123456"
                className="h-11 w-36 rounded-xl border border-slate-200 px-3 text-center font-mono text-lg tracking-widest text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
              />
              <SaveButton busy={busy}>Turn on</SaveButton>
              <button
                type="button"
                onClick={() => setSetup(null)}
                className="text-sm text-muted hover:text-navy"
              >
                Cancel
              </button>
            </div>
          </form>
        </div>
      )}

      {!codes && on && mode === "idle" && (
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm text-muted">
            {codesLeft} recovery code
            {codesLeft === 1 ? "" : "s"} left.
          </p>
          <div className="flex gap-2">
            <button
              onClick={() => setMode("regenerate")}
              className="rounded-lg px-3 py-2 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
            >
              New recovery codes
            </button>
            <button
              onClick={() => setMode("disable")}
              className="rounded-lg px-3 py-2 text-sm font-semibold text-rose-600 ring-1 ring-rose-200 hover:bg-rose-50"
            >
              Turn off
            </button>
          </div>
        </div>
      )}

      {!codes && on && mode === "regenerate" && (
        <form onSubmit={regenerate} className="flex flex-wrap items-end gap-3">
          <TextInput
            label="Code from your app"
            name="code"
            minLength={6}
            pattern="\d{6}"
            title="Enter the 6-digit code"
            required
            inputMode="numeric"
            maxLength={6}
            className="w-44"
          />
          <SaveButton busy={busy}>Make new codes</SaveButton>
          <button
            type="button"
            onClick={() => setMode("idle")}
            className="h-10 text-sm text-muted hover:text-navy"
          >
            Cancel
          </button>
          <p className="w-full text-xs text-muted">
            Your old recovery codes will stop working.
          </p>
        </form>
      )}

      {!codes && on && mode === "disable" && (
        <form onSubmit={disable} className="grid gap-4 sm:grid-cols-2">
          <TextInput
            label="Your password"
            name="password"
            maxLength={128}
            type="password"
            required
            autoComplete="current-password"
          />
          <TextInput
            label="Code from your app (or a recovery code)"
            name="code"
            minLength={6}
            maxLength={20}
            required
          />
          <div className="flex justify-end gap-3 sm:col-span-2">
            <button
              type="button"
              onClick={() => setMode("idle")}
              className="text-sm text-muted hover:text-navy"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className="h-10 rounded-xl bg-rose-500 px-5 text-sm font-semibold text-white hover:bg-rose-600 disabled:opacity-50"
            >
              {busy ? "Saving…" : "Turn off two-step login"}
            </button>
          </div>
        </form>
      )}
    </Card>
  );
}

function RecoveryCodes({
  codes,
  fileName,
  onDone,
}: {
  codes: string[];
  fileName: string;
  onDone: () => void;
}) {
  const feedback = useFeedback();
  const text = codes.join("\n");

  return (
    <div className="space-y-4">
      <div className="rounded-xl bg-accent/5 p-4 ring-1 ring-accent/20">
        <p className="text-sm font-semibold text-navy">
          Save these recovery codes now
        </p>
        <p className="mt-1 text-xs text-muted">
          If you lose your phone, each code lets you log in once. You won&apos;t
          see them again.
        </p>
        <ul className="mt-4 grid grid-cols-2 gap-2 whitespace-nowrap font-mono text-sm text-navy xl:grid-cols-4">
          {codes.map((code) => (
            <li
              key={code}
              className="rounded-lg bg-white px-3 py-2 text-center ring-1 ring-slate-200"
            >
              {code}
            </li>
          ))}
        </ul>
      </div>
      <div className="flex flex-wrap justify-end gap-2">
        <button
          onClick={() =>
            navigator.clipboard
              .writeText(text)
              .then(() => feedback.toast("Codes copied"))
          }
          className="rounded-lg px-3 py-2 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
        >
          Copy
        </button>
        <a
          href={`data:text/plain;charset=utf-8,${encodeURIComponent(`OpalPOS recovery codes\n\n${text}\n`)}`}
          download={fileName}
          className="rounded-lg px-3 py-2 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
        >
          Download
        </a>
        <button
          onClick={onDone}
          className="rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-white hover:bg-accent/90"
        >
          I saved them
        </button>
      </div>
    </div>
  );
}
