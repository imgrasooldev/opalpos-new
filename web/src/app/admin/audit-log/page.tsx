"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { Icon } from "@/components/icons";

import { actionLabel, AdminShell, timeAgo, useAdmin } from "../admin-kit";

type Entry = {
  id: string;
  admin_id: string | null;
  admin_name: string;
  business_id: string | null;
  business_name: string | null;
  action: string;
  detail: string | null;
  created_at: string;
};

type AuditPage = {
  items: Entry[];
  total: number;
  page: number;
  pages: number;
  actions: string[];
  admins: { id: string; name: string }[];
};

type Filters = {
  admin_id: string;
  action: string;
  scope: "" | "platform" | "shops";
  q: string;
  since: string;
};

const EMPTY: Filters = {
  admin_id: "",
  action: "",
  scope: "",
  q: "",
  since: "",
};

const SINCE: [string, string][] = [
  ["", "Any time"],
  ["1", "Last 24 hours"],
  ["7", "Last 7 days"],
  ["30", "Last 30 days"],
  ["90", "Last 90 days"],
];

const selectClass =
  "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";

export default function AuditLogPage() {
  const { admin, getJson, logout } = useAdmin();
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<AuditPage | null>(null);

  useEffect(() => {
    const timer = setTimeout(
      () => setFilters((f) => (f.q === search ? f : { ...f, q: search })),
      300,
    );
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    let active = true;
    const query = new URLSearchParams({ page: String(page) });
    if (filters.admin_id) query.set("admin_id", filters.admin_id);
    if (filters.action) query.set("action", filters.action);
    if (filters.scope) query.set("scope", filters.scope);
    if (filters.q.trim()) query.set("q", filters.q.trim());
    if (filters.since) {
      const since = new Date(Date.now() - Number(filters.since) * 86400000);
      query.set("since", since.toISOString());
    }
    getJson<AuditPage>(`audit-log?${query}`).then((result) => {
      if (active) setData(result);
    });
    return () => {
      active = false;
    };
  }, [filters, page, getJson]);

  function set<K extends keyof Filters>(key: K, value: Filters[K]) {
    setFilters((current) => ({ ...current, [key]: value }));
    setPage(1);
  }

  const filtered = Object.entries(filters).some(([, value]) => value);

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/audit-log"
      title="Audit log"
      subtitle="Everything every admin did: sign-ins, team, plans, shops, billing and settings."
      breadcrumb={["Admin", "System", "Audit log"]}
    >
      <Card flush>
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-6 py-4">
          <div className="relative min-w-56 flex-1">
            <Icon
              name="search"
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
            />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search admin, shop or details"
              className="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
            />
          </div>
          <select
            aria-label="Admin"
            value={filters.admin_id}
            onChange={(event) => set("admin_id", event.target.value)}
            className={selectClass}
          >
            <option value="">All admins</option>
            {data?.admins.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Action"
            value={filters.action}
            onChange={(event) => set("action", event.target.value)}
            className={selectClass}
          >
            <option value="">All actions</option>
            {data?.actions.map((action) => (
              <option key={action} value={action}>
                {actionLabel(action)}
              </option>
            ))}
          </select>
          <select
            aria-label="Area"
            value={filters.scope}
            onChange={(event) =>
              set("scope", event.target.value as Filters["scope"])
            }
            className={selectClass}
          >
            <option value="">Shops and platform</option>
            <option value="shops">Shops only</option>
            <option value="platform">Platform only</option>
          </select>
          <select
            aria-label="When"
            value={filters.since}
            onChange={(event) => set("since", event.target.value)}
            className={selectClass}
          >
            {SINCE.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          {filtered && (
            <button
              type="button"
              onClick={() => {
                setFilters(EMPTY);
                setSearch("");
                setPage(1);
              }}
              className="text-sm font-semibold text-muted hover:text-navy"
            >
              Clear
            </button>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-6 py-3 font-semibold">When</th>
                <th className="px-6 py-3 font-semibold">Admin</th>
                <th className="px-6 py-3 font-semibold">What</th>
                <th className="px-6 py-3 font-semibold">Shop</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {!data &&
                Array.from({ length: 6 }, (_, i) => (
                  <tr key={i}>
                    <td colSpan={4} className="px-6 py-3">
                      <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
                    </td>
                  </tr>
                ))}
              {data?.items.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-6 py-12 text-center text-muted">
                    Nothing matches these filters.
                  </td>
                </tr>
              )}
              {data?.items.map((entry) => (
                <tr key={entry.id} className="align-top">
                  <td
                    className="whitespace-nowrap px-6 py-3 text-muted"
                    title={new Date(entry.created_at).toLocaleString("en-US")}
                  >
                    {timeAgo(entry.created_at)}
                  </td>
                  <td className="whitespace-nowrap px-6 py-3 font-semibold text-navy">
                    {entry.admin_name}
                  </td>
                  <td className="px-6 py-3">
                    <p className="font-medium text-navy">
                      {actionLabel(entry.action)}
                    </p>
                    {entry.detail && (
                      <p className="mt-0.5 text-muted">{entry.detail}</p>
                    )}
                  </td>
                  <td className="px-6 py-3">
                    {entry.business_id ? (
                      <Link
                        href={`/admin/businesses/${entry.business_id}`}
                        className="font-medium text-accent hover:underline"
                      >
                        {entry.business_name}
                      </Link>
                    ) : entry.business_name ? (
                      <span className="text-muted">
                        {entry.business_name} (deleted)
                      </span>
                    ) : (
                      <span className="text-slate-400">Platform</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {data && data.pages > 1 && (
          <div className="flex items-center justify-between border-t border-slate-100 px-6 py-3 text-sm">
            <span className="text-muted">
              {data.total.toLocaleString("en-US")} entries · page {data.page} of{" "}
              {data.pages}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="h-9 rounded-lg px-3 font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= data.pages}
                onClick={() => setPage((p) => p + 1)}
                className="h-9 rounded-lg px-3 font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </Card>
    </AdminShell>
  );
}
