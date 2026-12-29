"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { NoAccess } from "@/components/no-access";
import { PackSelect } from "@/components/pack-editor";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import {
  CELL_INPUT,
  FILTER,
  HEAD,
  PRIMARY,
  SECONDARY,
  TH,
} from "@/components/stock-docs";
import {
  boxes,
  itemName,
  money,
  qty,
  type Location,
  type Pack,
} from "@/lib/catalog";
import type { Forecast, PurchaseOrder, Supplier } from "@/lib/stock-docs";

/** Quantity and cost are of what it is bought in: one, or a pack. */
type Line = Forecast & {
  picked: boolean;
  pack: Pack | null;
  quantity: string;
  supplier: string;
};

const LOOK: [number, string][] = [
  [7, "Sales of the last 7 days"],
  [14, "Sales of the last 14 days"],
  [30, "Sales of the last 30 days"],
  [60, "Sales of the last 60 days"],
  [90, "Sales of the last 90 days"],
];
const COVER: [number, string][] = [
  [7, "Enough for 1 week"],
  [14, "Enough for 2 weeks"],
  [21, "Enough for 3 weeks"],
  [30, "Enough for 1 month"],
  [60, "Enough for 2 months"],
];
/** The most lines a purchase order takes. */
const MOST_LINES = 500;

/** Whole packs, enough for what is needed. */
function inPack(need: number, pack: Pack | null): string {
  return String(pack ? Math.ceil(need / pack.units) : need);
}

function lineOf(f: Forecast): Line {
  const need = Number(f.suggested);
  // By the carton when at least one is needed; otherwise singles.
  const pack =
    boxes(f.packs)
      .filter((p) => p.units <= need)
      .sort((a, b) => a.units - b.units)[0] ?? null;
  return {
    ...f,
    picked: true,
    pack,
    quantity: inPack(need, pack),
    supplier: f.supplier_id ?? "",
  };
}

const each = (l: Line) => Number(l.unit_cost ?? 0) * (l.pack?.units ?? 1);

/** 5 days, 1.5 days, none. */
function Lasts({ line, cover }: { line: Line; cover: number }) {
  if (line.days_left === null)
    return <span className="text-muted">None sold</span>;
  const days = Number(line.days_left);
  const tone =
    days < 3 ? "text-rose-600" : days < cover ? "text-amber-700" : "text-navy";
  return (
    <span className={`font-semibold ${tone}`}>
      {Number(line.on_hand) <= 0
        ? "Out now"
        : days < 1
          ? "Under a day"
          : `${Math.floor(days)} ${Math.floor(days) === 1 ? "day" : "days"}`}
    </span>
  );
}

/** How fast it sells, in words a person counts in. */
function speed(perDay: number): string {
  if (perDay >= 1) return `${qty(perDay.toFixed(1))} a day`;
  if (perDay * 7 >= 1) return `${qty((perDay * 7).toFixed(1))} a week`;
  return `${qty((perDay * 30).toFixed(1))} a month`;
}

