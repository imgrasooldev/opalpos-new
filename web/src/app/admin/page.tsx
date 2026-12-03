"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { AppShell, Card, StatTile, type NavSection } from "@/components/app-shell";

type Stats = {
  businesses_total: number;
  businesses_active: number;
  businesses_suspended: number;
  users_total: number;
  new_businesses_7d: number;
  new_businesses_30d: number;
  signups_last_14_days: { day: string; count: number }[];
};

type BusinessRow = {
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

type BusinessPage = { items: BusinessRow[]; total: number; page: number; page_size: number };
type Status = "" | "active" | "suspended";

const PAGE_SIZE = 20;

const NAV: NavSection[] = [
  { items: [{ label: "Dashboard", icon: "dashboard", href: "/admin" }] },
  {
    title: "Platform",
    items: [
      { label: "Businesses", icon: "store", href: "/admin#businesses" },
      { label: "Plans", icon: "layers", soon: true },
      { label: "Billing", icon: "card", soon: true },
      { label: "Reports", icon: "chart", soon: true },
    ],
  },
  { title: "System", items: [{ label: "Settings", icon: "settings", soon: true }] },
];

export default function AdminDashboardPage() {
  const router = useRouter();
  const [admin, setAdmin] = useState<{ name: string; email: string } | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [page, setPage] = useState<BusinessPage | null>(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<Status>("");
  const [pageNumber, setPageNumber] = useState(1);
  const [savingId, setSavingId] = useState<string | null>(null);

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
    getJson<Stats>("stats").then(setStats);
  }, [getJson]);

  useEffect(() => {
    const query = new URLSearchParams({ page: String(pageNumber), page_size: String(PAGE_SIZE) });
    if (search.trim()) {
      query.set("search", search.trim());
    }
    if (status) {
      query.set("status", status);
    }
    const timer = setTimeout(() => {
      getJson<BusinessPage>(`businesses?${query}`).then(setPage);
    }, 250);
    return () => clearTimeout(timer);
  }, [getJson, search, status, pageNumber]);

  async function toggle(business: BusinessRow) {
    const action = business.is_active ? "Suspend" : "Activate";
    if (!window.confirm(`${action} "${business.name}"?`)) {
      return;
    }
    setSavingId(business.id);
    const response = await fetch(`/api/admin/businesses/${business.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ is_active: !business.is_active }),
    });
    setSavingId(null);
    if (!response.ok) {
      window.alert("Could not save. Please try again.");
      return;
    }
    const updated = (await response.json()) as BusinessRow;
    setPage((current) =>
      current ? { ...current, items: current.items.map((b) => (b.id === updated.id ? updated : b)) } : current,
    );
    getJson<Stats>("stats").then(setStats);
  }

  async function logout() {
    await fetch("/api/admin/logout", { method: "POST" });
    router.replace("/admin/login");
  }

  const pages = page ? Math.max(1, Math.ceil(page.total / PAGE_SIZE)) : 1;
  const maxSignups = Math.max(1, ...(stats?.signups_last_14_days.map((d) => d.count) ?? [0]));

  return (
    <AppShell
      badge="Admin"
      nav={NAV}
      active="/admin"
      user={admin ? { name: admin.name, detail: admin.email } : null}
      onLogout={logout}
      title="SaaS Dashboard"
      breadcrumb={["Home", "Dashboard"]}
    >
      <div className="space-y-6">
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
          <StatTile label="Businesses" value={stats?.businesses_total} icon="store" />
          <StatTile label="Active" value={stats?.businesses_active} icon="check" tone="green" />
          <StatTile label="Suspended" value={stats?.businesses_suspended} icon="pause" tone="red" />
          <StatTile label="Users" value={stats?.users_total} icon="users" tone="violet" />
          <StatTile label="New, 7 days" value={stats?.new_businesses_7d} icon="trend" tone="amber" />
          <StatTile label="New, 30 days" value={stats?.new_businesses_30d} icon="trend" tone="amber" />
        </div>

        <Card title="Sign-ups" subtitle="New businesses per day, last 14 days">
          <div className="flex h-40 items-end gap-2">
            {stats?.signups_last_14_days.map((d) => (
              <div key={d.day} className="flex flex-1 flex-col items-center gap-1" title={`${d.day}: ${d.count}`}>
                <span className="text-xs font-medium text-slate-500">{d.count || ""}</span>
                <div
                  className="w-full max-w-10 rounded-md bg-accent"
                  style={{ height: `${(d.count / maxSignups) * 110}px`, minHeight: d.count ? 6 : 2, opacity: d.count ? 1 : 0.2 }}
                />
                <span className="text-[11px] text-slate-400">{d.day.slice(8)}</span>
              </div>
            ))}
          </div>
        </Card>

        <Card
          id="businesses"
          title="Businesses"
          subtitle={page ? `${page.total} in total` : "Loading…"}
          flush
          toolbar={
            <div className="flex w-full gap-2 sm:w-auto">
              <input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPageNumber(1);
                }}
                placeholder="Search name, email, phone, owner"
                className="min-w-0 flex-1 rounded-lg border-0 bg-slate-100 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-accent/30 sm:w-72 sm:flex-none"
              />
              <select
                value={status}
                onChange={(e) => {
                  setStatus(e.target.value as Status);
                  setPageNumber(1);
                }}
                className="rounded-lg border-0 bg-slate-100 px-3 py-2 text-sm outline-none"
              >
                <option value="">All</option>
                <option value="active">Active</option>
                <option value="suspended">Suspended</option>
              </select>
            </div>
          }
        >
          <div className="overflow-x-auto">
            <table className="w-full whitespace-nowrap text-left text-sm">
              <thead className="text-xs font-semibold uppercase text-slate-400">
                <tr className="border-b border-dashed border-slate-200">
                  <th className="px-5 py-3">Business</th>
                  <th className="px-5 py-3">Owner</th>
                  <th className="hidden px-5 py-3 xl:table-cell">Contact</th>
                  <th className="px-5 py-3 text-center">Users</th>
                  <th className="hidden px-5 py-3 text-center xl:table-cell">Branches</th>
                  <th className="hidden px-5 py-3 lg:table-cell">Joined</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-dashed divide-slate-200">
                {page?.items.map((b) => (
                  <tr key={b.id} className="hover:bg-slate-50/60">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-3">
                        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-accent/10 font-bold text-accent">
                          {b.name[0]?.toUpperCase()}
                        </span>
                        <span className="max-w-48 truncate font-semibold text-slate-800">{b.name}</span>
                      </div>
                    </td>
                    <td className="px-5 py-3">
                      <span className="text-slate-700">{b.owner_name}</span>
                      {b.owner_username && <div className="text-xs text-slate-400">@{b.owner_username}</div>}
                    </td>
                    <td className="hidden px-5 py-3 text-slate-600 xl:table-cell">
                      {b.email}
                      {b.phone && <div className="text-xs text-slate-400">{b.phone}</div>}
                    </td>
                    <td className="px-5 py-3 text-center font-medium">{b.users_count}</td>
                    <td className="hidden px-5 py-3 text-center font-medium xl:table-cell">{b.branches_count}</td>
                    <td className="hidden px-5 py-3 text-slate-600 lg:table-cell">{new Date(b.created_at).toLocaleDateString()}</td>
                    <td className="px-5 py-3">
                      <span
                        className={`rounded-md px-2 py-1 text-xs font-semibold ${
                          b.is_active ? "bg-emerald-50 text-emerald-600" : "bg-rose-50 text-rose-600"
                        }`}
                      >
                        {b.is_active ? "Active" : "Suspended"}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-right">
                      <button
                        onClick={() => toggle(b)}
                        disabled={savingId === b.id}
                        className={`rounded-lg px-3 py-1.5 text-xs font-semibold disabled:opacity-50 ${
                          b.is_active
                            ? "bg-rose-50 text-rose-600 hover:bg-rose-100"
                            : "bg-emerald-50 text-emerald-600 hover:bg-emerald-100"
                        }`}
                      >
                        {b.is_active ? "Suspend" : "Activate"}
                      </button>
                    </td>
                  </tr>
                ))}
                {page && page.items.length === 0 && (
                  <tr>
                    <td colSpan={8} className="px-5 py-12 text-center text-slate-400">
                      No businesses found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between border-t border-dashed border-slate-200 px-5 py-3 text-sm">
            <span className="text-slate-500">
              Page {pageNumber} of {pages}
            </span>
            <div className="flex gap-2">
              <button
                disabled={pageNumber <= 1}
                onClick={() => setPageNumber((n) => n - 1)}
                className="rounded-lg bg-slate-100 px-3 py-1.5 font-medium text-slate-600 hover:bg-slate-200 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                disabled={pageNumber >= pages}
                onClick={() => setPageNumber((n) => n + 1)}
                className="rounded-lg bg-slate-100 px-3 py-1.5 font-medium text-slate-600 hover:bg-slate-200 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </Card>
      </div>
    </AppShell>
  );
}
