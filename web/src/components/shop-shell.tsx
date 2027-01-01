"use client";

import { announceFieldErrors, cleanMessage } from "@/lib/field-errors";
import { isScreenLocked } from "@/lib/idle-lock";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import {
  AppShell,
  type NavItem,
  type NavSection,
} from "@/components/app-shell";
import { AutoLock } from "@/components/auto-lock";
import {
  GlobalSearch,
  type SearchKinds,
  type SearchPage,
} from "@/components/global-search";
import { Icon } from "@/components/icons";
import { NotificationBell } from "@/components/notification-bell";
import { NpsSurvey } from "@/components/nps-survey";
import { PinSwitch } from "@/components/pin-switch";
import { DrawerPrompt } from "@/components/start-drawer";
import { WhatsNewButton } from "@/components/whats-new";

/** The release this tab loaded (git commit); "dev" locally. */
export const APP_VERSION = process.env.NEXT_PUBLIC_APP_VERSION || "dev";

export type Me = {
  id: string;
  business_id: string;
  username: string;
  name: string;
  email: string | null;
  phone: string | null;
  role: "owner" | "manager" | "cashier";
  role_name: string;
  permissions: string[];
  has_pin: boolean;
  /** Two-step login (authenticator app) is on. */
  two_step: boolean;
  recovery_codes_left: number;
  /** Logs in with a password (not PIN only). */
  password_login: boolean;
  /** Set after a PIN switch: who opened this device with a password. */
  device_admin: string | null;
  /** Set after a PIN log-in on a register nobody opened with a password: its name. */
  device_register: string | null;
  admin_view: {
    admin_name: string;
    ends_at: string;
    temp_data_hours: number;
    setup: boolean;
  } | null;
  subscription: Subscription | null;
};

export type SubscriptionStatus =
  "trialing" | "active" | "past_due" | "unpaid" | "expired" | "canceled";

export type Subscription = {
  status: SubscriptionStatus;
  plan_name: string | null;
  trial_ends_at: string | null;
  days_left: number | null;
  blocked: boolean;
  /** Waiting for OpalPOS to approve the shop. */
  pending: boolean;
  /** The plan costs nothing: the shop stays open when the trial ends. */
  free_plan: boolean;
};

const PLAN_PAGE = "/settings/plan";

/** The owner has every permission; others get their role's (see backend app/modules/team/permissions.py). */
export function can(me: Me | null, permission: string): boolean {
  return Boolean(me?.permissions.includes(permission));
}

/** Extra words people type to find a shop page from the header search. */
const PAGE_WORDS: Record<string, string> = {
  "/dashboard": "home overview sales today stats",
  "/sell": "checkout ring up register sale pos cart pay",
  "/sales": "transactions receipts returns refunds history orders",
  "/sales/discounts":
    "promotions offers deals bogo buy one get one happy hour bundle automatic discount",
  "/reports":
    "sales summary net gross profit margin tax payments items categories staff end of day",
  "/items": "products catalog inventory sku barcode stock",
  "/customers": "clients buyers loyalty",
  "/inventory/transfers": "move stock store branch location send receive",
  "/inventory/counts": "cycle count stocktake inventory count audit",
  "/inventory/expiry":
    "expiry expired expiring batch lot best before write off fefo",
  "/purchases": "po purchase order reorder buy restock vendor",
  "/purchases/restock":
    "reorder low stock forecast sales speed velocity running out buy suggest",
  "/purchases/suppliers": "vendors distributors wholesaler",
  "/users": "staff team user management employees cashiers managers pin",
  "/users/roles": "permissions access",
  "/users/departments": "department counter",
  "/users/transfers": "move transfer store branch",
  "/users/jobs": "wage hourly rate pay",
  "/registers": "drawer clock in out time clock cash",
  "/registers/timecards": "hours shifts payroll pay",
  "/registers/drawers": "cash drawer pay in pay out",
  "/settings": "settings",
  "/billing": "plan subscription invoices payment",
};

