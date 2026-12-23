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
import {
  ALL_TIME,
  DateRangePicker,
  type DateRange,
} from "@/components/date-range-picker";
import { Icon } from "@/components/icons";

import { actionLabel, AdminShell, timeAgo, useAdmin } from "../admin-kit";
import { stamp, type ExportColumn } from "@/lib/export";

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
};

const EMPTY: Filters = {
  admin_id: "",
  action: "",
  scope: "",
  q: "",
};

const selectClass =
  "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";

const COLUMNS: ExportColumn<Entry>[] = [
  ["When", (e) => stamp(e.created_at)],
  ["Admin", (e) => e.admin_name],
  ["What", (e) => actionLabel(e.action)],
  ["Detail", (e) => e.detail],
  ["Shop", (e) => e.business_name ?? "Platform"],
];

export default function AuditLogPage() {
  const { admin, getJson, logout } = useAdmin();
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [when, setWhen] = useState<DateRange>(ALL_TIME);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = usePageSize("audit-log", 50);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [sort, setSort] = useState("-when");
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
    const query = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
      sort,
    });
    if (filters.admin_id) query.set("admin_id", filters.admin_id);
    if (filters.action) query.set("action", filters.action);
    if (filters.scope) query.set("scope", filters.scope);
    if (filters.q.trim()) query.set("q", filters.q.trim());
    if (when.from && when.to) {
      // Whole days in this computer's time zone.
      const since = new Date(`${when.from}T00:00:00`);
      const until = new Date(`${when.to}T00:00:00`);
      until.setDate(until.getDate() + 1);
      query.set("since", since.toISOString());
      query.set("until", until.toISOString());
    }
    source.current = `audit-log?${query}`;
    getJson<AuditPage>(source.current).then((result) => {
      if (active) setData(result);
    });
    return () => {
      active = false;
    };
  }, [filters, when, page, pageSize, sort, getJson]);

  function sortBy(next: string) {
    setSort(next);
    setPage(1);
  }

  function set<K extends keyof Filters>(key: K, value: Filters[K]) {
    setFilters((current) => ({ ...current, [key]: value }));
    setPage(1);
  }

  const filtered =
    Object.entries(filters).some(([, value]) => value) || when.preset !== "all";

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
          <DateRangePicker
            value={when}
            onChange={(range) => {
              setWhen(range);
              setPage(1);
            }}
            allowAll
          />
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

          {filtered && (
            <button
              type="button"
              onClick={() => {
                setFilters(EMPTY);
                setWhen(ALL_TIME);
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
                <SortTh
                  label="When"
                  field="when"
                  firstDescending
                  sort={sort}
                  onSort={sortBy}
                  className="px-6 py-3 font-semibold"
                />
                <SortTh
                  label="Admin"
                  field="admin"
                  sort={sort}
                  onSort={sortBy}
                  className="px-6 py-3 font-semibold"
                />
                <SortTh
                  label="What"
                  field="action"
                  sort={sort}
                  onSort={sortBy}
                  className="px-6 py-3 font-semibold"
                />
                <SortTh
                  label="Shop"
                  field="shop"
                  sort={sort}
                  onSort={sortBy}
                  className="px-6 py-3 font-semibold"
                />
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

        {data && (
          <TablePager
            page={page}
            pageSize={pageSize}
            total={data.total}
            onPage={setPage}
            onPageSize={setPageSize}
            exportAs={{
              name: "audit-log",
              columns: COLUMNS,
              rows: () => allRows<Entry>(getJson, source.current),
            }}
          />
        )}
      </Card>
    </AdminShell>
  );
}
