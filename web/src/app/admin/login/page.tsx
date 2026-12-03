"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { AuthCard, ErrorMessage, Field, SubmitButton } from "@/components/auth-card";
import { postForm } from "@/lib/form";

export default function AdminLoginPage() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const form = new FormData(event.currentTarget);
    const message = await postForm("/api/admin/login", {
      email: form.get("email"),
      password: form.get("password"),
    });
    if (message) {
      setError(message);
      setBusy(false);
      return;
    }
    router.replace("/admin");
  }

  return (
    <AuthCard title="SaaS Admin" subtitle="For the OpalPOS team only.">
      <form onSubmit={onSubmit} className="space-y-5">
        <ErrorMessage message={error} />
        <Field label="Email" name="email" type="email" required autoComplete="username" icon="mail" />
        <Field label="Password" name="password" type="password" required autoComplete="current-password" icon="lock" />
        <SubmitButton busy={busy}>Log in</SubmitButton>
      </form>
    </AuthCard>
  );
}