/** Settings pages the menu shows as one link. */
const SETTINGS_PAGES: SearchPage[] = [
  {
    label: "Business",
    href: "/settings/business",
    words: "name address logo time zone currency",
    under: "Settings",
  },
  {
    label: "Locations",
    href: "/settings/branches",
    words: "branches stores",
    under: "Settings",
  },
  {
    label: "Registers",
    href: "/settings/registers",
    words: "devices pair counter",
    under: "Settings",
  },
  {
    label: "Reward points",
    href: "/settings/rewards",
    words: "loyalty points rewards add-on",
    under: "Settings",
  },
  {
    label: "Card machines",
    href: "/settings/card-machines",
    words: "payment terminal card reader pax valor",
    under: "Settings",
  },
  {
    label: "Taxes",
    href: "/settings/taxes",
    words: "sales tax rate",
    under: "Settings",
  },
  {
    label: "Receipts",
    href: "/settings/receipts",
    words: "receipt print footer numbering",
    under: "Settings",
  },
  {
    label: "Payments",
    href: "/settings/payments",
    words: "card cash tender",
    under: "Settings",
  },
  {
    label: "Age verification",
    href: "/settings/age-verification",
    words: "id check 21",
    under: "Settings",
  },
  {
    label: "Notifications",
    href: "/settings/notifications",
    words: "email sms alerts",
    under: "Settings",
  },
  {
    label: "Cash drawer",
    href: "/settings/cash-drawer",
    words: "blind count safe drop till",
    under: "Settings",
  },
  {
    label: "Approvals",
    href: "/settings/approvals",
    words: "manager pin approve pay out",
    under: "Settings",
  },
];

/** Pages this person can open, for the header search. */
function searchPages(me: Me | null): SearchPage[] {
  const pages: SearchPage[] = [];
  const add = (item: NavItem, under?: string) => {
    if (item.href && !item.soon) {
      pages.push({
        label: item.label,
        href: item.href,
        words: PAGE_WORDS[item.href] ?? "",
        under,
      });
    }
    item.children?.forEach((child) => add(child, item.label));
  };
  navFor(me).forEach((section) => section.items.forEach((item) => add(item)));
  if (pages.some((page) => page.href.startsWith("/settings"))) {
    pages.push(
      ...SETTINGS_PAGES.filter((p) => !pages.some((q) => q.href === p.href)),
    );
  }
  if (me && ownLogin(me)) {
    pages.push({
      label: "Your account",
      href: "/account",
      words: "two-step 2fa security authenticator",
    });
  }
  return pages;
}

const SEARCH_KINDS: SearchKinds = {
  item: ["Products", "box"],
  customer: ["Customers", "user"],
  person: ["Staff", "user"],
};

