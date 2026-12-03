"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AppShell, Card, StatTile, type NavSection } from "@/components/app-shell";

type Me = {
  id: string;
  username: string;
  name: string;
  email: string | null;
  phone: string | null;
  role: string;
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
      { label: "Branches", icon: "store", soon: true },
      { label: "Settings", icon: "settings", soon: true },
    ],
  },
];

export default function DashboardPage() {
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

  async function logout() {
    await fetch("/api/auth/logout", { method: "POST" });
    router.replace("/login");
  }

  return (
    <AppShell
      nav={NAV}
      active="/dashboard"
      user={me ? { name: me.name, detail: `@${me.username} · ${me.role}` } : null}
      onLogout={logout}
      title="Dashboard"
      breadcrumb={["Home", "Dashboard"]}
    >
      <div className="space-y-6">
        <div className="rounded-xl bg-sidebar p-6 text-white">
          <p className="text-sm text-slate-400">Welcome back</p>
          <h2 className="mt-1 text-2xl font-bold">{me ? me.name : "…"}</h2>
          <p className="mt-2 max-w-xl text-sm text-slate-400">
            Your business is set up. Products, sales and reports will appear here as they are added.
          </p>
        </div>

        <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
          <StatTile label="Today's sales" value="–" icon="cart" hint="Coming with Sales" />
          <StatTile label="Orders today" value="–" icon="trend" tone="green" hint="Coming with Sales" />
          <StatTile label="Products" value="–" icon="box" tone="violet" hint="Coming with Products" />
          <StatTile label="Customers" value="–" icon="users" tone="amber" hint="Coming with Customers" />
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <Card title="Your account">
            {me ? (
              <dl className="grid grid-cols-3 gap-y-3 text-sm">
                <dt className="text-slate-400">Name</dt>
                <dd className="col-span-2 font-medium text-slate-800">{me.name}</dd>
                <dt className="text-slate-400">Username</dt>
                <dd className="col-span-2 font-medium text-slate-800">@{me.username}</dd>
                <dt className="text-slate-400">Role</dt>
                <dd className="col-span-2 font-medium capitalize text-slate-800">{me.role}</dd>
                <dt className="text-slate-400">Email</dt>
                <dd className="col-span-2 text-slate-800">{me.email ?? "–"}</dd>
                <dt className="text-slate-400">Phone</dt>
                <dd className="col-span-2 text-slate-800">{me.phone ?? "–"}</dd>
              </dl>
            ) : (
              <p className="text-sm text-slate-400">Loading…</p>
            )}
          </Card>
          <Card title="Next steps" subtitle="What comes in the next releases">
            <ol className="space-y-3 text-sm">
              {["Add your products and prices", "Make your first sale", "See today's sales report"].map(
                (step, index) => (
                  <li key={step} className="flex items-center gap-3">
                    <span className="flex h-7 w-7 items-center justify-center rounded-full bg-accent/10 text-xs font-bold text-accent">
                      {index + 1}
                    </span>
                    <span className="text-slate-700">{step}</span>
                  </li>
                ),
              )}
            </ol>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
