"use client";

import Link from "next/link";
import {
  allRows,
  SortTh,
  TablePager,
  usePageSize,
} from "@/components/data-table";
import { useEffect, useRef, useState } from "react";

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
  type ShopHealth,
} from "../admin-kit";
import { stamp, type ExportColumn } from "@/lib/export";

const TABS: ["" | HealthLevel, string][] = [
  ["", "All"],
  ["high", "At risk"],
  ["medium", "Watch"],
  ["healthy", "Healthy"],
];

const COLUMNS: ExportColumn<ShopHealth>[] = [
  ["Shop", (h) => h.name],
  ["Subscription", (h) => h.status],
  ["Health", (h) => HEALTH_LEVELS[h.level].label],
  ["Score", (h) => h.score],
  ["Why", (h) => h.reasons.join("; ")],
  ["Last used", (h) => stamp(h.last_seen_at)],
  ["Days used (14)", (h) => h.active_days],
  ["People active (7d)", (h) => h.users_active],
  ["People", (h) => h.users_total],
  ["Open tickets", (h) => h.open_tickets],
];

export default function ShopHealthPage() {
  const { admin, getJson, logout } = useAdmin();
  const [level, setLevel] = useState<"" | HealthLevel>("high");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = usePageSize("shop-health", 50);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [sort, setSort] = useState("score");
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
    const query = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
      sort,
    });
    if (level) query.set("level", level);
    if (q.trim()) query.set("q", q.trim());
    source.current = `shop-health?${query}`;
    getJson<HealthPage>(source.current).then((result) => {
      if (active) setData(result);
    });
    return () => {
      active = false;
    };
  }, [level, q, page, pageSize, sort, getJson]);

  function sortBy(next: string) {
    setSort(next);
    setPage(1);
  }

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
                <SortTh
                  label="Shop"
                  field="name"
                  sort={sort}
                  onSort={sortBy}
                  className="px-6 py-3 font-semibold"
                />
                <SortTh
                  label="Health"
                  field="score"
                  sort={sort}
                  onSort={sortBy}
                  className="px-6 py-3 font-semibold"
                />
                <th className="px-6 py-3 font-semibold">Why</th>
                <SortTh
                  label="Last used"
                  field="last_seen"
                  firstDescending
                  sort={sort}
                  onSort={sortBy}
                  className="px-6 py-3 font-semibold"
                />
                <SortTh
                  label="Days used (14)"
                  field="active_days"
                  firstDescending
                  align="right"
                  sort={sort}
                  onSort={sortBy}
                  className="px-6 py-3 text-right font-semibold"
                />
                <SortTh
                  label="People active (7d)"
                  field="users"
                  firstDescending
                  align="right"
                  sort={sort}
                  onSort={sortBy}
                  className="px-6 py-3 text-right font-semibold"
                />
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

        {data && (
          <TablePager
            page={page}
            pageSize={pageSize}
            total={data.total}
            onPage={setPage}
            onPageSize={setPageSize}
            exportAs={{
              name: "shop-health",
              columns: COLUMNS,
              rows: () => allRows<ShopHealth>(getJson, source.current),
            }}
          />
        )}
      </Card>
      <p className="mt-4 text-xs text-muted">
        Score out of 100 from the last 14 days: how recently and how often the
        shop signed in, how many of its people use it, overdue bills and open
        tickets. Sales will count once the POS is selling.
      </p>
    </AdminShell>
  );
}
