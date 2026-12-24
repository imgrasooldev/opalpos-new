"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { AddonsCard } from "@/components/addons-card";
import { Card } from "@/components/app-shell";
import { Icon } from "@/components/icons";
import { DownloadDataCard } from "@/components/download-data";
import { PromoCodeCard } from "@/components/promo-code";
import { ReferAShopCard } from "@/components/refer-a-shop";
import {
  can,
  ShopShell,
  useShop,
  type Subscription,
} from "@/components/shop-shell";

type Plan = {
  id: string;
  code: string;
  name: string;
  description: string | null;
  price_monthly_cents: number;
  max_branches: number | null;
  max_users: number | null;
  max_products: number | null;
};

type FullSubscription = Subscription & {
  plan: Plan | null;
  usage: { branches: number; users: number; products: number };
};

type Invoice = {
  number: string;
  description: string;
  period_start: string | null;
  period_end: string | null;
  amount_cents: number;
  paid_cents: number;
  status: "open" | "paid" | "void";
  due_on: string;
  paid_at: string | null;
  overdue: boolean;
};

/** "2026-12-09" as Dec 9, 2026. */
function day(value: string) {
  return new Date(`${value}T12:00:00Z`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
}

const LIMITS: { key: "branches" | "users" | "products"; label: string }[] = [
  { key: "branches", label: "Branches" },
  { key: "users", label: "Staff accounts" },
  { key: "products", label: "Products" },
];

const STATUS_TEXT: Record<Subscription["status"], string> = {
  trialing: "Free trial",
  active: "Active",
  past_due: "Payment due",
  unpaid: "Paused: bill overdue",
  expired: "Trial ended",
  canceled: "Canceled",
};

function money(cents: number) {
  return (cents / 100).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: cents % 100 ? 2 : 0,
  });
}

function limitText(value: number | null) {
  return value === null ? "Unlimited" : value.toLocaleString("en-US");
}

