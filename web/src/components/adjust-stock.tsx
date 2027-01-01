"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { SelectInput, TextInput } from "@/components/form-bits";
import { blockEnterSubmit } from "@/components/form-validation";
import { Icon } from "@/components/icons";
import { VariantPicker } from "@/components/item-bits";
import type { Shop } from "@/components/shop-shell";
import { itemName, qty, type Location } from "@/lib/catalog";

export type AdjustLine = {
  variant_id: string;
  name: string;
  on_hand: number | null;
  decimals: boolean;
  quantity: string;
  // Received only: the batch's expiry date (yyyy-mm-dd) and code.
  expires_on?: string;
  lot_code?: string;
};

const REASON_HELP: Record<string, [string, string, number]> = {
  received: [
    "Stock received",
    "New stock came in (without a purchase order).",
    1,
  ],
  returned: [
    "Restock return",
    "A customer returned it and it can be sold again.",
    1,
  ],
  recount: [
    "Inventory recount",
    "You counted it: the count becomes the new stock.",
    0,
  ],
  damaged: ["Damaged", "Broken or leaking.", -1],
  expired: [
    "Expired",
    "Past its expiry date (batches: use the Expiry page).",
    -1,
  ],
  theft: ["Theft", "Stolen.", -1],
  lost: ["Lost", "Missing for another reason.", -1],
};

