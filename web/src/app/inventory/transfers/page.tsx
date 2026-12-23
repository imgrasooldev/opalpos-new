"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Card } from "@/components/app-shell";
import { allShopRows, TablePager, usePageSize } from "@/components/data-table";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { Badge, FILTER, HEAD, PRIMARY } from "@/components/stock-docs";
import { qty, type Location, type Page } from "@/lib/catalog";
import { TRANSFER_STATUS, when, type Transfer } from "@/lib/stock-docs";
import { num, stamp, type ExportColumn } from "@/lib/export";

const COLUMNS: ExportColumn<Transfer>[] = [
  ["Transfer", (t) => t.number],
  ["From", (t) => t.from_name],
  ["To", (t) => t.to_name],
  ["Units", (t) => num(t.units)],
  ["Received", (t) => num(t.received_units)],
  ["Status", (t) => TRANSFER_STATUS[t.status][0]],
  ["Created", (t) => stamp(t.created_at)],
  ["Created by", (t) => t.created_by],
  ["Sent", (t) => stamp(t.sent_at)],
  ["Received on", (t) => stamp(t.received_at)],
  ["Note", (t) => t.note],
];

export default function TransfersPage() {
  const shop = useShop();
  const { me, request } = shop;
  const [locations, setLocations] = useState<Location[]>([]);
  const [branch, setBranch] = useState("");
  const [status, setStatus] = useState("");
  const [pageNo, setPageNo] = useState(1);
  const [pageSize, setPageSize] = usePageSize("transfers", 50);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [page, setPage] = useState<Page<Transfer> | null>(null);
  const canView = can(me, "inventory.view");
  const canEdit = can(me, "inventory.transfer");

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
      page_size: String(pageSize),
    });
    if (branch) p.set("branch_id", branch);
    if (status) p.set("status", status);
    source.current = `inventory/transfers?${p}`;
    request<Page<Transfer>>("GET", source.current).then(({ data }) => {
      if (live)
        setPage(data ?? { items: [], total: 0, page: 1, page_size: pageSize });
    });
    return () => {
      live = false;
    };
  }, [me, canView, request, branch, status, pageNo, pageSize]);

  const rows = page?.items ?? [];
  const tooFew = locations.filter((l) => l.is_active).length < 2;

  return (
    <ShopShell
      shop={shop}
      active="/inventory/transfers"
      title="Transfers"
      subtitle="Move stock from one location to another: send it, then the other store receives it."
      breadcrumb={["Inventory", "Transfers"]}
      actions={
        canEdit &&
        !tooFew && (
          <Link href="/inventory/transfers/new" className={PRIMARY}>
            <Icon name="plus" className="h-4 w-4" />
            New transfer
          </Link>
        )
      }
    >
      {me && !canView ? (
        <NoAccess what="transfers" />
      ) : (
        <Card flush>
          <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-6 py-4">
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
              aria-label="Status"
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setPageNo(1);
              }}
              className={FILTER}
            >
              <option value="">Any status</option>
              {Object.entries(TRANSFER_STATUS).map(([key, [label]]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className={HEAD}>
                <tr>
                  <th className="px-6 py-3">Transfer</th>
                  <th className="px-4 py-3">From</th>
                  <th className="px-4 py-3">To</th>
                  <th className="px-4 py-3 text-right">Units</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-6 py-3">Last update</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!page && (
                  <tr>
                    <td colSpan={6} className="px-6 py-3">
                      <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                    </td>
                  </tr>
                )}
                {page && rows.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-6 py-14 text-center">
                      <p className="font-semibold text-navy">
                        No transfers yet
                      </p>
                      <p className="mt-1 text-sm text-muted">
                        {tooFew
                          ? "Add a second location to move stock between stores."
                          : "Send stock from one store to another and track it until it arrives."}
                      </p>
                    </td>
                  </tr>
                )}
                {rows.map((t) => {
                  const short =
                    t.received_units !== null &&
                    Number(t.received_units) < Number(t.units);
                  return (
                    <tr key={t.id} className="hover:bg-slate-50/60">
                      <td className="px-6 py-3">
                        <Link
                          href={`/inventory/transfers/${t.id}`}
                          className="font-semibold text-navy hover:text-accent"
                        >
                          {t.number}
                        </Link>
                        {t.note && (
                          <p className="max-w-[240px] truncate text-xs text-muted">
                            {t.note}
                          </p>
                        )}
                      </td>
                      <td className="px-4 py-3 text-navy">{t.from_name}</td>
                      <td className="px-4 py-3 text-navy">{t.to_name}</td>
                      <td className="px-4 py-3 text-right tabular-nums">
                        {t.received_units !== null ? (
                          <span className={short ? "text-amber-600" : ""}>
                            {qty(t.received_units)} of {qty(t.units)}
                          </span>
                        ) : (
                          qty(t.units)
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <Badge status={TRANSFER_STATUS[t.status]} />
                      </td>
                      <td className="px-6 py-3 text-muted">
                        {when(t.received_at ?? t.sent_at ?? t.created_at)}
                      </td>
                    </tr>
                  );
                })}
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
                name: "transfers",
                columns: COLUMNS,
                rows: () => allShopRows<Transfer>(request, source.current),
              }}
            />
          )}
        </Card>
      )}
    </ShopShell>
  );
}
