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
import {
  PlanPicker,
  suggestPlan,
  type PlanChoice,
} from "@/components/plan-picker";
import { StoreAddressPreview } from "@/components/store-address-preview";
import { requireOneOf } from "@/lib/field-errors";
import { postForm } from "@/lib/form";
import { SLUG_PATTERN, suggestSlug } from "@/lib/store-address";

type SignupPlans = {
  trial_days: number | null;
  trial_plan_id: string | null;
  plans: PlanChoice[];
};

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
  const [step, setStep] = useState<"details" | "plan">("details");
  const [offer, setOffer] = useState<SignupPlans | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const referralCode = useReferralCode();
  const planId =
    picked ?? (offer && suggestPlan(offer.plans, offer.trial_plan_id));

  useEffect(() => {
    fetch("/api/platform")
      .then((response) => (response.ok ? response.json() : null))
      .then((status) => setSignupsOpen(status?.signups_open !== false))
      .catch(() => null);
    fetch("/api/platform/plans")
      .then((response) => (response.ok ? response.json() : null))
      .catch(() => null)
      .then((plans: SignupPlans | null) =>
        setOffer(plans ?? { trial_days: null, trial_plan_id: null, plans: [] }),
      );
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
    // First their details, then the plan. With no plans to show the form is sent straight away.
    if (step === "details" && offer?.plans.length !== 0) {
      setError(null);
      setStep("plan");
      window.scrollTo({ top: 0 });
      return;
    }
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
      plan_id: planId,
    });
    if (message) {
      // What the server refuses (a taken username, for example) is almost always in the details.
      setStep("details");
      setError(message);
      setBusy(false);
      return;
    }
    router.replace("/dashboard");
  }

  return (
    <AuthCard
      title={step === "plan" ? "Choose your plan" : "Create your account"}
      subtitle={
        step === "plan"
          ? `${offer?.trial_days ? `Free for ${offer.trial_days} days once your shop is approved.` : "Starts with a free trial."} No card needed.`
          : "Set up your business in a minute."
      }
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
        <form onSubmit={onSubmit}>
          {/* Hidden, not removed, on the plan step: what was typed stays in the form. */}
          <div className={step === "plan" ? "hidden" : "space-y-4"}>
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
            <SubmitButton busy={busy}>Continue</SubmitButton>
          </div>
          {step === "plan" && (
            <div className="space-y-5">
              {offer ? (
                <PlanPicker
                  plans={offer.plans}
                  value={planId}
                  onChange={setPicked}
                />
              ) : (
                <div className="h-64 animate-pulse rounded-xl bg-slate-100" />
              )}
              <p className="text-xs text-muted">
                You can change your plan later.
              </p>
              <SubmitButton busy={busy || !offer}>Create account</SubmitButton>
              <button
                type="button"
                disabled={busy}
                onClick={() => setStep("details")}
                className="block w-full text-center text-sm font-semibold text-accent hover:underline disabled:opacity-60"
              >
                Back to your details
              </button>
            </div>
          )}
        </form>
      )}
    </AuthCard>
  );
}
