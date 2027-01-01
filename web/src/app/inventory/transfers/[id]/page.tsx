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
import { SelectInput, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { VariantPicker } from "@/components/item-bits";
import { NoAccess } from "@/components/no-access";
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
import { itemName, qty, type Location } from "@/lib/catalog";
import { TRANSFER_STATUS, when, type Transfer } from "@/lib/stock-docs";
import { num } from "@/lib/export";

type Line = {
  variant_id: string;
  name: string;
  sku: string | null;
  available: number;
  decimals: boolean;
  quantity: string;
  received: string;
  sent: string;
  got: string | null;
};

function linesOf(t: Transfer): Line[] {
  return t.lines.map((l) => ({
    variant_id: l.variant_id,
    name: itemName(l.product_name, l.variant_name),
    sku: l.sku,
    available: Number(l.from_on_hand),
    decimals: false,
    quantity: String(Number(l.quantity)),
    received: String(Number(l.quantity)),
    sent: l.quantity,
    got: l.received_quantity,
  }));
}

export default function TransferPage() {
  return (
    <Suspense>
      <TransferView />
    </Suspense>
  );
}

function TransferView() {
  const params = useParams<{ id?: string }>();
  const id = params.id;
  const router = useRouter();
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const [locations, setLocations] = useState<Location[]>([]);
  const [transfer, setTransfer] = useState<Transfer | null>(null);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [note, setNote] = useState("");
  const [lines, setLines] = useState<Line[]>([]);
  const list = useLocalPages("transfer-lines", lines, "", ALL_ROWS);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canView = can(me, "inventory.view");
  const canEdit = can(me, "inventory.transfer");
  const status = transfer?.status ?? "draft";
  const editing = canEdit && status === "draft";

  const show = useCallback((t: Transfer) => {
    setTransfer(t);
    setFrom(t.from_branch_id);
    setTo(t.to_branch_id);
    setNote(t.note ?? "");
    setLines(linesOf(t));
  }, []);

  useEffect(() => {
    if (!me || !canView) return;
    request<Location[]>("GET", "branches").then(({ data }) => {
      const open = (data ?? []).filter((l) => l.is_active);
      setLocations(open);
      if (!id && open.length > 1) {
        setFrom((f) => f || open[0].id);
        setTo((t) => t || open[1].id);
      }
    });
  }, [me, canView, request, id]);

  useEffect(() => {
    if (!me || !canView || !id) return;
    request<Transfer>("GET", `inventory/transfers/${id}`).then(({ data }) => {
      if (data) show(data);
    });
  }, [me, canView, request, id, show]);

  function setLine(variantId: string, change: Partial<Line>) {
    setLines((c) =>
      c.map((l) => (l.variant_id === variantId ? { ...l, ...change } : l)),
    );
  }

  async function run(
    action: () => Promise<{ data: Transfer | null; error: string | null }>,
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
      note: note.trim() || null,
      lines: lines.map((l) => ({
        variant_id: l.variant_id,
        quantity: l.quantity.trim() || "0",
      })),
    };
  }

  async function save(send: boolean) {
    if (!lines.length) {
      setError("Add at least one item.");
      return;
    }
    if (!id) {
      const made = await run(
        () =>
          request<Transfer>("POST", "inventory/transfers", {
            from_branch_id: from,
            to_branch_id: to,
            send,
            ...body(),
          }),
        send ? "Transfer sent" : "Draft saved",
      );
      if (made) router.replace(`/inventory/transfers/${made.id}`);
      return;
    }
    const saved = await run(
      () => request<Transfer>("PATCH", `inventory/transfers/${id}`, body()),
      send ? "Transfer sent" : "Draft saved",
    );
    if (saved && send)
      await run(
        () => request<Transfer>("POST", `inventory/transfers/${id}/send`),
        "Transfer sent",
      );
  }

  async function receive() {
    const ok = await feedback.confirm({
      title: `Receive at ${transfer?.to_name}?`,
      message:
        "The received counts are added to stock there. Anything short stays on record on this transfer.",
      confirmLabel: "Receive",
    });
    if (!ok) return;
    await run(
      () =>
        request<Transfer>("POST", `inventory/transfers/${id}/receive`, {
          lines: lines.map((l) => ({
            variant_id: l.variant_id,
            received: l.received.trim() || "0",
          })),
        }),
      "Stock received",
    );
  }

  async function cancel() {
    const ok = await feedback.confirm({
      title: "Cancel this transfer?",
      message:
        status === "in_transit"
          ? `The stock goes back to ${transfer?.from_name}.`
          : "The draft is kept as cancelled.",
      confirmLabel: "Cancel transfer",
      danger: true,
    });
    if (!ok) return;
    await run(
      () => request<Transfer>("POST", `inventory/transfers/${id}/cancel`),
      "Transfer cancelled",
    );
  }

  const fromName = locations.find((l) => l.id === from)?.name ?? "";
  const totalUnits = lines.reduce((sum, l) => sum + Number(l.quantity || 0), 0);

  return (
    <ShopShell
      shop={shop}
      active="/inventory/transfers"
      title={transfer ? `Transfer ${transfer.number}` : "New transfer"}
      subtitle={
        transfer
          ? `${transfer.from_name} → ${transfer.to_name}`
          : "Pick where the stock leaves from and where it goes."
      }
      breadcrumb={["Inventory", "Transfers", transfer?.number ?? "New"]}
      actions={
        <Link href="/inventory/transfers" className={SECONDARY}>
          All transfers
        </Link>
      }
    >
      {me && !canView ? (
        <NoAccess what="transfers" />
      ) : (
        <div className="space-y-6">
          {error && (
            <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
              {error}
            </p>
          )}
          <Card>
            {transfer && !editing ? (
              <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
                <Fact
                  label="Status"
                  value={<Badge status={TRANSFER_STATUS[transfer.status]} />}
                />
                <Fact
                  label="Created"
                  value={`${when(transfer.created_at)}${transfer.created_by ? ` · ${transfer.created_by}` : ""}`}
                />
                <Fact
                  label="Sent"
                  value={
                    transfer.sent_at
                      ? `${when(transfer.sent_at)} · ${transfer.sent_by ?? ""}`
                      : "—"
                  }
                />
                <Fact
                  label="Received"
                  value={
                    transfer.received_at
                      ? `${when(transfer.received_at)} · ${transfer.received_by ?? ""}`
                      : "—"
                  }
                />
                {transfer.note && (
                  <div className="sm:col-span-2 lg:col-span-4">
                    <Fact label="Note" value={transfer.note} />
                  </div>
                )}
              </div>
            ) : (
              <div className="grid gap-4 sm:grid-cols-3">
                <SelectInput
                  label="From"
                  value={from}
                  disabled={Boolean(id)}
                  onChange={(e) => setFrom(e.target.value)}
                  options={locations.map((l) => [l.id, l.name])}
                />
                <SelectInput
                  label="To"
                  value={to}
                  disabled={Boolean(id)}
                  onChange={(e) => setTo(e.target.value)}
                  options={locations.map((l) => [l.id, l.name])}
                />
                <TextInput
                  label="Note (optional)"
                  value={note}
                  maxLength={255}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="e.g. Weekend restock"
                />
              </div>
            )}
          </Card>

          <Card
            flush
            title="Items"
            subtitle={
              editing
                ? `In stock shows what ${fromName || "the sender"} has now.`
                : status === "in_transit"
                  ? "Enter what actually arrived. Less than sent is kept on record."
                  : undefined
            }
          >
            {editing && (
              <div className="border-b border-slate-100 px-6 py-4">
                <VariantPicker
                  shop={shop}
                  branchId={from}
                  onlyTracked
                  onPick={(hit) =>
                    setLines((c) =>
                      c.some((l) => l.variant_id === hit.variant_id)
                        ? c.map((l) =>
                            l.variant_id === hit.variant_id
                              ? {
                                  ...l,
                                  quantity: String(
                                    Number(l.quantity || 0) +
                                      (hit.pack?.units ?? 1),
                                  ),
                                }
                              : l,
                          )
                        : [
                            ...c,
                            {
                              variant_id: hit.variant_id,
                              name: itemName(
                                hit.product_name,
                                hit.variant_name,
                              ),
                              sku: hit.sku,
                              available: Number(hit.stock ?? 0),
                              decimals: hit.allow_decimal,
                              quantity: String(hit.pack?.units ?? 1),
                              received: String(hit.pack?.units ?? 1),
                              sent: "0",
                              got: null,
                            },
                          ],
                    )
                  }
                />
              </div>
            )}
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className={HEAD}>
                  <tr>
                    <th className="px-6 py-2.5">Item</th>
                    {editing && (
                      <th className={`${TH} text-right`}>In stock</th>
                    )}
                    <th className={`${TH} w-32 text-right`}>
                      {editing ? "Send" : "Sent"}
                    </th>
                    {status === "in_transit" && canEdit && (
                      <th className={`${TH} w-32 text-right`}>Received</th>
                    )}
                    {status === "received" && (
                      <th className={`${TH} text-right`}>Received</th>
                    )}
                    {editing && <th className="w-12" />}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {id && !transfer && (
                    <tr>
                      <td colSpan={5} className="px-6 py-3">
                        <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  )}
                  {(transfer || !id) && lines.length === 0 && (
                    <tr>
                      <td
                        colSpan={5}
                        className="px-6 py-8 text-center text-sm text-muted"
                      >
                        Search or scan items to add them.
                      </td>
                    </tr>
                  )}
                  {list.rows?.map((l) => {
                    const over =
                      editing && Number(l.quantity || 0) > l.available;
                    const short =
                      l.got !== null && Number(l.got) < Number(l.sent);
                    return (
                      <tr key={l.variant_id}>
                        <td className="px-6 py-2.5">
                          <p className="font-semibold text-navy">{l.name}</p>
                          {l.sku && (
                            <p className="text-xs text-muted">SKU {l.sku}</p>
                          )}
                        </td>
                        {editing && (
                          <td className="px-4 py-2.5 text-right tabular-nums text-muted">
                            {qty(l.available)}
                          </td>
                        )}
                        <td className="px-4 py-2.5 text-right tabular-nums">
                          {editing ? (
                            <input
                              aria-label={`Quantity to send of ${l.name}`}
                              type="number"
                              min="0"
                              step={l.decimals ? "0.001" : "1"}
                              value={l.quantity}
                              onChange={(e) =>
                                setLine(l.variant_id, {
                                  quantity: e.target.value,
                                })
                              }
                              className={`${CELL_INPUT} ${over ? "border-rose-300 text-rose-600" : ""}`}
                            />
                          ) : (
                            qty(l.sent)
                          )}
                        </td>
                        {status === "in_transit" && canEdit && (
                          <td className="px-4 py-2.5">
                            <input
                              aria-label={`Received of ${l.name}`}
                              type="number"
                              min="0"
                              max={Number(l.sent)}
                              value={l.received}
                              onChange={(e) =>
                                setLine(l.variant_id, {
                                  received: e.target.value,
                                })
                              }
                              className={CELL_INPUT}
                            />
                          </td>
                        )}
                        {status === "received" && (
                          <td
                            className={`px-4 py-2.5 text-right font-semibold tabular-nums ${short ? "text-amber-600" : "text-navy"}`}
                          >
                            {qty(l.got)}
                            {short && (
                              <span className="ml-1 text-xs font-normal">
                                ({qty(Number(l.got) - Number(l.sent))})
                              </span>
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
            {lines.length > 0 && (
              <div className="border-t border-slate-100 px-6 py-3 text-right text-sm text-muted">
                {lines.length} {lines.length === 1 ? "item" : "items"} ·{" "}
                {qty(editing ? totalUnits : transfer?.units)} units
              </div>
            )}
            <TablePager
              {...list.pager}
              exportAs={exportOf<Line>(
                `transfer-${transfer?.number ?? "new"}`,
                [
                  ["Item", (l) => l.name],
                  ["SKU", (l) => l.sku],
                  ["Sent", (l) => num(editing ? l.quantity : l.sent)],
                  ["Received", (l) => num(l.got)],
                ],
                () => lines,
              )}
            />
          </Card>

          {canEdit && (
            <div className="flex flex-wrap justify-end gap-3">
              {transfer && (status === "draft" || status === "in_transit") && (
                <button onClick={cancel} disabled={busy} className={DANGER}>
                  Cancel transfer
                </button>
              )}
              {editing && (
                <>
                  <button
                    onClick={() => save(false)}
                    disabled={busy || from === to || !from}
                    className={SECONDARY}
                  >
                    Save draft
                  </button>
                  <button
                    onClick={() => save(true)}
                    disabled={busy || from === to || !from}
                    className={PRIMARY}
                  >
                    Send now
                  </button>
                </>
              )}
              {status === "in_transit" && (
                <button onClick={receive} disabled={busy} className={PRIMARY}>
                  Receive at {transfer?.to_name}
                </button>
              )}
            </div>
          )}
          {editing && from === to && from && (
            <p className="text-right text-sm text-rose-600">
              Pick two different locations.
            </p>
          )}
        </div>
      )}
    </ShopShell>
  );
}
