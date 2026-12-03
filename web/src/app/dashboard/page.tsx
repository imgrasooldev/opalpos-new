"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AppShell, Card, StatTile, type NavSection } from "@/components/app-shell";
import { Icon, type IconName } from "@/components/icons";

type Me = {
  id: string;
  username: string;
  name: string;
  email: string | null;
  phone: string | null;
  role: string;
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

  const firstName = me?.name.split(" ")[0];

  return (
    <AppShell
      nav={NAV}
      active="/dashboard"
      user={me ? { name: me.name, detail: `@${me.username} · ${me.role}` } : null}
      onLogout={logout}
      title={me ? `Hello, ${firstName}` : "Dashboard"}
      subtitle="Here is how your shop is doing today."
      breadcrumb={["Home", "Dashboard"]}
      notice={me?.admin_view && <AdminViewBanner view={me.admin_view} />}
      actions={
        <span
          className="inline-flex cursor-default items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white opacity-90"
          title="Coming with Sales"
        >
          <Icon name="plus" className="h-4 w-4" />
          New sale
          <span className="rounded bg-white/20 px-1.5 text-[10px] uppercase">Soon</span>
        </span>
      }
    >
      <div className="space-y-6">
        <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
          <StatTile label="Today's sales" value="–" icon="cart" hint="Coming with Sales" />
          <StatTile label="Orders today" value="–" icon="receipt" hint="Coming with Sales" />
          <StatTile label="Products" value="–" icon="box" tone="violet" hint="Coming with Products" />
          <StatTile label="Customers" value="–" icon="users" tone="amber" hint="Coming with Customers" />
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <Card title="Quick actions" subtitle="Shortcuts for the counter" className="lg:col-span-2">
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              {QUICK.map((q) => (
                <div
                  key={q.label}
                  className="group relative flex cursor-default flex-col items-start rounded-2xl bg-slate-50 p-4 ring-1 ring-slate-200/70 transition hover:bg-white hover:shadow-lg"
                >
                  <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent/10 text-accent">
                    <Icon name={q.icon} />
                  </span>
                  <p className="mt-4 text-sm font-semibold text-navy">{q.label}</p>
                  <p className="mt-0.5 text-xs text-slate-400">{q.hint}</p>
                  <span className="absolute right-3 top-3 rounded-md bg-white px-1.5 py-0.5 text-[10px] font-semibold uppercase text-slate-400 ring-1 ring-slate-200">
                    Soon
                  </span>
                </div>
              ))}
            </div>
          </Card>

          <Card title="Getting started" subtitle={`${DONE} of ${STEPS.length} done`}>
            <div className="h-2 overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-accent"
                style={{ width: `${(DONE / STEPS.length) * 100}%` }}
              />
            </div>
            <ol className="mt-5 space-y-3">
              {STEPS.map((step, index) => {
                const done = index < DONE;
                return (
                  <li key={step} className="flex items-center gap-3 text-sm">
                    <span
                      className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                        done ? "bg-teal text-white" : "bg-slate-100 text-slate-400"
                      }`}
                    >
                      {done ? <Icon name="check" className="h-4 w-4" /> : index + 1}
                    </span>
                    <span className={done ? "text-slate-400 line-through" : "font-medium text-slate-700"}>{step}</span>
                  </li>
                );
              })}
            </ol>
          </Card>
        </div>

        <Card title="Your account">
          {me ? (
            <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
              <span className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-accent text-xl font-bold text-white">
                {me.name
                  .split(" ")
                  .map((p) => p[0])
                  .slice(0, 2)
                  .join("")
                  .toUpperCase()}
              </span>
              <dl className="grid flex-1 grid-cols-2 gap-4 text-sm md:grid-cols-4">
                {[
                  ["Name", me.name],
                  ["Username", `@${me.username}`],
                  ["Email", me.email ?? "–"],
                  ["Phone", me.phone ?? "–"],
                ].map(([label, value]) => (
                  <div key={label} className="rounded-xl bg-slate-50 px-4 py-3">
                    <dt className="text-xs text-slate-400">{label}</dt>
                    <dd className="mt-1 truncate font-semibold text-navy">{value}</dd>
                  </div>
                ))}
              </dl>
              <span className="w-fit rounded-full bg-accent/10 px-3 py-1 text-xs font-semibold capitalize text-accent">
                {me.role}
              </span>
            </div>
          ) : (
            <div className="h-16 animate-pulse rounded-xl bg-slate-100" />
          )}
        </Card>
      </div>
    </AppShell>
  );
}

const QUICK: { label: string; hint: string; icon: IconName }[] = [
  { label: "New sale", hint: "Ring up a customer", icon: "cart" },
  { label: "Add product", hint: "Vapes, e-liquids, glass", icon: "box" },
  { label: "Add customer", hint: "Save regulars", icon: "users" },
  { label: "Reports", hint: "Today and this month", icon: "chart" },
];

const STEPS = ["Create your account", "Add your products and prices", "Make your first sale", "Invite your staff"];
const DONE = 1;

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
