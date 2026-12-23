"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Card } from "@/components/app-shell";
import { allRows, TablePager, usePageSize } from "@/components/data-table";
import { Icon } from "@/components/icons";

import {
  AdminShell,
  SubscriptionPill,
  canManageShops,
  formatDate,
  timeAgo,
  useAdmin,
} from "../admin-kit";
import {
  Progress,
  RemindButton,
  useRemind,
  type ShopOnboarding,
} from "../onboarding-kit";
import { stamp, type ExportColumn } from "@/lib/export";

type Show = "all" | "stuck" | "not_done" | "done";
type Funnel = { key: string; label: string; shops: number; percent: number };
type OnboardingPage = {
  items: ShopOnboarding[];
  total: number;
  counts: Record<Show, number>;
  funnel: Funnel[];
};

const TABS: [Show, string][] = [
  ["stuck", "Stuck"],
  ["not_done", "Not finished"],
  ["done", "Finished"],
  ["all", "All"],
];

const COLUMNS: ExportColumn<ShopOnboarding>[] = [
  ["Shop", (s) => s.name],
  ["Subscription", (s) => s.status],
  ["Signed up", (s) => stamp(s.created_at)],
  ["Steps done", (s) => s.done],
  ["Steps", (s) => s.total],
  ["Next step", (s) => s.next_step ?? "All done"],
  ["Stuck", (s) => s.stuck],
  ["Last reminder", (s) => stamp(s.last_nudged_at)],
];

export default function OnboardingAdminPage() {
  const { admin, getJson, logout } = useAdmin();
  const [show, setShow] = useState<Show>("stuck");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [pageSize, setPageSize] = usePageSize("onboarding", 20);
  const [data, setData] = useState<OnboardingPage | null>(null);
  const { remind, busy } = useRemind((shop) =>
    setData((d) =>
      d
        ? {
            ...d,
            items: d.items.map((s) => (s.id === shop.id ? shop : s)),
          }
        : d,
    ),
  );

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
      show,
    });
    if (q.trim()) query.set("q", q.trim());
    source.current = `onboarding?${query}`;
    getJson<OnboardingPage>(source.current).then((r) => active && setData(r));
    return () => {
      active = false;
    };
  }, [getJson, page, pageSize, q, show]);

  const canRemind = canManageShops(admin);

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/onboarding"
      title="Onboarding"
      subtitle="How far each trialing and paying shop got with setting up. Help the stuck ones before the trial ends."
      breadcrumb={["Admin", "Platform", "Onboarding"]}
    >
      <div className="space-y-6">
        <Card
          title="Setup funnel"
          subtitle={
            data
              ? `Share of ${data.counts.all} shop${data.counts.all === 1 ? "" : "s"} that did each step.`
              : undefined
          }
        >
          {!data ? (
            <div className="h-48 animate-pulse rounded-xl bg-slate-100" />
          ) : (
            <ul className="space-y-3">
              {data.funnel.map((step) => (
                <li
                  key={step.key}
                  className="grid grid-cols-[minmax(0,12rem)_1fr_4.5rem] items-center gap-3 text-sm"
                  title={`${step.shops} of ${data.counts.all} shops`}
                >
                  <span className="truncate text-navy">{step.label}</span>
                  <span className="h-2 overflow-hidden rounded-full bg-slate-100">
                    <span
                      className="block h-full rounded-full bg-accent"
                      style={{ width: `${step.percent}%` }}
                    />
                  </span>
                  <span className="text-right tabular-nums text-muted">
                    <span className="font-semibold text-navy">
                      {step.percent}%
                    </span>{" "}
                    · {step.shops}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card flush>
          <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-6 py-4">
            <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
              {TABS.map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => {
                    setShow(value);
                    setPage(1);
                  }}
                  className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${
                    show === value
                      ? "bg-white text-navy shadow-sm"
                      : "text-muted hover:text-navy"
                  }`}
                >
                  {label}
                  {data && (
                    <span className="ml-1.5 text-xs font-medium text-muted">
                      {data.counts[value]}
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
                  <th className="px-6 py-3 font-semibold">Signed up</th>
                  <th className="px-6 py-3 font-semibold">Progress</th>
                  <th className="px-6 py-3 font-semibold">Next step</th>
                  {canRemind && <th className="px-6 py-3" />}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!data &&
                  Array.from({ length: 5 }, (_, i) => (
                    <tr key={i}>
                      <td colSpan={5} className="px-6 py-3">
                        <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  ))}
                {data?.items.length === 0 && (
                  <tr>
                    <td
                      colSpan={5}
                      className="px-6 py-12 text-center text-muted"
                    >
                      {show === "stuck"
                        ? "No shops are stuck right now."
                        : "No shops here."}
                    </td>
                  </tr>
                )}
                {data?.items.map((s) => (
                  <tr key={s.id} className="align-top">
                    <td className="px-6 py-3">
                      <Link
                        href={`/admin/businesses/${s.id}`}
                        className="font-semibold text-navy hover:text-accent"
                      >
                        {s.name}
                      </Link>
                      <div className="mt-1">
                        <SubscriptionPill status={s.status} />
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-6 py-3 text-muted">
                      {formatDate(s.created_at)}
                      <p className="text-xs text-slate-400">
                        {timeAgo(s.created_at)}
                      </p>
                    </td>
                    <td className="px-6 py-3">
                      <Progress shop={s} />
                    </td>
                    <td className="px-6 py-3 text-navy">
                      {s.next_step ?? (
                        <span className="font-semibold text-teal">
                          All done
                        </span>
                      )}
                    </td>
                    {canRemind && (
                      <td className="px-6 py-3">
                        <RemindButton
                          shop={s}
                          busy={busy === s.id}
                          onRemind={() => remind(s)}
                        />
                      </td>
                    )}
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
                name: "onboarding",
                columns: COLUMNS,
                rows: () => allRows<ShopOnboarding>(getJson, source.current),
              }}
            />
          )}
        </Card>
        <p className="text-xs text-muted">
          A shop is stuck when it signed up more than 3 days ago and has not
          finished. Steps come from the shop&apos;s own data; test data made by
          an admin doesn&apos;t count.
        </p>
      </div>
    </AdminShell>
  );
}
