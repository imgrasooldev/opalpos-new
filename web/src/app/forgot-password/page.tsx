"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import {
  AuthCard,
  ErrorMessage,
  Field,
  SubmitButton,
} from "@/components/auth-card";
import { postForm } from "@/lib/form";

export default function ForgotPasswordPage() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const login = (
      new FormData(event.currentTarget).get("login") as string
    ).trim();
    const message = await postForm("/api/auth/password/forgot", { login });
    if (message) {
      setError(message);
      setBusy(false);
      return;
    }
    router.push(`/reset-password?login=${encodeURIComponent(login)}`);
  }

  return (
    <AuthCard
      title="Forgot your password?"
      subtitle="Enter your username, email or phone. We'll email a 6-digit code to the address on your account."
      footer={{
        text: "Remembered it?",
        linkText: "Back to log in",
        href: "/login",
      }}
    >
      <form onSubmit={onSubmit} className="space-y-5">
        <ErrorMessage message={error} />
        <Field
          label="Username, email or phone"
          name="login"
          minLength={3}
          maxLength={255}
          required
          autoComplete="username"
          icon="user"
          placeholder="e.g. cloud.nine"
        />
        <SubmitButton busy={busy}>Send code</SubmitButton>
      </form>
    </AuthCard>
  );
}
