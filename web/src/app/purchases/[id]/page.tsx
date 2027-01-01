"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import {
  ALL_ROWS,
  exportOf,
  TablePager,
  useLocalPages,
} from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { SelectInput, TextInput, Toggle } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { VariantPicker } from "@/components/item-bits";
import { NoAccess } from "@/components/no-access";
import { PackSelect } from "@/components/pack-editor";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import {
  Badge,
  CELL_INPUT,
  DANGER,
  Fact,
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
import {
  ORDER_STATUS,
  when,
  type PurchaseOrder,
  type Suggestion,
  type Supplier,
} from "@/lib/stock-docs";
import { num } from "@/lib/export";

/** Quantities and the cost are of what it is bought in: one, or a pack. */
type Line = {
  packs: Pack[];
  pack: Pack | null;
  variant_id: string;
  name: string;
  sku: string | null;
  code: string | null; // the supplier's code
  on_hand: number;
  quantity: string;
  unit_cost: string;
  received: number;
  now: string; // receiving now
  expires: string; // expiry date of what arrives now (optional)
  lot: string;
};

/** The API takes no more on one order. */
const MOST_LINES = 500;

const DAY = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeZone: "UTC",
});

function linesOf(o: PurchaseOrder): Line[] {
  return o.lines.map((l) => {
    const pack = l.pack
      ? { name: l.pack.name, units: l.pack.units, barcode: null }
      : null;
    const by = pack?.units ?? 1;
    const left = Math.max(Number(l.quantity) - Number(l.received_quantity), 0);
    // The size it was ordered in stays on the list, also when the item no longer has it.
    const packs = boxes([...(l.packs ?? []), ...(pack ? [pack] : [])]);
    return {
      variant_id: l.variant_id,
      name: itemName(l.product_name, l.variant_name),
      sku: l.sku,
      code: l.supplier_code,
      on_hand: Number(l.on_hand),
      packs,
      pack,
      quantity: String(Number(l.quantity) / by),
      unit_cost: Number(l.pack?.cost ?? l.unit_cost).toFixed(2),
      received: Number(l.received_quantity) / by,
      now: String(left / by),
      expires: "",
      lot: "",
    };
  });
}

/** The API counts in single units. */
function singles(value: string, line: Line): string {
  const typed = value.trim() || "0";
  if (!line.pack) return typed;
  return String(Math.round(Number(typed) * line.pack.units * 1000) / 1000);
}

/** The same amount in another pack: whole packs, enough for what was asked. */
function inPack(line: Line, pack: Pack | null): Partial<Line> {
  const from = line.pack?.units ?? 1;
  const to = pack?.units ?? 1;
  const amount = (Number(line.quantity || 0) * from) / to;
  return {
    pack,
    quantity: String(pack ? Math.ceil(amount) : amount),
    unit_cost: line.unit_cost.trim()
      ? ((Number(line.unit_cost) / from) * to).toFixed(2)
      : "",
  };
}

export default function PurchaseOrderPage() {
  return (
    <Suspense>
      <PurchaseOrderView />
    </Suspense>
  );
}

