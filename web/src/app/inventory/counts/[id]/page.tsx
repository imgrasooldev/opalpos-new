"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";

import { Card } from "@/components/app-shell";
import {
  ALL_ROWS,
  exportOf,
  TablePager,
  useLocalPages,
} from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { Toggle } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { VariantPicker } from "@/components/item-bits";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import {
  Badge,
  CELL_INPUT,
  DANGER,
  Fact,
  FILTER,
  HEAD,
  PRIMARY,
  SECONDARY,
  TH,
} from "@/components/stock-docs";
import { itemName, money, qty } from "@/lib/catalog";
import { COUNT_STATUS, when, type StockCount } from "@/lib/stock-docs";
import { num, type ExportColumn } from "@/lib/export";

/** What's typed per item; "" = not counted yet. */
type Typed = Record<string, string>;
type CountLine = StockCount["lines"][number];

function typedOf(count: StockCount): Typed {
  return Object.fromEntries(
    count.lines.map((l) => [
      l.variant_id,
      l.counted === null ? "" : String(Number(l.counted)),
    ]),
  );
}

export default function CountPage() {
  return (
    <Suspense>
      <CountView />
    </Suspense>
  );
}

function CountView() {
  const { id } = useParams<{ id: string }>();
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const router = useRouter();
  const [count, setCount] = useState<StockCount | null>(null);
  const [typed, setTyped] = useState<Typed>({});
  const [saved, setSaved] = useState<Typed>({});
  const [show, setShow] = useState("all");
  const [zero, setZero] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canView = can(me, "inventory.view");
  const canEdit = can(me, "inventory.count");
  const open = count?.status === "open" && canEdit;
  const showCost = count?.value_difference !== null;

  const take = useCallback((c: StockCount) => {
    setCount(c);
    const t = typedOf(c);
    setTyped(t);
    setSaved(t);
  }, []);

  useEffect(() => {
    if (!me || !canView) return;
    request<StockCount>("GET", `inventory/counts/${id}`).then(({ data }) => {
      if (data) take(data);
    });
  }, [me, canView, request, id, take]);

  const changed = useMemo(
    () => Object.keys(typed).filter((k) => typed[k] !== saved[k]),
    [typed, saved],
  );

  async function save(quiet = false): Promise<boolean> {
    if (!changed.length) return true;
    setBusy(true);
    setError(null);
    const { data, error: problem } = await request<StockCount>(
      "PUT",
      `inventory/counts/${id}/lines`,
      {
        lines: changed.map((k) => ({
          variant_id: k,
          counted: typed[k].trim() === "" ? null : typed[k].trim(),
        })),
      },
    );
    setBusy(false);
    if (problem || !data) {
      setError(problem ?? "Something went wrong.");
      return false;
    }
    take(data);
    if (!quiet) feedback.toast("Counts saved");
    return true;
  }

  async function finish() {
    const left =
      (count?.items ?? 0) - Object.values(typed).filter((v) => v !== "").length;
    const ok = await feedback.confirm({
      title: "Apply this count to stock?",
      message: `Each counted item's stock becomes its count.${
        left > 0
          ? zero
            ? ` ${left} not counted will be set to 0.`
            : ` ${left} not counted stay as they are.`
          : ""
      } This can't be undone.`,
      confirmLabel: "Apply count",
    });
    if (!ok || !(await save(true))) return;
    setBusy(true);
    const { data, error: problem } = await request<StockCount>(
      "POST",
      `inventory/counts/${id}/finish`,
      { zero_uncounted: zero },
    );
    setBusy(false);
    if (problem || !data) {
      setError(problem ?? "Something went wrong.");
      return;
    }
    take(data);
    feedback.toast("Stock updated from the count");
  }

  async function cancel() {
    const ok = await feedback.confirm({
      title: "Cancel this count?",
      message: "Nothing changes in stock.",
      confirmLabel: "Cancel count",
      danger: true,
    });
    if (!ok) return;
    const { data, error: problem } = await request<StockCount>(
      "POST",
      `inventory/counts/${id}/cancel`,
    );
    if (problem || !data) setError(problem ?? "Something went wrong.");
    else take(data);
  }

  async function scanned(variantId: string, label: string, add: number) {
    const known = count?.lines.some((l) => l.variant_id === variantId);
    const next = String(Number(typed[variantId] || 0) + add);
    if (known) {
      setTyped((t) => ({ ...t, [variantId]: next }));
      return;
    }
    // A new item for this count: save it straight away so it joins the list.
    const { data, error: problem } = await request<StockCount>(
      "PUT",
      `inventory/counts/${id}/lines`,
      { lines: [{ variant_id: variantId, counted: String(add) }] },
    );
    if (problem || !data) {
      setError(problem ?? "Something went wrong.");
      return;
    }
    const keep = typed;
    setCount(data);
    setSaved((s) => ({ ...s, [variantId]: String(add) }));
    setTyped({ ...keep, [variantId]: String(add) });
    feedback.toast(`${label} added`);
  }

  const lines = (count?.lines ?? []).filter((l) => {
    const value = typed[l.variant_id] ?? "";
    if (show === "todo") return value === "";
    if (show === "diff")
      return value !== "" && Number(value) !== Number(l.on_hand);
    return true;
  });
  const list = useLocalPages("count-lines", count && lines, show, ALL_ROWS);
  const countedNow = Object.values(typed).filter((v) => v !== "").length;

  return (
    <ShopShell
      shop={shop}
      active="/inventory/counts"
      title={count ? `${count.number} · ${count.name}` : "Stock count"}
      subtitle={count ? count.branch_name : undefined}
      breadcrumb={["Inventory", "Stock counts", count?.number ?? "…"]}
      actions={
        <div className="flex flex-wrap gap-2">
          <Link href="/inventory/counts" className={SECONDARY}>
            All counts
          </Link>
          {open && (
            <Link
              href={`/inventory/counts/${id}/scan`}
              onClick={async (event) => {
                if (!changed.length) return;
                // What was typed here goes along.
                event.preventDefault();
                if (await save(true))
                  router.push(`/inventory/counts/${id}/scan`);
              }}
              className={PRIMARY}
            >
              <Icon name="camera" className="h-4 w-4" />
              Count with camera
            </Link>
          )}
        </div>
      }
    >
      {me && !canView ? (
        <NoAccess what="stock counts" />
      ) : (
        <div className="space-y-6">
          {error && (
            <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
              {error}
            </p>
          )}
          {count && (
            <Card>
              <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
                <Fact
                  label="Status"
                  value={<Badge status={COUNT_STATUS[count.status]} />}
                />
                <Fact
                  label="Counted"
                  value={`${countedNow} of ${count.items} items`}
                />
                <Fact
                  label="Difference"
                  value={
                    count.units_difference === null
                      ? "—"
                      : `${Number(count.units_difference) > 0 ? "+" : ""}${qty(count.units_difference)} units${
                          showCost ? ` · ${money(count.value_difference)}` : ""
                        }`
                  }
                />
                <Fact
                  label={count.status === "open" ? "Started" : "Finished"}
                  value={
                    count.status === "open"
                      ? `${when(count.created_at)}${count.created_by ? ` · ${count.created_by}` : ""}`
                      : `${when(count.finished_at)}${count.finished_by ? ` · ${count.finished_by}` : ""}`
                  }
                />
              </div>
            </Card>
          )}

          <Card flush>
            <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-6 py-4">
              {open && (
                <div className="min-w-[260px] flex-1">
                  <VariantPicker
                    shop={shop}
                    branchId={count?.branch_id}
                    onlyTracked
                    placeholder="Scan or search: each scan adds 1, a carton what it holds"
                    onPick={(hit) =>
                      scanned(
                        hit.variant_id,
                        itemName(hit.product_name, hit.variant_name),
                        hit.pack?.units ?? 1,
                      )
                    }
                  />
                </div>
              )}
              <select
                aria-label="Show"
                value={show}
                onChange={(e) => setShow(e.target.value)}
                className={FILTER}
              >
                <option value="all">All items</option>
                <option value="todo">Not counted yet</option>
                <option value="diff">With a difference</option>
              </select>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[680px] text-left text-sm">
                <thead className={HEAD}>
                  <tr>
                    <th className="px-6 py-2.5">Item</th>
                    <th className={`${TH} text-right`}>
                      {count?.status === "open" ? "In system" : "Was"}
                    </th>
                    <th className={`${TH} w-32 text-right`}>Counted</th>
                    <th className={`${TH} text-right`}>Difference</th>
                    {showCost && <th className={`${TH} text-right`}>Value</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {!count && (
                    <tr>
                      <td colSpan={5} className="px-6 py-3">
                        <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  )}
                  {count && lines.length === 0 && (
                    <tr>
                      <td
                        colSpan={5}
                        className="px-6 py-8 text-center text-sm text-muted"
                      >
                        {count.items === 0
                          ? "Scan items to start counting."
                          : "Nothing to show here."}
                      </td>
                    </tr>
                  )}
                  {list.rows?.map((l) => {
                    const value = typed[l.variant_id] ?? "";
                    const diff =
                      value === "" ? null : Number(value) - Number(l.on_hand);
                    return (
                      <tr key={l.variant_id}>
                        <td className="px-6 py-2.5">
                          <p className="font-semibold text-navy">
                            {itemName(l.product_name, l.variant_name)}
                          </p>
                          <p className="text-xs text-muted">
                            {[l.sku && `SKU ${l.sku}`, l.barcode]
                              .filter(Boolean)
                              .join(" · ")}
                          </p>
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-muted">
                          {qty(l.on_hand)}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums">
                          {open ? (
                            <input
                              aria-label={`Counted ${itemName(l.product_name, l.variant_name)}`}
                              type="number"
                              min="0"
                              value={value}
                              onChange={(e) =>
                                setTyped((t) => ({
                                  ...t,
                                  [l.variant_id]: e.target.value,
                                }))
                              }
                              className={CELL_INPUT}
                            />
                          ) : (
                            qty(l.counted)
                          )}
                        </td>
                        <td
                          className={`px-4 py-2.5 text-right font-semibold tabular-nums ${
                            diff === null || diff === 0
                              ? "text-muted"
                              : diff < 0
                                ? "text-rose-600"
                                : "text-teal"
                          }`}
                        >
                          {diff === null
                            ? "—"
                            : `${diff > 0 ? "+" : ""}${qty(diff)}`}
                        </td>
                        {showCost && (
                          <td className="px-4 py-2.5 text-right tabular-nums text-muted">
                            {diff === null || !l.cost
                              ? "—"
                              : money(diff * Number(l.cost))}
                          </td>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <TablePager
              {...list.pager}
              exportAs={exportOf(
                `count-${count?.number}`,
                [
                  ["Product", (l: CountLine) => l.product_name],
                  ["Variant", (l) => l.variant_name],
                  ["SKU", (l) => l.sku],
                  ["Barcode", (l) => l.barcode],
                  ["In system", (l) => num(l.on_hand)],
                  ["Counted", (l) => num(typed[l.variant_id])],
                  [
                    "Difference",
                    (l) =>
                      typed[l.variant_id]
                        ? Number(typed[l.variant_id]) - Number(l.on_hand)
                        : null,
                  ],
                  ...(showCost
                    ? ([
                        ["Cost", (l) => num(l.cost)],
                      ] as ExportColumn<CountLine>[])
                    : []),
                ],
                () => lines,
              )}
            />
          </Card>

          {open && (
            <div className="flex flex-wrap items-center justify-end gap-3">
              <div className="mr-auto max-w-md">
                <Toggle
                  label="Set items not counted to 0"
                  description="For a full count: anything you didn't find on the shelf is gone."
                  checked={zero}
                  onChange={setZero}
                />
              </div>
              <button onClick={cancel} disabled={busy} className={DANGER}>
                Cancel count
              </button>
              <button
                onClick={() => save()}
                disabled={busy || !changed.length}
                className={SECONDARY}
              >
                Save progress
              </button>
              <button onClick={finish} disabled={busy} className={PRIMARY}>
                Apply to stock
              </button>
            </div>
          )}
        </div>
      )}
    </ShopShell>
  );
}
