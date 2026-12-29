"use client";

import Link from "next/link";
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { useFeedback } from "@/components/feedback";
import { Icon, type IconName } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, type useShop } from "@/components/shop-shell";

type Shop = ReturnType<typeof useShop>;

/** Settings sections, in the order of the side list. */
export const SECTIONS: {
  href: string;
  label: string;
  icon: IconName;
  hint: string;
  keywords: string[];
}[] = [
  {
    href: "/settings/business",
    label: "Business",
    icon: "store",
    hint: "Name, logo, address, EIN, time zone",
    keywords: [
      "profile",
      "logo",
      "address",
      "ein",
      "tax id",
      "website",
      "time zone",
      "date format",
      "fiscal year",
      "week",
    ],
  },
  {
    href: "/settings/branches",
    label: "Locations",
    icon: "layers",
    hint: "Addresses, phone and opening hours",
    keywords: ["branch", "store", "hours", "opening", "address", "phone"],
  },
  {
    href: "/settings/registers",
    label: "Registers",
    icon: "cart",
    hint: "Shop devices, activation codes, cash drawers",
    keywords: [
      "device",
      "register",
      "terminal",
      "ipad",
      "pair",
      "code",
      "drawer",
      "till",
    ],
  },
  {
    href: "/settings/rewards",
    label: "Reward points",
    icon: "sparkles",
    hint: "Points customers earn and spend (add-on)",
    keywords: ["loyalty", "points", "rewards", "customers", "add-on"],
  },
  {
    href: "/settings/card-machines",
    label: "Card machines",
    icon: "card",
    hint: "Payment terminals next to each register",
    keywords: [
      "terminal",
      "card reader",
      "pax",
      "valor",
      "credit card",
      "payment",
    ],
  },
  {
    href: "/settings/taxes",
    label: "Taxes",
    icon: "receipt",
    hint: "Sales tax and vape excise tax",
    keywords: ["sales tax", "excise", "vat", "rate", "percent", "per ml"],
  },
  {
    href: "/settings/receipts",
    label: "Receipts & numbers",
    icon: "history",
    hint: "Header, footer, return policy, numbering",
    keywords: [
      "receipt",
      "header",
      "footer",
      "return policy",
      "barcode",
      "invoice number",
      "prefix",
      "numbering",
      "email receipt",
    ],
  },
  {
    href: "/settings/payments",
    label: "Payments",
    icon: "card",
    hint: "Payment types, quick cash, tips",
    keywords: [
      "cash",
      "card",
      "check",
      "gift card",
      "store credit",
      "tips",
      "gratuity",
      "rounding",
      "denominations",
      "quick cash",
    ],
  },
  {
    href: "/settings/age-verification",
    label: "Age verification",
    icon: "shield",
    hint: "ID check at checkout, minimum age",
    keywords: ["age", "id", "21", "verify", "scan", "license", "tobacco"],
  },
  {
    href: "/settings/cash-drawer",
    label: "Cash drawer",
    icon: "card",
    hint: "Blind count, safe drops",
    keywords: [
      "drawer",
      "cash",
      "blind",
      "count",
      "midnight",
      "close",
      "starting",
      "safe",
      "drop",
      "till",
    ],
  },
  {
    href: "/settings/approvals",
    label: "Manager approval",
    icon: "key",
    hint: "Actions that need a manager's PIN",
    keywords: [
      "approval",
      "manager",
      "override",
      "pin",
      "pay out",
      "cash difference",
      "short",
    ],
  },
  {
    href: "/settings/notifications",
    label: "Notifications",
    icon: "bell",
    hint: "Daily summary and alert emails",
    keywords: [
      "email",
      "alert",
      "daily summary",
      "low stock",
      "refund",
      "cash difference",
      "drawer",
    ],
  },
];

