"use client";

import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  useEffect,
  useState,
  useSyncExternalStore,
  type FormEvent,
} from "react";

import {
  AuthCard,
  ErrorMessage,
  Field,
  PasswordMeter,
  SubmitButton,
} from "@/components/auth-card";
import { StoreAddressPreview } from "@/components/store-address-preview";
import { requireOneOf } from "@/lib/field-errors";
import { postForm } from "@/lib/form";
import { SLUG_PATTERN, suggestSlug } from "@/lib/store-address";

/** The ?ref= code of a "Refer a shop" link, if the visitor came from one. */
function useReferralCode(): string | null {
  return useSyncExternalStore(
    () => () => {},
    () => {
      const code = new URLSearchParams(window.location.search).get("ref");
      return code && /^[A-Za-z0-9]{4,12}$/.test(code) ? code : null;
    },
    () => null,
  );
}

export default function RegisterPage() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [businessName, setBusinessName] = useState("");
  const [slug, setSlug] = useState("");
  const [signupsOpen, setSignupsOpen] = useState(true);
  const referralCode = useReferralCode();

  useEffect(() => {
    fetch("/api/platform")
      .then((response) => (response.ok ? response.json() : null))
      .then((status) => setSignupsOpen(status?.signups_open !== false))
      .catch(() => null);
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (
      !requireOneOf(
        event.currentTarget,
        ["email", "phone"],
        "Give an email or a phone number.",
      )
    )
      return;
    setBusy(true);
    setError(null);
    const form = new FormData(event.currentTarget);
    const optional = (name: string) =>
      (form.get(name) as string).trim() || null;
    const message = await postForm("/api/auth/register", {
      business_name: form.get("business_name"),
      owner_name: form.get("owner_name"),
      username: (form.get("username") as string).trim().toLowerCase(),
      email: optional("email"),
      phone: optional("phone"),
      password: form.get("password"),
      device_name: "Web",
      slug: slug.trim().toLowerCase() || null,
      referral_code: referralCode,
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
      {!signupsOpen ? (
        <div className="space-y-4 text-center">
          <p className="rounded-xl bg-slate-100 px-4 py-4 text-sm text-navy">
            New sign-ups are paused right now. Please check back soon.
          </p>
          <Link
            href="/login"
            className="inline-block text-sm font-semibold text-accent hover:underline"
          >
            Already have an account? Log in
          </Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          {referralCode && (
            <p className="rounded-xl bg-teal/10 px-4 py-3 text-sm text-teal">
              You were invited by another OpalPOS shop.
            </p>
          )}
          <ErrorMessage message={error} />
          <Field
            label="Business name"
            name="business_name"
            minLength={2}
            maxLength={150}
            required
            icon="store"
            placeholder="e.g. Cloud Nine Smoke Shop"
            onValueChange={setBusinessName}
          />
          <div>
            <Field
              label="Store web address (optional)"
              name="slug"
              title="3–40 letters, numbers or dashes, not at the start or end"
              icon="external"
              minLength={3}
              maxLength={40}
              pattern={SLUG_PATTERN}
              placeholder={suggestSlug(businessName) || "e.g. cloud9"}
              onValueChange={setSlug}
              hint="A short name for your online store. Letters, numbers and dashes."
            />
            <StoreAddressPreview
              slug={slug.trim().toLowerCase() || suggestSlug(businessName)}
            />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label="Your name"
              name="owner_name"
              minLength={2}
              maxLength={150}
              required
              autoComplete="name"
              icon="user"
              placeholder="Full name"
            />
            <Field
              label="Username"
              name="username"
              pattern="[A-Za-z0-9._]{3,30}"
              minLength={3}
              maxLength={30}
              title="3–30 letters, numbers, dot or underscore"
              required
              autoComplete="username"
              icon="sparkles"
              placeholder="e.g. cloud.nine"
              hint="Small letters, numbers, . or _"
            />
            <Field
              label="Email"
              name="email"
              maxLength={254}
              type="email"
              autoComplete="email"
              icon="mail"
              placeholder="Optional"
            />
            <Field
              label="Phone"
              name="phone"
              minLength={7}
              maxLength={30}
              type="tel"
              autoComplete="tel"
              icon="phone"
              placeholder="Optional"
            />
          </div>
          <Field
            label="Password"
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
          <SubmitButton busy={busy}>Create account</SubmitButton>
        </form>
      )}
    </AuthCard>
  );
}
