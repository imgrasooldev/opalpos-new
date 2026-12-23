"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Card } from "@/components/app-shell";
import { allShopRows, TablePager, usePageSize } from "@/components/data-table";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { money, qty } from "@/lib/catalog";
import { when, type SalePage, type SaleRow } from "@/lib/sales";
import { num, stamp, type ExportColumn } from "@/lib/export";

const INPUT =
  "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-accent";

type Branch = { id: string; name: string; is_active: boolean };

const COLUMNS: ExportColumn<SaleRow>[] = [
  ["Receipt", (r) => r.code],
  ["Type", (r) => (r.kind === "return" ? "Return" : "Sale")],
  ["When", (r) => stamp(r.created_at)],
  ["Location", (r) => r.branch_name],
  ["Cashier", (r) => r.cashier],
  ["Customer", (r) => r.customer_name],
  ["Items", (r) => num(r.items)],
  ["Paid by", (r) => r.methods.join(", ")],
  ["Total", (r) => (r.kind === "return" ? -Number(r.total) : Number(r.total))],
];

export default function SalesPage() {
  const shop = useShop();
  const { me, request } = shop;
  const router = useRouter();
  const [data, setData] = useState<SalePage | null>(null);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [search, setSearch] = useState("");
  const [kind, setKind] = useState("");
  const [branch, setBranch] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = usePageSize("sales", 25);
  /** What the table shows now, for the export. */
  const source = useRef("");

  const allowed = can(me, "sales.sell") || can(me, "sales.view");

  useEffect(() => {
    if (!me || !allowed) return;
    request<Branch[]>("GET", "branches").then((r) =>
      setBranches((r.data ?? []).filter((b) => b.is_active)),
    );
  }, [me, allowed, request]);

  useEffect(() => {
    if (!me || !allowed) return;
    let active = true;
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (search.trim()) params.set("search", search.trim());
    if (kind) params.set("kind", kind);
    if (branch) params.set("branch_id", branch);
    if (start) params.set("start", start);
    if (end) params.set("end", end);
    source.current = `sales?${params}`;
    const timer = setTimeout(async () => {
      const result = await request<SalePage>("GET", `sales?${params}`);
      if (active) setData(result.data);
    }, 200);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [me, allowed, request, search, kind, branch, start, end, page, pageSize]);

  const everyone = can(me, "sales.view");

  return (
    <ShopShell
      shop={shop}
      active="/sales"
      title="Sales history"
      subtitle={
        everyone
          ? "Every sale and return, newest first."
          : "Your sales and returns, newest first."
      }
      breadcrumb={["Sales", "Sales history"]}
      actions={
        can(me, "sales.sell") && (
          <Link
            href="/sell"
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="cart" className="h-4 w-4" />
            New sale
          </Link>
        )
      }
    >
      {me && !allowed ? (
        <NoAccess what="sales" />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            {[
              ["Net sales", data ? money(data.net) : "…"],
              ["Sales", data ? String(data.count_sales) : "…"],
              ["Returns", data ? String(data.count_returns) : "…"],
            ].map(([label, value]) => (
              <Card key={label}>
                <div className="p-5">
                  <p className="text-xs font-semibold uppercase tracking-wide text-muted">
                    {label}
                  </p>
                  <p className="mt-1 text-2xl font-bold tabular-nums text-navy">
                    {value}
                  </p>
                </div>
              </Card>
            ))}
          </div>
          <Card>
            <div className="flex flex-wrap gap-3 border-b border-slate-100 p-4">
              <input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                aria-label="Search sales"
                placeholder="Receipt number or customer"
                className={`${INPUT} min-w-56 flex-1`}
              />
              <select
                aria-label="Sales or returns"
                value={kind}
                onChange={(e) => {
                  setKind(e.target.value);
                  setPage(1);
                }}
                className={INPUT}
              >
                <option value="">Sales and returns</option>
                <option value="sale">Sales</option>
                <option value="return">Returns</option>
              </select>
              {branches.length > 1 && (
                <select
                  aria-label="Location"
                  value={branch}
                  onChange={(e) => {
                    setBranch(e.target.value);
                    setPage(1);
                  }}
                  className={INPUT}
                >
                  <option value="">All locations</option>
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </select>
              )}
              <input
                type="date"
                aria-label="From"
                value={start}
                onChange={(e) => {
                  setStart(e.target.value);
                  setPage(1);
                }}
                className={INPUT}
              />
              <input
                type="date"
                aria-label="To"
                value={end}
                onChange={(e) => {
                  setEnd(e.target.value);
                  setPage(1);
                }}
                className={INPUT}
              />
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                  <tr>
                    <th className="px-6 py-3 text-left">Receipt</th>
                    <th className="px-6 py-3 text-left">When</th>
                    <th className="px-6 py-3 text-left">Location</th>
                    <th className="px-6 py-3 text-left">Cashier</th>
                    <th className="px-6 py-3 text-left">Customer</th>
                    <th className="px-6 py-3 text-right">Items</th>
                    <th className="px-6 py-3 text-left">Paid by</th>
                    <th className="px-6 py-3 text-right">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data?.items.map((row) => (
                    <tr
                      key={row.id}
                      onClick={() => router.push(`/sales/${row.id}`)}
                      className="cursor-pointer hover:bg-slate-50"
                    >
                      <td className="px-6 py-3 font-semibold text-navy">
                        <Link href={`/sales/${row.id}`}>{row.code}</Link>
                        {row.kind === "return" && (
                          <span className="ml-2 rounded bg-rose-50 px-1.5 py-0.5 text-xs font-semibold text-rose-600">
                            Return
                          </span>
                        )}
                        {row.has_returns && (
                          <span className="ml-2 rounded bg-amber-50 px-1.5 py-0.5 text-xs font-semibold text-amber-700">
                            Returned
                          </span>
                        )}
                      </td>
                      <td className="px-6 py-3 text-muted">
                        {when(row.created_at)}
                      </td>
                      <td className="px-6 py-3">{row.branch_name}</td>
                      <td className="px-6 py-3">{row.cashier ?? "—"}</td>
                      <td className="px-6 py-3">{row.customer_name ?? "—"}</td>
                      <td className="px-6 py-3 text-right tabular-nums">
                        {qty(row.items)}
                      </td>
                      <td className="px-6 py-3 text-muted">
                        {row.methods.join(", ")}
                      </td>
                      <td
                        className={`px-6 py-3 text-right font-semibold tabular-nums ${row.kind === "return" ? "text-rose-600" : "text-navy"}`}
                      >
                        {row.kind === "return" ? "-" : ""}
                        {money(row.total)}
                      </td>
                    </tr>
                  ))}
                  {data && data.items.length === 0 && (
                    <tr>
                      <td
                        colSpan={8}
                        className="px-6 py-12 text-center text-muted"
                      >
                        No sales yet.
                      </td>
                    </tr>
                  )}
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
                  name: "sales",
                  columns: COLUMNS,
                  rows: () => allShopRows<SaleRow>(request, source.current),
                }}
              />
            )}
          </Card>
        </div>
      )}
    </ShopShell>
  );
}