function navFor(me: Me | null): NavSection[] {
  const people = [
    can(me, "users.view") && {
      label: "Users",
      icon: "user" as const,
      href: "/users",
    },
    can(me, "roles.view") && {
      label: "Roles",
      icon: "key" as const,
      href: "/users/roles",
    },
    can(me, "users.view") && {
      label: "Departments",
      icon: "layers" as const,
      href: "/users/departments",
    },
    can(me, "users.view") && {
      label: "Jobs",
      icon: "card" as const,
      href: "/users/jobs",
    },
    can(me, "users.view") && {
      label: "Transfers",
      icon: "history" as const,
      href: "/users/transfers",
    },
  ].filter((item) => item !== false);
  const store: NavItem[] = [];
  if (can(me, "sales.sell") || can(me, "sales.view")) {
    store.push({
      label: "Sales",
      icon: "receipt",
      children: [
        ...(can(me, "sales.sell")
          ? [{ label: "Sell", icon: "cart" as const, href: "/sell" }]
          : []),
        { label: "Sales history", icon: "receipt", href: "/sales" },
        ...(can(me, "products.view")
          ? [
              {
                label: "Discounts",
                icon: "sparkles" as const,
                href: "/sales/discounts",
              },
            ]
          : []),
      ],
    });
  }
  if (can(me, "products.view")) {
    store.push({
      label: "Products",
      icon: "box",
      children: [
        { label: "All products", icon: "box", href: "/items" },
        ...(can(me, "products.add")
          ? [
              {
                label: "Product library",
                icon: "search" as const,
                href: "/items/library",
              },
            ]
          : []),
        { label: "Categories", icon: "layers", href: "/items/categories" },
        { label: "Modifier groups", icon: "plus", href: "/items/modifiers" },
        { label: "Labels", icon: "check", href: "/items/item-labels" },
        { label: "Checkout discounts", icon: "card", href: "/items/discounts" },
        { label: "Brands", icon: "sparkles", href: "/items/brands" },
        { label: "Variations", icon: "settings", href: "/items/options" },
        { label: "Units", icon: "chart", href: "/items/units" },
        { label: "Selling price groups", icon: "card", href: "/items/price-lists" },
        { label: "Print labels", icon: "receipt", href: "/items/labels" },
      ],
    });
  }
  if (can(me, "inventory.view")) {
    store.push({
      label: "Inventory",
      icon: "warehouse",
      children: [
        { label: "Stock", icon: "layers", href: "/inventory" },
        { label: "Transfers", icon: "store", href: "/inventory/transfers" },
        { label: "Stock counts", icon: "check", href: "/inventory/counts" },
        { label: "Expiry", icon: "calendar", href: "/inventory/expiry" },
        { label: "Stock history", icon: "history", href: "/inventory/history" },
      ],
    });
  }
  if (can(me, "purchases.view")) {
    store.push({
      label: "Purchasing",
      icon: "truck",
      children: [
        { label: "Purchase orders", icon: "receipt", href: "/purchases" },
        { label: "What to order", icon: "chart", href: "/purchases/restock" },
        { label: "Suppliers", icon: "users", href: "/purchases/suppliers" },
      ],
    });
  }
  if (can(me, "customers.view")) {
    store.push({
      label: "Customers",
      icon: "users",
      children: [
        { label: "Customer list", icon: "users", href: "/customers" },
        { label: "Groups", icon: "layers", href: "/customers/groups" },
        { label: "Sign-up form", icon: "phone", href: "/customers/signup" },
      ],
    });
  }
  // Every shop person works on a register; reports need their own permissions.
  store.push({
    label: "Registers",
    icon: "monitor",
    children: [
      { label: "This register", icon: "cart", href: "/registers" },
      ...(can(me, "registers.view")
        ? [
            {
              label: "Cash drawers",
              icon: "card" as const,
              href: "/registers/drawers",
            },
          ]
        : []),
      ...(can(me, "timecards.view")
        ? [
            {
              label: "Timecards",
              icon: "clock" as const,
              href: "/registers/timecards",
            },
          ]
        : []),
    ],
  });
  const nav = NAV.map((section) =>
    section.title === "Store"
      ? {
          ...section,
          items: [...store, ...section.items],
        }
      : {
          ...section,
          items: section.items.filter(
            (item) => item.href !== "/reports" || can(me, "reports.view"),
          ),
        },
  );
  if (people.length === 0) return nav;
  return nav.map((section) =>
    section.title === "Business"
      ? {
          ...section,
          items: [
            {
              label: "Team",
              icon: "user" as const,
              children: people,
            },
            ...section.items,
          ],
        }
      : section,
  );
}

const NAV: NavSection[] = [
  { items: [{ label: "Dashboard", icon: "dashboard", href: "/dashboard" }] },
  {
    title: "Store",
    items: [],
  },
  {
    title: "Business",
    items: [
      { label: "Reports", icon: "bars", href: "/reports" },
      { label: "Locations", icon: "pin", href: "/settings/branches" },
      { label: "Plan & billing", icon: "card", href: PLAN_PAGE },
      { label: "Help & support", icon: "help", href: "/support" },
      { label: "Settings", icon: "settings", href: "/settings/business" },
    ],
  },
];

/** code: the API's error code (e.g. "clocked_in"), when it gave one. */
type Result<T> = { data: T | null; error: string | null; code?: string };

