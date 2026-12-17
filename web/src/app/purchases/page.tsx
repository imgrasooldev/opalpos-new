"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import {
  Badge,
  FILTER,
  HEAD,
  Pager,
  PRIMARY,
  SECONDARY,
} from "@/components/stock-docs";
import { money, qty, type Location, type Page } from "@/lib/catalog";
import {
  ORDER_STATUS,
  when,
  type PurchaseOrder,
  type Supplier,
} from "@/lib/stock-docs";

const PAGE_SIZE = 50;
const DAY = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeZone: "UTC",
});

export default function PurchaseOrdersPage() {
  const shop = useShop();
  const { me, request } = shop;
  const [locations, setLocations] = useState<Location[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [branch, setBranch] = useState("");
  const [supplier, setSupplier] = useState("");
  const [status, setStatus] = useState("open");
  const [pageNo, setPageNo] = useState(1);
  const [page, setPage] = useState<Page<PurchaseOrder> | null>(null);
  const canView = can(me, "purchases.view");
  const canEdit = can(me, "purchases.edit");

  useEffect(() => {
    if (!me || !canView) return;
    Promise.all([
      request<Location[]>("GET", "branches"),
      request<Supplier[]>("GET", "suppliers?include_inactive=true"),
    ]).then(([l, s]) => {
      setLocations(l.data ?? []);
      setSuppliers(s.data ?? []);
    });
  }, [me, canView, request]);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    const p = new URLSearchParams({
      page: String(pageNo),
      page_size: String(PAGE_SIZE),
    });
    if (branch) p.set("branch_id", branch);
    if (supplier) p.set("supplier_id", supplier);
    if (status) p.set("status", status);
    request<Page<PurchaseOrder>>("GET", `purchase-orders?${p}`).then(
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
  }, [me, canView, request, branch, supplier, status, pageNo]);

  const rows = page?.items ?? [];

  return (
    <ShopShell
      shop={shop}
      active="/purchases"
      title="Purchase orders"
      subtitle="Order stock from your suppliers and receive it into a location."
      breadcrumb={["Purchasing", "Purchase orders"]}
      actions={
        canEdit && (
          <div className="flex gap-2">
            <Link href="/purchases/suppliers" className={SECONDARY}>
              Suppliers
            </Link>
            <Link href="/purchases/new" className={PRIMARY}>
              <Icon name="plus" className="h-4 w-4" />
              New order
            </Link>
          </div>
        )
      }
    >
      {me && !canView ? (
        <NoAccess what="purchase orders" />
      ) : (
        <Card flush>
          <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-6 py-4">
            <select
              aria-label="Status"
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setPageNo(1);
              }}
              className={FILTER}
            >
              <option value="open">Open (not finished)</option>
              <option value="">Any status</option>
              {Object.entries(ORDER_STATUS).map(([key, [label]]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
            {suppliers.length > 0 && (
              <select
                aria-label="Supplier"
                value={supplier}
                onChange={(e) => {
                  setSupplier(e.target.value);
                  setPageNo(1);
                }}
                className={FILTER}
              >
                <option value="">All suppliers</option>
                {suppliers.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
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
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead className={HEAD}>
                <tr>
                  <th className="px-6 py-3">Order</th>
                  <th className="px-4 py-3">Supplier</th>
                  <th className="px-4 py-3">Deliver to</th>
                  <th className="px-4 py-3">Expected</th>
                  <th className="px-4 py-3 text-right">Received</th>
                  <th className="px-4 py-3 text-right">Total</th>
                  <th className="px-6 py-3">Status</th>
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
                    <td colSpan={7} className="px-6 py-14 text-center">
                      <p className="font-semibold text-navy">
                        No purchase orders here
                      </p>
                      <p className="mt-1 text-sm text-muted">
                        {suppliers.length
                          ? "Start one from your low stock: New order → Add low stock items."
                          : "Add your suppliers first, then order from them."}
                      </p>
                    </td>
                  </tr>
                )}
                {rows.map((o) => (
                  <tr key={o.id} className="hover:bg-slate-50/60">
                    <td className="px-6 py-3">
                      <Link
                        href={`/purchases/${o.id}`}
                        className="font-semibold text-navy hover:text-accent"
                      >
                        {o.number}
                      </Link>
                      <p className="text-xs text-muted">{when(o.created_at)}</p>
                    </td>
                    <td className="px-4 py-3 text-navy">{o.supplier_name}</td>
                    <td className="px-4 py-3 text-navy">{o.branch_name}</td>
                    <td className="px-4 py-3 text-muted">
                      {o.expected_on
                        ? DAY.format(new Date(o.expected_on))
                        : "—"}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">
                      {qty(o.received_units)} of {qty(o.units)}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold tabular-nums text-navy">
                      {money(o.total)}
                    </td>
                    <td className="px-6 py-3">
                      <Badge status={ORDER_STATUS[o.status]} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {page && (
            <Pager
              total={page.total}
              pageNo={pageNo}
              pageSize={PAGE_SIZE}
              noun="order"
              onPage={setPageNo}
            />
          )}
        </Card>
      )}
    </ShopShell>
  );
}
