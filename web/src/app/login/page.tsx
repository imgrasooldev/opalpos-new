"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";

import { AuthCard, ErrorMessage, Field, SubmitButton } from "@/components/auth-card";
import { postForm } from "@/lib/form";

export default function LoginPage() {
  return (
    <Suspense>
      <LoginView />
    </Suspense>
  );
}

function LoginView() {
  const params = useSearchParams();
  const justReset = params.get("reset") === "1";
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
      title="Welcome back"
      subtitle="Log in with your username, email or phone number."
      tab="login"
    >
      <form onSubmit={onSubmit} className="space-y-5">
        {justReset && !error && (
          <p className="rounded-xl bg-teal/10 px-4 py-3 text-sm font-medium text-teal">
            Password changed. Log in with your new password.
          </p>
        )}
        <ErrorMessage message={error} />
        <Field
          label="Username, email or phone"
          name="login"
          required
          autoComplete="username"
          icon="user"
          placeholder="e.g. cloud.nine"
        />
        <Field
          label="Password"
          name="password"
          type="password"
          required
          autoComplete="current-password"
          icon="lock"
          placeholder="Your password"
        />
        <div className="-mt-2 text-right">
          <Link href="/forgot-password" className="text-sm font-semibold text-accent hover:underline">
            Forgot password?
          </Link>
        </div>
        <SubmitButton busy={busy}>Log in</SubmitButton>
      </form>
    </AuthCard>
  );
}
