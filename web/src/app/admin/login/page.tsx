"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import {
  AuthCard,
  ErrorMessage,
  Field,
  SubmitButton,
} from "@/components/auth-card";

type Step = "password" | "code";

async function post(
  url: string,
  body: unknown,
): Promise<{ ok: boolean; json: Record<string, unknown> | null }> {
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    return { ok: response.ok, json: await response.json().catch(() => null) };
  } catch {
    return {
      ok: false,
      json: {
        error: { message: "Cannot reach the server. Check your connection." },
      },
    };
  }
}

function errorOf(json: Record<string, unknown> | null): {
  code?: string;
  message: string;
} {
  const error = (json?.error ?? {}) as {
    code?: string;
    message?: string;
    details?: { message: string }[];
  };
  return {
    code: error.code,
    message:
      error.details?.[0]?.message ?? error.message ?? "Something went wrong.",
  };
}

export default function AdminLoginPage() {
  const router = useRouter();
  const [step, setStep] = useState<Step>("password");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [justReset, setJustReset] = useState(false);
  useEffect(() => {
    // After /admin/reset-password: read once on load (no search-params Suspense needed).
    if (new URLSearchParams(window.location.search).get("reset") === "1") {
      setJustReset(true); // eslint-disable-line react-hooks/set-state-in-effect
    }
  }, []);
  const [useRecovery, setUseRecovery] = useState(false);

  async function onPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const form = new FormData(event.currentTarget);
    const { ok, json } = await post("/api/admin/login", {
      email: form.get("email"),
      password: form.get("password"),
    });
    setBusy(false);
    if (!ok) {
      setError(errorOf(json).message);
      return;
    }
    if (json?.mfa_required) {
      setStep("code");
      return;
    }
    router.replace("/admin");
  }

  async function onCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const code = (
      new FormData(event.currentTarget).get("code") as string
    ).trim();
    const { ok, json } = await post("/api/admin/mfa", { code });
    setBusy(false);
    if (!ok) {
      const { code: errorCode, message } = errorOf(json);
      if (errorCode === "mfa_expired") {
        setStep("password");
      }
      setError(message);
      return;
    }
    router.replace("/admin");
  }

  if (step === "code") {
    return (
      <AuthCard
        title="Two-step login"
        subtitle={
          useRecovery
            ? "Enter one of the recovery codes you saved. Each code works once."
            : "Open your authenticator app and enter the 6-digit code for OpalPOS Admin."
        }
      >
        <form onSubmit={onCode} className="space-y-5">
          <ErrorMessage message={error} />
          {useRecovery ? (
            <Field
              key="recovery"
              label="Recovery code"
              name="code"
              minLength={6}
              maxLength={20}
              required
              icon="key"
              placeholder="abcd-efgh"
              autoComplete="one-time-code"
            />
          ) : (
            <Field
              key="app"
              label="6-digit code"
              name="code"
              required
              icon="shield"
              inputMode="numeric"
              pattern="\d{6}"
              maxLength={6}
              placeholder="123456"
              autoComplete="one-time-code"
            />
          )}
          <SubmitButton busy={busy}>Verify and log in</SubmitButton>
          <div className="flex items-center justify-between text-sm">
            <button
              type="button"
              onClick={() => {
                setUseRecovery((value) => !value);
                setError(null);
              }}
              className="font-semibold text-accent hover:underline"
            >
              {useRecovery
                ? "Use the app code"
                : "Lost your phone? Use a recovery code"}
            </button>
            <button
              type="button"
              onClick={() => {
                setStep("password");
                setError(null);
              }}
              className="text-muted hover:text-navy"
            >
              Start again
            </button>
          </div>
        </form>
      </AuthCard>
    );
  }

  return (
    <AuthCard title="SaaS Admin" subtitle="For the OpalPOS team only.">
      <form onSubmit={onPassword} className="space-y-5">
        {justReset && !error && (
          <p className="rounded-xl bg-teal/10 px-4 py-3 text-sm font-medium text-teal">
            Password changed. Log in with your new password.
          </p>
        )}
        <ErrorMessage message={error} />
        <Field
          label="Email"
          name="email"
          type="email"
          required
          autoComplete="username"
          icon="mail"
        />
        <Field
          label="Password"
          name="password"
          type="password"
          required
          maxLength={128}
          autoComplete="current-password"
          icon="lock"
        />
        <SubmitButton busy={busy}>Log in</SubmitButton>
        <p className="text-center text-sm">
          <Link
            href="/admin/forgot-password"
            className="font-semibold text-accent hover:underline"
          >
            Forgot password?
          </Link>
        </p>
      </form>
    </AuthCard>
  );
}
