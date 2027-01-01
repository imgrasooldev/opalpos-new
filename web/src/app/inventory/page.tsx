"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { AdjustStockDialog, type AdjustLine } from "@/components/adjust-stock";
import {
  allShopRows,
  exportOf,
  TablePager,
  usePageSize,
} from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { RowMenu, type RowAction } from "@/components/row-menu";
import { TextInput } from "@/components/form-bits";
import { can, ShopShell, useShop, type Shop } from "@/components/shop-shell";
import {
  isPiece,
  itemName,
  money,
  qty,
  type Category,
  type Location,
  type Page,
  type StockRow,
  type StockSummary,
} from "@/lib/catalog";
import { num, type ExportColumn } from "@/lib/export";

const PANEL = "overflow-hidden rounded-2xl ring-1 ring-slate-100";

const FILTER =
  "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";

export default function StockPage() {
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const [locations, setLocations] = useState<Location[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [branch, setBranch] = useState("");
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("all");
  const [pageNo, setPageNo] = useState(1);
  const [pageSize, setPageSize] = usePageSize("stock", 50);
  const [page, setPage] = useState<Page<StockRow> | null>(null);
  const [summary, setSummary] = useState<StockSummary | null>(null);
  const [adjusting, setAdjusting] = useState<AdjustLine[] | null>(null);
  const [levels, setLevels] = useState<StockRow | null>(null);
  const canView = can(me, "inventory.view");
  const canAdjust = can(me, "inventory.adjust");
  const canLevels = can(me, "inventory.levels");

  // Links from alerts: /inventory?branch=<id>&status=low|out (read once on load).
  useEffect(() => {
    const p = new URLSearchParams(window.location.search);
    const wanted = p.get("status");
    if (wanted && ["low", "out", "in"].includes(wanted)) {
      setStatus(wanted); // eslint-disable-line react-hooks/set-state-in-effect
    }
    const where = p.get("branch");
    if (where) setBranch(where);
  }, []);

  useEffect(() => {
    if (!me || !canView) return;
    Promise.all([
      request<Location[]>("GET", "branches"),
      can(me, "products.view")
        ? request<Category[]>("GET", "categories")
        : Promise.resolve({ data: [] }),
    ]).then(([l, c]) => {
      const open = (l.data ?? []).filter((x) => x.is_active);
      setLocations(open);
      // One store: its own levels (reorder point, shelf) apply, so show it as picked.
      if (open.length === 1) setBranch(open[0].id);
      setCategories((c.data as Category[]) ?? []);
    });
  }, [me, canView, request]);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(typed);
      setPageNo(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [typed]);

  const params = useCallback(() => {
    const p = new URLSearchParams({
      status,
      page: String(pageNo),
      page_size: String(pageSize),
    });
    if (branch) p.set("branch_id", branch);
    if (search.trim()) p.set("search", search.trim());
    if (category) p.set("category_id", category);
    return p.toString();
  }, [branch, search, category, status, pageNo, pageSize]);

  const load = useCallback(async () => {
    const [rows, totals] = await Promise.all([
      request<Page<StockRow>>("GET", `inventory?${params()}`),
      request<StockSummary>(
        "GET",
        `inventory/summary${branch ? `?branch_id=${branch}` : ""}`,
      ),
    ]);
    setPage(rows.data ?? { items: [], total: 0, page: 1, page_size: pageSize });
    setSummary(totals.data);
  }, [request, params, branch, pageSize]);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    Promise.all([
      request<Page<StockRow>>("GET", `inventory?${params()}`),
      request<StockSummary>(
        "GET",
        `inventory/summary${branch ? `?branch_id=${branch}` : ""}`,
      ),
    ]).then(([rows, totals]) => {
      if (!live) return;
      setPage(
        rows.data ?? { items: [], total: 0, page: 1, page_size: pageSize },
      );
      setSummary(totals.data);
    });
    return () => {
      live = false;
    };
  }, [me, canView, request, params, branch, pageSize]);

  const rows = page?.items ?? [];
  const perLocation = !branch && locations.length > 1 && locations.length <= 4;
  const showCost = summary?.value_at_cost !== null && summary !== null;
  const columns: ExportColumn<StockRow>[] = [
    ["Product", (r) => r.product_name],
    ["Variant", (r) => r.variant_name],
    ["SKU", (r) => r.sku],
    ["Barcode", (r) => r.barcode],
    ["Category", (r) => r.category],
    ...(branch
      ? []
      : locations.map((l): ExportColumn<StockRow> => [
          `Stock: ${l.name}`,
          (r) => num(r.by_location[l.id] ?? 0),
        ])),
    ["On hand", (r) => num(r.on_hand)],
    ["Unit", (r) => r.unit],
    ["Incoming", (r) => num(r.incoming)],
    ["Alert at", (r) => num(r.reorder_point)],
    ["Price", (r) => num(r.price)],
    ...(branch
      ? ([["Shelf", (r) => r.bin_location]] as ExportColumn<StockRow>[])
      : []),
    ...(showCost
      ? ([
          ["Cost", (r) => num(r.cost)],
          ["Value", (r) => num(r.value)],
        ] as ExportColumn<StockRow>[])
      : []),
  ];

  function lineFor(row: StockRow): AdjustLine {
    const where = branch || locations[0]?.id || "";
    return {
      variant_id: row.variant_id,
      name: itemName(row.product_name, row.variant_name),
      on_hand: Number(row.by_location[where] ?? 0),
      decimals: false,
      quantity: "",
    };
  }

  function actionsFor(row: StockRow): RowAction[] {
    return [
      ...(canAdjust
        ? [
            {
              label: "Adjust stock",
              icon: "plus" as const,
              onPick: () => setAdjusting([lineFor(row)]),
            },
          ]
        : []),
      // Levels belong to one location: pick it in the filter first.
      ...(canLevels && branch
        ? [
            {
              label: "Alert levels",
              icon: "sliders" as const,
              onPick: () => setLevels(row),
            },
          ]
        : []),
      {
        label: "History",
        icon: "history",
        href: `/inventory/history?variant_id=${row.variant_id}`,
      },
    ];
  }

  return (
    <ShopShell
      shop={shop}
      active="/inventory"
      title="Stock"
      subtitle="What you have on hand, what is running low and what it is worth."
      breadcrumb={["Inventory", "Stock"]}
      actions={
        canAdjust && (
          <button
            onClick={() => setAdjusting([])}
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90"
          >
            <Icon name="plus" className="h-4 w-4" />
            Adjust stock
          </button>
        )
      }
    >
      {me && !canView ? (
        <NoAccess what="stock" />
      ) : (
        <div className="space-y-5">
          {/* The gaps show the line color: one card, split by thin lines. */}
          <div className={`${PANEL} grid grid-cols-2 gap-px bg-slate-100 xl:grid-cols-4`}>
            <Tile
              label="Items tracked"
              value={summary ? summary.tracked.toLocaleString("en-US") : "…"}
              hint={summary ? `${qty(summary.units)} units on hand` : ""}
            />
            <Tile
              label="Low stock"
              value={summary ? String(summary.low_stock) : "…"}
              title="At or below their alert"
              tone={summary && summary.low_stock > 0 ? "amber" : undefined}
              onClick={() => {
                setStatus("low");
                setPageNo(1);
              }}
            />
            <Tile
              label="Out of stock"
              value={summary ? String(summary.out_of_stock) : "…"}
              title="Zero or less"
              tone={summary && summary.out_of_stock > 0 ? "rose" : undefined}
              onClick={() => {
                setStatus("out");
                setPageNo(1);
              }}
            />
            <Tile
              label={showCost ? "Stock value at cost" : "Stock value at retail"}
              value={
                summary
                  ? money(
                      showCost ? summary.value_at_cost : summary.value_at_price,
                    )
                  : "…"
              }
              hint={
                summary && showCost
                  ? `${money(summary.value_at_price)} at retail`
                  : ""
              }
            />
          </div>

          <section className={`${PANEL} bg-white [--field:var(--card)]`}>
            <div className="flex flex-wrap items-center gap-3 px-5 py-4">
              <label className="relative min-w-[220px] flex-1">
                <Icon
                  name="search"
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                />
                <input
                  value={typed}
                  onChange={(e) => setTyped(e.target.value)}
                  placeholder="Search by name, SKU or barcode"
                  aria-label="Search stock"
                  className={`${FILTER} w-full pl-9`}
                />
              </label>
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
              {categories.length > 0 && (
                <select
                  aria-label="Category"
                  value={category}
                  onChange={(e) => {
                    setCategory(e.target.value);
                    setPageNo(1);
                  }}
                  className={FILTER}
                >
                  <option value="">All categories</option>
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              )}
              <select
                aria-label="Stock status"
                value={status}
                onChange={(e) => {
                  setStatus(e.target.value);
                  setPageNo(1);
                }}
                className={FILTER}
              >
                <option value="all">Any stock</option>
                <option value="in">In stock</option>
                <option value="low">Low stock</option>
                <option value="out">Out of stock</option>
              </select>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[980px] text-left text-sm">
                <thead className="border-b border-slate-100 text-xs text-slate-400 [&_th]:font-medium">
                  <tr>
                    <th className="px-6 py-3">Item</th>
                    <th className="px-4 py-3">Actions</th>
                    <th className="px-4 py-3">Category</th>
                    <th className="px-4 py-3">Status</th>
                    {perLocation &&
                      locations.map((l) => (
                        <th key={l.id} className="px-4 py-3 text-right">
                          {l.name}
                        </th>
                      ))}
                    <th className="px-4 py-3 text-right">
                      {perLocation ? "Total" : "On hand"}
                    </th>
                    <th
                      className="px-4 py-3 text-right"
                      title="On open purchase orders or transfers on the way"
                    >
                      Incoming
                    </th>
                    <th className="px-4 py-3 text-right">Alert at</th>
                    {branch && <th className="px-4 py-3">Shelf</th>}
                    {showCost && <th className="px-4 py-3 text-right">Cost</th>}
                    {showCost && (
                      <th className="px-4 py-3 text-right">Value</th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {!page && (
                    <tr>
                      <td colSpan={10} className="px-6 py-3">
                        <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  )}
                  {page && rows.length === 0 && (
                    <tr>
                      <td colSpan={10} className="px-6 py-14 text-center">
                        <p className="font-semibold text-navy">No items here</p>
                        <p className="mt-1 text-sm text-muted">
                          Items that track stock show up here.{" "}
                          {can(me, "products.add") && (
                            <Link
                              href="/items/new"
                              className="font-semibold text-accent"
                            >
                              Add an item
                            </Link>
                          )}
                        </p>
                      </td>
                    </tr>
                  )}
                  {rows.map((row) => {
                    const onHand = Number(row.on_hand);
                    return (
                      <tr key={row.variant_id}>
                        <td className="px-6 py-3">
                          <Link
                            href={`/items/${row.product_id}`}
                            className="font-semibold text-navy hover:text-accent"
                          >
                            {row.product_name}
                          </Link>
                          <p className="text-xs text-muted">
                            {[row.variant_name, row.sku && `SKU ${row.sku}`]
                              .filter(Boolean)
                              .join(" · ")}
                          </p>
                        </td>
                        <td className="px-4 py-3">
                          <RowMenu
                            label={`Actions for ${itemName(row.product_name, row.variant_name)}`}
                            actions={actionsFor(row)}
                          />
                        </td>
                        <td className="px-4 py-3 text-slate-600">
                          {row.category ?? "–"}
                        </td>
                        <td className="px-4 py-3">
                          <StockPill onHand={onHand} low={row.low} />
                        </td>
                        {perLocation &&
                          locations.map((l) => (
                            <td
                              key={l.id}
                              className="px-4 py-3 text-right tabular-nums text-muted"
                            >
                              {qty(row.by_location[l.id] ?? 0)}
                            </td>
                          ))}
                        <td
                          className="px-4 py-3 text-right font-semibold tabular-nums text-navy"
                        >
                          {qty(onHand)}
                          {row.unit && !isPiece(row.unit) && (
                            <span className="ml-1 text-xs font-normal text-muted">
                              {row.unit}
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums">
                          {Number(row.incoming ?? 0) > 0 ? (
                            qty(row.incoming)
                          ) : (
                            <span className="text-slate-300">–</span>
                          )}
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums text-muted">
                          {qty(row.reorder_point)}
                          {row.restock_to && (
                            <p className="text-xs">
                              up to {qty(row.restock_to)}
                            </p>
                          )}
                        </td>
                        {branch && (
                          <td className="whitespace-nowrap px-4 py-3 text-muted">
                            {row.bin_location ?? "–"}
                          </td>
                        )}
                        {showCost && (
                          <td className="px-4 py-3 text-right tabular-nums">
                            {money(row.cost)}
                          </td>
                        )}
                        {showCost && (
                          <td className="px-4 py-3 text-right tabular-nums">
                            {money(onHand === 0 && row.cost !== null ? 0 : row.value)}
                          </td>
                        )}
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
                exportAs={exportOf("stock", columns, () =>
                  allShopRows<StockRow>(request, `inventory?${params()}`),
                )}
              />
            )}
          </section>
        </div>
      )}

      {adjusting && (
        <AdjustStockDialog
          shop={shop}
          locations={locations}
          startLocation={branch}
          startLines={adjusting}
          onClose={() => setAdjusting(null)}
          onDone={async () => {
            setAdjusting(null);
            feedback.toast("Stock updated");
            await load();
          }}
        />
      )}
      {levels && (
        <LevelsDialog
          shop={shop}
          row={levels}
          branchName={locations.find((l) => l.id === branch)?.name ?? ""}
          branchId={branch}
          onClose={() => setLevels(null)}
          onDone={async () => {
            setLevels(null);
            feedback.toast("Levels saved");
            await load();
          }}
        />
      )}
    </ShopShell>
  );
}

/** One location's own reorder point, order-up-to level and shelf spot for an item. */
function LevelsDialog({
  shop,
  row,
  branchId,
  branchName,
  onClose,
  onDone,
}: {
  shop: Shop;
  row: StockRow;
  branchId: string;
  branchName: string;
  onClose: () => void;
  onDone: () => Promise<void>;
}) {
  const [point, setPoint] = useState(
    row.location_reorder_point
      ? String(Number(row.location_reorder_point))
      : "",
  );
  const [upTo, setUpTo] = useState(
    row.restock_to ? String(Number(row.restock_to)) : "",
  );
  const [spot, setSpot] = useState(row.bin_location ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setBusy(true);
    setError(null);
    const { error: problem } = await shop.request("PUT", "inventory/reorder", {
      branch_id: branchId,
      lines: [
        {
          variant_id: row.variant_id,
          reorder_point: point.trim() || null,
          restock_to: upTo.trim() || null,
          bin_location: spot.trim() || null,
        },
      ],
    });
    setBusy(false);
    if (problem) {
      setError(problem);
      return;
    }
    await onDone();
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
      <form
        onSubmit={(e) => {
          e.preventDefault();
          save();
        }}
        className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-2xl"
      >
        <div>
          <h2 className="text-lg font-bold text-navy">
            {itemName(row.product_name, row.variant_name)}
          </h2>
          <p className="text-sm text-muted">Levels at {branchName}</p>
        </div>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextInput
            label="Low stock alert at"
            type="number"
            min="0"
            value={point}
            onChange={(e) => setPoint(e.target.value)}
            placeholder={
              row.location_reorder_point === null && row.reorder_point
                ? `Item: ${qty(row.reorder_point)}`
                : "None"
            }
            hint="Empty = the item's own alert."
          />
          <TextInput
            label="Order up to"
            type="number"
            min="0"
            value={upTo}
            onChange={(e) => setUpTo(e.target.value)}
            placeholder="e.g. 24"
            hint="Purchase orders suggest enough to reach this."
          />
        </div>
        <TextInput
          label="Shelf / bin"
          value={spot}
          maxLength={60}
          onChange={(e) => setSpot(e.target.value)}
          placeholder="e.g. Rack 2 / Row 1 / Pos 3"
        />
        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy}
            className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
          >
            {busy ? "Saving…" : "Save"}
          </button>
        </div>
      </form>
    </div>,
    document.body,
  );
}

function StockPill({ onHand, low }: { onHand: number; low: boolean }) {
  const [text, tone] =
    onHand <= 0
      ? ["Out", "bg-rose-50 text-rose-600"]
      : low
        ? ["Low", "bg-amber-50 text-amber-700"]
        : ["In stock", "bg-emerald-50 text-emerald-700"];
  return (
    <span
      className={`inline-block whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${tone}`}
    >
      {text}
    </span>
  );
}

function Tile({
  label,
  value,
  hint,
  title,
  tone,
  onClick,
}: {
  label: string;
  value: string;
  hint?: string;
  title?: string;
  tone?: "amber" | "rose";
  onClick?: () => void;
}) {
  const color =
    tone === "amber"
      ? "text-amber-600"
      : tone === "rose"
        ? "text-rose-600"
        : "text-navy";
  const body = (
    <>
      <span className="block text-[13px] text-muted">{label}</span>
      <span
        className={`mt-1.5 block text-2xl font-semibold tabular-nums ${color}`}
      >
        {value}
      </span>
      {hint && <span className="mt-1 block text-xs text-slate-400">{hint}</span>}
    </>
  );
  const style = "flex flex-col items-start bg-white px-5 py-5 text-left sm:px-6";
  return onClick ? (
    <button
      type="button"
      title={title}
      onClick={onClick}
      className={`${style} outline-none transition hover:bg-slate-50 focus-visible:bg-slate-50`}
    >
      {body}
    </button>
  ) : (
    <div className={style} title={title}>
      {body}
    </div>
  );
}
