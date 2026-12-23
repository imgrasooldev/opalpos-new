"use client";

import Link from "next/link";
import { allRows, TablePager, usePageSize } from "@/components/data-table";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";

import { Card } from "@/components/app-shell";
import { Icon } from "@/components/icons";
import {
  CATEGORY_LABELS,
  ReplyDue,
  StatusBadge,
  when,
  type TicketRow,
  type TicketStatus,
} from "@/components/ticket-thread";

import { AdminShell, useAdmin } from "../admin-kit";
import { stamp, type ExportColumn } from "@/lib/export";

type Page = {
  items: TicketRow[];
  total: number;
  page: number;
  page_size: number;
  counts: Record<TicketStatus | "overdue", number>;
};

type Tab = TicketStatus | "overdue" | "";
type Who = "" | "mine" | "unassigned";

const COLUMNS: ExportColumn<TicketRow>[] = [
  ["Ticket", (t) => t.number],
  ["Subject", (t) => t.subject],
  ["Shop", (t) => t.business_name],
  ["From", (t) => t.created_by_name],
  ["Category", (t) => CATEGORY_LABELS[t.category]],
  ["Priority", (t) => t.priority],
  ["Status", (t) => t.status],
  ["Assigned to", (t) => t.assigned_admin_name],
  ["Messages", (t) => t.messages],
  ["Opened", (t) => stamp(t.created_at)],
  ["Last message", (t) => stamp(t.last_message_at)],
  ["Closed", (t) => stamp(t.closed_at)],
];

export default function TicketsPage() {
  return (
    <Suspense>
      <TicketsView />
    </Suspense>
  );
}

