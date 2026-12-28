"use client";

import { announceFieldErrors, cleanMessage } from "@/lib/field-errors";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { AppShell, type NavSection } from "@/components/app-shell";
import { NotificationBell } from "@/components/notification-bell";
import type { useFeedback } from "@/components/feedback";

import { GlobalSearch } from "./global-search";

type Feedback = ReturnType<typeof useFeedback>;

export type Stats = {
  businesses_total: number;
  businesses_active: number;
  businesses_suspended: number;
  businesses_pending: number;
  users_total: number;
  businesses_trialing: number;
  trials_ending_3d: number;
  businesses_expired: number;
  mrr_cents: number;
  new_businesses_7d: number;
  new_businesses_30d: number;
  signups_last_14_days: { day: string; count: number }[];
  status_counts: Partial<Record<SubscriptionStatus, number>>;
};

export type BusinessRow = {
  id: string;
  name: string;
  slug: string;
  store_url: string | null;
  email: string | null;
  phone: string | null;
  owner_name: string | null;
  owner_username: string | null;
  users_count: number;
  branches_count: number;
  is_active: boolean;
  /** Empty: waiting for a super admin to approve it. */
  approved_at: string | null;
  created_at: string;
  plan_id: string | null;
  plan_name: string | null;
  subscription_status: SubscriptionStatus;
  trial_ends_at: string | null;
  /** Closing shop: everything is deleted after this time. */
  delete_after: string | null;
};

export type BusinessPage = {
  items: BusinessRow[];
  total: number;
  page: number;
  page_size: number;
};

export type BusinessUser = {
  id: string;
  name: string;
  username: string;
  email: string | null;
  phone: string | null;
  role: "owner" | "manager" | "cashier";
  is_active: boolean;
  last_login_at: string | null;
};

export type BusinessDetail = BusinessRow & {
  currency: string;
  timezone: string;
  owner: BusinessUser | null;
  users: BusinessUser[];
  branches: {
    id: string;
    name: string;
    address: string | null;
    is_active: boolean;
  }[];
};

export type AdminAction = {
  id: string;
  admin_name: string;
  action: string;
  detail: string | null;
  created_at: string;
};

/** Download a file (ZIP / CSV) from the admin API. Returns an error message, or null when saved. */
export async function downloadAdmin(path: string): Promise<string | null> {
  try {
    const response = await fetch(`/api/admin/${path}`);
    if (response.status === 401) {
      window.location.assign(new URL("/admin/login", window.location.origin));
      return "Please log in.";
    }
    if (!response.ok) {
      const json = await response.json().catch(() => null);
      return json?.error?.message ?? "Could not download. Please try again.";
    }
    const name =
      /filename="([^"]+)"/.exec(
        response.headers.get("content-disposition") ?? "",
      )?.[1] ?? "opalpos-download.zip";
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
    return null;
  } catch {
    return "Cannot reach the server. Check your connection.";
  }
}