/** Signed-in shop user plus helpers for /api/shop/...; a 401 sends the user to the login page. */
export function useShop() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    let active = true;
    fetch("/api/auth/me")
      .then(async (response) => {
        if (!response.ok) {
          if (!isScreenLocked()) router.replace("/login");
          return;
        }
        const user = (await response.json()) as Me;
        if (active) {
          setMe(user);
        }
      })
      .catch(() => router.replace("/login"));
    return () => {
      active = false;
    };
  }, [router]);

  const request = useCallback(
    async <T,>(
      method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE",
      path: string,
      body?: unknown,
    ): Promise<Result<T>> => {
      try {
        const response = await fetch(`/api/shop/${path}`, {
          method,
          headers: {
            "Content-Type": "application/json",
            "X-App-Version": APP_VERSION,
          },
          body: body === undefined ? undefined : JSON.stringify(body),
        });
        if (response.status === 401) {
          // A locked register keeps its page under the PIN pad.
          if (!isScreenLocked()) router.replace("/login");
          return { data: null, error: "Please log in." };
        }
        const json =
          response.status === 204
            ? null
            : await response.json().catch(() => null);
        if (response.ok) {
          return { data: json as T, error: null };
        }
        const detail = json?.error?.details?.[0];
        announceFieldErrors(json?.error?.details);
        return {
          data: null,
          code: json?.error?.code,
          error: detail?.message
            ? cleanMessage(detail.message)
            : (json?.error?.message ?? "Something went wrong."),
        };
      } catch {
        return {
          data: null,
          error: "Cannot reach the server. Check your connection.",
        };
      }
    },
    [router],
  );

  const logout = useCallback(async () => {
    await fetch("/api/auth/logout", { method: "POST" });
    router.replace("/login");
  }, [router]);

  return { me, request, logout };
}

export type Shop = ReturnType<typeof useShop>;

/** In with their own password: not a PIN, nor a SaaS admin viewing the shop. */
export function ownLogin(me: Me): boolean {
  return (
    me.password_login &&
    !me.device_admin &&
    !me.device_register &&
    !me.admin_view
  );
}

/** In with a 4-digit PIN. What needs their password then says so (the API refuses it too). */
export function byPin(me: Me | null): boolean {
  return Boolean(me?.device_register || me?.device_admin);
}

export function ShopShell({
  shop,
  active,
  title,
  subtitle,
  breadcrumb,
  actions,
  compact,
  slim,
  children,
}: {
  shop: Shop;
  active: string;
  title: string;
  subtitle?: string;
  breadcrumb: string[];
  actions?: ReactNode;
  /** The register screen: slim title bar, and nothing that gets between the cashier and the sale. */
  compact?: boolean;
  /** A low title, for a page with a long form. */
  slim?: boolean;
  children: ReactNode;
}) {
  const { me } = shop;
  return (
    <AppShell
      nav={navFor(me)}
      navLoading={!me}
      active={active}
      user={
        me
          ? {
              name: me.name,
              role: me.role_name,
              detail: `@${me.username} · ${me.role_name}${me.device_admin ? ` · ${me.device_admin}'s device` : me.device_register ? ` · ${me.device_register}` : ""}`,
              accountHref: ownLogin(me) ? "/account" : undefined,
            }
          : null
      }
      onLogout={shop.logout}
      lock={Boolean(me?.device_register)}
      title={title}
      subtitle={subtitle}
      breadcrumb={breadcrumb}
      actions={actions}
      compact={compact}
      slim={slim}
      search={
        <GlobalSearch
          pages={searchPages(me)}
          endpoint="/api/shop/search"
          kinds={SEARCH_KINDS}
          placeholder="Search pages, items, customers…"
          title="A page (timecards, taxes…), or an item name, SKU or barcode, a customer, or staff"
        />
      }
      headerTools={
        <>
          <PinSwitch />
          <WhatsNewButton />
          <NotificationBell base="/api/shop" />
        </>
      }
      notice={
        <>
          <MaintenanceBanner />
          {me?.admin_view ? (
            <AdminViewBanner view={me.admin_view} />
          ) : (
            me?.subscription &&
            !me.subscription.pending && (
              <PlanBanner
                subscription={me.subscription}
                active={active}
                urgentOnly={compact}
              />
            )
          )}
        </>
      }
    >
      {me?.subscription?.pending &&
      !me.admin_view &&
      !active.startsWith("/support") ? (
        <PendingApproval />
      ) : me?.subscription?.blocked &&
        !me.admin_view &&
        active !== PLAN_PAGE &&
        !active.startsWith("/support") ? (
        <PlanEnded subscription={me.subscription} />
      ) : (
        children
      )}
      {me?.device_register && <AutoLock userId={me.id} />}
      {me && !me.admin_view && !me.subscription?.blocked && (
        <DrawerPrompt me={me} active={active} />
      )}
      {me &&
        !compact &&
        !me.admin_view &&
        (me.role === "owner" || me.role === "manager") && <NpsSurvey />}
    </AppShell>
  );
}