/** The settings page frame: side list of sections with search, and the section on the right. */
export function SettingsFrame({
  shop,
  active,
  title,
  subtitle,
  actions,
  children,
}: {
  shop: Shop;
  active: string;
  title: string;
  subtitle: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();
  const matches = useMemo(
    () =>
      needle
        ? SECTIONS.filter((s) =>
            [s.label, s.hint, ...s.keywords].some((text) =>
              text.toLowerCase().includes(needle),
            ),
          )
        : SECTIONS,
    [needle],
  );

  return (
    <ShopShell
      shop={shop}
      active="/settings/business"
      title={title}
      subtitle={subtitle}
      breadcrumb={["Home", "Settings", title]}
      actions={actions}
    >
      <div className="grid gap-6 lg:grid-cols-[260px_minmax(0,1fr)]">
        <nav
          aria-label="Settings"
          className="space-y-3 lg:sticky lg:top-24 lg:self-start"
        >
          <label className="relative block">
            <Icon
              name="search"
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
            />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search settings"
              aria-label="Search settings"
              className="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
            />
          </label>
          <ul className="rounded-2xl bg-white p-2 shadow-sm ring-1 ring-slate-100">
            {matches.map((section) => {
              const current = section.href === active;
              return (
                <li key={section.href}>
                  <Link
                    href={section.href}
                    aria-current={current ? "page" : undefined}
                    className={`flex items-center gap-3 rounded-xl px-3 py-2.5 ${
                      current
                        ? "bg-accent/10 text-accent"
                        : "text-navy hover:bg-slate-50"
                    }`}
                  >
                    <Icon name={section.icon} className="h-4 w-4 shrink-0" />
                    <span className="min-w-0">
                      <span className="block text-sm font-semibold">
                        {section.label}
                      </span>
                      {needle && (
                        <span className="block truncate text-xs text-muted">
                          {section.hint}
                        </span>
                      )}
                    </span>
                  </Link>
                </li>
              );
            })}
            {matches.length === 0 && (
              <li className="px-3 py-4 text-center text-sm text-muted">
                Nothing matches “{query}”.
              </li>
            )}
          </ul>
        </nav>
        <div className="min-w-0 space-y-6">{children}</div>
      </div>
    </ShopShell>
  );
}

export type ShopSettings = {
  receipt: {
    header: string;
    footer: string;
    return_policy: string;
    show_logo: boolean;
    show_address: boolean;
    show_phone: boolean;
    show_cashier: boolean;
    show_tax_breakdown: boolean;
    show_barcode: boolean;
    use_alternate_names?: boolean;
    offer_digital: boolean;
  };
  numbering: Record<
    "sale" | "refund" | "purchase_order" | "transfer" | "adjustment",
    {
      prefix: string;
      include_year: boolean;
      digits: number;
      next_number: number;
    }
  >;
  payments: {
    methods: { key: string; name: string; enabled: boolean }[];
    quick_cash: number[];
    cash_rounding: "none" | "nickel";
    tips: { enabled: boolean; percents: number[]; allow_custom: boolean };
  };
  age_check: {
    enabled: boolean;
    minimum_age: number;
    when: "every_sale" | "restricted_items";
    allow_manual_entry: boolean;
    remember_verified_customers: boolean;
  };
  approvals: {
    pay_out: boolean;
    pay_out_over: string;
    cash_difference: boolean;
    cash_difference_over: string;
  };
  drawer: {
    blind_count: boolean;
    drop_over: string;
    auto_close: boolean;
    /** "HH:MM", 24-hour, in the shop's time zone. */
    auto_close_at: string;
    starting_cash: string | null;
  };
  rewards: {
    points_per_dollar: number;
    reward_points: number;
    reward_value: string;
    show_on_receipt: boolean;
  };
  notifications: {
    daily_summary: { enabled: boolean; recipients: string[] };
    low_stock: { enabled: boolean; recipients: string[] };
    large_refund: { enabled: boolean; recipients: string[]; over: string };
    cash_difference: { enabled: boolean; recipients: string[]; over: string };
  } | null;
};

type SectionKey = Exclude<keyof ShopSettings, never>;

/**
 * One settings section as a draft: edit it with `set`, then `save` sends the whole section.
 * `dirty` is true while the draft differs from what was saved.
 */
export function useSettingsSection<K extends SectionKey>(shop: Shop, key: K) {
  const { request } = shop;
  const feedback = useFeedback();
  const [saved, setSaved] = useState<NonNullable<ShopSettings[K]> | null>(null);
  const [draft, setDraft] = useState<NonNullable<ShopSettings[K]> | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    request<ShopSettings>("GET", "settings").then(({ data }) => {
      if (!live || !data || !data[key]) return;
      const value = data[key] as NonNullable<ShopSettings[K]>;
      setSaved(value);
      setDraft(value);
    });
    return () => {
      live = false;
    };
  }, [request, key]);

  const save = useCallback(async () => {
    if (!draft) return;
    setBusy(true);
    const { data, error } = await request<ShopSettings>(
      "PUT",
      `settings/${key}`,
      draft,
    );
    setBusy(false);
    if (error || !data) {
      feedback.toast(error ?? "Couldn't save", "error");
      return;
    }
    const value = data[key] as NonNullable<ShopSettings[K]>;
    setSaved(value);
    setDraft(value);
    feedback.toast("Settings saved");
  }, [draft, feedback, key, request]);

  const dirty = JSON.stringify(saved) !== JSON.stringify(draft);
  return {
    draft,
    set: setDraft,
    save,
    busy,
    dirty,
    reset: () => setDraft(saved),
    canEdit: can(shop.me, "settings.edit"),
  };
}

/** Save bar under a settings section; shows only while there are unsaved changes. */
export function SaveBar({
  dirty,
  busy,
  onSave,
  onReset,
}: {
  dirty: boolean;
  busy: boolean;
  onSave: () => void;
  onReset: () => void;
}) {
  if (!dirty) return null;
  return (
    <div className="sticky bottom-4 z-20 flex items-center justify-between gap-4 theme-dark rounded-2xl bg-raised px-5 py-3 ring-1 ring-slate-200 shadow-2xl">
      <p className="text-sm font-semibold">You have unsaved changes</p>
      <div className="flex gap-2">
        <button
          type="button"
          onClick={onReset}
          className="h-9 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-300 hover:bg-slate-50"
        >
          Discard
        </button>
        <button
          type="button"
          onClick={onSave}
          disabled={busy}
          className="h-9 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
        >
          {busy ? "Saving…" : "Save"}
        </button>
      </div>
    </div>
  );
}

/** Shown instead of a section to people who can't edit settings. */
export function SettingsLocked({ shop }: { shop: Shop }) {
  if (!shop.me || can(shop.me, "settings.edit")) return null;
  return <NoAccess what="these settings" />;
}
