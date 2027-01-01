"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import {
  AuthCard,
  ErrorMessage,
  Field,
  SubmitButton,
} from "@/components/auth-card";
import { postForm } from "@/lib/form";

/** A new device becomes a register with the code from its box. After that staff only need their PIN. */
export default function ActivatePage() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const code = String(new FormData(event.currentTarget).get("code") ?? "");
    const message = await postForm("/api/device/activate", {
      code: code.trim(),
    });
    if (message) {
      setError(message);
      setBusy(false);
      return;
    }
    router.replace("/login");
  }

  return (
    <AuthCard
      title="Set up this register"
      subtitle="Type the activation code that came with this device."
    >
      <form onSubmit={onSubmit} className="space-y-5">
        <ErrorMessage message={error} />
        <Field
          label="Activation code"
          name="code"
          minLength={8}
          maxLength={12}
          required
          autoComplete="off"
          icon="lock"
          inputMode="numeric"
          placeholder="1234-5678"
          hint="8 numbers. It works once; after that, staff log in here with their PIN."
        />
        <SubmitButton busy={busy}>Set up register</SubmitButton>
      </form>
      <p className="mt-6 text-center text-sm">
        <Link
          href="/login"
          className="font-semibold text-accent hover:underline"
        >
          Log in with a password instead
        </Link>
      </p>
    </AuthCard>
  );
}