/** Send JSON to the admin API. Returns the parsed body, or a readable error message. */
export async function sendAdmin<T>(
  method: "POST" | "PUT" | "PATCH" | "DELETE",
  path: string,
  body?: unknown,
): Promise<{ data: T | null; error: string | null }> {
  try {
    const response = await fetch(`/api/admin/${path}`, {
      method,
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (response.status === 401) {
      window.location.assign(new URL("/admin/login", window.location.origin));
      return { data: null, error: "Please log in." };
    }
    const json =
      response.status === 204 ? null : await response.json().catch(() => null);
    if (response.ok) {
      return { data: json as T, error: null };
    }
    const detail = json?.error?.details?.[0];
    announceFieldErrors(json?.error?.details);
    return {
      data: null,
      error: detail?.message
        ? cleanMessage(detail.message)
        : (json?.error?.message ?? "Could not save. Please try again."),
    };
  } catch {
    return {
      data: null,
      error: "Cannot reach the server. Check your connection.",
    };
  }
}

/** Ask, then open the shop as its owner in a new tab (short session, admin data is temporary). */
export async function openAsOwner(
  business: BusinessRow,
  feedback: Feedback,
  setup = false,
): Promise<void> {
  const ok = await feedback.confirm(
    setup
      ? {
          title: `Fill ${business.name} for the owner?`,
          message:
            "The shop opens for 2 hours so you can add its products, stock, taxes and staff. Everything you add or change there stays and is the shop's own. Sales and cash drawers are off. This replaces any shop login in this browser.",
          confirmLabel: "Open setup",
        }
      : {
          title: `Open ${business.name} as owner?`,
          message:
            "You'll see the shop exactly as the owner does, for 30 minutes. Anything you add there is removed automatically after 2 hours. This replaces any shop login in this browser.",
          confirmLabel: "Open as owner",
        },
  );
  if (!ok) {
    return;
  }
  const tab = window.open("", "_blank");
  const response = await fetch(
    `/api/admin/open-as-owner/${business.id}${setup ? "?setup=1" : ""}`,
    { method: "POST" },
  );
  if (!response.ok) {
    tab?.close();
    const json = await response.json().catch(() => null);
    feedback.toast(json?.error?.message ?? "Could not open the shop.", "error");
    return;
  }
  if (tab) {
    tab.location.href = "/dashboard";
  } else {
    window.location.assign(new URL("/dashboard", window.location.origin));
  }
}

const ACTION_LABELS: Record<string, string> = {
  suspended: "Suspended the business",
  activated: "Activated the business",
  approved: "Approved the business",
  library_added: "Added a library product",
  library_edited: "Edited a library product",
  library_imported: "Imported into the product library",
  library_deleted: "Deleted from the product library",
  edited_business: "Edited business details",
  edited_owner: "Edited owner details",
  reset_password: "Reset the owner's password",
  signed_out_everyone: "Signed everyone out",
  changed_subscription: "Changed the plan",
  opened_as_owner: "Opened the shop as owner",
  opened_for_setup: "Opened the shop to set it up",
  deleted_test_data: "Deleted admin test data",
  created_business: "Added the business",
  added_store: "Added a store",
  added_registers: "Added registers",
  removed_register: "Removed a register",
  devices_shipped: "Marked devices as shipped",
  devices_not_shipped: "Marked devices as not shipped",
  made_register_code: "Made a register's activation code",
  printed_pairing_codes: "Made activation codes",
  signed_in: "Signed in",
  changed_own_password: "Changed own password",
  added_admin: "Added an admin",
  changed_admin: "Changed an admin",
  reset_admin_2fa: "Reset an admin's two-step login",
  created_plan: "Added a plan",
  changed_plan: "Changed a plan",
  sent_announcement: "Sent an announcement",
  changed_settings: "Changed platform settings",
  created_flag: "Added a feature flag",
  changed_flag: "Changed a feature flag",
  deleted_flag: "Deleted a feature flag",
  created_invoice: "Made an invoice",
  ran_invoices: "Ran monthly invoices",
  voided_invoice: "Voided an invoice",
  recorded_payment: "Recorded a payment",
  removed_payment: "Removed a payment",
  deleted_business: "Deleted a business",
  exported_data: "Downloaded the shop's data",
  downloaded_backup: "Downloaded a backup",
  ended_session: "Signed out a browser",
  sent_setup_reminder: "Sent a setup reminder",
  restored_shop: "Restored a shop from a backup",
  changed_alerts: "Changed alert settings",
  sent_test_alert: "Sent a test alert",
  changed_email_template: "Changed an email's wording",
  reset_email_template: "Reset an email to the built-in wording",
  sent_test_sms: "Sent a test SMS",
  changed_referrals: "Changed the referral program",
  rewarded_referral: "Gave a referral reward",
  rejected_referral: "Rejected a referral",
  drafted_note: "Drafted a What's new note",
  published_note: "Published a What's new note",
  edited_note: "Edited a What's new note",
  deleted_note: "Deleted a What's new note",
  changed_nps: "Changed the feedback survey",
  logged_privacy_request: "Logged a privacy request",
  closed_privacy_request_done: "Closed a privacy request",
  closed_privacy_request_denied: "Denied a privacy request",
  changed_retention: "Changed data retention",
  changed_allowed_ips: "Changed allowed addresses",
  created_coupon: "Made a coupon",
  updated_coupon: "Changed a coupon",
  applied_coupon: "Applied a promo code",
  removed_coupon: "Removed a promo code",
  changed_credit: "Changed OpalPOS credit",
  refunded_payment: "Refunded a payment",
  scheduled_deletion: "Set the shop to be deleted",
  canceled_deletion: "Canceled the shop's deletion",
  sent_test_email: "Sent a test email",
};

export function actionLabel(action: string) {
  return ACTION_LABELS[action] ?? action.replaceAll("_", " ");
}

export type AdminRole = "super_admin" | "support" | "billing";

export type Admin = {
  id: string;
  name: string;
  email: string;
  role: AdminRole;
  totp_enabled: boolean;
  recovery_codes_left: number;
};

export const ROLE_LABELS: Record<AdminRole, string> = {
  super_admin: "Super admin",
  support: "Support",
  billing: "Billing",
};

/** Super and billing admins can change plans, trials and subscriptions. */
export function canBill(admin: Admin | null) {
  return admin?.role === "super_admin" || admin?.role === "billing";
}

/** Support and super admins can change shops; billing admins only look (for now). */
export function canManageShops(admin: Admin | null) {
  return admin?.role === "super_admin" || admin?.role === "support";
}

function navFor(admin: Admin | null): NavSection[] {
  const system: NavSection["items"] = [
    { label: "Monitoring", icon: "pulse", href: "/admin/monitoring" },
    { label: "Alerts", icon: "bell", href: "/admin/alerts" },
    { label: "My account", icon: "user", href: "/admin/account" },
  ];
  if (admin?.role === "super_admin") {
    system.splice(
      1,
      0,
      { label: "Admin team", icon: "shield", href: "/admin/team" },
      { label: "Audit log", icon: "clock", href: "/admin/audit-log" },
      { label: "Backups", icon: "database", href: "/admin/backups" },
      { label: "Security", icon: "lock", href: "/admin/security" },
    );
  }
  if (canManageShops(admin)) {
    system.push({ label: "Emails", icon: "mail", href: "/admin/emails" });
  }
  system.push({ label: "Privacy", icon: "shield", href: "/admin/privacy" });
  system.push({ label: "Settings", icon: "settings", href: "/admin/settings" });
  return [
    { items: [{ label: "Dashboard", icon: "dashboard", href: "/admin" }] },
    {
      title: "Platform",
      items: [
        { label: "Businesses", icon: "store", href: "/admin/businesses" },
        { label: "Product library", icon: "box", href: "/admin/library" },
        { label: "Plans", icon: "layers", href: "/admin/plans" },
        { label: "Support tickets", icon: "mail", href: "/admin/tickets" },
        { label: "Announcements", icon: "bell", href: "/admin/announcements" },
        { label: "Shop health", icon: "pulse", href: "/admin/shop-health" },
        { label: "Onboarding", icon: "sparkles", href: "/admin/onboarding" },
        { label: "Registers", icon: "receipt", href: "/admin/registers" },
        { label: "Referrals", icon: "users", href: "/admin/referrals" },
        { label: "What's new", icon: "bolt", href: "/admin/whats-new" },
        { label: "Feedback", icon: "trend", href: "/admin/feedback" },
        ...(canBill(admin)
          ? [
              {
                label: "Billing",
                icon: "card" as const,
                href: "/admin/billing",
              },
              {
                label: "Reports",
                icon: "chart" as const,
                href: "/admin/reports",
              },
            ]
          : []),
      ],
    },
    { title: "System", items: system },
  ];
}

/** Extra words people type to find a page from the header search. */
const PAGE_WORDS: Record<string, string> = {
  "/admin": "home overview stats sign-ups",
  "/admin/businesses":
    "shops stores customers owners add business suspend trial open as owner",
  "/admin/plans": "pricing packages limits price",
  "/admin/tickets": "support help tickets messages sla",
  "/admin/announcements": "news notify notifications message all shops",
  "/admin/shop-health": "churn risk at risk inactive usage health score",
  "/admin/billing":
    "invoices payments paid unpaid overdue subscriptions money charge",
  "/admin/reports": "mrr revenue churn conversion trials growth csv export",
  "/admin/monitoring": "server health errors jobs traffic uptime logs status",
  "/admin/team": "admins staff members roles invite",
  "/admin/audit-log": "audit log history activity who changed actions",
  "/admin/emails": "email log sent mail smtp test email",
  "/admin/backups": "backup download export all shops data zip restore",
  "/admin/onboarding":
    "onboarding setup progress checklist funnel stuck new shops activation remind",
  "/admin/privacy":
    "privacy ccpa data request delete my data right to know retention gdpr keep logs",
  "/admin/whats-new":
    "what's new changelog release notes updates announce features",
  "/admin/feedback":
    "feedback nps net promoter score survey rating comments satisfaction",
  "/admin/referrals":
    "referrals refer a friend invite link credit reward affiliate",
  "/admin/registers":
    "registers devices pos terminals online offline app version browser paired",
  "/admin/alerts":
    "alerts incidents downtime outage status page uptime errors email failing on call notify",
  "/admin/security":
    "security sessions signed in browsers devices ip address allowlist office logins history",
  "/admin/settings":
    "sign-ups free trial overdue bills maintenance banner feature flags switches",
  "/admin/account":
    "profile password two-step 2fa mfa authenticator recovery codes",
};

export type AdminPage = {
  label: string;
  href: string;
  words: string;
  /** Name of the page it sits on, for parts of a page and pages under another. */
  under?: string;
};

/** Pages under another page, and parts of a page, found from the header search. */
const PAGE_PARTS: {
  parent: string;
  label: string;
  href: string;
  words: string;
}[] = [
  {
    parent: "/admin/tickets",
    label: "Ready replies",
    href: "/admin/tickets/replies",
    words: "canned saved replies templates answers",
  },
  {
    parent: "/admin/settings",
    label: "New sign-ups",
    href: "/admin/settings#sign-ups",
    words: "signups create account register open closed",
  },
  {
    parent: "/admin/settings",
    label: "Free trial",
    href: "/admin/settings#free-trial",
    words: "trial days length",
  },
  {
    parent: "/admin/settings",
    label: "Overdue bills",
    href: "/admin/settings#overdue-bills",
    words: "past due unpaid block grace days",
  },
  {
    parent: "/admin/settings",
    label: "Maintenance banner",
    href: "/admin/settings#banner",
    words: "notice downtime strip message",
  },
  {
    parent: "/admin/settings",
    label: "Feature flags",
    href: "/admin/settings#feature-flags",
    words: "features beta turn on off rollout",
  },
  {
    parent: "/admin/account",
    label: "Profile",
    href: "/admin/account#profile",
    words: "my name email",
  },
  {
    parent: "/admin/account",
    label: "Change password",
    href: "/admin/account#password",
    words: "my password reset",
  },
  {
    parent: "/admin/account",
    label: "Where you're signed in",
    href: "/admin/account#sessions",
    words: "sessions browsers devices sign out logins history",
  },
  {
    parent: "/admin/account",
    label: "Two-step login",
    href: "/admin/account#two-step",
    words: "2fa mfa authenticator recovery codes two factor",
  },
];

/** Pages this admin can open, and parts of them, for the header search. */
export function adminPages(admin: Admin | null): AdminPage[] {
  const pages = navFor(admin)
    .flatMap((section) => section.items)
    .filter((item) => item.href)
    .map((item) => ({
      label: item.label,
      href: item.href as string,
      words: PAGE_WORDS[item.href as string] ?? "",
    }));
  const parts = PAGE_PARTS.flatMap((part) => {
    const parent = pages.find((page) => page.href === part.parent);
    return parent
      ? [
          {
            label: part.label,
            href: part.href,
            words: part.words,
            under: parent.label,
          },
        ]
      : [];
  });
  return [...pages, ...parts];
}

/**
 * The signed-in admin, kept between page changes so the role-based menu (Billing, Reports,
 * Admin team, Audit log) doesn't disappear and come back on every click. Refreshed on each page.
 */
let knownAdmin: Admin | null = null;

/** Signed-in admin plus a JSON getter that sends the admin back to the login page on 401. */
export function useAdmin() {
  const router = useRouter();
  const [admin, setAdminState] = useState<Admin | null>(knownAdmin);

  const setAdmin = useCallback((value: Admin | null) => {
    knownAdmin = value;
    setAdminState(value);
  }, []);

  const getJson = useCallback(
    async <T,>(path: string): Promise<T | null> => {
      const response = await fetch(`/api/admin/${path}`);
      if (response.status === 401) {
        knownAdmin = null;
        router.replace("/admin/login");
        return null;
      }
      return response.ok ? ((await response.json()) as T) : null;
    },
    [router],
  );

  useEffect(() => {
    getJson<Admin>("auth/me").then((me) => {
      if (me) setAdmin(me);
    });
  }, [getJson, setAdmin]);

  const logout = useCallback(async () => {
    knownAdmin = null;
    await fetch("/api/admin/logout", { method: "POST" });
    router.replace("/admin/login");
  }, [router]);

  const refreshAdmin = useCallback(
    () => getJson<Admin>("auth/me").then(setAdmin),
    [getJson, setAdmin],
  );

  return { admin, getJson, logout, refreshAdmin };
}

const RENEW_EVERY_MS = 5 * 60_000;
let renewedAt = 0;

/**
 * Working (clicks, keys, scrolling) keeps the admin signed in; an idle page is signed out after
 * 2 hours. Pages also load things by themselves (the bell, tickets), so that must not count.
 */
function useStaySignedIn() {
  useEffect(() => {
    const renew = () => {
      if (Date.now() - renewedAt < RENEW_EVERY_MS) return;
      renewedAt = Date.now();
      // If it fails, the next page load says whether to log in again.
      fetch("/api/admin/renew", { method: "POST" }).catch(() => null);
    };
    const events = ["pointerdown", "keydown", "wheel"] as const;
    const options = { capture: true, passive: true };
    events.forEach((name) => window.addEventListener(name, renew, options));
    return () =>
      events.forEach((name) =>
        window.removeEventListener(name, renew, options),
      );
  }, []);
}

/** Suspend or activate after our confirm dialog. Returns the updated row, or null if cancelled or failed. */
export async function toggleBusiness(
  business: BusinessRow,
  feedback: Feedback,
): Promise<BusinessRow | null> {
  const suspending = business.is_active;
  const ok = await feedback.confirm({
    title: suspending
      ? `Suspend ${business.name}?`
      : `Activate ${business.name}?`,
    message: suspending
      ? "Everyone in this shop will be logged out and won't be able to log in until you activate it again."
      : "Staff of this shop will be able to log in again.",
    confirmLabel: suspending ? "Suspend" : "Activate",
    danger: suspending,
  });
  if (!ok) {
    return null;
  }
  const { data, error } = await sendAdmin<BusinessRow>(
    "PATCH",
    `businesses/${business.id}`,
    {
      is_active: !business.is_active,
    },
  );
  if (!data) {
    feedback.toast(error ?? "Could not save. Please try again.", "error");
    return null;
  }
  feedback.toast(
    suspending
      ? `${business.name} suspended`
      : `${business.name} is active again`,
  );
  return data;
}

/** Super admins only: lets a pending shop in; its free trial starts now. */
export async function approveBusiness(
  business: BusinessRow,
  feedback: Feedback,
): Promise<BusinessRow | null> {
  const ok = await feedback.confirm({
    title: `Approve ${business.name}?`,
    message:
      "The shop opens now and its free trial starts today. The owner is emailed.",
    confirmLabel: "Approve",
  });
  if (!ok) return null;
  const { data, error } = await sendAdmin<BusinessRow>(
    "POST",
    `businesses/${business.id}/approve`,
  );
  if (!data) {
    feedback.toast(error ?? "Could not save. Please try again.", "error");
    return null;
  }
  feedback.toast(`${business.name} is approved and open`);
  return data;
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
  admin: Admin | null;
  onLogout: () => void;
  active: string;
  title: string;
  subtitle?: string;
  breadcrumb: string[];
  actions?: ReactNode;
  children: ReactNode;
}) {
  useStaySignedIn();
  return (
    <AppShell
      headerTools={<NotificationBell base="/api/admin" />}
      search={<GlobalSearch pages={adminPages(admin)} />}
      badge="Admin"
      nav={navFor(admin)}
      navLoading={!admin}
      active={active}
      user={
        admin
          ? {
              name: admin.name,
              detail: `${ROLE_LABELS[admin.role]} · ${admin.email}`,
            }
          : null
      }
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

export function BusinessAvatar({
  name,
  size = "md",
}: {
  name: string;
  size?: "md" | "lg";
}) {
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

export type SubscriptionStatus =
  "trialing" | "active" | "past_due" | "unpaid" | "expired" | "canceled";

export type Plan = {
  id: string;
  code: string;
  name: string;
  description: string | null;
  price_monthly_cents: number;
  max_branches: number | null;
  max_users: number | null;
  max_products: number | null;
  is_public: boolean;
  is_active: boolean;
  sort_order: number;
  shops: number;
};

export const SUBSCRIPTION_LABELS: Record<SubscriptionStatus, string> = {
  trialing: "Trial",
  active: "Paying",
  past_due: "Payment due",
  unpaid: "Blocked: unpaid",
  expired: "Trial ended",
  canceled: "Canceled",
};

export type HealthLevel = "high" | "medium" | "healthy";

export type ShopHealth = {
  id: string;
  name: string;
  status: SubscriptionStatus;
  score: number;
  level: HealthLevel;
  reasons: string[];
  last_seen_at: string | null;
  active_days: number;
  users_active: number;
  users_total: number;
  open_tickets: number;
  created_at: string;
};

export type HealthPage = {
  items: ShopHealth[];
  total: number;
  page: number;
  pages: number;
  counts: Record<HealthLevel, number>;
};

export const HEALTH_LEVELS: Record<
  HealthLevel,
  { label: string; pill: string; bar: string }
> = {
  high: {
    label: "At risk",
    pill: "bg-rose-50 text-rose-600",
    bar: "bg-rose-500",
  },
  medium: {
    label: "Watch",
    pill: "bg-amber-50 text-amber-700",
    bar: "bg-amber-400",
  },
  healthy: { label: "Healthy", pill: "bg-teal/10 text-teal", bar: "bg-teal" },
};

/** Score 0-100 as a short bar with the number. */
export function HealthScore({
  health,
}: {
  health: Pick<ShopHealth, "score" | "level">;
}) {
  return (
    <span
      className="flex items-center gap-2"
      title={`Health score ${health.score} of 100`}
    >
      <span className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-100">
        <span
          className={`block h-full rounded-full ${HEALTH_LEVELS[health.level].bar}`}
          style={{ width: `${Math.max(health.score, 3)}%` }}
        />
      </span>
      <span className="w-7 text-right text-xs font-semibold tabular-nums text-navy">
        {health.score}
      </span>
    </span>
  );
}

export function formatMoney(cents: number) {
  return (cents / 100).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: cents % 100 ? 2 : 0,
  });
}

export function daysLeft(iso: string | null) {
  if (!iso) return null;
  return Math.max(
    0,
    Math.ceil((parseUtc(iso).getTime() - Date.now()) / 86400000),
  );
}

/** Plan status, calm colours: blue for trial, green paying, red when the shop is blocked or owes. */
export function SubscriptionPill({
  status,
  trialEndsAt,
}: {
  status: SubscriptionStatus;
  trialEndsAt?: string | null;
}) {
  const tone =
    status === "active"
      ? "bg-teal/10 text-teal"
      : status === "trialing"
        ? "bg-accent/10 text-accent"
        : "bg-rose-50 text-rose-600";
  const left = status === "trialing" ? daysLeft(trialEndsAt ?? null) : null;
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${tone}`}
    >
      {SUBSCRIPTION_LABELS[status]}
      {left !== null && ` · ${left} d left`}
    </span>
  );
}

export function StatusPill({
  active,
  pending = false,
}: {
  active: boolean;
  /** Waiting for a super admin to approve it. */
  pending?: boolean;
}) {
  if (active && pending) {
    return (
      <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-700">
        <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />
        Pending
      </span>
    );
  }
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${
        active ? "bg-teal/10 text-teal" : "bg-rose-50 text-rose-600"
      }`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${active ? "bg-teal" : "bg-rose-500"}`}
      />
      {active ? "Active" : "Suspended"}
    </span>
  );
}

/** Show 10-digit US numbers as (202) 555-0123; anything else as typed. */
export function formatPhone(phone: string | null) {
  if (!phone) return null;
  const digits = phone.replace(/\D/g, "").replace(/^1(?=\d{10}$)/, "");
  return digits.length === 10
    ? `(${digits.slice(0, 3)}) ${digits.slice(3, 6)}-${digits.slice(6)}`
    : phone;
}

/** API times are UTC; add the Z when a database (SQLite in tests) drops it. */
function parseUtc(iso: string) {
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
}

export function formatDate(iso: string) {
  return parseUtc(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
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