export default function RestockPage() {
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const [locations, setLocations] = useState<Location[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [branch, setBranch] = useState("");
  const [supplier, setSupplier] = useState("");
  const [days, setDays] = useState(30);
  const [cover, setCover] = useState(14);
  const [lines, setLines] = useState<Line[] | null>(null);
  const [made, setMade] = useState<PurchaseOrder[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canView = can(me, "purchases.view");
  const canOrder = can(me, "purchases.order");

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    Promise.all([
      request<Location[]>("GET", "branches"),
      request<Supplier[]>("GET", "suppliers"),
    ]).then(([l, s]) => {
      if (!live) return;
      const open = (l.data ?? []).filter((x) => x.is_active);
      setLocations(open);
      setSuppliers(s.data ?? []);
      setBranch((b) => b || open[0]?.id || "");
    });
    return () => {
      live = false;
    };
  }, [me, canView, request]);

  const load = useCallback(async () => {
    const query = new URLSearchParams({
      branch_id: branch,
      days: String(days),
      cover: String(cover),
      ...(supplier ? { supplier_id: supplier } : {}),
    });
    return request<Forecast[]>("GET", `purchase-orders/forecast?${query}`);
  }, [request, branch, supplier, days, cover]);

  useEffect(() => {
    if (!branch) return;
    let live = true;
    load().then(({ data, error: problem }) => {
      if (!live) return;
      setLines((data ?? []).map(lineOf));
      setError(problem);
    });
    return () => {
      live = false;
    };
  }, [branch, load]);

  function change(id: string, part: Partial<Line>) {
    setLines(
      (c) => c?.map((l) => (l.variant_id === id ? { ...l, ...part } : l)) ?? c,
    );
  }

  // A supplier that is closed now can't get an order.
  const rows = (lines ?? []).map((l) =>
    suppliers.some((s) => s.id === l.supplier) ? l : { ...l, supplier: "" },
  );
  const picked = rows.filter((l) => l.picked && Number(l.quantity) > 0);
  const homeless = picked.filter((l) => !l.supplier).length;
  const total = picked.reduce(
    (sum, l) => sum + Number(l.quantity) * each(l),
    0,
  );
  const orders = new Set(picked.map((l) => l.supplier)).size;

  /** One draft for each supplier; what is on a draft is not listed any more. */
  async function make() {
    setBusy(true);
    setError(null);
    const done: PurchaseOrder[] = [];
    let problem: string | null = null;
    for (const id of new Set(picked.map((l) => l.supplier))) {
      const mine = picked.filter((l) => l.supplier === id);
      for (let i = 0; i < mine.length && !problem; i += MOST_LINES) {
        const result = await request<PurchaseOrder>("POST", "purchase-orders", {
          supplier_id: id,
          branch_id: branch,
          lines: mine.slice(i, i + MOST_LINES).map((l) => ({
            variant_id: l.variant_id,
            quantity: String(
              Math.round(Number(l.quantity) * (l.pack?.units ?? 1) * 1000) /
                1000,
            ),
            ...(l.pack
              ? {
                  pack: {
                    name: l.pack.name ?? "Pack",
                    units: l.pack.units,
                    cost: each(l).toFixed(2),
                  },
                }
              : { unit_cost: l.unit_cost ?? "0" }),
          })),
        });
        if (result.data) done.push(result.data);
        else problem = result.error ?? "Couldn't make the order.";
      }
      if (problem) break;
    }
    setMade(done);
    if (done.length) {
      feedback.toast(
        `${done.length} draft ${done.length === 1 ? "order" : "orders"} made`,
      );
      const { data } = await load();
      const left = new Set(
        rows.filter((l) => !l.picked).map((l) => l.variant_id),
      );
      setLines(
        (data ?? []).map((f) => ({
          ...lineOf(f),
          picked: !left.has(f.variant_id),
        })),
      );
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
    setError(problem);
    setBusy(false);
  }

  return (
    <ShopShell
      shop={shop}
      active="/purchases/restock"
      title="What to order"
      subtitle="Worked out from how fast each item sells. What runs out first is at the top."
      breadcrumb={["Purchasing", "What to order"]}
      actions={
        <Link href="/purchases" className={SECONDARY}>
          Purchase orders
        </Link>
      }
    >
      {me && !canView ? (
        <NoAccess what="purchase orders" />
      ) : (
        <div className="space-y-4">
          {made.length > 0 && (
            <div className="rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
              Draft {made.length === 1 ? "order" : "orders"} made:{" "}
              {made.map((o, i) => (
                <span key={o.id}>
                  {i > 0 && ", "}
                  <Link
                    href={`/purchases/${o.id}`}
                    className="font-semibold underline"
                  >
                    {o.number} ({o.supplier_name})
                  </Link>
                </span>
              ))}
              . Check {made.length === 1 ? "it" : "them"}, then mark as ordered.
            </div>
          )}
          {error && (
            <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
              {error}
            </p>
          )}
          <Card flush>
            <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-6 py-4">
              {locations.length > 1 && (
                <select
                  aria-label="Location"
                  value={branch}
                  onChange={(e) => {
                    setLines(null);
                    setMade([]);
                    setBranch(e.target.value);
                  }}
                  className={FILTER}
                >
                  {locations.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name}
                    </option>
                  ))}
                </select>
              )}
              <select
                aria-label="Sales to look at"
                value={days}
                onChange={(e) => {
                  setLines(null);
                  setDays(Number(e.target.value));
                }}
                className={FILTER}
              >
                {LOOK.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
              <select
                aria-label="How long it must last"
                value={cover}
                onChange={(e) => {
                  setLines(null);
                  setCover(Number(e.target.value));
                }}
                className={FILTER}
              >
                {COVER.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
              {suppliers.length > 1 && (
                <select
                  aria-label="Supplier"
                  value={supplier}
                  onChange={(e) => {
                    setLines(null);
                    setSupplier(e.target.value);
                  }}
                  className={`${FILTER} max-w-56`}
                >
                  <option value="">All suppliers</option>
                  {suppliers.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              )}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[980px] text-left text-sm">
                <thead className={HEAD}>
                  <tr>
                    <th className="w-10 py-2.5 pl-6">
                      <input
                        type="checkbox"
                        aria-label="Order all of them"
                        checked={rows.length > 0 && rows.every((l) => l.picked)}
                        onChange={(e) =>
                          setLines(
                            rows.map((l) => ({
                              ...l,
                              picked: e.target.checked,
                            })),
                          )
                        }
                        className="h-4 w-4 accent-accent"
                      />
                    </th>
                    <th className={TH}>Item</th>
                    <th className={`${TH} text-right`}>In stock</th>
                    <th className={`${TH} text-right`}>Sold</th>
                    <th className={TH}>Lasts</th>
                    <th className={`${TH} w-36 text-right`}>Order</th>
                    <th className={`${TH} w-52`}>Supplier</th>
                    <th className={`${TH} pr-6 text-right`}>Cost</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {!lines && (
                    <tr>
                      <td colSpan={8} className="px-6 py-3">
                        <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  )}
                  {lines?.length === 0 && (
                    <tr>
                      <td colSpan={8} className="px-6 py-14 text-center">
                        <p className="font-semibold text-navy">
                          Nothing to order
                        </p>
                        <p className="mt-1 text-sm text-muted">
                          What you have, with what is on order, lasts long
                          enough. New here? This list fills in as you sell.
                        </p>
                      </td>
                    </tr>
                  )}
                  {rows.map((l) => {
                    const name = itemName(l.product_name, l.variant_name);
                    return (
                      <tr
                        key={l.variant_id}
                        className={l.picked ? "" : "opacity-60"}
                      >
                        <td className="py-2.5 pl-6">
                          <input
                            type="checkbox"
                            aria-label={`Order ${name}`}
                            checked={l.picked}
                            onChange={(e) =>
                              change(l.variant_id, { picked: e.target.checked })
                            }
                            className="h-4 w-4 accent-accent"
                          />
                        </td>
                        <td className="px-4 py-2.5">
                          <p className="font-semibold text-navy">{name}</p>
                          <p className="text-xs text-muted">
                            {l.supplier_code ?? l.sku ?? ""}
                          </p>
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-navy">
                          {qty(l.on_hand)}
                          {Number(l.on_order) > 0 && (
                            <p className="text-xs text-muted">
                              +{qty(l.on_order)} on order
                            </p>
                          )}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-navy">
                          {qty(l.sold)}
                          {Number(l.per_day) > 0 && (
                            <p className="text-xs text-muted">
                              {speed(Number(l.per_day))}
                            </p>
                          )}
                        </td>
                        <td className="px-4 py-2.5">
                          <Lasts line={l} cover={cover} />
                          {l.low && (
                            <p className="text-xs text-muted">Low stock</p>
                          )}
                        </td>
                        <td className="px-4 py-2.5">
                          <input
                            type="number"
                            min="0"
                            step={l.pack ? "1" : "any"}
                            aria-label={`How many ${name}`}
                            value={l.quantity}
                            onChange={(e) =>
                              change(l.variant_id, { quantity: e.target.value })
                            }
                            className={CELL_INPUT}
                          />
                          {boxes(l.packs).length > 0 && (
                            <div className="mt-1">
                              <PackSelect
                                label={`What ${name} is bought in`}
                                packs={boxes(l.packs)}
                                units={l.pack?.units ?? 1}
                                onChange={(pack) =>
                                  change(l.variant_id, {
                                    pack,
                                    quantity: inPack(Number(l.suggested), pack),
                                  })
                                }
                              />
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-2.5">
                          <select
                            aria-label={`Supplier of ${name}`}
                            value={l.supplier}
                            onChange={(e) =>
                              change(l.variant_id, { supplier: e.target.value })
                            }
                            className={`h-9 w-full rounded-lg border bg-white px-2 text-sm text-navy outline-none focus:border-accent ${
                              l.picked && !l.supplier
                                ? "border-amber-400"
                                : "border-slate-200"
                            }`}
                          >
                            <option value="">Pick one</option>
                            {suppliers.map((s) => (
                              <option key={s.id} value={s.id}>
                                {s.name}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td className="px-4 py-2.5 pr-6 text-right font-semibold tabular-nums text-navy">
                          {l.unit_cost === null
                            ? "—"
                            : money(Number(l.quantity || 0) * each(l))}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {rows.length > 0 && (
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-6 py-4">
                <div className="text-sm text-navy">
                  <b>{picked.length}</b> of {rows.length}{" "}
                  {rows.length === 1 ? "item" : "items"} · <b>{money(total)}</b>
                  {homeless > 0 && suppliers.length > 0 && (
                    <label className="mt-2 flex flex-wrap items-center gap-2 text-xs text-amber-700">
                      {homeless} without a supplier. Order{" "}
                      {homeless === 1 ? "it" : "them"} from
                      <select
                        value=""
                        onChange={(e) =>
                          setLines(
                            rows.map((l) =>
                              l.picked && !l.supplier
                                ? { ...l, supplier: e.target.value }
                                : l,
                            ),
                          )
                        }
                        className="h-9 rounded-lg border border-amber-400 bg-white px-2 text-sm text-navy outline-none"
                      >
                        <option value="">Pick a supplier</option>
                        {suppliers.map((s) => (
                          <option key={s.id} value={s.id}>
                            {s.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                </div>
                {canOrder &&
                  (suppliers.length ? (
                    <button
                      type="button"
                      onClick={make}
                      disabled={busy || !picked.length || homeless > 0}
                      className={PRIMARY}
                    >
                      {busy
                        ? "Making drafts…"
                        : orders > 1
                          ? `Make ${orders} draft orders`
                          : "Make draft order"}
                    </button>
                  ) : (
                    <Link href="/purchases/suppliers" className={PRIMARY}>
                      Add a supplier
                    </Link>
                  ))}
              </div>
            )}
          </Card>
        </div>
      )}
    </ShopShell>
  );
}
