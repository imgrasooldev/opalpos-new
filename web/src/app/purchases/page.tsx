"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { allShopRows, TablePager, usePageSize } from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { SelectInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop, type Shop } from "@/components/shop-shell";
import {
  Badge,
  FILTER,
  HEAD,
  PRIMARY,
  SECONDARY,
} from "@/components/stock-docs";
import { money, qty, type Location, type Page } from "@/lib/catalog";
import {
  ORDER_STATUS,
  when,
  type PurchaseOrder,
  type ReorderResult,
  type Supplier,
} from "@/lib/stock-docs";
import { num, stamp, type ExportColumn } from "@/lib/export";

const COLUMNS: ExportColumn<PurchaseOrder>[] = [
  ["Order", (o) => o.number],
  ["Supplier", (o) => o.supplier_name],
  ["Deliver to", (o) => o.branch_name],
  ["Created", (o) => stamp(o.created_at)],
  ["Expected", (o) => o.expected_on],
  ["Units", (o) => num(o.units)],
  ["Received", (o) => num(o.received_units)],
  ["Shipping", (o) => num(o.shipping)],
  ["Total", (o) => num(o.total)],
  ["Status", (o) => ORDER_STATUS[o.status][0]],
  ["Reference", (o) => o.reference],
];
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
  const [pageSize, setPageSize] = usePageSize("purchase-orders", 50);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [page, setPage] = useState<Page<PurchaseOrder> | null>(null);
  const [reordering, setReordering] = useState(false);
  const [reload, setReload] = useState(0);
  const canView = can(me, "purchases.view");
  const canEdit = can(me, "purchases.order");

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
      page_size: String(pageSize),
    });
    if (branch) p.set("branch_id", branch);
    if (supplier) p.set("supplier_id", supplier);
    if (status) p.set("status", status);
    source.current = `purchase-orders?${p}`;
    request<Page<PurchaseOrder>>("GET", source.current).then(({ data }) => {
      if (live)
        setPage(data ?? { items: [], total: 0, page: 1, page_size: pageSize });
    });
    return () => {
      live = false;
    };
  }, [
    me,
    canView,
    request,
    branch,
    supplier,
    status,
    pageNo,
    pageSize,
    reload,
  ]);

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
            <button onClick={() => setReordering(true)} className={SECONDARY}>
              <Icon name="cart" className="h-4 w-4" />
              Reorder low stock
            </button>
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
            <TablePager
              page={pageNo}
              pageSize={pageSize}
              total={page.total}
              onPage={setPageNo}
              onPageSize={setPageSize}
              exportAs={{
                name: "purchase-orders",
                columns: COLUMNS,
                rows: () => allShopRows<PurchaseOrder>(request, source.current),
              }}
            />
          )}
        </Card>
      )}
      {reordering && (
        <ReorderDialog
          shop={shop}
          locations={locations.filter((l) => l.is_active)}
          startBranch={branch}
          onClose={(made) => {
            setReordering(false);
            if (made) {
              setStatus("draft");
              setPageNo(1);
              setReload((n) => n + 1);
            }
          }}
        />
      )}
    </ShopShell>
  );
}

/** One draft purchase order per supplier for everything low at a location (Lightspeed / Square style). */
function ReorderDialog({
  shop,
  locations,
  startBranch,
  onClose,
}: {
  shop: Shop;
  locations: Location[];
  startBranch: string;
  onClose: (made: boolean) => void;
}) {
  const feedback = useFeedback();
  const [branch, setBranch] = useState(startBranch || locations[0]?.id || "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ReorderResult | null>(null);

  async function make() {
    setBusy(true);
    setError(null);
    const { data, error: problem } = await shop.request<ReorderResult>(
      "POST",
      "purchase-orders/reorder",
      { branch_id: branch },
    );
    setBusy(false);
    if (problem || !data) {
      setError(problem ?? "Something went wrong.");
      return;
    }
    if (data.orders.length && !data.without_supplier) {
      feedback.toast(
        `${data.orders.length} draft ${data.orders.length === 1 ? "order" : "orders"} made`,
      );
      onClose(true);
      return;
    }
    setResult(data);
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Reorder low stock"
    >
      <div
        className="absolute inset-0 bg-navy/40 backdrop-blur-sm"
        onClick={() => onClose(Boolean(result?.orders.length))}
      />
      <div className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-2xl">
        <h2 className="text-lg font-bold text-navy">Reorder low stock</h2>
        {!result ? (
          <>
            <p className="text-sm text-muted">
              Everything at or below its reorder point goes on a draft purchase
              order, one per supplier, up to its &ldquo;order up to&rdquo;
              level. Stock already on order or on its way is taken off. Check
              the drafts, then mark them as ordered.
            </p>
            {error && (
              <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
                {error}
              </p>
            )}
            {locations.length > 1 && (
              <SelectInput
                label="For location"
                value={branch}
                onChange={(e) => setBranch(e.target.value)}
                options={locations.map((l) => [l.id, l.name])}
              />
            )}
            <div className="flex justify-end gap-3 pt-2">
              <button onClick={() => onClose(false)} className={SECONDARY}>
                Cancel
              </button>
              <button
                onClick={make}
                disabled={busy || !branch}
                className={PRIMARY}
              >
                {busy ? "Making drafts…" : "Make draft orders"}
              </button>
            </div>
          </>
        ) : (
          <>
            <p className="text-sm text-navy">
              {result.orders.length
                ? `${result.orders.length} draft ${result.orders.length === 1 ? "order" : "orders"} made: ${result.orders.map((o) => `${o.number} (${o.supplier_name})`).join(", ")}.`
                : "No draft orders were made."}
            </p>
            {result.without_supplier > 0 && (
              <p className="rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-800">
                {result.without_supplier} low{" "}
                {result.without_supplier === 1 ? "item has" : "items have"} no
                supplier. Pick a supplier on the item (or receive it once on a
                purchase order) so it&apos;s reordered next time, or add{" "}
                {result.without_supplier === 1 ? "it" : "them"} to an order with
                &ldquo;Add low stock items&rdquo;.
              </p>
            )}
            <div className="flex justify-end pt-2">
              <button
                onClick={() => onClose(result.orders.length > 0)}
                className={PRIMARY}
              >
                Done
              </button>
            </div>
          </>
        )}
      </div>
    </div>,
    document.body,
  );
}