/** Change stock for one or more items at one location, with a reason (like Square's Adjust stock). */
export function AdjustStockDialog({
  shop,
  locations,
  startLocation,
  startLines,
  onClose,
  onDone,
}: {
  shop: Shop;
  locations: Location[];
  startLocation: string;
  startLines: AdjustLine[];
  onClose: () => void;
  onDone: () => Promise<void>;
}) {
  const { request } = shop;
  const [branch, setBranch] = useState(startLocation || locations[0]?.id || "");
  const [reason, setReason] = useState("received");
  const [note, setNote] = useState("");
  const [lines, setLines] = useState<AdjustLine[]>(startLines);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [label, help, sign] = REASON_HELP[reason];

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  // Counts on hand are per location: refresh them when the location changes.
  useEffect(() => {
    if (!branch || !lines.length) return;
    let live = true;
    Promise.all(
      lines.map((line) =>
        request<{ variant_id: string; stock: string | null }[]>(
          "GET",
          `variants?${new URLSearchParams({ search: line.name.split(" · ")[0], branch_id: branch, limit: "50" })}`,
        ),
      ),
    ).then((results) => {
      if (!live) return;
      setLines((current) =>
        current.map((line, i) => {
          const hit = results[i].data?.find(
            (h) => h.variant_id === line.variant_id,
          );
          return hit
            ? {
                ...line,
                on_hand: hit.stock === null ? null : Number(hit.stock),
              }
            : line;
        }),
      );
    });
    return () => {
      live = false;
    };
    // Only when the location changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [branch]);

  async function submit() {
    setError(null);
    const ready = lines.filter((l) => l.quantity.trim() !== "");
    if (!ready.length) {
      setError("Enter a quantity for at least one item.");
      return;
    }
    setBusy(true);
    const { error: problem } = await request("POST", "inventory/adjust", {
      branch_id: branch,
      reason,
      note: note.trim() || null,
      lines: ready.map((l) => ({
        variant_id: l.variant_id,
        quantity: l.quantity.trim(),
        ...(reason === "received" && l.expires_on
          ? { expires_on: l.expires_on, lot_code: l.lot_code?.trim() || null }
          : {}),
      })),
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
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
        onKeyDown={blockEnterSubmit}
        className="dialog-in relative flex max-h-[92vh] w-full max-w-3xl flex-col rounded-2xl bg-white shadow-2xl"
      >
        <div className="space-y-4 overflow-y-auto p-6">
          <h2 className="text-lg font-bold text-navy">Adjust stock</h2>
          {error && (
            <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
              {error}
            </p>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            {locations.length > 1 && (
              <SelectInput
                label="Location"
                value={branch}
                onChange={(e) => setBranch(e.target.value)}
                options={locations.map((l) => [l.id, l.name])}
              />
            )}
            <SelectInput
              label="Reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              options={Object.entries(REASON_HELP).map(([key, [name]]) => [
                key,
                name,
              ])}
              hint={help}
            />
          </div>
          <VariantPicker
            shop={shop}
            branchId={branch}
            onlyTracked
            onPick={(hit) =>
              setLines((current) =>
                current.some((l) => l.variant_id === hit.variant_id)
                  ? current.map((l) =>
                      l.variant_id === hit.variant_id && hit.pack
                        ? {
                            ...l,
                            quantity: String(
                              Number(l.quantity || 0) + hit.pack.units,
                            ),
                          }
                        : l,
                    )
                  : [
                      ...current,
                      {
                        variant_id: hit.variant_id,
                        name: itemName(hit.product_name, hit.variant_name),
                        on_hand: hit.stock === null ? null : Number(hit.stock),
                        decimals: hit.allow_decimal,
                        // A scanned carton says how many.
                        quantity:
                          hit.pack && hit.pack.units > 1
                            ? String(hit.pack.units)
                            : "",
                      },
                    ],
              )
            }
          />
          <div className="overflow-hidden rounded-xl border border-slate-200">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-4 py-2.5">Item</th>
                  <th className="px-3 py-2.5 text-right">In stock</th>
                  <th className="w-32 px-3 py-2.5">
                    {sign > 0 ? "Add" : sign < 0 ? "Remove" : "Counted"}
                  </th>
                  {reason === "received" && (
                    <th className="w-40 px-3 py-2.5">Expires (optional)</th>
                  )}
                  <th className="px-3 py-2.5 text-right">New stock</th>
                  <th className="w-10" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {lines.length === 0 && (
                  <tr>
                    <td
                      colSpan={reason === "received" ? 6 : 5}
                      className="px-4 py-6 text-center text-sm text-muted"
                    >
                      Search or scan items to add them.
                    </td>
                  </tr>
                )}
                {lines.map((line) => {
                  const amount = Number(line.quantity || 0);
                  const now = line.on_hand ?? 0;
                  const after =
                    line.quantity === ""
                      ? null
                      : sign === 0
                        ? amount
                        : now + sign * amount;
                  return (
                    <tr key={line.variant_id}>
                      <td className="px-4 py-2 font-semibold text-navy">
                        {line.name}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums text-muted">
                        {qty(now)}
                      </td>
                      <td className="px-3 py-2">
                        <input
                          aria-label={`Quantity for ${line.name}`}
                          type="number"
                          min="0"
                          max="10000000"
                          step={line.decimals ? "0.001" : "1"}
                          value={line.quantity}
                          onChange={(e) =>
                            setLines((current) =>
                              current.map((l) =>
                                l.variant_id === line.variant_id
                                  ? { ...l, quantity: e.target.value }
                                  : l,
                              ),
                            )
                          }
                          className="h-9 w-full rounded-lg border border-slate-200 px-2 text-sm outline-none focus:border-accent focus:ring-2 focus:ring-accent/10"
                        />
                      </td>
                      {reason === "received" && (
                        <td className="px-3 py-2">
                          <input
                            aria-label={`Expiry date for ${line.name}`}
                            type="date"
                            value={line.expires_on ?? ""}
                            onChange={(e) =>
                              setLines((current) =>
                                current.map((l) =>
                                  l.variant_id === line.variant_id
                                    ? { ...l, expires_on: e.target.value }
                                    : l,
                                ),
                              )
                            }
                            className="h-9 w-full rounded-lg border border-slate-200 px-2 text-sm outline-none focus:border-accent focus:ring-2 focus:ring-accent/10"
                          />
                          {line.expires_on && (
                            <input
                              aria-label={`Batch number for ${line.name}`}
                              placeholder="Batch / lot (optional)"
                              maxLength={60}
                              value={line.lot_code ?? ""}
                              onChange={(e) =>
                                setLines((current) =>
                                  current.map((l) =>
                                    l.variant_id === line.variant_id
                                      ? { ...l, lot_code: e.target.value }
                                      : l,
                                  ),
                                )
                              }
                              className="mt-1 h-8 w-full rounded-lg border border-slate-200 px-2 text-xs outline-none focus:border-accent focus:ring-2 focus:ring-accent/10"
                            />
                          )}
                        </td>
                      )}
                      <td
                        className={`px-3 py-2 text-right font-semibold tabular-nums ${
                          after !== null && after < 0
                            ? "text-rose-600"
                            : "text-navy"
                        }`}
                      >
                        {after === null ? "—" : qty(after)}
                      </td>
                      <td className="pr-3">
                        <button
                          type="button"
                          aria-label={`Remove ${line.name}`}
                          onClick={() =>
                            setLines((c) =>
                              c.filter((l) => l.variant_id !== line.variant_id),
                            )
                          }
                          className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                        >
                          <Icon name="trash" className="h-4 w-4" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <TextInput
            label="Note (optional)"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            maxLength={255}
            placeholder={
              reason === "received"
                ? "e.g. Invoice 4471 from the distributor"
                : "Why?"
            }
          />
        </div>
        <div className="flex justify-end gap-3 border-t border-slate-100 px-6 py-4">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy || !branch}
            className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
          >
            {busy ? "Saving…" : `Save · ${label}`}
          </button>
        </div>
      </form>
    </div>,
    document.body,
  );
}
