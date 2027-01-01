"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SelectInput } from "@/components/form-bits";
import { blockEnterSubmit } from "@/components/form-validation";
import { NoAccess } from "@/components/no-access";
import { PackSelect } from "@/components/pack-editor";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { boxes, money, qty, type Location, type Product } from "@/lib/catalog";

export default function ItemStockPage() {
  return (
    <Suspense>
      <ItemStock />
    </Suspense>
  );
}

/** Quantity and cost are of what it comes in: one, or a carton of `units`. */
type Line = { quantity: string; cost: string; note: string; units: number };

const CELL =
  "h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/10";

/** How many came in of each variation, at one location. */
function ItemStock() {
  const { id } = useParams<{ id: string }>();
  const shop = useShop();
  const { me, request } = shop;
  const router = useRouter();
  const feedback = useFeedback();
  const [product, setProduct] = useState<Product | null>(null);
  const [locations, setLocations] = useState<Location[]>([]);
  const [decimals, setDecimals] = useState(false);
  const [branch, setBranch] = useState("");
  const [lines, setLines] = useState<Record<string, Line>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const allowed = can(me, "inventory.adjust");
  const seesCost = can(me, "products.edit");

  useEffect(() => {
    if (!me || !can(me, "inventory.adjust")) return;
    let live = true;
    Promise.all([
      request<Product>("GET", `products/${id}`),
      request<Location[]>("GET", "branches"),
      request<{ id: string; allow_decimal: boolean }[]>("GET", "units"),
    ]).then(([p, l, u]) => {
      if (!live) return;
      if (!p.data) {
        setError(p.error ?? "This item doesn't exist anymore.");
        return;
      }
      const item = p.data;
      const places = (l.data ?? []).filter(
        (x) =>
          x.is_active && (item.all_locations || item.branch_ids.includes(x.id)),
      );
      setProduct(item);
      setLocations(places);
      setBranch(places[0]?.id ?? "");
      setDecimals(
        Boolean(u.data?.find((x) => x.id === item.unit_id)?.allow_decimal),
      );
      setLines(startLines(item));
    });
    return () => {
      live = false;
    };
  }, [me, id, request]);

  const change = (key: string, part: Partial<Line>) =>
    setLines((all) => ({ ...all, [key]: { ...all[key], ...part } }));

  const variants = product?.variants.filter((v) => v.is_active) ?? [];
  const packed = variants.some((v) => boxes(v.packs).length > 0);
  const total = variants.reduce((sum, v) => {
    const line = lines[v.id];
    return sum + Number(line?.quantity || 0) * Number(line?.cost || 0);
  }, 0);

  async function save() {
    setError(null);
    const ready = variants.filter((v) => Number(lines[v.id].quantity) > 0);
    if (!ready.length) {
      setError("Enter a quantity for at least one row.");
      return;
    }
    setBusy(true);
    const { error: problem } = await request("POST", "inventory/adjust", {
      branch_id: branch,
      reason: "received",
      lines: ready.map((v) => {
        const line = lines[v.id];
        return {
          variant_id: v.id,
          quantity:
            line.units > 1
              ? String(Number(line.quantity) * line.units)
              : line.quantity.trim(),
          note: line.note.trim() || null,
          ...(seesCost &&
          line.cost.trim() &&
          (Number(line.cost) / line.units).toFixed(4) !==
            Number(v.cost ?? NaN).toFixed(4)
            ? { unit_cost: (Number(line.cost) / line.units).toFixed(4) }
            : {}),
        };
      }),
    });
    if (problem) {
      setBusy(false);
      setError(problem);
      return;
    }
    const place = locations.find((l) => l.id === branch)?.name;
    feedback.toast(`Stock added${place ? ` at ${place}` : ""}`);
    // With more than one location, the next one may be waiting.
    if (locations.length > 1) {
      const { data } = await request<Product>("GET", `products/${id}`);
      setBusy(false);
      if (data) {
        setProduct(data);
        setLines(startLines(data));
      }
      return;
    }
    router.push(`/items/${id}`);
  }

  return (
    <ShopShell
      shop={shop}
      active="/items"
      title="Add stock"
      subtitle={product?.name ?? ""}
      breadcrumb={["Products", "All products", "Stock"]}
      actions={
        <Link
          href={`/items/${id}`}
          className="h-10 rounded-xl bg-white px-4 py-2.5 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
        >
          Back to product
        </Link>
      }
    >
      {me && !allowed ? (
        <NoAccess what="stock" />
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            save();
          }}
          onKeyDown={blockEnterSubmit}
          className="space-y-6"
        >
          {error && (
            <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm font-medium text-rose-600">
              {error}
            </p>
          )}
          {!product ? (
            !error && (
              <div className="h-48 animate-pulse rounded-2xl bg-white" />
            )
          ) : !product.track_stock ? (
            <Card>
              <p className="text-sm text-navy">
                This product doesn&apos;t track stock. Turn on Track stock on
                its page first.
              </p>
            </Card>
          ) : (
            <Card
              title={locations.find((l) => l.id === branch)?.name ?? "Stock"}
              subtitle="Added to what is on hand. Date and who did it are kept in the stock history."
            >
              {locations.length > 1 && (
                <div className="mb-5 max-w-xs">
                  <SelectInput
                    label="Location"
                    value={branch}
                    onChange={(e) => setBranch(e.target.value)}
                    options={locations.map((l) => [l.id, l.name])}
                  />
                </div>
              )}
              <div className="-mx-6 overflow-x-auto">
                <table className="w-full min-w-[820px] text-left text-sm">
                  <thead className="border-y border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                    <tr>
                      <th className="px-6 py-2.5">Product</th>
                      <th className="w-24 px-2 py-2.5 text-right">On hand</th>
                      {packed && <th className="w-36 px-2 py-2.5">Comes in</th>}
                      <th className="w-32 px-2 py-2.5">Quantity</th>
                      {seesCost && (
                        <>
                          <th className="w-32 px-2 py-2.5">
                            {packed ? "Cost each $" : "Unit cost $"}
                          </th>
                          <th className="w-28 px-2 py-2.5 text-right">
                            Subtotal
                          </th>
                        </>
                      )}
                      <th className="px-6 py-2.5">Note</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {variants.map((v) => {
                      const line = lines[v.id];
                      const name = v.name || product.name;
                      return (
                        <tr key={v.id}>
                          <td className="px-6 py-2 font-semibold text-navy">
                            {name}
                          </td>
                          <td className="px-2 py-2 text-right tabular-nums text-muted">
                            {qty(v.stock[branch] ?? "0")}
                          </td>
                          {packed && (
                            <td className="px-2 py-2">
                              <PackSelect
                                label={`What ${name} comes in`}
                                packs={boxes(v.packs)}
                                units={line.units}
                                onChange={(pack) => {
                                  const units = pack?.units ?? 1;
                                  change(v.id, {
                                    units,
                                    cost: line.cost.trim()
                                      ? (
                                          (Number(line.cost) / line.units) *
                                          units
                                        ).toFixed(2)
                                      : "",
                                  });
                                }}
                              />
                            </td>
                          )}
                          <td className="px-2 py-2">
                            <input
                              type="number"
                              aria-label={`Quantity of ${name}`}
                              min="0"
                              max="10000000"
                              step={decimals ? "0.001" : "1"}
                              placeholder="0"
                              value={line.quantity}
                              onChange={(e) =>
                                change(v.id, { quantity: e.target.value })
                              }
                              className={CELL}
                            />
                            {line.units > 1 && Number(line.quantity) > 0 && (
                              <span className="mt-1 block text-[11px] text-muted">
                                = {qty(Number(line.quantity) * line.units)}{" "}
                                singles
                              </span>
                            )}
                          </td>
                          {seesCost && (
                            <>
                              <td className="px-2 py-2">
                                <input
                                  type="number"
                                  aria-label={`Unit cost of ${name}`}
                                  min="0"
                                  max="1000000"
                                  step="0.01"
                                  placeholder="0.00"
                                  value={line.cost}
                                  onChange={(e) =>
                                    change(v.id, { cost: e.target.value })
                                  }
                                  className={CELL}
                                />
                              </td>
                              <td className="px-2 py-2 text-right tabular-nums text-navy">
                                {money(
                                  Number(line.quantity || 0) *
                                    Number(line.cost || 0),
                                )}
                              </td>
                            </>
                          )}
                          <td className="px-6 py-2">
                            <input
                              aria-label={`Note for ${name}`}
                              maxLength={255}
                              placeholder="Optional"
                              value={line.note}
                              onChange={(e) =>
                                change(v.id, { note: e.target.value })
                              }
                              className={CELL}
                            />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm font-semibold text-navy">
                  {seesCost && `Total cost: ${money(total)}`}
                </p>
                <button
                  type="submit"
                  disabled={busy || !branch}
                  className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
                >
                  {busy ? "Saving…" : "Save stock"}
                </button>
              </div>
            </Card>
          )}
        </form>
      )}
    </ShopShell>
  );
}

function startLines(product: Product): Record<string, Line> {
  return Object.fromEntries(
    product.variants.map((v) => [
      v.id,
      { quantity: "", cost: v.cost ?? "", note: "", units: 1 },
    ]),
  );
}
