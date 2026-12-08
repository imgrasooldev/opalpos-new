"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { Icon } from "@/components/icons";

import {
  AdminShell,
  HEALTH_LEVELS,
  HealthScore,
  SubscriptionPill,
  timeAgo,
  useAdmin,
  type HealthLevel,
  type HealthPage,
} from "../admin-kit";

const TABS: ["" | HealthLevel, string][] = [
  ["", "All"],
  ["high", "At risk"],
  ["medium", "Watch"],
  ["healthy", "Healthy"],
];

export default function ShopHealthPage() {
  const { admin, getJson, logout } = useAdmin();
  const [level, setLevel] = useState<"" | HealthLevel>("high");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<HealthPage | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setQ(search);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    let active = true;
    const query = new URLSearchParams({ page: String(page) });
    if (level) query.set("level", level);
    if (q.trim()) query.set("q", q.trim());
    getJson<HealthPage>(`shop-health?${query}`).then((result) => {
      if (active) setData(result);
    });
    return () => {
      active = false;
    };
  }, [level, q, page, getJson]);

  const total = data
    ? data.counts.high + data.counts.medium + data.counts.healthy
    : null;

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/shop-health"
      title="Shop health"
      subtitle="How much each trialing and paying shop uses OpalPOS. Call the ones at risk before they leave."
      breadcrumb={["Admin", "Platform", "Shop health"]}
    >
      <Card flush>
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-6 py-4">
          <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
            {TABS.map(([value, label]) => (
              <button
                key={value}
                type="button"
                onClick={() => {
                  setLevel(value);
                  setPage(1);
                }}
                className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${
                  level === value
                    ? "bg-white text-navy shadow-sm"
                    : "text-muted hover:text-navy"
                }`}
              >
                {label}
                {data && (
                  <span className="ml-1.5 text-xs font-medium text-muted">
                    {value ? data.counts[value] : total}
                  </span>
                )}
              </button>
            ))}
          </div>
          <div className="relative min-w-56 flex-1">
            <Icon
              name="search"
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
            />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search shop name"
              className="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-6 py-3 font-semibold">Shop</th>
                <th className="px-6 py-3 font-semibold">Health</th>
                <th className="px-6 py-3 font-semibold">Why</th>
                <th className="px-6 py-3 font-semibold">Last used</th>
                <th className="px-6 py-3 text-right font-semibold">
                  Days used (14)
                </th>
                <th className="px-6 py-3 text-right font-semibold">
                  People active (7d)
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {!data &&
                Array.from({ length: 6 }, (_, i) => (
                  <tr key={i}>
                    <td colSpan={6} className="px-6 py-3">
                      <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
                    </td>
                  </tr>
                ))}
              {data?.items.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-6 py-12 text-center text-muted">
                    {level === "high"
                      ? "No shops at risk right now."
                      : "No shops here."}
                  </td>
                </tr>
              )}
              {data?.items.map((h) => (
                <tr key={h.id} className="align-top">
                  <td className="px-6 py-3">
                    <Link
                      href={`/admin/businesses/${h.id}`}
                      className="font-semibold text-navy hover:text-accent"
                    >
                      {h.name}
                    </Link>
                    <div className="mt-1">
                      <SubscriptionPill status={h.status} />
                    </div>
                  </td>
                  <td className="px-6 py-3">
                    <span
                      className={`mb-1.5 inline-block rounded-full px-2.5 py-0.5 text-xs font-semibold ${HEALTH_LEVELS[h.level].pill}`}
                    >
                      {HEALTH_LEVELS[h.level].label}
                    </span>
                    <HealthScore health={h} />
                  </td>
                  <td className="px-6 py-3 text-muted">
                    {h.reasons.length ? (
                      <ul className="space-y-0.5">
                        {h.reasons.map((r) => (
                          <li key={r}>{r}</li>
                        ))}
                      </ul>
                    ) : (
                      <span className="text-slate-400">—</span>
                    )}
                  </td>
                  <td className="whitespace-nowrap px-6 py-3 text-muted">
                    {h.last_seen_at ? timeAgo(h.last_seen_at) : "Never"}
                  </td>
                  <td className="px-6 py-3 text-right tabular-nums text-navy">
                    {h.active_days}
                  </td>
                  <td className="px-6 py-3 text-right tabular-nums text-navy">
                    {h.users_active} of {h.users_total}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {data && data.pages > 1 && (
          <div className="flex items-center justify-between border-t border-slate-100 px-6 py-3 text-sm">
            <span className="text-muted">
              {data.total} shops · page {data.page} of {data.pages}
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
      <p className="mt-4 text-xs text-muted">
        Score out of 100 from the last 14 days: how recently and how often the shop
        signed in, how many of its people use it, overdue bills and open tickets.
        Sales will count once the POS is selling.
      </p>
    </AdminShell>
  );
}
