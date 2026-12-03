"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { AuthCard, ErrorMessage, Field, PasswordMeter, SubmitButton } from "@/components/auth-card";
import { postForm } from "@/lib/form";

export default function RegisterPage() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [password, setPassword] = useState("");

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const form = new FormData(event.currentTarget);
    const optional = (name: string) => (form.get(name) as string).trim() || null;
    const message = await postForm("/api/auth/register", {
      business_name: form.get("business_name"),
      owner_name: form.get("owner_name"),
      username: (form.get("username") as string).trim().toLowerCase(),
      email: optional("email"),
      phone: optional("phone"),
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
      title="Create your account"
      subtitle="Set up your business in a minute."
      tab="register"
    >
      <form onSubmit={onSubmit} className="space-y-4">
        <ErrorMessage message={error} />
        <Field label="Business name" name="business_name" required icon="store" placeholder="e.g. Cloud Nine Smoke Shop" />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Your name" name="owner_name" required autoComplete="name" icon="user" placeholder="Full name" />
          <Field
            label="Username"
            name="username"
            required
            autoComplete="username"
            icon="sparkles"
            placeholder="e.g. cloud.nine"
            hint="Small letters, numbers, . or _"
          />
          <Field label="Email" name="email" type="email" autoComplete="email" icon="mail" placeholder="Optional" />
          <Field label="Phone" name="phone" type="tel" autoComplete="tel" icon="phone" placeholder="Optional" />
        </div>
        <Field
          label="Password"
          name="password"
          type="password"
          required
          minLength={8}
          autoComplete="new-password"
          icon="lock"
          placeholder="At least 8 characters"
          onValueChange={setPassword}
        />
        <PasswordMeter password={password} />
        <SubmitButton busy={busy}>Create account</SubmitButton>
      </form>
    </AuthCard>
  );
}
