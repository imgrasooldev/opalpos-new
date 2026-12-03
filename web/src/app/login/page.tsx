"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { AuthCard, ErrorMessage, Field, SubmitButton } from "@/components/auth-card";
import { postForm } from "@/lib/form";

export default function LoginPage() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const form = new FormData(event.currentTarget);
    const message = await postForm("/api/auth/login", {
      login: form.get("login"),
      password: form.get("password"),
      device_name: "Web",
    });
    if (message) {
      setError(message);
      setBusy(false);
      return;
    }
    router.replace("/dashboard");
  }

  return (
    <AuthCard
      title="Log in"
      subtitle="Use your username, email or phone number."
      footer={{ text: "New to OpalPOS?", linkText: "Create an account", href: "/register" }}
    >
      <form onSubmit={onSubmit} className="space-y-4">
        <ErrorMessage message={error} />
        <Field label="Username, email or phone" name="login" required autoComplete="username" />
        <Field label="Password" name="password" type="password" required autoComplete="current-password" />
        <SubmitButton busy={busy}>Log in</SubmitButton>
      </form>
    </AuthCard>
  );
}
