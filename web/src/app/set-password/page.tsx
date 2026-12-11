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

/** Opened from the invite email of a shop the OpalPOS team added: the owner sets a password. */
export default function SetPasswordPage() {
  return (
    <Suspense>
      <SetPasswordView />
    </Suspense>
  );
}

function SetPasswordView() {
  const router = useRouter();
  const token = useSearchParams().get("token") ?? "";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(
    token ? null : "This link is incomplete. Open it again from your email.",
  );
  const [password, setPassword] = useState("");

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const message = await postForm("/api/auth/password/set", {
      token,
      password,
    });
    if (message) {
      setError(message);
      setBusy(false);
      return;
    }
    router.replace("/login?reset=1");
  }

  return (
    <AuthCard
      title="Set your password"
      subtitle="Choose the password you'll use to log in to OpalPOS. Your username is in the email."
      footer={{
        text: "Link expired?",
        linkText: "Get a reset code",
        href: "/forgot-password",
      }}
    >
      <form onSubmit={onSubmit} className="space-y-5">
        <ErrorMessage message={error} />
        <Field
          label="New password"
          name="password"
          maxLength={128}
          type="password"
          required
          minLength={8}
          autoComplete="new-password"
          icon="lock"
          placeholder="At least 8 characters"
          onValueChange={setPassword}
        />
        <PasswordMeter password={password} />
        <SubmitButton busy={busy || !token}>Set password</SubmitButton>
      </form>
    </AuthCard>
  );
}