type PlatformBanner = {
  message: string;
  level: "info" | "warning" | "critical";
  link: string | null;
};

const BANNER_TONES: Record<PlatformBanner["level"], string> = {
  info: "bg-accent text-white",
  warning: "bg-amber-100 text-amber-900",
  critical: "bg-rose-600 text-white",
};

/** Message from the OpalPOS team (SaaS admin > Settings > Maintenance banner). */
function MaintenanceBanner() {
  const [banner, setBanner] = useState<PlatformBanner | null>(null);
  const [hidden, setHidden] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetch("/api/platform")
      .then((response) => (response.ok ? response.json() : null))
      .then((status) => {
        if (!active) return;
        setHidden(sessionStorage.getItem("opalpos-banner-hidden"));
        setBanner(status?.banner ?? null);
      })
      .catch(() => null);
    return () => {
      active = false;
    };
  }, []);

  if (!banner || hidden === banner.message) return null;
  return (
    <div
      role="status"
      className={`flex items-center gap-3 px-4 py-2.5 text-sm font-medium sm:px-8 ${BANNER_TONES[banner.level]}`}
    >
      <Icon name="bell" className="h-4 w-4 shrink-0" />
      <p className="min-w-0 flex-1">
        {banner.message}
        {banner.link && /^(https:\/\/|\/(?![/\\]))/.test(banner.link) && (
          <a
            href={banner.link}
            target="_blank"
            rel="noreferrer"
            className="ml-2 font-semibold underline underline-offset-2"
          >
            Details
          </a>
        )}
      </p>
      {banner.level !== "critical" && (
        <button
          type="button"
          aria-label="Hide this message"
          onClick={() => {
            sessionStorage.setItem("opalpos-banner-hidden", banner.message);
            setHidden(banner.message);
          }}
          className="shrink-0 rounded-md px-2 text-lg leading-none opacity-70 hover:opacity-100"
        >
          ×
        </button>
      )}
    </div>
  );
}

const SETUP_LINKS = [
  ["Business", "/settings/business"],
  ["Taxes", "/settings/taxes"],
  ["Products", "/items"],
  ["Stock", "/inventory"],
  ["Staff", "/users"],
];

/** Shown while a SaaS admin has this shop open as its owner. */
function AdminViewBanner({ view }: { view: NonNullable<Me["admin_view"]> }) {
  const router = useRouter();
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 15000);
    return () => clearInterval(timer);
  }, []);

  const minutesLeft = Math.max(
    0,
    Math.ceil((new Date(view.ends_at).getTime() - now) / 60000),
  );

  async function end() {
    await fetch("/api/auth/logout", { method: "POST" });
    window.close();
    router.replace("/admin/businesses");
  }

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 theme-dark bg-raised px-4 py-2.5 text-sm sm:px-8">
      <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-slate-50">
        <Icon name="eye" className="h-4 w-4" />
      </span>
      <p className="min-w-0 flex-1">
        <span className="font-semibold">{view.admin_name}</span>{" "}
        {view.setup
          ? "is setting this shop up."
          : "is viewing this shop as the owner."}{" "}
        <span className="text-muted">
          {view.setup
            ? "Everything added now stays. Sales are off."
            : `Anything added now is removed after ${view.temp_data_hours} hours.`}{" "}
          Ends in {minutesLeft} min.
        </span>
      </p>
      {view.setup && (
        <nav aria-label="Setup" className="flex flex-wrap gap-x-4 gap-y-1">
          {SETUP_LINKS.map(([label, href]) => (
            <Link
              key={href}
              href={href}
              className="font-semibold underline-offset-4 hover:underline"
            >
              {label}
            </Link>
          ))}
        </nav>
      )}
      <button
        onClick={end}
        className="rounded-lg bg-slate-50 px-3 py-1.5 text-xs font-semibold hover:bg-slate-100"
      >
        End session
      </button>
    </div>
  );
}