function TicketsView() {
  const params = useSearchParams();
  const router = useRouter();
  const { admin, getJson, logout } = useAdmin();
  const [tab, setTab] = useState<Tab>(() => {
    const value = params.get("status");
    return value === "open" ||
      value === "waiting" ||
      value === "closed" ||
      value === "overdue"
      ? value
      : "open";
  });
  const [who, setWho] = useState<Who>("");
  const [search, setSearch] = useState("");
  const [pageNumber, setPageNumber] = useState(1);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [pageSize, setPageSize] = usePageSize("tickets", 20);
  const [sort, setSort] = useState("");
  const [page, setPage] = useState<Page | null>(null);

  useEffect(() => {
    const query = new URLSearchParams({
      page: String(pageNumber),
      page_size: String(pageSize),
    });
    if (tab) query.set("status", tab);
    if (who) query.set(who, "true");
    if (search.trim()) query.set("search", search.trim());
    if (sort) query.set("sort", sort);
    let active = true;
    source.current = `tickets?${query}`;
    const timer = setTimeout(() => {
      getJson<Page>(source.current).then((data) => active && setPage(data));
    }, 200);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [getJson, tab, who, search, pageNumber, pageSize, sort]);

  const counts = page?.counts;
  const tabs: { key: Tab; label: string; count?: number }[] = [
    { key: "open", label: "Needs reply", count: counts?.open },
    { key: "overdue", label: "Late", count: counts?.overdue },
    { key: "waiting", label: "Waiting for shop", count: counts?.waiting },
    { key: "closed", label: "Closed", count: counts?.closed },
    {
      key: "",
      label: "All",
      count: counts ? counts.open + counts.waiting + counts.closed : undefined,
    },
  ];

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/tickets"
      title="Support tickets"
      subtitle="Questions and problems from shops. Reply, assign, close."
      breadcrumb={["Admin", "Platform", "Support tickets"]}
      actions={
        <Link
          href="/admin/tickets/replies"
          className="inline-flex h-10 items-center rounded-xl bg-white/10 px-4 text-sm font-semibold text-white ring-1 ring-white/20 hover:bg-white/15"
        >
          Ready replies
        </Link>
      }
    >
      <Card flush>
        <div className="flex flex-col gap-4 border-b border-slate-100 px-6 pt-5 xl:flex-row xl:items-end xl:justify-between">
          <div className="flex gap-6 overflow-x-auto [scrollbar-width:none]">
            {tabs.map((t) => (
              <button
                key={t.label}
                onClick={() => {
                  setTab(t.key);
                  setPageNumber(1);
                }}
                className={`-mb-px flex shrink-0 items-center gap-2 border-b-2 pb-4 text-sm font-semibold transition ${
                  tab === t.key
                    ? "border-accent text-accent"
                    : "border-transparent text-muted hover:text-navy"
                }`}
              >
                {t.label}
                <span
                  className={`rounded-full px-2 py-0.5 text-xs ${
                    tab === t.key
                      ? "bg-accent/10 text-accent"
                      : "bg-slate-100 text-muted"
                  }`}
                >
                  {t.count ?? "–"}
                </span>
              </button>
            ))}
          </div>
          <div className="flex flex-wrap gap-3 pb-4">
            <select
              value={who}
              onChange={(e) => {
                setWho(e.target.value as Who);
                setPageNumber(1);
              }}
              className="h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent"
              aria-label="Assigned to"
            >
              <option value="">Everyone&apos;s</option>
              <option value="mine">Assigned to me</option>
              <option value="unassigned">Not assigned</option>
            </select>
            <select
              value={sort}
              onChange={(e) => {
                setSort(e.target.value);
                setPageNumber(1);
              }}
              className="h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent"
              aria-label="Sort tickets"
            >
              <option value="">Sort: best for this tab</option>
              <option value="-updated">Latest activity</option>
              <option value="updated">Waiting longest</option>
              <option value="-created">Newest tickets</option>
              <option value="created">Oldest tickets</option>
              <option value="-number">Ticket # (high to low)</option>
              <option value="subject">Subject A–Z</option>
              <option value="-priority">Priority</option>
            </select>
            <div className="relative w-full sm:w-64">
              <Icon
                name="search"
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              />
              <input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPageNumber(1);
                }}
                placeholder="#number, subject or shop"
                className="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
              />
            </div>
          </div>
        </div>

        <ul className="divide-y divide-slate-100">
          {!page &&
            [0, 1, 2].map((i) => (
              <li key={i} className="px-6 py-4">
                <div className="h-12 animate-pulse rounded-lg bg-slate-100" />
              </li>
            ))}
          {page?.items.length === 0 && (
            <li className="flex flex-col items-center gap-2 px-6 py-14 text-center">
              <span className="flex h-10 w-10 items-center justify-center rounded-full bg-teal/10 text-teal">
                <Icon name="check" className="h-5 w-5" />
              </span>
              <p className="text-sm font-semibold text-navy">Nothing here</p>
              <p className="text-xs text-muted">No tickets match this view.</p>
            </li>
          )}
          {page?.items.map((t) => (
            <li key={t.id}>
              <button
                onClick={() => router.push(`/admin/tickets/${t.id}`)}
                className="flex w-full flex-wrap items-center gap-4 px-6 py-4 text-left hover:bg-accent/[0.03]"
              >
                <span className="w-14 shrink-0 font-mono text-xs text-muted">
                  #{t.number}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2">
                    {(t.priority === "urgent" || t.priority === "high") && (
                      <span className="rounded-md bg-rose-50 px-1.5 py-0.5 text-[10px] font-bold uppercase text-rose-600">
                        {t.priority}
                      </span>
                    )}
                    <span className="truncate text-sm font-semibold text-navy">
                      {t.subject}
                    </span>
                  </span>
                  <span className="mt-0.5 block truncate text-xs text-muted">
                    {t.business_name} · {t.created_by_name ?? "—"} ·{" "}
                    {CATEGORY_LABELS[t.category]} · {t.messages} msg ·{" "}
                    {when(t.last_message_at)}
                  </span>
                </span>
                <span className="hidden w-36 truncate text-xs text-muted md:block">
                  {t.assigned_admin_name ?? (
                    <span className="text-slate-400">Not assigned</span>
                  )}
                </span>
                <ReplyDue ticket={t} />
                <StatusBadge status={t.status} side="admin" />
              </button>
            </li>
          ))}
        </ul>

        {page && (
          <TablePager
            page={pageNumber}
            pageSize={pageSize}
            total={page.total}
            onPage={setPageNumber}
            onPageSize={setPageSize}
            exportAs={{
              name: "tickets",
              columns: COLUMNS,
              rows: () => allRows<TicketRow>(getJson, source.current),
            }}
          />
        )}
      </Card>
    </AdminShell>
  );
}
