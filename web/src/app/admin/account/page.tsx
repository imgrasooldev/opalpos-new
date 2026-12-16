"use client";

import { useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";

import { AdminShell, ROLE_LABELS, sendAdmin, useAdmin } from "../admin-kit";
import { SessionsCard } from "../sessions";
import { TwoStepCard } from "@/components/two-step-card";

export default function AdminAccountPage() {
  const { admin, logout, refreshAdmin, getJson } = useAdmin();

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/account"
      title="My account"
      subtitle="Your password, two-step login and where you're signed in."
      breadcrumb={["Admin", "System", "My account"]}
    >
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <TwoStepCard
            on={admin ? admin.totp_enabled : null}
            codesLeft={admin?.recovery_codes_left ?? 0}
            send={<T,>(path: string, body?: unknown) =>
              sendAdmin<T>("POST", path, body)
            }
            base="auth/2fa"
            note="Admins can open any shop, so we strongly recommend turning this on."
            fileName="opalpos-admin-recovery-codes.txt"
            onChanged={refreshAdmin}
          />
          <PasswordCard />
          <SessionsCard getJson={getJson} />
        </div>
        <Card id="profile" title="Profile">
          {admin ? (
            <dl className="space-y-4 text-sm">
              <div>
                <dt className="text-xs text-muted">Name</dt>
                <dd className="mt-0.5 font-semibold text-navy">{admin.name}</dd>
              </div>
              <div>
                <dt className="text-xs text-muted">Email</dt>
                <dd className="mt-0.5 font-semibold text-navy">
                  {admin.email}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-muted">Role</dt>
                <dd className="mt-1">
                  <span className="rounded-md bg-accent/10 px-2 py-0.5 text-xs font-semibold text-accent">
                    {ROLE_LABELS[admin.role]}
                  </span>
                </dd>
              </div>
            </dl>
          ) : (
            <div className="h-32 animate-pulse rounded-xl bg-slate-100" />
          )}
        </Card>
      </div>
    </AdminShell>
  );
}

function PasswordCard() {
  const feedback = useFeedback();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    if (form.get("new_password") !== form.get("confirm")) {
      setError("The two new passwords don't match.");
      return;
    }
    setBusy(true);
    setError(null);
    const response = await fetch("/api/admin/password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        current_password: form.get("current"),
        new_password: form.get("new_password"),
      }),
    });
    setBusy(false);
    if (!response.ok) {
      const json = await response.json().catch(() => null);
      setError(
        json?.error?.details?.[0]?.message ??
          json?.error?.message ??
          "Could not change the password.",
      );
      return;
    }
    formElement.reset();
    feedback.toast("Password changed. Other browsers were signed out.");
  }

  return (
    <Card
      id="password"
      title="Change password"
      subtitle="At least 10 characters. Other browsers will be signed out."
    >
      <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600 sm:col-span-2">
            {error}
          </p>
        )}
        <TextInput
          label="Current password"
          name="current"
          maxLength={128}
          type="password"
          required
          autoComplete="current-password"
          className="sm:col-span-2"
        />
        <TextInput
          label="New password"
          name="new_password"
          maxLength={128}
          type="password"
          required
          minLength={10}
          autoComplete="new-password"
        />
        <TextInput
          label="Repeat new password"
          name="confirm"
          maxLength={128}
          type="password"
          required
          minLength={10}
          autoComplete="new-password"
        />
        <div className="flex justify-end sm:col-span-2">
          <SaveButton busy={busy}>Change password</SaveButton>
        </div>
      </form>
    </Card>
  );
}