/** Trial days left, or a payment problem. Nothing for a paying shop. */
function PlanBanner({
  subscription,
  active,
  urgentOnly = false,
}: {
  subscription: Subscription;
  active: string;
  urgentOnly?: boolean;
}) {
  const { status, days_left: left, plan_name: plan } = subscription;
  let text: string;
  let urgent = false;
  if (status === "trialing" && left !== null) {
    urgent = left <= 3 && !subscription.free_plan;
    text =
      left === 0
        ? "Your free trial ends today."
        : `Free trial: ${left} day${left === 1 ? "" : "s"} left${plan ? ` on ${plan}` : ""}.`;
    if (subscription.free_plan) text += " Your shop stays open after it.";
  } else if (status === "past_due") {
    urgent = true;
    text = "A bill is overdue. Please pay it to keep using OpalPOS.";
  } else if (status === "unpaid") {
    urgent = true;
    text =
      "Your bill is overdue, so the shop is paused. Pay it to start again.";
  } else if (status === "expired" || status === "canceled") {
    urgent = true;
    text =
      status === "expired"
        ? "Your free trial has ended."
        : "Your OpalPOS plan has ended.";
  } else {
    return null;
  }
  if (urgentOnly && !urgent) return null;
  return (
    <div
      className={`flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5 text-sm sm:px-8 ${
        urgent ? "bg-rose-50 text-rose-700" : "bg-accent/10 text-navy"
      }`}
    >
      <Icon
        name="clock"
        className={`h-4 w-4 shrink-0 ${urgent ? "text-rose-500" : "text-accent"}`}
      />
      <p className="min-w-0 flex-1">{text}</p>
      {active !== PLAN_PAGE && (
        <Link
          href={PLAN_PAGE}
          className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
            urgent
              ? "bg-rose-600 text-white hover:bg-rose-700"
              : "bg-accent text-white hover:bg-accent/90"
          }`}
        >
          See plans
        </Link>
      )}
    </div>
  );
}

/** Instead of the page, when the trial or plan has ended. */
function PendingApproval() {
  return (
    <div className="mx-auto max-w-lg rounded-2xl bg-white p-8 text-center shadow-[0_8px_30px_rgba(15,23,42,0.06)] ring-1 ring-slate-200/70">
      <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-amber-50 text-amber-600">
        <Icon name="clock" className="h-7 w-7" />
      </span>
      <h2 className="mt-5 text-xl font-bold text-navy">
        Your shop is waiting for approval
      </h2>
      <p className="mt-2 text-sm text-muted">
        The OpalPOS team is checking your details. We&apos;ll email you as soon
        as your shop opens, and your free trial starts then.
      </p>
      <button
        type="button"
        onClick={() => window.location.reload()}
        className="mt-6 inline-flex h-11 items-center rounded-xl bg-accent px-6 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
      >
        Check again
      </button>
      <p className="mt-4 text-sm text-muted">
        Questions?{" "}
        <Link
          href="/support"
          className="font-semibold text-accent hover:underline"
        >
          Contact support
        </Link>
      </p>
    </div>
  );
}

function PlanEnded({ subscription }: { subscription: Subscription }) {
  const trial = subscription.status === "expired";
  const unpaid = subscription.status === "unpaid";
  return (
    <div className="mx-auto max-w-lg rounded-2xl bg-white p-8 text-center shadow-[0_8px_30px_rgba(15,23,42,0.06)] ring-1 ring-slate-200/70">
      <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-accent/10 text-accent">
        <Icon name="card" className="h-7 w-7" />
      </span>
      <h2 className="mt-5 text-xl font-bold text-navy">
        {unpaid
          ? "Your shop is paused: bill overdue"
          : trial
            ? "Your free trial has ended"
            : "Your plan has ended"}
      </h2>
      <p className="mt-2 text-sm text-muted">
        {unpaid
          ? "Your data is safe. Pay the open bill and the shop opens again, just as you left it."
          : "Your data is safe. Choose a plan to keep selling with OpalPOS — everything will be just as you left it."}
      </p>
      <Link
        href={PLAN_PAGE}
        className="mt-6 inline-flex h-11 items-center rounded-xl bg-accent px-6 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
      >
        {unpaid ? "See bill" : "See plans"}
      </Link>
      <p className="mt-4 text-sm text-muted">
        Questions?{" "}
        <Link
          href="/support"
          className="font-semibold text-accent hover:underline"
        >
          Contact support
        </Link>
      </p>
    </div>
  );
}
