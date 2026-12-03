"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { Icon, type IconName } from "@/components/icons";

import {
  AdminShell,
  BusinessAvatar,
  StatusPill,
  formatDate,
  formatPhone,
  timeAgo,
  toggleBusiness,
  useAdmin,
  type BusinessPage,
  type BusinessRow,
  type Stats,
} from "../admin-kit";

type Status = "" | "active" | "suspended";

const PAGE_SIZE = 15;

export default function BusinessesPage() {
  return (
    <Suspense>
      <BusinessesView />
    </Suspense>
  );
}

function BusinessesView() {
  const params = useSearchParams();
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [stats, setStats] = useState<Stats | null>(null);
  const [page, setPage] = useState<BusinessPage | null>(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<Status>(() => {
    const value = params.get("status");
    return value === "active" || value === "suspended" ? value : "";
  });
  const [pageNumber, setPageNumber] = useState(1);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [selected, setSelected] = useState<BusinessRow | null>(null);

  useEffect(() => {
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
    setSavingId(business.id);
    const updated = await toggleBusiness(business, feedback);
    setSavingId(null);
    if (!updated) {
      return;
    }
    setPage((current) =>
      current ? { ...current, items: current.items.map((b) => (b.id === updated.id ? updated : b)) } : current,
    );
    setSelected((current) => (current?.id === updated.id ? updated : current));
    getJson<Stats>("stats").then(setStats);
  }

  const pages = page ? Math.max(1, Math.ceil(page.total / PAGE_SIZE)) : 1;
  const tabs: { key: Status; label: string; count?: number }[] = [
    { key: "", label: "All", count: stats?.businesses_total },
    { key: "active", label: "Active", count: stats?.businesses_active },
    { key: "suspended", label: "Suspended", count: stats?.businesses_suspended },
  ];

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/businesses"
      title="Businesses"
      subtitle="Search, review and suspend shops."
      breadcrumb={["Admin", "Platform", "Businesses"]}
    >
      <Card flush>
        <div className="flex flex-col gap-4 border-b border-slate-100 px-6 pt-5 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex gap-6">
            {tabs.map((tab) => (
              <button
                key={tab.label}
                onClick={() => {
                  setStatus(tab.key);
                  setPageNumber(1);
                }}
                className={`-mb-px flex items-center gap-2 border-b-2 pb-4 text-sm font-semibold transition ${
                  status === tab.key ? "border-accent text-accent" : "border-transparent text-muted hover:text-navy"
                }`}
              >
                {tab.label}
                <span
                  className={`rounded-full px-2 py-0.5 text-xs ${
                    status === tab.key ? "bg-accent/10 text-accent" : "bg-slate-100 text-muted"
                  }`}
                >
                  {tab.count ?? "–"}
                </span>
              </button>
            ))}
          </div>
          <div className="relative pb-4 lg:w-80">
            <Icon
              name="search"
              className="pointer-events-none absolute left-3 top-[calc(50%-8px)] h-4 w-4 -translate-y-1/2 text-slate-400"
            />
            <input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPageNumber(1);
              }}
              placeholder="Search name, email, phone, owner"
              className="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm sm:whitespace-nowrap">
            <thead className="text-[11px] font-semibold uppercase tracking-wider text-muted">
              <tr className="border-b border-slate-100">
                <th className="py-3 pl-4 pr-2 sm:px-6">Business</th>
                <th className="hidden px-6 py-3 sm:table-cell">Owner</th>
                <th className="hidden px-6 py-3 xl:table-cell">Contact</th>
                <th className="hidden px-6 py-3 text-center md:table-cell">Users</th>
                <th className="hidden px-6 py-3 text-center xl:table-cell">Branches</th>
                <th className="hidden px-6 py-3 lg:table-cell">Joined</th>
                <th className="py-3 pr-4 sm:px-6">Status</th>
                <th className="hidden px-6 py-3 text-right sm:table-cell">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {page?.items.map((b) => (
                <tr key={b.id} onClick={() => setSelected(b)} className="cursor-pointer transition hover:bg-accent/[0.03]">
                  <td className="py-4 pl-4 pr-2 sm:px-6">
                    <div className="flex items-center gap-3">
                      <BusinessAvatar name={b.name} />
                      <div className="min-w-0">
                        <p className="max-w-36 truncate sm:max-w-48 font-semibold text-navy">{b.name}</p>
                        <p className="text-xs text-muted">{timeAgo(b.created_at)}</p>
                      </div>
                    </div>
                  </td>
                  <td className="hidden px-6 py-4 sm:table-cell">
                    <span className="font-medium text-navy">{b.owner_name}</span>
                    {b.owner_username && <div className="text-xs text-muted">@{b.owner_username}</div>}
                  </td>
                  <td className="hidden px-6 py-4 text-navy xl:table-cell">
                    {b.email ?? "–"}
                    {b.phone && <div className="text-xs text-muted">{formatPhone(b.phone)}</div>}
                  </td>
                  <td className="hidden px-6 py-4 text-center font-semibold text-navy md:table-cell">{b.users_count}</td>
                  <td className="hidden px-6 py-4 text-center font-semibold text-navy xl:table-cell">{b.branches_count}</td>
                  <td className="hidden px-6 py-4 text-muted lg:table-cell">{formatDate(b.created_at)}</td>
                  <td className="whitespace-nowrap py-4 pr-4 sm:px-6">
                    <StatusPill active={b.is_active} />
                  </td>
                  <td className="hidden px-6 py-4 text-right sm:table-cell">
                    <button
                      onClick={(event) => {
                        event.stopPropagation();
                        toggle(b);
                      }}
                      disabled={savingId === b.id}
                      className={`rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 transition disabled:opacity-50 ${
                        b.is_active
                          ? "text-slate-600 ring-slate-200 hover:bg-slate-50"
                          : "text-accent ring-accent/30 hover:bg-accent/5"
                      }`}
                    >
                      {b.is_active ? "Suspend" : "Activate"}
                    </button>
                  </td>
                </tr>
              ))}
              {!page &&
                [0, 1, 2, 3].map((i) => (
                  <tr key={i}>
                    <td colSpan={8} className="px-6 py-3">
                      <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                    </td>
                  </tr>
                ))}
              {page && page.items.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-6 py-16 text-center">
                    <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
                      <Icon name="store" />
                    </span>
                    <p className="mt-3 text-sm font-semibold text-navy">No businesses found</p>
                    <p className="mt-1 text-xs text-muted">Try another search or tab.</p>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="flex flex-col gap-3 border-t border-slate-100 px-6 py-4 text-sm sm:flex-row sm:items-center sm:justify-between">
          <span className="text-muted">
            {page
              ? page.total
                ? `Showing ${(pageNumber - 1) * PAGE_SIZE + 1}–${Math.min(pageNumber * PAGE_SIZE, page.total)} of ${page.total}`
                : "No results"
              : "Loading…"}
          </span>
          <Pager page={pageNumber} pages={pages} onChange={setPageNumber} />
        </div>
      </Card>

      {selected && (
        <BusinessDrawer
          business={selected}
          saving={savingId === selected.id}
          onToggle={() => toggle(selected)}
          onClose={() => setSelected(null)}
        />
      )}
    </AdminShell>
  );
}

