"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { AppShell, type NavSection } from "@/components/app-shell";
import { Icon } from "@/components/icons";

export type Me = {
  id: string;
  business_id: string;
  username: string;
  name: string;
  email: string | null;
  phone: string | null;
  role: "owner" | "manager" | "cashier";
  admin_view: { admin_name: string; ends_at: string; temp_data_hours: number } | null;
};

const NAV: NavSection[] = [
  { items: [{ label: "Dashboard", icon: "dashboard", href: "/dashboard" }] },
  {
    title: "Store",
    items: [
      { label: "Sales", icon: "cart", soon: true },
      { label: "Products", icon: "box", soon: true },
      { label: "Customers", icon: "users", soon: true },
      { label: "Inventory", icon: "layers", soon: true },
    ],
  },
  {
    title: "Business",
    items: [
      { label: "Reports", icon: "chart", soon: true },
      { label: "Branches", icon: "store", href: "/settings/branches" },
      { label: "Settings", icon: "settings", href: "/settings/business" },
    ],
  },
];

type Result<T> = { data: T | null; error: string | null };

/** Signed-in shop user plus helpers for /api/shop/...; a 401 sends the user to the login page. */
export function useShop() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    let active = true;
    fetch("/api/auth/me")
      .then(async (response) => {
        if (!response.ok) {
          router.replace("/login");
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
    async <T,>(method: "GET" | "POST" | "PATCH" | "DELETE", path: string, body?: unknown): Promise<Result<T>> => {
      try {
        const response = await fetch(`/api/shop/${path}`, {
          method,
          headers: { "Content-Type": "application/json" },
          body: body === undefined ? undefined : JSON.stringify(body),
        });
        if (response.status === 401) {
          router.replace("/login");
          return { data: null, error: "Please log in." };
        }
        const json = response.status === 204 ? null : await response.json().catch(() => null);
        if (response.ok) {
          return { data: json as T, error: null };
        }
        const detail = json?.error?.details?.[0];
        return { data: null, error: detail?.message ?? json?.error?.message ?? "Something went wrong." };
      } catch {
        return { data: null, error: "Cannot reach the server. Check your connection." };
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

export function ShopShell({
  shop,
  active,
  title,
  subtitle,
  breadcrumb,
  actions,
  children,
}: {
  shop: Shop;
  active: string;
  title: string;
  subtitle?: string;
  breadcrumb: string[];
  actions?: ReactNode;
  children: ReactNode;
}) {
  const { me } = shop;
  return (
    <AppShell
      nav={NAV}
      active={active}
      user={me ? { name: me.name, detail: `@${me.username} · ${me.role}` } : null}
      onLogout={shop.logout}
      title={title}
      subtitle={subtitle}
      breadcrumb={breadcrumb}
      actions={actions}
      notice={me?.admin_view && <AdminViewBanner view={me.admin_view} />}
    >
      {children}
    </AppShell>
  );
}

/** Shown while a SaaS admin has this shop open as its owner. */
function AdminViewBanner({ view }: { view: NonNullable<Me["admin_view"]> }) {
  const router = useRouter();
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 15000);
    return () => clearInterval(timer);
  }, []);

  const minutesLeft = Math.max(0, Math.ceil((new Date(view.ends_at).getTime() - now) / 60000));

  async function end() {
    await fetch("/api/auth/logout", { method: "POST" });
    window.close();
    router.replace("/admin/businesses");
  }

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 bg-navy px-4 py-2.5 text-sm text-white sm:px-8">
      <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-white/10">
        <Icon name="eye" className="h-4 w-4" />
      </span>
      <p className="min-w-0 flex-1">
        <span className="font-semibold">{view.admin_name}</span> is viewing this shop as the owner.{" "}
        <span className="text-white/70">
          Anything added now is removed after {view.temp_data_hours} hours. Ends in {minutesLeft} min.
        </span>
      </p>
      <button onClick={end} className="rounded-lg bg-white/10 px-3 py-1.5 text-xs font-semibold hover:bg-white/20">
        End session
      </button>
    </div>
  );
}