export default function PlanPage() {
  const shop = useShop();
  const { request, me } = shop;
  const [sub, setSub] = useState<FullSubscription | null>(null);
  const [plans, setPlans] = useState<Plan[] | null>(null);
  const [invoices, setInvoices] = useState<Invoice[] | null>(null);
  const isOwner = me?.role === "owner";
  const seesBills = can(me, "billing.view");

  useEffect(() => {
    if (!seesBills) return;
    let active = true;
    request<Invoice[]>("GET", "subscription/invoices").then(
      ({ data }) => active && setInvoices(data ?? []),
    );
    return () => {
      active = false;
    };
  }, [request, seesBills]);

  useEffect(() => {
    let active = true;
    Promise.all([
      request<FullSubscription>("GET", "subscription"),
      request<Plan[]>("GET", "subscription/plans"),
    ]).then(([s, p]) => {
      if (!active) return;
      setSub(s.data);
      setPlans(p.data ?? []);
    });
    return () => {
      active = false;
    };
  }, [request]);

  const ended = sub?.blocked;

  return (
    <ShopShell
      shop={shop}
      active="/settings/plan"
      title="Plan & billing"
      subtitle="Your OpalPOS plan and what it includes."
      breadcrumb={["Business", "Plan & billing"]}
    >
      <div className="space-y-6">
        <div className="grid gap-6 lg:grid-cols-3">
          <Card title="Your plan">
            {!sub ? (
              <div className="h-32 animate-pulse rounded-xl bg-slate-100" />
            ) : (
              <>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="text-2xl font-bold text-navy">
                      {sub.plan?.name ?? "OpalPOS"}
                    </p>
                    {sub.plan && (
                      <p className="text-sm text-muted">
                        {money(sub.plan.price_monthly_cents)} / month
                      </p>
                    )}
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                      sub.status === "active"
                        ? "bg-teal/10 text-teal"
                        : sub.status === "trialing"
                          ? "bg-accent/10 text-accent"
                          : "bg-rose-50 text-rose-600"
                    }`}
                  >
                    {STATUS_TEXT[sub.status]}
                  </span>
                </div>
                {sub.status === "trialing" && sub.days_left !== null && (
                  <p className="mt-4 rounded-xl bg-accent/5 px-3 py-2 text-sm text-accent">
                    {sub.days_left === 0
                      ? "Your free trial ends today."
                      : `${sub.days_left} day${sub.days_left === 1 ? "" : "s"} left in your free trial.`}{" "}
                    {sub.free_plan
                      ? "Your shop stays open on this plan after it. Turn on the add-ons you want to keep."
                      : "No card needed until then."}
                  </p>
                )}
                {ended && (
                  <p className="mt-4 rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-600">
                    {sub.status === "unpaid"
                      ? "Your bill is overdue, so the shop is paused. Your data is safe; pay the open invoice below to start again."
                      : `${sub.status === "expired" ? "Your free trial has ended." : "Your plan has ended."} Your data is safe; choose a plan below to start again.`}
                  </p>
                )}
              </>
            )}
          </Card>

          <Card
            title="What you use"
            subtitle="Against your plan's limits"
            className="lg:col-span-2"
          >
            {!sub ? (
              <div className="h-32 animate-pulse rounded-xl bg-slate-100" />
            ) : (
              <ul className="space-y-5">
                {LIMITS.map(({ key, label }) => {
                  const limit = sub.plan ? sub.plan[`max_${key}`] : null;
                  const used = sub.usage[key];
                  const share = limit ? Math.min(100, (used / limit) * 100) : 0;
                  return (
                    <li key={key}>
                      <div className="flex justify-between text-sm">
                        <span className="text-muted">{label}</span>
                        <span className="font-semibold text-navy">
                          {used.toLocaleString("en-US")}{" "}
                          <span className="text-muted">
                            of {limitText(limit)}
                          </span>
                        </span>
                      </div>
                      <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className={`h-full rounded-full ${share >= 100 ? "bg-rose-500" : "bg-accent"}`}
                          style={{
                            width: limit
                              ? `${Math.max(share, used ? 3 : 0)}%`
                              : used
                                ? "6%"
                                : 0,
                          }}
                        />
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>
        </div>

        {seesBills && <AddonsCard request={request} isOwner={isOwner} />}

        {seesBills && <PromoCodeCard request={request} />}

        {isOwner && <ReferAShopCard request={request} />}

        {seesBills && invoices && invoices.length > 0 && (
          <Card title="Invoices" subtitle="Bills from OpalPOS" flush>
            <ul className="divide-y divide-slate-100">
              {invoices.map((invoice) => {
                const owed = invoice.amount_cents - invoice.paid_cents;
                return (
                  <li
                    key={invoice.number}
                    className="flex flex-wrap items-center justify-between gap-3 px-6 py-4"
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-navy">
                        {invoice.number}{" "}
                        <span className="font-normal text-muted">
                          · {invoice.description}
                        </span>
                      </p>
                      <p className="mt-0.5 text-xs text-muted">
                        {invoice.status === "paid" && invoice.paid_at
                          ? `Paid ${new Date(invoice.paid_at).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })}`
                          : `Due ${day(invoice.due_on)}`}
                        {invoice.status === "open" &&
                          invoice.paid_cents > 0 &&
                          ` · ${money(owed)} left to pay`}
                      </p>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="text-sm font-semibold text-navy">
                        {money(invoice.amount_cents)}
                      </span>
                      <span
                        className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                          invoice.status === "paid"
                            ? "bg-teal/10 text-teal"
                            : invoice.overdue
                              ? "bg-rose-50 text-rose-600"
                              : "bg-accent/10 text-accent"
                        }`}
                      >
                        {invoice.status === "paid"
                          ? "Paid"
                          : invoice.overdue
                            ? "Overdue"
                            : "Due"}
                      </span>
                    </div>
                  </li>
                );
              })}
            </ul>
            <p className="border-t border-slate-100 px-6 py-3 text-xs text-muted">
              To pay by card, ACH or check,{" "}
              <Link
                href="/support"
                className="font-semibold text-accent hover:underline"
              >
                contact OpalPOS support
              </Link>
              .
            </p>
          </Card>
        )}

        <div>
          <h2 className="text-base font-bold text-navy">Plans</h2>
          <p className="mt-0.5 text-sm text-muted">
            Online payment is coming soon. To start or change a plan now,{" "}
            <Link
              href="/support"
              className="font-semibold text-accent hover:underline"
            >
              contact OpalPOS support
            </Link>
            .
          </p>
        </div>
        <div className="grid gap-6 md:grid-cols-3">
          {!plans &&
            [0, 1, 2].map((i) => (
              <div
                key={i}
                className="h-64 animate-pulse rounded-2xl bg-white ring-1 ring-slate-200/70"
              />
            ))}
          {plans?.map((plan) => {
            const current = sub?.plan?.id === plan.id;
            return (
              <section
                key={plan.id}
                className={`flex flex-col rounded-2xl bg-white p-6 shadow-[0_8px_30px_rgba(15,23,42,0.06)] ${
                  current ? "ring-2 ring-accent" : "ring-1 ring-slate-200/70"
                }`}
              >
                <div className="flex items-center justify-between">
                  <p className="text-lg font-bold text-navy">{plan.name}</p>
                  {current && (
                    <span className="rounded-full bg-accent/10 px-2.5 py-1 text-xs font-semibold text-accent">
                      Your plan
                    </span>
                  )}
                </div>
                {plan.description && (
                  <p className="mt-1 text-sm text-muted">{plan.description}</p>
                )}
                <p className="mt-4">
                  <span className="text-3xl font-bold text-navy">
                    {money(plan.price_monthly_cents)}
                  </span>
                  <span className="text-sm text-muted"> / month</span>
                </p>
                <ul className="mt-5 flex-1 space-y-2 text-sm">
                  {LIMITS.map(({ key, label }) => (
                    <li key={key} className="flex items-center gap-2 text-navy">
                      <Icon name="check" className="h-4 w-4 text-teal" />
                      {limitText(plan[`max_${key}`])} {label.toLowerCase()}
                    </li>
                  ))}
                </ul>
              </section>
            );
          })}
        </div>

        {isOwner && <DownloadDataCard />}
      </div>
    </ShopShell>
  );
}