function PurchaseOrderView() {
  const params = useParams<{ id?: string }>();
  const id = params.id;
  const router = useRouter();
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const [locations, setLocations] = useState<Location[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [order, setOrder] = useState<PurchaseOrder | null>(null);
  const [supplier, setSupplier] = useState("");
  const [branch, setBranch] = useState("");
  const [expected, setExpected] = useState("");
  const [reference, setReference] = useState("");
  const [shipping, setShipping] = useState("0.00");
  const [note, setNote] = useState("");
  const [lines, setLines] = useState<Line[]>([]);
  const list = useLocalPages("order-lines", lines, "", ALL_ROWS);
  const [updateCost, setUpdateCost] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canView = can(me, "purchases.view");
  const canOrder = can(me, "purchases.order");
  const canReceive = can(me, "purchases.receive");
  const status = order?.status ?? "draft";
  const editing = canOrder && status === "draft";
  const receiving =
    canReceive && (status === "ordered" || status === "partial");

  const show = useCallback((o: PurchaseOrder) => {
    setOrder(o);
    setSupplier(o.supplier_id);
    setBranch(o.branch_id);
    setExpected(o.expected_on ?? "");
    setReference(o.reference ?? "");
    setShipping(Number(o.shipping).toFixed(2));
    setNote(o.note ?? "");
    setLines(linesOf(o));
  }, []);

  useEffect(() => {
    if (!me || !canView) return;
    Promise.all([
      request<Location[]>("GET", "branches"),
      request<Supplier[]>("GET", "suppliers"),
    ]).then(([l, s]) => {
      const open = (l.data ?? []).filter((x) => x.is_active);
      setLocations(open);
      setSuppliers(s.data ?? []);
      if (!id) {
        setBranch((b) => b || open[0]?.id || "");
        setSupplier((x) => x || s.data?.[0]?.id || "");
      }
    });
  }, [me, canView, request, id]);

  useEffect(() => {
    if (!me || !canView || !id) return;
    request<PurchaseOrder>("GET", `purchase-orders/${id}`).then(({ data }) => {
      if (data) show(data);
    });
  }, [me, canView, request, id, show]);

  function setLine(variantId: string, change: Partial<Line>) {
    setLines((c) =>
      c.map((l) => (l.variant_id === variantId ? { ...l, ...change } : l)),
    );
  }

  async function run(
    action: () => Promise<{ data: PurchaseOrder | null; error: string | null }>,
    done: string,
  ) {
    setBusy(true);
    setError(null);
    const { data, error: problem } = await action();
    setBusy(false);
    if (problem || !data) {
      setError(problem ?? "Something went wrong.");
      return null;
    }
    feedback.toast(done);
    show(data);
    return data;
  }

  function body() {
    return {
      supplier_id: supplier,
      branch_id: branch,
      expected_on: expected || null,
      reference: reference.trim() || null,
      note: note.trim() || null,
      shipping: shipping.trim() || "0",
      lines: lines.map((l) => ({
        variant_id: l.variant_id,
        quantity: singles(l.quantity, l),
        ...(l.pack
          ? {
              pack: {
                name: l.pack.name ?? "Pack",
                units: l.pack.units,
                cost: l.unit_cost.trim() || "0",
              },
            }
          : { unit_cost: l.unit_cost.trim() || "0" }),
      })),
    };
  }

  async function save(place: boolean) {
    if (!lines.length) {
      setError("Add at least one item.");
      return;
    }
    const saved = id
      ? await run(
          () =>
            request<PurchaseOrder>("PATCH", `purchase-orders/${id}`, body()),
          "Order saved",
        )
      : await run(
          () => request<PurchaseOrder>("POST", "purchase-orders", body()),
          "Order saved",
        );
    if (!saved) return;
    if (place)
      await run(
        () =>
          request<PurchaseOrder>("POST", `purchase-orders/${saved.id}/order`),
        "Marked as ordered",
      );
    if (!id) router.replace(`/purchases/${saved.id}`);
  }

  async function addLowStock() {
    setError(null);
    const { data, error: problem } = await request<Suggestion[]>(
      "GET",
      `purchase-orders/suggest?${new URLSearchParams({ branch_id: branch, ...(supplier ? { supplier_id: supplier } : {}), out_of_stock: "true" })}`,
    );
    if (problem) {
      setError(problem);
      return;
    }
    const fresh = (data ?? []).filter(
      (s) => !lines.some((l) => l.variant_id === s.variant_id),
    );
    const low = fresh.filter((s) => s.reorder_point !== null);
    const gone = fresh.filter((s) => s.reorder_point === null);
    const room = MOST_LINES - lines.length - low.length;
    const place =
      locations.find((b) => b.id === branch)?.name ?? "this location";
    // A shop that never set alerts would find nothing low while its shelves are empty.
    const also =
      gone.length > 0 &&
      room > 0 &&
      (await feedback.confirm({
        title:
          gone.length > room
            ? `Add the first ${room} items that ran out?`
            : `Add ${gone.length} ${gone.length === 1 ? "item" : "items"} that ran out?`,
        message: `${low.length ? "" : "No item is at its low stock alert. "}${gone.length === 1 ? "1 item has" : `${gone.length >= 1000 ? "1,000 or more" : gone.length} items have`} none left at ${place} and no low stock alert${supplier ? " (from this supplier, or with no supplier set)" : ""}. They are added with a quantity of 1, which you can change.${gone.length > room ? ` An order holds ${MOST_LINES} items.` : ""}`,
        confirmLabel: "Add them",
      }));
    const chosen = [
      ...low.slice(0, Math.max(MOST_LINES - lines.length, 0)),
      ...(also ? gone.slice(0, room) : []),
    ];
    if (!chosen.length) {
      if (!gone.length)
        feedback.toast("Nothing low here that isn't already on order");
      else if (room <= 0)
        feedback.toast(`An order holds ${MOST_LINES} items`, "error");
      return;
    }
    setLines((c) => [
      ...c,
      ...chosen.map((s) => ({
        variant_id: s.variant_id,
        name: itemName(s.product_name, s.variant_name),
        sku: s.sku,
        code: s.supplier_code,
        packs: boxes(s.packs),
        pack: null,
        on_hand: Number(s.on_hand),
        quantity: String(Number(s.suggested)),
        unit_cost: s.unit_cost ? Number(s.unit_cost).toFixed(2) : "",
        received: 0,
        now: "0",
        expires: "",
        lot: "",
      })),
    ]);
    feedback.toast(
      `${chosen.length} ${chosen.length === 1 ? "item" : "items"} added`,
    );
  }

  async function receive() {
    const ready = lines.filter((l) => Number(l.now || 0) > 0);
    if (!ready.length) {
      setError("Enter how many arrived.");
      return;
    }
    const ok = await feedback.confirm({
      title: `Receive into ${order?.branch_name}?`,
      message: `${ready.length} ${ready.length === 1 ? "item" : "items"} are added to stock there.${
        updateCost
          ? " Item costs move to the average of what's on hand and this delivery."
          : ""
      }`,
      confirmLabel: "Receive",
    });
    if (!ok) return;
    await run(
      () =>
        request<PurchaseOrder>("POST", `purchase-orders/${id}/receive`, {
          update_cost: updateCost,
          lines: ready.map((l) => ({
            variant_id: l.variant_id,
            received: singles(l.now, l),
            [l.pack ? "pack_cost" : "unit_cost"]: l.unit_cost.trim() || null,
            ...(l.expires
              ? { expires_on: l.expires, lot_code: l.lot.trim() || null }
              : {}),
          })),
        }),
      "Stock received",
    );
  }

  async function act(
    path: "cancel" | "close",
    title: string,
    message: string,
    done: string,
  ) {
    const ok = await feedback.confirm({
      title,
      message,
      confirmLabel: title.replace("?", ""),
      danger: true,
    });
    if (!ok) return;
    await run(
      () => request<PurchaseOrder>("POST", `purchase-orders/${id}/${path}`),
      done,
    );
  }

  const subtotal = lines.reduce(
    (s, l) => s + Number(l.quantity || 0) * Number(l.unit_cost || 0),
    0,
  );
  const total = subtotal + Number(shipping || 0);
  const noSuppliers = !id && suppliers.length === 0;

  return (
    <ShopShell
      shop={shop}
      active="/purchases"
      title={order ? `Purchase order ${order.number}` : "New purchase order"}
      subtitle={
        order
          ? `${order.supplier_name} → ${order.branch_name}`
          : "What to order, from whom, and where it's delivered."
      }
      breadcrumb={["Purchasing", "Purchase orders", order?.number ?? "New"]}
      actions={
        <Link href="/purchases" className={SECONDARY}>
          All orders
        </Link>
      }
    >
      {me && !canView ? (
        <NoAccess what="purchase orders" />
      ) : noSuppliers ? (
        <Card>
          <p className="font-semibold text-navy">Add a supplier first</p>
          <p className="mt-1 text-sm text-muted">
            Purchase orders are placed with a supplier.
          </p>
          <Link href="/purchases/suppliers" className={`${PRIMARY} mt-4`}>
            Add a supplier
          </Link>
        </Card>
      ) : (
        <div className="space-y-6">
          {error && (
            <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
              {error}
            </p>
          )}
          <Card>
            {order && !editing ? (
              <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
                <Fact
                  label="Status"
                  value={<Badge status={ORDER_STATUS[order.status]} />}
                />
                <Fact
                  label="Expected"
                  value={
                    order.expected_on
                      ? DAY.format(new Date(order.expected_on))
                      : "—"
                  }
                />
                <Fact label="Ordered" value={when(order.ordered_at)} />
                <Fact label="Supplier ref." value={order.reference ?? "—"} />
                {order.note && (
                  <div className="sm:col-span-2 lg:col-span-4">
                    <Fact label="Note" value={order.note} />
                  </div>
                )}
              </div>
            ) : (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <SelectInput
                  label="Supplier"
                  value={supplier}
                  onChange={(e) => setSupplier(e.target.value)}
                  options={suppliers.map((s) => [s.id, s.name])}
                />
                <SelectInput
                  label="Deliver to"
                  value={branch}
                  onChange={(e) => setBranch(e.target.value)}
                  options={locations.map((l) => [l.id, l.name])}
                />
                <TextInput
                  label="Expected on"
                  type="date"
                  value={expected}
                  onChange={(e) => setExpected(e.target.value)}
                />
                <TextInput
                  label="Supplier ref. (optional)"
                  value={reference}
                  maxLength={60}
                  onChange={(e) => setReference(e.target.value)}
                  placeholder="Their order or invoice number"
                />
                <TextInput
                  label="Shipping ($)"
                  type="number"
                  min="0"
                  step="0.01"
                  value={shipping}
                  onChange={(e) => setShipping(e.target.value)}
                />
                <TextInput
                  label="Note (optional)"
                  value={note}
                  maxLength={500}
                  onChange={(e) => setNote(e.target.value)}
                />
              </div>
            )}
          </Card>

          <Card
            flush
            title="Items"
            subtitle={
              receiving
                ? "Enter what arrived now. You can receive the rest later."
                : undefined
            }
            toolbar={
              editing && (
                <button
                  onClick={addLowStock}
                  disabled={!branch}
                  className={SECONDARY}
                >
                  <Icon name="bolt" className="h-4 w-4" />
                  Add low stock items
                </button>
              )
            }
          >
            {editing && (
              <div className="border-b border-slate-100 px-6 py-4">
                <VariantPicker
                  shop={shop}
                  branchId={branch}
                  onlyTracked
                  onPick={(hit) =>
                    setLines((c) =>
                      c.some((l) => l.variant_id === hit.variant_id)
                        ? c
                        : [
                            ...c,
                            {
                              variant_id: hit.variant_id,
                              name: itemName(
                                hit.product_name,
                                hit.variant_name,
                              ),
                              sku: hit.sku,
                              code: null,
                              packs: boxes(hit.packs),
                              pack:
                                hit.pack && hit.pack.units > 1
                                  ? hit.pack
                                  : null,
                              on_hand: Number(hit.stock ?? 0),
                              quantity: "1",
                              unit_cost: "",
                              received: 0,
                              now: "0",
                              expires: "",
                              lot: "",
                            },
                          ],
                    )
                  }
                />
              </div>
            )}
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className={HEAD}>
                  <tr>
                    <th className="px-6 py-2.5">Item</th>
                    <th className={`${TH} text-right`}>In stock</th>
                    <th className={`${TH} w-36 text-right`}>Ordered</th>
                    <th className={`${TH} w-32 text-right`}>Cost each</th>
                    <th className={`${TH} text-right`}>Total</th>
                    {status !== "draft" && (
                      <th className={`${TH} text-right`}>Received</th>
                    )}
                    {receiving && (
                      <th className={`${TH} w-28 text-right`}>Receive now</th>
                    )}
                    {receiving && (
                      <th className={`${TH} w-40`}>Expires (optional)</th>
                    )}
                    {editing && <th className="w-12" />}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {id && !order && (
                    <tr>
                      <td colSpan={8} className="px-6 py-3">
                        <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  )}
                  {(order || !id) && lines.length === 0 && (
                    <tr>
                      <td
                        colSpan={8}
                        className="px-6 py-8 text-center text-sm text-muted"
                      >
                        Search or scan items, or add everything that&apos;s low
                        at this location.
                      </td>
                    </tr>
                  )}
                  {list.rows?.map((l) => {
                    const lineTotal =
                      Number(l.quantity || 0) * Number(l.unit_cost || 0);
                    const done = l.received >= Number(l.quantity);
                    return (
                      <tr key={l.variant_id}>
                        <td className="px-6 py-2.5">
                          <p className="font-semibold text-navy">{l.name}</p>
                          {l.pack && Number(l.quantity) > 0 && (
                            <p className="text-xs text-muted">
                              {qty(singles(l.quantity, l))} singles
                            </p>
                          )}
                          {(l.sku || l.code) && (
                            <p className="text-xs text-muted">
                              {[
                                l.sku && `SKU ${l.sku}`,
                                l.code && `Supplier code ${l.code}`,
                              ]
                                .filter(Boolean)
                                .join(" · ")}
                            </p>
                          )}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-muted">
                          {qty(l.on_hand)}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums">
                          {editing ? (
                            <input
                              aria-label={`Quantity of ${l.name}`}
                              type="number"
                              min="0"
                              value={l.quantity}
                              onChange={(e) =>
                                setLine(l.variant_id, {
                                  quantity: e.target.value,
                                })
                              }
                              className={CELL_INPUT}
                            />
                          ) : (
                            qty(l.quantity)
                          )}
                          {editing && l.packs.length > 0 && (
                            <div className="mt-1">
                              <PackSelect
                                label={`What ${l.name} is bought in`}
                                packs={l.packs}
                                units={l.pack?.units ?? 1}
                                onChange={(pack) =>
                                  setLine(l.variant_id, inPack(l, pack))
                                }
                              />
                            </div>
                          )}
                          {!editing && l.pack && (
                            <p className="text-xs text-muted">
                              {l.pack.name} of {l.pack.units}
                            </p>
                          )}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums">
                          {editing || receiving ? (
                            <input
                              aria-label={`Unit cost of ${l.name}`}
                              type="number"
                              min="0"
                              step="0.01"
                              value={l.unit_cost}
                              placeholder="0.00"
                              onChange={(e) =>
                                setLine(l.variant_id, {
                                  unit_cost: e.target.value,
                                })
                              }
                              className={CELL_INPUT}
                            />
                          ) : (
                            money(l.unit_cost)
                          )}
                        </td>
                        <td className="px-4 py-2.5 text-right font-semibold tabular-nums text-navy">
                          {money(lineTotal)}
                        </td>
                        {status !== "draft" && (
                          <td
                            className={`px-4 py-2.5 text-right tabular-nums ${done ? "text-teal" : l.received > 0 ? "text-amber-600" : "text-muted"}`}
                          >
                            {qty(l.received)}
                          </td>
                        )}
                        {receiving && (
                          <td className="px-4 py-2.5">
                            <input
                              aria-label={`Receive now of ${l.name}`}
                              type="number"
                              min="0"
                              value={l.now}
                              onChange={(e) =>
                                setLine(l.variant_id, { now: e.target.value })
                              }
                              className={CELL_INPUT}
                            />
                          </td>
                        )}
                        {receiving && (
                          <td className="px-4 py-2.5">
                            <input
                              aria-label={`Expiry date of ${l.name}`}
                              type="date"
                              value={l.expires}
                              onChange={(e) =>
                                setLine(l.variant_id, {
                                  expires: e.target.value,
                                })
                              }
                              className="h-9 w-full rounded-lg border border-slate-200 px-2 text-sm outline-none focus:border-accent focus:ring-2 focus:ring-accent/10"
                            />
                            {l.expires && (
                              <input
                                aria-label={`Batch number of ${l.name}`}
                                placeholder="Batch / lot (optional)"
                                maxLength={60}
                                value={l.lot}
                                onChange={(e) =>
                                  setLine(l.variant_id, { lot: e.target.value })
                                }
                                className="mt-1 h-8 w-full rounded-lg border border-slate-200 px-2 text-xs outline-none focus:border-accent focus:ring-2 focus:ring-accent/10"
                              />
                            )}
                          </td>
                        )}
                        {editing && (
                          <td className="pr-4">
                            <button
                              type="button"
                              aria-label={`Remove ${l.name}`}
                              onClick={() =>
                                setLines((c) =>
                                  c.filter(
                                    (x) => x.variant_id !== l.variant_id,
                                  ),
                                )
                              }
                              className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                            >
                              <Icon name="trash" className="h-4 w-4" />
                            </button>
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
              exportAs={exportOf<Line>(
                `order-${order?.number ?? "new"}`,
                [
                  ["Item", (l) => l.name],
                  ["SKU", (l) => l.sku],
                  ["Supplier code", (l) => l.code],
                  [
                    "Bought in",
                    (l) =>
                      l.pack ? `${l.pack.name} of ${l.pack.units}` : "Single",
                  ],
                  ["Ordered", (l) => num(l.quantity)],
                  ["Cost each", (l) => num(l.unit_cost)],
                  [
                    "Total",
                    (l) => Number(l.quantity || 0) * Number(l.unit_cost || 0),
                  ],
                  ["Received", (l) => l.received],
                ],
                () => lines,
              )}
            />
            {lines.length > 0 && (
              <div className="space-y-1 border-t border-slate-100 px-6 py-4 text-right text-sm">
                <p className="text-muted">
                  Subtotal{" "}
                  <span className="ml-3 tabular-nums text-navy">
                    {money(subtotal)}
                  </span>
                </p>
                <p className="text-muted">
                  Shipping{" "}
                  <span className="ml-3 tabular-nums text-navy">
                    {money(shipping || 0)}
                  </span>
                </p>
                <p className="text-base font-bold text-navy">
                  Total{" "}
                  <span className="ml-3 tabular-nums">{money(total)}</span>
                </p>
              </div>
            )}
          </Card>

          {(canOrder || receiving) && (
            <div className="flex flex-wrap items-center justify-end gap-3">
              {receiving && (
                <div className="mr-auto max-w-md">
                  <Toggle
                    label="Update item costs"
                    description="Average the cost of what's on hand with this delivery (recommended)."
                    checked={updateCost}
                    onChange={setUpdateCost}
                  />
                </div>
              )}
              {order &&
                canOrder &&
                (status === "draft" || status === "ordered") && (
                  <button
                    onClick={() =>
                      act(
                        "cancel",
                        "Cancel order?",
                        "Nothing was received on it. It's kept as cancelled.",
                        "Order cancelled",
                      )
                    }
                    disabled={busy}
                    className={DANGER}
                  >
                    Cancel order
                  </button>
                )}
              {canOrder && status === "partial" && (
                <button
                  onClick={() =>
                    act(
                      "close",
                      "Close order?",
                      "The rest won't come. What arrived stays in stock.",
                      "Order closed",
                    )
                  }
                  disabled={busy}
                  className={DANGER}
                >
                  Close order
                </button>
              )}
              {editing && (
                <>
                  <button
                    onClick={() => save(false)}
                    disabled={busy || !supplier || !branch}
                    className={SECONDARY}
                  >
                    Save draft
                  </button>
                  <button
                    onClick={() => save(true)}
                    disabled={busy || !supplier || !branch}
                    className={PRIMARY}
                  >
                    Mark as ordered
                  </button>
                </>
              )}
              {receiving && (
                <button onClick={receive} disabled={busy} className={PRIMARY}>
                  Receive stock
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </ShopShell>
  );
}
