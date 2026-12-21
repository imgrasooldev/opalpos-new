"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { count } from "@/components/catalog-list";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { qty, REASONS, type Location, type Page } from "@/lib/catalog";

type Movement = {
  id: string;
  created_at: string;
  variant_id: string;
  product_name: string;
  variant_name: string;
  sku: string | null;
  location: string;
  reason: string;
  change: string;
  quantity_after: string;
  note: string | null;
  user: string | null;
};

const PAGE_SIZE = 50;
const FILTER =
  "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";
const WHEN = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeStyle: "short",
});

export default function HistoryPage() {
  return (
    <Suspense>
      <History />
    </Suspense>
  );
}

function History() {
  const shop = useShop();
  const { me, request } = shop;
  const variantId = useSearchParams().get("variant_id") ?? "";
  const [locations, setLocations] = useState<Location[]>([]);
  const [branch, setBranch] = useState("");
  const [reason, setReason] = useState("");
  const [pageNo, setPageNo] = useState(1);
  const [page, setPage] = useState<Page<Movement> | null>(null);
  const canView = can(me, "inventory.view");

  useEffect(() => {
    if (!me || !canView) return;
    request<Location[]>("GET", "branches").then(({ data }) =>
      setLocations(data ?? []),
    );
  }, [me, canView, request]);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    const p = new URLSearchParams({
      page: String(pageNo),
      page_size: String(PAGE_SIZE),
    });
    if (branch) p.set("branch_id", branch);
    if (reason) p.set("reason", reason);
    if (variantId) p.set("variant_id", variantId);
    request<Page<Movement>>("GET", `inventory/history?${p}`).then(
      ({ data }) => {
        if (live)
          setPage(
            data ?? { items: [], total: 0, page: 1, page_size: PAGE_SIZE },
          );
      },
    );
    return () => {
      live = false;
    };
  }, [me, canView, request, branch, reason, pageNo, variantId]);

  const rows = page?.items ?? [];
  const pages = page ? Math.max(1, Math.ceil(page.total / PAGE_SIZE)) : 1;

  return (
    <ShopShell
      shop={shop}
      active="/inventory/history"
      title="Stock history"
      subtitle="Every change to stock: who, when, where and why."
      breadcrumb={["Inventory", "Stock history"]}
    >
      {me && !canView ? (
        <NoAccess what="stock history" />
      ) : (
        <Card flush>
          <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-6 py-4">
            {variantId && rows[0] && (
              <span className="inline-flex items-center gap-2 rounded-xl bg-accent/10 px-3 py-2 text-sm font-semibold text-navy">
                {rows[0].product_name}
                {rows[0].variant_name && ` · ${rows[0].variant_name}`}
                <Link
                  href="/inventory/history"
                  className="text-muted hover:text-rose-600"
                  aria-label="Show all items"
                >
                  ×
                </Link>
              </span>
            )}
            {locations.length > 1 && (
              <select
                aria-label="Location"
                value={branch}
                onChange={(e) => {
                  setBranch(e.target.value);
                  setPageNo(1);
                }}
                className={FILTER}
              >
                <option value="">All locations</option>
                {locations.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name}
                  </option>
                ))}
              </select>
            )}
            <select
              aria-label="Reason"
              value={reason}
              onChange={(e) => {
                setReason(e.target.value);
                setPageNo(1);
              }}
              className={FILTER}
            >
              <option value="">All reasons</option>
              {Object.entries(REASONS).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[880px] text-left text-sm">
              <thead className="border-b border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-6 py-3">When</th>
                  <th className="px-4 py-3">Item</th>
                  <th className="px-4 py-3">Location</th>
                  <th className="px-4 py-3">Reason</th>
                  <th className="px-4 py-3 text-right">Change</th>
                  <th className="px-4 py-3 text-right">After</th>
                  <th className="px-6 py-3">By</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!page && (
                  <tr>
                    <td colSpan={7} className="px-6 py-3">
                      <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                    </td>
                  </tr>
                )}
                {page && rows.length === 0 && (
                  <tr>
                    <td
                      colSpan={7}
                      className="px-6 py-14 text-center text-sm text-muted"
                    >
                      No stock changes yet.
                    </td>
                  </tr>
                )}
                {rows.map((row) => {
                  const change = Number(row.change);
                  return (
                    <tr key={row.id}>
                      <td className="whitespace-nowrap px-6 py-3 text-muted">
                        {WHEN.format(new Date(row.created_at))}
                      </td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-navy">
                          {row.product_name}
                        </p>
                        <p className="text-xs text-muted">
                          {[row.variant_name, row.sku && `SKU ${row.sku}`]
                            .filter(Boolean)
                            .join(" · ")}
                        </p>
                      </td>
                      <td className="px-4 py-3 text-muted">{row.location}</td>
                      <td className="px-4 py-3">
                        <p className="text-navy">
                          {REASONS[row.reason] ?? row.reason}
                        </p>
                        {row.note && (
                          <p className="text-xs text-muted">{row.note}</p>
                        )}
                      </td>
                      <td
                        className={`px-4 py-3 text-right font-semibold tabular-nums ${
                          change > 0
                            ? "text-teal"
                            : change < 0
                              ? "text-rose-600"
                              : "text-muted"
                        }`}
                      >
                        {change > 0 ? "+" : ""}
                        {qty(change)}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums">
                        {qty(row.quantity_after)}
                      </td>
                      <td className="px-6 py-3 text-muted">
                        {row.user ?? "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {page && (
            <div className="flex items-center justify-between border-t border-slate-100 px-6 py-3 text-sm">
              <p className="text-muted">{count(page.total, "change")}</p>
              {pages > 1 && (
                <div className="flex items-center gap-2">
                  <span className="text-muted">
                    Page {pageNo} of {pages}
                  </span>
                  <button
                    disabled={pageNo <= 1}
                    onClick={() => setPageNo(pageNo - 1)}
                    className="h-9 rounded-xl px-3 font-semibold text-navy ring-1 ring-slate-200 disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    disabled={pageNo >= pages}
                    onClick={() => setPageNo(pageNo + 1)}
                    className="h-9 rounded-xl px-3 font-semibold text-navy ring-1 ring-slate-200 disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              )}
            </div>
          )}
        </Card>
      )}
    </ShopShell>
  );
}
