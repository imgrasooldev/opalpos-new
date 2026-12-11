"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";

import {
  AuthCard,
  ErrorMessage,
  Field,
  PasswordMeter,
  SubmitButton,
} from "@/components/auth-card";
import { postForm } from "@/lib/form";

export default function AdminResetPasswordPage() {
  return (
    <Suspense>
      <ResetPasswordView />
    </Suspense>
  );
}

function ResetPasswordView() {
  const router = useRouter();
  const params = useSearchParams();
  const email = params.get("email") ?? "";
  // From the button in the email: the code is filled in already.
  const emailedCode = (params.get("code") ?? "")
    .replace(/[^0-9]/g, "")
    .slice(0, 6);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [resent, setResent] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const form = new FormData(event.currentTarget);
    const message = await postForm("/api/admin/password/reset", {
      email: (form.get("email") as string).trim(),
      code: (form.get("code") as string).trim(),
      password: form.get("password"),
    });
    if (message) {
      setError(message);
      setBusy(false);
      return;
    }
    router.replace("/admin/login?reset=1");
  }

  async function resend() {
    if (!email) return;
    await postForm("/api/admin/password/forgot", { email });
    setResent(true);
  }

  return (
    <AuthCard
      title="Enter your code"
      subtitle="Check your email for a 6-digit code. It works for 15 minutes. Two-step login stays on."
      footer={{
        text: "Didn't get an email?",
        linkText: "Try again",
        href: "/admin/forgot-password",
      }}
    >
      <form onSubmit={onSubmit} className="space-y-5">
        <ErrorMessage message={error} />
        {resent && (
          <p className="rounded-xl bg-teal/10 px-4 py-3 text-sm font-medium text-teal">
            We sent a new code.
          </p>
        )}
        <Field
          label="Email"
          name="email"
          type="email"
          maxLength={255}
          required
          autoComplete="username"
          icon="mail"
          defaultValue={email}
        />
        <Field
          label="6-digit code"
          name="code"
          minLength={6}
          title="The 6 digits from the email"
          required
          icon="key"
          inputMode="numeric"
          pattern="\d{6}"
          maxLength={6}
          autoComplete="one-time-code"
          placeholder="123456"
          defaultValue={emailedCode}
        />
        <Field
          label="New password"
          name="password"
          maxLength={128}
          type="password"
          required
          minLength={10}
          autoComplete="new-password"
          icon="lock"
          placeholder="At least 10 characters"
          onValueChange={setPassword}
        />
        <PasswordMeter password={password} />
        <SubmitButton busy={busy}>Set new password</SubmitButton>
        {email && (
          <p className="text-center text-sm text-muted">
            <button
              type="button"
              onClick={resend}
              className="font-semibold text-accent hover:underline"
            >
              Send a new code
            </button>
          </p>
        )}
      </form>
    </AuthCard>
  );
}
