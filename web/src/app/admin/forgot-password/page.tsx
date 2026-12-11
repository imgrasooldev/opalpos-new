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

export default function AdminForgotPasswordPage() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const email = (
      new FormData(event.currentTarget).get("email") as string
    ).trim();
    const message = await postForm("/api/admin/password/forgot", { email });
    if (message) {
      setError(message);
      setBusy(false);
      return;
    }
    router.push(`/admin/reset-password?email=${encodeURIComponent(email)}`);
  }

  return (
    <AuthCard
      title="Forgot your password?"
      subtitle="Enter your admin email. We'll email you a 6-digit code."
      footer={{
        text: "Remembered it?",
        linkText: "Back to log in",
        href: "/admin/login",
      }}
    >
      <form onSubmit={onSubmit} className="space-y-5">
        <ErrorMessage message={error} />
        <Field
          label="Email"
          name="email"
          type="email"
          maxLength={255}
          required
          autoComplete="username"
          icon="mail"
        />
        <SubmitButton busy={busy}>Send code</SubmitButton>
      </form>
    </AuthCard>
  );
}
