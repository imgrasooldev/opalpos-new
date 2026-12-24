"use client";

import { useCallback, useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { ownLogin, ShopShell, useShop, type Me } from "@/components/shop-shell";
import { TwoStepCard } from "@/components/two-step-card";

export default function AccountPage() {
  const shop = useShop();
  const { me, request } = shop;
  const [mine, setMine] = useState<Me | null>(null);

  const reload = useCallback(async () => {
    const response = await fetch("/api/auth/me", { cache: "no-store" });
    if (response.ok) setMine((await response.json()) as Me);
  }, []);

  useEffect(() => {
    let live = true;
    fetch("/api/auth/me", { cache: "no-store" })
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => live && data && setMine(data as Me));
    return () => {
      live = false;
    };
  }, []);

  const own = me && ownLogin(me);

  return (
    <ShopShell
      shop={shop}
      active="/account"
      title="Your account"
      subtitle="Your sign-in and two-step login."
      breadcrumb={["Home", "Your account"]}
    >
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          {me && !own ? (
            <Card title="Two-step login">
              <p className="text-sm text-muted">
                {me.admin_view
                  ? "Only the owner can change this, from their own log-in."
                  : me.device_admin || (me.device_register && me.password_login)
                    ? "Log in with your own password (not a PIN switch) to change this."
                    : "You log in with a PIN on the shop's device, so two-step login doesn't apply."}
              </p>
            </Card>
          ) : (
            <TwoStepCard
              on={mine ? mine.two_step : null}
              codesLeft={mine?.recovery_codes_left ?? 0}
              send={<T,>(path: string, body?: unknown) =>
                request<T>("POST", path, body)
              }
              base="auth/two-step"
              note={
                me?.role === "owner"
                  ? "Recommended for owners: even with your password, no one can log in without your phone."
                  : "Even with your password, no one can log in without your phone."
              }
              fileName="opalpos-recovery-codes.txt"
              onChanged={reload}
            />
          )}
        </div>
        <Card title="Profile">
          {me ? (
            <dl className="space-y-4 text-sm">
              <div>
                <dt className="text-xs text-muted">Name</dt>
                <dd className="mt-0.5 font-semibold text-navy">{me.name}</dd>
              </div>
              <div>
                <dt className="text-xs text-muted">Username</dt>
                <dd className="mt-0.5 font-semibold text-navy">
                  @{me.username}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-muted">Role</dt>
                <dd className="mt-0.5 font-semibold text-navy">
                  {me.role_name}
                </dd>
              </div>
            </dl>
          ) : (
            <div className="h-32 animate-pulse rounded-xl bg-slate-100" />
          )}
        </Card>
      </div>
    </ShopShell>
  );
}
