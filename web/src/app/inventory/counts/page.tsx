"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { allShopRows, TablePager, usePageSize } from "@/components/data-table";
import { SelectInput, TextInput } from "@/components/form-bits";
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
import {
  money,
  qty,
  type Category,
  type Location,
  type Page,
} from "@/lib/catalog";
import { COUNT_STATUS, when, type StockCount } from "@/lib/stock-docs";
import { num, stamp, type ExportColumn } from "@/lib/export";

const COLUMNS: ExportColumn<StockCount>[] = [
  ["Count", (c) => c.number],
  ["Name", (c) => c.name],
  ["Location", (c) => c.branch_name],
  ["Items", (c) => c.items],
  ["Counted", (c) => c.counted_items],
  ["Units difference", (c) => num(c.units_difference)],
  ["Value difference", (c) => num(c.value_difference)],
  ["Status", (c) => COUNT_STATUS[c.status][0]],
  ["Started", (c) => stamp(c.created_at)],
  ["Started by", (c) => c.created_by],
  ["Finished", (c) => stamp(c.finished_at)],
  ["Finished by", (c) => c.finished_by],
];

export default function CountsPage() {
  const shop = useShop();
  const { me, request } = shop;
  const [locations, setLocations] = useState<Location[]>([]);
  const [branch, setBranch] = useState("");
  const [status, setStatus] = useState("");
  const [pageNo, setPageNo] = useState(1);
  const [pageSize, setPageSize] = usePageSize("stock-counts", 50);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [page, setPage] = useState<Page<StockCount> | null>(null);
  const [starting, setStarting] = useState(false);
  const canView = can(me, "inventory.view");
  const canEdit = can(me, "inventory.count");

  useEffect(() => {
    if (!me || !canView) return;
    request<Location[]>("GET", "branches").then(({ data }) =>
      setLocations((data ?? []).filter((l) => l.is_active)),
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
    source.current = `inventory/counts?${p}`;
    request<Page<StockCount>>("GET", source.current).then(({ data }) => {
      if (live)
        setPage(data ?? { items: [], total: 0, page: 1, page_size: pageSize });
    });
    return () => {
      live = false;
    };
  }, [me, canView, request, branch, status, pageNo, pageSize]);

  const rows = page?.items ?? [];

  return (
    <ShopShell
      shop={shop}
      active="/inventory/counts"
      title="Stock counts"
      subtitle="Count what's on the shelf, check the differences, then apply them to stock."
      breadcrumb={["Inventory", "Stock counts"]}
      actions={
        canEdit && (
          <button onClick={() => setStarting(true)} className={PRIMARY}>
            <Icon name="plus" className="h-4 w-4" />
            New count
          </button>
        )
      }
    >
      {me && !canView ? (
        <NoAccess what="stock counts" />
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
              {Object.entries(COUNT_STATUS).map(([key, [label]]) => (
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
                  <th className="px-6 py-3">Count</th>
                  <th className="px-4 py-3">Location</th>
                  <th className="px-4 py-3 text-right">Counted</th>
                  <th className="px-4 py-3 text-right">Difference</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-6 py-3">Started</th>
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
                      <p className="font-semibold text-navy">No counts yet</p>
                      <p className="mt-1 text-sm text-muted">
                        Count one category a week, or the whole store at once.
                      </p>
                    </td>
                  </tr>
                )}
                {rows.map((c) => {
                  const diff = Number(c.units_difference ?? 0);
                  return (
                    <tr key={c.id} className="hover:bg-slate-50/60">
                      <td className="px-6 py-3">
                        <Link
                          href={`/inventory/counts/${c.id}`}
                          className="font-semibold text-navy hover:text-accent"
                        >
                          {c.number} · {c.name}
                        </Link>
                      </td>
                      <td className="px-4 py-3 text-navy">{c.branch_name}</td>
                      <td className="px-4 py-3 text-right tabular-nums">
                        {c.counted_items} of {c.items}
                      </td>
                      <td
                        className={`px-4 py-3 text-right tabular-nums ${diff < 0 ? "text-rose-600" : diff > 0 ? "text-teal" : "text-muted"}`}
                      >
                        {c.units_difference === null
                          ? "—"
                          : `${diff > 0 ? "+" : ""}${qty(diff)}`}
                        {c.value_difference !== null &&
                          Number(c.value_difference) !== 0 && (
                            <span className="ml-1 text-xs">
                              ({money(c.value_difference)})
                            </span>
                          )}
                      </td>
                      <td className="px-4 py-3">
                        <Badge status={COUNT_STATUS[c.status]} />
                      </td>
                      <td className="px-6 py-3 text-muted">
                        {when(c.created_at)}
                        {c.created_by && ` · ${c.created_by}`}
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
                name: "stock-counts",
                columns: COLUMNS,
                rows: () => allShopRows<StockCount>(request, source.current),
              }}
            />
          )}
        </Card>
      )}
      {starting && (
        <NewCount
          shop={shop}
          locations={locations}
          startBranch={branch}
          onClose={() => setStarting(false)}
        />
      )}
    </ShopShell>
  );
}

function NewCount({
  shop,
  locations,
  startBranch,
  onClose,
}: {
  shop: Shop;
  locations: Location[];
  startBranch: string;
  onClose: () => void;
}) {
  const { request, me } = shop;
  const router = useRouter();
  const [branch, setBranch] = useState(startBranch || locations[0]?.id || "");
  const [kind, setKind] = useState("category");
  const [categories, setCategories] = useState<Category[]>([]);
  const [category, setCategory] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!can(me, "products.view")) return;
    request<Category[]>("GET", "categories").then(({ data }) => {
      setCategories(data ?? []);
      setCategory((c) => c || data?.[0]?.id || "");
    });
  }, [me, request]);

  async function start() {
    setBusy(true);
    setError(null);
    const { data, error: problem } = await request<StockCount>(
      "POST",
      "inventory/counts",
      {
        branch_id: branch,
        name: name.trim() || null,
        full: kind === "full",
        category_id: kind === "category" ? category || null : null,
      },
    );
    setBusy(false);
    if (problem || !data) {
      setError(problem ?? "Something went wrong.");
      return;
    }
    // On a phone the camera is what you came for.
    const phone = window.matchMedia("(pointer: coarse)").matches;
    router.push(`/inventory/counts/${data.id}${phone ? "/scan" : ""}`);
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <div className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-2xl">
        <h2 className="text-lg font-bold text-navy">New stock count</h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        {locations.length > 1 && (
          <SelectInput
            label="Location"
            value={branch}
            onChange={(e) => setBranch(e.target.value)}
            options={locations.map((l) => [l.id, l.name])}
          />
        )}
        <SelectInput
          label="What to count"
          value={kind}
          onChange={(e) => setKind(e.target.value)}
          options={[
            ["category", "One category"],
            ["full", "Everything (full count)"],
            ["scan", "Only what I scan"],
          ]}
          hint={
            kind === "scan"
              ? "Start empty and scan items as you count them."
              : kind === "full"
                ? "Every item that tracks stock is on the list."
                : "Every item in the category (and its sub-categories)."
          }
        />
        {kind === "category" && (
          <SelectInput
            label="Category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            options={categories.map((c) => [c.id, c.name])}
          />
        )}
        <TextInput
          label="Name (optional)"
          value={name}
          maxLength={120}
          onChange={(e) => setName(e.target.value)}
          placeholder="e.g. Monday disposables"
        />
        <div className="flex justify-end gap-3 pt-2">
          <button onClick={onClose} className={SECONDARY}>
            Cancel
          </button>
          <button
            onClick={start}
            disabled={busy || !branch || (kind === "category" && !category)}
            className={PRIMARY}
          >
            {busy ? "Starting…" : "Start count"}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
