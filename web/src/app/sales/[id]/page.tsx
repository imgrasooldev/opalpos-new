"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";
import { Receipt, ReceiptPrintStyle } from "@/components/receipt";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { itemName, money, qty } from "@/lib/catalog";
import { openCashDrawer } from "@/lib/drawer-kick";
import type { Here } from "@/lib/registers";
import {
  cents,
  dollars,
  modifierWords,
  when,
  type PaymentSettings,
  type Sale,
} from "@/lib/sales";

const PRIMARY =
  "inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90 disabled:opacity-50";
const SECONDARY =
  "inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-50";

export default function SalePageView() {
  return (
    <Suspense>
      <SaleView />
    </Suspense>
  );
}

function SaleView() {
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const { id } = useParams<{ id: string }>();
  const [sale, setSale] = useState<Sale | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [returning, setReturning] = useState(false);

  const load = useCallback(async () => {
    const result = await request<Sale>("GET", `sales/${id}`);
    setSale(result.data);
    setError(result.data ? null : result.error);
  }, [id, request]);

  useEffect(() => {
    if (!me) return;
    let active = true;
    request<Sale>("GET", `sales/${id}`).then((result) => {
      if (!active) return;
      setSale(result.data);
      setError(result.data ? null : result.error);
    });
    return () => {
      active = false;
    };
  }, [me, id, request]);

  const left = sale
    ? sale.lines.reduce(
        (sum, l) => sum + Number(l.quantity) - Number(l.returned),
        0,
      )
    : 0;
  const canReturn = sale?.kind === "sale" && left > 0 && can(me, "sales.sell");

  return (
    <ShopShell
      shop={shop}
      active="/sales"
      title={
        sale
          ? `${sale.kind === "return" ? "Return" : "Sale"} ${sale.code}`
          : "Sale"
      }
      subtitle={
        sale
          ? `${when(sale.created_at)} · ${sale.branch_name}${sale.register_name ? ` · ${sale.register_name}` : ""}`
          : undefined
      }
      breadcrumb={["Sales", "Sales history", sale?.code ?? "…"]}
      actions={
        sale && (
          <div className="flex gap-2">
            <button onClick={() => window.print()} className={SECONDARY}>
              <Icon name="receipt" className="h-4 w-4" />
              Print receipt
            </button>
            {canReturn && (
              <button onClick={() => setReturning(true)} className={PRIMARY}>
                Return items
              </button>
            )}
          </div>
        )
      }
    >
      <ReceiptPrintStyle />
      {error && (
        <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
          {error}
        </p>
      )}
      {sale && (
        <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
          <div className="space-y-6">
            <Card>
              <div className="grid gap-4 p-6 sm:grid-cols-3">
                <Fact label="Cashier" value={sale.cashier ?? "—"} />
                <Fact
                  label="Customer"
                  value={
                    sale.customer_id ? (
                      <Link
                        href={`/customers/${sale.customer_id}`}
                        className="text-accent hover:underline"
                      >
                        {sale.customer_name}
                      </Link>
                    ) : (
                      "—"
                    )
                  }
                />
                <Fact
                  label="ID check"
                  value={
                    sale.age_check === "scanned"
                      ? "ID scanned"
                      : sale.age_check === "entered"
                        ? "Date of birth typed in"
                        : sale.age_check === "known"
                          ? "Customer checked before"
                          : "Not needed"
                  }
                />
                {sale.approved_by && (
                  <Fact label="Approved by" value={sale.approved_by} />
                )}
                {sale.original_id && (
                  <Fact
                    label="Return of"
                    value={
                      <Link
                        href={`/sales/${sale.original_id}`}
                        className="text-accent hover:underline"
                      >
                        {sale.original_code}
                      </Link>
                    }
                  />
                )}
                {sale.returns.length > 0 && (
                  <Fact label="Returns" value={sale.returns.join(", ")} />
                )}
                {sale.note && <Fact label="Note" value={sale.note} />}
              </div>
            </Card>
            <Card>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                    <tr>
                      <th className="px-6 py-3 text-left">Item</th>
                      <th className="px-6 py-3 text-right">Qty</th>
                      <th className="px-6 py-3 text-right">Price</th>
                      <th className="px-6 py-3 text-right">Discount</th>
                      <th className="px-6 py-3 text-right">Tax</th>
                      <th className="px-6 py-3 text-right">Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {sale.lines.map((line) => (
                      <tr key={line.id}>
                        <td className="px-6 py-3">
                          <p className="font-semibold text-navy">
                            {itemName(line.product_name, line.variant_name)}
                          </p>
                          {line.modifiers?.map((m, i) => (
                            <p key={i} className="text-xs text-navy">
                              + {modifierWords(m)}
                            </p>
                          ))}
                          <p className="text-xs text-muted">
                            {line.sku && `SKU ${line.sku}`}
                            {Number(line.returned) > 0 &&
                              ` · ${qty(line.returned)} returned`}
                            {sale.kind === "return" &&
                              !line.restock &&
                              " · not restocked"}
                            {line.cost !== null &&
                              ` · cost ${money(line.cost)}`}
                          </p>
                        </td>
                        <td className="px-6 py-3 text-right tabular-nums">
                          {qty(line.quantity)}
                        </td>
                        <td className="px-6 py-3 text-right tabular-nums">
                          {money(line.unit_price)}
                        </td>
                        <td className="px-6 py-3 text-right tabular-nums">
                          {Number(line.discount) > 0
                            ? `-${money(line.discount)}`
                            : "—"}
                        </td>
                        <td className="px-6 py-3 text-right tabular-nums">
                          {money(line.tax)}
                        </td>
                        <td className="px-6 py-3 text-right font-semibold tabular-nums">
                          {money(line.total)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
          <Receipt sale={sale} />
        </div>
      )}
      {returning && sale && (
        <ReturnDialog
          sale={sale}
          request={request}
          onClose={() => setReturning(false)}
          onDone={async (code, cash) => {
            setReturning(false);
            feedback.toast(`Return ${code} done`);
            load();
            if (!cash) return;
            // Cash goes back to the customer: open this register's drawer.
            const place = await request<Here>("GET", "register");
            const printer = place.data?.device.printer;
            const problem = printer ? await openCashDrawer(printer) : null;
            if (problem) feedback.toast(problem, "error");
          }}
        />
      )}
    </ShopShell>
  );
}

function Fact({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <p className="text-xs font-semibold uppercase tracking-wide text-muted">
        {label}
      </p>
      <p className="mt-1 text-sm text-navy">{value}</p>
    </div>
  );
}

type Request = ReturnType<typeof useShop>["request"];

function ReturnDialog({
  sale,
  request,
  onClose,
  onDone,
}: {
  sale: Sale;
  request: Request;
  onClose: () => void;
  onDone: (code: string, cash: boolean) => void;
}) {
  const open = sale.lines.filter(
    (l) => Number(l.quantity) - Number(l.returned) > 0,
  );
  const [picked, setPicked] = useState<
    Record<string, { quantity: number; restock: boolean }>
  >({});
  const [methods, setMethods] = useState<PaymentSettings["methods"]>([]);
  const [method, setMethod] = useState(sale.payments[0]?.method ?? "cash");
  const [pin, setPin] = useState("");
  const [needPin, setNeedPin] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    request<{ payments: PaymentSettings }>("GET", "settings").then((r) =>
      setMethods((r.data?.payments.methods ?? []).filter((m) => m.enabled)),
    );
  }, [request]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  // What comes back per unit: price after discounts plus the tax on it (the server works out the same).
  const refund = open.reduce((sum, line) => {
    const n = picked[line.id]?.quantity ?? 0;
    if (!n) return sum;
    const share = n / Number(line.quantity);
    const gross = Math.round(cents(line.unit_price) * n);
    return (
      sum +
      gross -
      Math.round(cents(line.discount) * share) +
      Math.round(cents(line.tax) * share)
    );
  }, 0);

  async function submit() {
    const lines = Object.entries(picked)
      .filter(([, v]) => v.quantity > 0)
      .map(([line_id, v]) => ({
        line_id,
        quantity: String(v.quantity),
        restock: v.restock,
      }));
    if (lines.length === 0) {
      setError("Pick what's coming back.");
      return;
    }
    setBusy(true);
    setError(null);
    const result = await request<Sale>(
      "POST",
      `register/sales/${sale.id}/return`,
      {
        lines,
        payments: [{ method, amount: dollars(refund) }],
        approval_pin: pin || null,
      },
    );
    setBusy(false);
    if (result.data) {
      onDone(result.data.code, method === "cash");
      return;
    }
    if (result.code === "approval_needed") {
      setNeedPin(true);
      setError("A return needs a manager. Ask a manager to type their PIN.");
      return;
    }
    if (result.code === "payments_dont_match") {
      setError(
        `${result.error} Cash refunds are rounded to the nickel; use another method or adjust.`,
      );
      return;
    }
    setError(
      result.code === "not_paired"
        ? "Returns are done on a register. Open this on a paired register."
        : result.error,
    );
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Return items"
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <div className="dialog-in relative max-h-[92vh] w-full max-w-2xl space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl">
        <h2 className="text-lg font-bold text-navy">
          Return items from {sale.code}
        </h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-600">
            {error}
          </p>
        )}
        <table className="w-full text-sm">
          <thead className="text-xs font-semibold uppercase tracking-wide text-muted">
            <tr>
              <th className="py-2 text-left">Item</th>
              <th className="py-2 text-right">Can return</th>
              <th className="py-2 text-right">Returning</th>
              <th className="py-2 text-center">Back on shelf</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {open.map((line) => {
              const max = Number(line.quantity) - Number(line.returned);
              const row = picked[line.id] ?? { quantity: 0, restock: true };
              return (
                <tr key={line.id}>
                  <td className="py-2.5 pr-3">
                    {itemName(line.product_name, line.variant_name)}
                    {line.modifiers?.map((m, i) => (
                      <span key={i} className="block text-xs text-muted">
                        + {modifierWords(m)}
                      </span>
                    ))}
                  </td>
                  <td className="py-2.5 text-right tabular-nums">{qty(max)}</td>
                  <td className="py-2.5 text-right">
                    <input
                      type="number"
                      min={0}
                      max={max}
                      aria-label={`Returning ${line.product_name}`}
                      value={row.quantity || ""}
                      onChange={(e) =>
                        setPicked((all) => ({
                          ...all,
                          [line.id]: {
                            ...row,
                            quantity: Math.min(
                              Math.max(Number(e.target.value) || 0, 0),
                              max,
                            ),
                          },
                        }))
                      }
                      className="h-9 w-20 rounded-lg border border-slate-200 px-2 text-right"
                    />
                  </td>
                  <td className="py-2.5 text-center">
                    <input
                      type="checkbox"
                      aria-label={`Put ${line.product_name} back on the shelf`}
                      checked={row.restock}
                      onChange={(e) =>
                        setPicked((all) => ({
                          ...all,
                          [line.id]: { ...row, restock: e.target.checked },
                        }))
                      }
                      className="h-4 w-4 accent-accent"
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <div className="flex flex-wrap gap-2">
          {methods.map((m) => (
            <button
              key={m.key}
              type="button"
              onClick={() => setMethod(m.key)}
              className={`h-10 min-w-24 flex-1 rounded-xl px-3 text-sm font-semibold ring-1 ${method === m.key ? "bg-accent text-white ring-accent" : "text-navy ring-slate-200"}`}
            >
              Refund {m.name}
            </button>
          ))}
        </div>
        {needPin && (
          <input
            type="password"
            inputMode="numeric"
            maxLength={4}
            aria-label="Manager PIN"
            placeholder="Manager PIN"
            value={pin}
            onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))}
            className="h-11 w-full rounded-xl border border-slate-200 px-3 text-center text-xl tracking-[0.5em]"
          />
        )}
        <div className="flex items-center justify-between gap-2">
          <p className="text-lg font-bold text-navy">
            Refund {money(dollars(refund))}
          </p>
          <div className="flex gap-2">
            <button onClick={onClose} className={SECONDARY}>
              Cancel
            </button>
            <button
              disabled={busy || refund <= 0 || (needPin && pin.length !== 4)}
              onClick={submit}
              className={PRIMARY}
            >
              {busy ? "Saving…" : "Give refund"}
            </button>
          </div>
        </div>
      </div>
    </div>,
    document.body,
  );
}
