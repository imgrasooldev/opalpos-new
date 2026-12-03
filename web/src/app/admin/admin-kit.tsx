"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { AppShell, type NavSection } from "@/components/app-shell";
import type { useFeedback } from "@/components/feedback";

type Feedback = ReturnType<typeof useFeedback>;

export type Stats = {
  businesses_total: number;
  businesses_active: number;
  businesses_suspended: number;
  users_total: number;
  new_businesses_7d: number;
  new_businesses_30d: number;
  signups_last_14_days: { day: string; count: number }[];
};

export type BusinessRow = {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  owner_name: string | null;
  owner_username: string | null;
  users_count: number;
  branches_count: number;
  is_active: boolean;
  created_at: string;
};

export type BusinessPage = { items: BusinessRow[]; total: number; page: number; page_size: number };

const NAV: NavSection[] = [
  { items: [{ label: "Dashboard", icon: "dashboard", href: "/admin" }] },
  {
    title: "Platform",
    items: [
      { label: "Businesses", icon: "store", href: "/admin/businesses" },
      { label: "Plans", icon: "layers", soon: true },
      { label: "Billing", icon: "card", soon: true },
      { label: "Reports", icon: "chart", soon: true },
    ],
  },
  { title: "System", items: [{ label: "Settings", icon: "settings", soon: true }] },
];

/** Signed-in admin plus a JSON getter that sends the admin back to the login page on 401. */
export function useAdmin() {
  const router = useRouter();
  const [admin, setAdmin] = useState<{ name: string; email: string } | null>(null);

  const getJson = useCallback(
    async <T,>(path: string): Promise<T | null> => {
      const response = await fetch(`/api/admin/${path}`);
      if (response.status === 401) {
        router.replace("/admin/login");
        return null;
      }
      return response.ok ? ((await response.json()) as T) : null;
    },
    [router],
  );

  useEffect(() => {
    getJson<{ name: string; email: string }>("auth/me").then(setAdmin);
  }, [getJson]);

  const logout = useCallback(async () => {
    await fetch("/api/admin/logout", { method: "POST" });
    router.replace("/admin/login");
  }, [router]);

  return { admin, getJson, logout };
}

/** Suspend or activate after our confirm dialog. Returns the updated row, or null if cancelled or failed. */
export async function toggleBusiness(business: BusinessRow, feedback: Feedback): Promise<BusinessRow | null> {
  const suspending = business.is_active;
  const ok = await feedback.confirm({
    title: suspending ? `Suspend ${business.name}?` : `Activate ${business.name}?`,
    message: suspending
      ? "Everyone in this shop will be logged out and won't be able to log in until you activate it again."
      : "Staff of this shop will be able to log in again.",
    confirmLabel: suspending ? "Suspend" : "Activate",
    danger: suspending,
  });
  if (!ok) {
    return null;
  }
  const response = await fetch(`/api/admin/businesses/${business.id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ is_active: !business.is_active }),
  });
  if (!response.ok) {
    feedback.toast("Could not save. Please try again.", "error");
    return null;
  }
  feedback.toast(suspending ? `${business.name} suspended` : `${business.name} is active again`);
  return (await response.json()) as BusinessRow;
}

export function AdminShell({
  admin,
  onLogout,
  active,
  title,
  subtitle,
  breadcrumb,
  actions,
  children,
}: {
  admin: { name: string; email: string } | null;
  onLogout: () => void;
  active: string;
  title: string;
  subtitle?: string;
  breadcrumb: string[];
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <AppShell
      badge="Admin"
      nav={NAV}
      active={active}
      user={admin ? { name: admin.name, detail: admin.email } : null}
      onLogout={onLogout}
      title={title}
      subtitle={subtitle}
      breadcrumb={breadcrumb}
      actions={actions}
    >
      {children}
    </AppShell>
  );
}

export function BusinessAvatar({ name, size = "md" }: { name: string; size?: "md" | "lg" }) {
  return (
    <span
      className={`flex shrink-0 items-center justify-center rounded-xl bg-accent/10 font-bold text-accent ${
        size === "lg" ? "h-14 w-14 text-xl" : "h-10 w-10 text-sm"
      }`}
    >
      {name[0]?.toUpperCase()}
    </span>
  );
}

export function StatusPill({ active }: { active: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${
        active ? "bg-teal/10 text-teal" : "bg-rose-50 text-rose-600"
      }`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${active ? "bg-teal" : "bg-rose-500"}`} />
      {active ? "Active" : "Suspended"}
    </span>
  );
}

/** Show 10-digit US numbers as (202) 555-0123; anything else as typed. */
export function formatPhone(phone: string | null) {
  if (!phone) return null;
  const digits = phone.replace(/\D/g, "").replace(/^1(?=\d{10}$)/, "");
  return digits.length === 10 ? `(${digits.slice(0, 3)}) ${digits.slice(3, 6)}-${digits.slice(6)}` : phone;
}

/** API times are UTC; add the Z when a database (SQLite in tests) drops it. */
function parseUtc(iso: string) {
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
}

export function formatDate(iso: string) {
  return parseUtc(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

export function timeAgo(iso: string) {
  const minutes = Math.round((Date.now() - parseUtc(iso).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days < 30 ? `${days} d ago` : formatDate(iso);
}