function Pager({ page, pages, onChange }: { page: number; pages: number; onChange: (page: number) => void }) {
  const start = Math.max(1, Math.min(page - 2, pages - 4));
  const numbers = Array.from({ length: Math.min(5, pages) }, (_, i) => start + i);
  const base = "flex h-9 min-w-9 items-center justify-center rounded-lg px-2 font-medium transition";
  return (
    <div className="flex items-center gap-1">
      <button
        disabled={page <= 1}
        onClick={() => onChange(page - 1)}
        className={`${base} text-muted hover:bg-slate-100 disabled:opacity-40`}
        aria-label="Previous page"
      >
        <Icon name="arrowRight" className="h-4 w-4 rotate-180" />
      </button>
      {numbers.map((n) => (
        <button
          key={n}
          onClick={() => onChange(n)}
          className={`${base} ${n === page ? "bg-accent text-white" : "text-navy hover:bg-slate-100"}`}
        >
          {n}
        </button>
      ))}
      <button
        disabled={page >= pages}
        onClick={() => onChange(page + 1)}
        className={`${base} text-muted hover:bg-slate-100 disabled:opacity-40`}
        aria-label="Next page"
      >
        <Icon name="arrowRight" className="h-4 w-4" />
      </button>
    </div>
  );
}

/** Slide-in panel with one shop's details and the suspend / activate action. */
function BusinessDrawer({
  business,
  saving,
  onToggle,
  onClose,
}: {
  business: BusinessRow;
  saving: boolean;
  onToggle: () => void;
  onClose: () => void;
}) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  const rows: { icon: IconName; label: string; value: string }[] = [
    { icon: "user", label: "Owner", value: business.owner_name ?? "–" },
    { icon: "sparkles", label: "Username", value: business.owner_username ? `@${business.owner_username}` : "–" },
    { icon: "mail", label: "Email", value: business.email ?? "–" },
    { icon: "phone", label: "Phone", value: formatPhone(business.phone) ?? "–" },
    { icon: "clock", label: "Joined", value: formatDate(business.created_at) },
  ];

  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label={business.name}>
      <div className="absolute inset-0 bg-navy/40 backdrop-blur-sm" onClick={onClose} />
      <aside className="drawer-in relative flex h-full w-full max-w-md flex-col bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
          <p className="text-sm font-semibold text-muted">Business details</p>
          <button
            onClick={onClose}
            className="rounded-lg p-2 text-slate-400 hover:bg-slate-100 hover:text-navy"
            aria-label="Close"
          >
            <Icon name="plus" className="h-5 w-5 rotate-45" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-6">
          <div className="flex items-center gap-4">
            <BusinessAvatar name={business.name} size="lg" />
            <div className="min-w-0">
              <h2 className="truncate text-xl font-bold text-navy">{business.name}</h2>
              <div className="mt-1.5">
                <StatusPill active={business.is_active} />
              </div>
            </div>
          </div>

          <div className="mt-6 grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-slate-50 px-4 py-3">
              <p className="text-xs text-muted">Users</p>
              <p className="mt-1 text-2xl font-bold text-navy">{business.users_count}</p>
            </div>
            <div className="rounded-xl bg-slate-50 px-4 py-3">
              <p className="text-xs text-muted">Branches</p>
              <p className="mt-1 text-2xl font-bold text-navy">{business.branches_count}</p>
            </div>
          </div>

          <dl className="mt-6 divide-y divide-slate-100 rounded-xl ring-1 ring-slate-100">
            {rows.map((row) => (
              <div key={row.label} className="flex items-center gap-3 px-4 py-3">
                <Icon name={row.icon} className="h-4 w-4 text-slate-400" />
                <dt className="w-24 text-sm text-muted">{row.label}</dt>
                <dd className="min-w-0 flex-1 truncate text-sm font-medium text-navy">{row.value}</dd>
              </div>
            ))}
          </dl>

          <p className="mt-6 text-xs text-muted">ID</p>
          <p className="mt-1 break-all font-mono text-xs text-navy">{business.id}</p>
        </div>

        <div className="border-t border-slate-100 p-6">
          {business.is_active && (
            <p className="mb-3 text-xs text-muted">Suspending stops everyone in this shop from logging in.</p>
          )}
          <button
            onClick={onToggle}
            disabled={saving}
            className={`h-11 w-full rounded-xl text-sm font-semibold transition disabled:opacity-50 ${
              business.is_active
                ? "bg-rose-50 text-rose-600 hover:bg-rose-100"
                : "bg-accent text-white hover:bg-accent/90"
            }`}
          >
            {saving ? "Saving…" : business.is_active ? "Suspend business" : "Activate business"}
          </button>
        </div>
      </aside>
    </div>
  );
}
