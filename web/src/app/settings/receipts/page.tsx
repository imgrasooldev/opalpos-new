"use client";

import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { TextArea, Toggle } from "@/components/form-bits";
import {
  SaveBar,
  SettingsFrame,
  useSettingsSection,
  type ShopSettings,
} from "@/components/settings-frame";
import { useShop } from "@/components/shop-shell";

type Business = {
  name: string;
  phone: string | null;
  logo: string | null;
  address_line1: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
};
type Receipt = ShopSettings["receipt"];
type Numbering = ShopSettings["numbering"];

const DOCUMENTS: [keyof Numbering, string][] = [
  ["sale", "Sales"],
  ["refund", "Refunds"],
  ["purchase_order", "Purchase orders"],
  ["transfer", "Stock transfers"],
  ["adjustment", "Stock adjustments"],
];

function example(format: Numbering["sale"]): string {
  const year = format.include_year ? `${new Date().getFullYear()}-` : "";
  return `${format.prefix}${year}${String(format.next_number).padStart(format.digits, "0")}`;
}

export default function ReceiptsPage() {
  const shop = useShop();
  const receipt = useSettingsSection(shop, "receipt");
  const numbering = useSettingsSection(shop, "numbering");
  const [business, setBusiness] = useState<Business | null>(null);
  const { request } = shop;

  useEffect(() => {
    request<Business>("GET", "business").then(({ data }) => setBusiness(data));
  }, [request]);

  const r = receipt.draft;
  const n = numbering.draft;
  const setR = (change: Partial<Receipt>) =>
    r && receipt.set({ ...r, ...change });
  const setN = (key: keyof Numbering, change: Partial<Numbering["sale"]>) =>
    n && numbering.set({ ...n, [key]: { ...n[key], ...change } });
  const locked = !receipt.canEdit;

  return (
    <SettingsFrame
      shop={shop}
      active="/settings/receipts"
      title="Receipts & numbers"
      subtitle="What your printed and emailed receipts say, and how sales and orders are numbered."
    >
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0 space-y-6">
          <Card title="Receipt text">
            {!r ? (
              <div className="h-48 animate-pulse rounded-xl bg-slate-100" />
            ) : (
              <div className="space-y-4">
                <TextArea
                  label="Header (top of the receipt)"
                  value={r.header}
                  maxLength={300}
                  disabled={locked}
                  onChange={(e) => setR({ header: e.target.value })}
                  placeholder="e.g. Follow us @cloudninevapes"
                />
                <TextArea
                  label="Footer (bottom of the receipt)"
                  value={r.footer}
                  maxLength={300}
                  disabled={locked}
                  onChange={(e) => setR({ footer: e.target.value })}
                />
                <TextArea
                  label="Return policy"
                  value={r.return_policy}
                  maxLength={1000}
                  disabled={locked}
                  onChange={(e) => setR({ return_policy: e.target.value })}
                  placeholder="e.g. Unopened items can be returned within 14 days with the receipt. No returns on opened e-liquids."
                />
              </div>
            )}
          </Card>

          <Card title="What the receipt shows">
            {r && (
              <div className="divide-y divide-slate-100">
                <Toggle
                  label="Logo"
                  checked={r.show_logo}
                  disabled={locked}
                  onChange={(v) => setR({ show_logo: v })}
                />
                <Toggle
                  label="Location address"
                  checked={r.show_address}
                  disabled={locked}
                  onChange={(v) => setR({ show_address: v })}
                />
                <Toggle
                  label="Location phone"
                  checked={r.show_phone}
                  disabled={locked}
                  onChange={(v) => setR({ show_phone: v })}
                />
                <Toggle
                  label="Cashier name"
                  checked={r.show_cashier}
                  disabled={locked}
                  onChange={(v) => setR({ show_cashier: v })}
                />
                <Toggle
                  label="Tax breakdown"
                  description="Each tax on its own line, not only the total."
                  checked={r.show_tax_breakdown}
                  disabled={locked}
                  onChange={(v) => setR({ show_tax_breakdown: v })}
                />
                <Toggle
                  label="Use alternate names"
                  description="Print the alternate name of an item or modifier that has one."
                  checked={r.use_alternate_names ?? false}
                  disabled={locked}
                  onChange={(v) => setR({ use_alternate_names: v })}
                />
                <Toggle
                  label="Receipt barcode"
                  description="Scan it to find the sale quickly for a return or exchange."
                  checked={r.show_barcode}
                  disabled={locked}
                  onChange={(v) => setR({ show_barcode: v })}
                />
                <Toggle
                  label="Offer email and text receipts"
                  description="At checkout the customer can choose paper, email, text or no receipt."
                  checked={r.offer_digital}
                  disabled={locked}
                  onChange={(v) => setR({ offer_digital: v })}
                />
              </div>
            )}
            <SaveBar
              dirty={receipt.dirty}
              busy={receipt.busy}
              onSave={receipt.save}
              onReset={receipt.reset}
            />
          </Card>

          <Card
            title="Numbering"
            subtitle="Each sale, refund and order gets the next number. Numbers never repeat."
            flush
          >
            <div className="overflow-x-auto">
              <table className="w-full min-w-[620px] text-left text-sm">
                <thead className="border-y border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                  <tr>
                    <th className="px-6 py-3">Document</th>
                    <th className="px-3 py-3">Prefix</th>
                    <th className="px-3 py-3">Add year</th>
                    <th className="px-3 py-3">Digits</th>
                    <th className="px-3 py-3">Next number</th>
                    <th className="px-6 py-3">Looks like</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {!n && (
                    <tr>
                      <td colSpan={6} className="px-6 py-3">
                        <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  )}
                  {n &&
                    DOCUMENTS.map(([key, label]) => (
                      <tr key={key}>
                        <td className="px-6 py-2 font-semibold text-navy">
                          {label}
                        </td>
                        <td className="px-3 py-2">
                          <input
                            value={n[key].prefix}
                            maxLength={8}
                            disabled={locked}
                            aria-label={`${label} prefix`}
                            onChange={(e) =>
                              setN(key, {
                                prefix: e.target.value
                                  .toUpperCase()
                                  .replace(/[^A-Z0-9-]/g, ""),
                              })
                            }
                            className="h-9 w-24 rounded-lg border border-slate-200 px-2 text-sm uppercase"
                          />
                        </td>
                        <td className="px-3 py-2">
                          <input
                            type="checkbox"
                            checked={n[key].include_year}
                            disabled={locked}
                            aria-label={`${label}: add year`}
                            onChange={(e) =>
                              setN(key, { include_year: e.target.checked })
                            }
                            className="h-4 w-4 accent-accent"
                          />
                        </td>
                        <td className="px-3 py-2">
                          <select
                            value={n[key].digits}
                            disabled={locked}
                            aria-label={`${label} digits`}
                            onChange={(e) =>
                              setN(key, { digits: Number(e.target.value) })
                            }
                            className="h-9 rounded-lg border border-slate-200 px-2 text-sm"
                          >
                            {[3, 4, 5, 6, 7, 8].map((d) => (
                              <option key={d} value={d}>
                                {d}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td className="px-3 py-2">
                          <input
                            type="number"
                            min={1}
                            max={99999999}
                            value={n[key].next_number}
                            disabled={locked}
                            aria-label={`${label} next number`}
                            onChange={(e) =>
                              setN(key, {
                                next_number: Math.max(
                                  1,
                                  Number(e.target.value) || 1,
                                ),
                              })
                            }
                            className="h-9 w-28 rounded-lg border border-slate-200 px-2 text-sm"
                          />
                        </td>
                        <td className="px-6 py-2 font-mono text-xs text-navy">
                          {example(n[key])}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
            <div className="px-6 pb-4">
              <SaveBar
                dirty={numbering.dirty}
                busy={numbering.busy}
                onSave={numbering.save}
                onReset={numbering.reset}
              />
            </div>
          </Card>
        </div>

        <ReceiptPreview
          receipt={r}
          business={business}
          saleNumber={n ? example(n.sale) : "S-00001"}
        />
      </div>
    </SettingsFrame>
  );
}

function ReceiptPreview({
  receipt,
  business,
  saleNumber,
}: {
  receipt: Receipt | null;
  business: Business | null;
  saleNumber: string;
}) {
  if (!receipt)
    return <div className="h-96 animate-pulse rounded-2xl bg-slate-100" />;
  const address = business
    ? [
        business.address_line1,
        [business.city, business.state, business.postal_code]
          .filter(Boolean)
          .join(" "),
      ]
        .filter(Boolean)
        .join(", ")
    : "";
  return (
    <div className="xl:sticky xl:top-24 xl:self-start">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">
        Preview
      </p>
      <div className="theme-light mx-auto w-full max-w-[300px] bg-white px-5 py-6 font-mono text-[11px] leading-relaxed text-slate-800 shadow-lg ring-1 ring-slate-200">
        <div className="space-y-1 text-center">
          {receipt.show_logo && business?.logo && (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={business.logo}
              alt=""
              className="mx-auto mb-2 h-12 w-12 object-contain grayscale"
            />
          )}
          <p className="text-sm font-bold">{business?.name ?? "Your shop"}</p>
          {receipt.show_address && address && <p>{address}</p>}
          {receipt.show_phone && business?.phone && <p>{business.phone}</p>}
          {receipt.header && (
            <p className="whitespace-pre-line pt-1">{receipt.header}</p>
          )}
        </div>
        <p className="my-3 border-t border-dashed border-slate-300" />
        <div className="flex justify-between">
          <span>Receipt {saleNumber}</span>
          <span>12/31 2:30 PM</span>
        </div>
        {receipt.show_cashier && <p>Cashier: Sam</p>}
        <p className="my-3 border-t border-dashed border-slate-300" />
        <div className="space-y-1">
          <div className="flex justify-between">
            <span>Disposable vape 5000</span>
            <span>19.99</span>
          </div>
          <div className="flex justify-between">
            <span>E-liquid 30 ml</span>
            <span>14.99</span>
          </div>
        </div>
        <p className="my-3 border-t border-dashed border-slate-300" />
        <div className="space-y-1">
          <div className="flex justify-between">
            <span>Subtotal</span>
            <span>34.98</span>
          </div>
          {receipt.show_tax_breakdown ? (
            <>
              <div className="flex justify-between">
                <span>Sales tax 8.25%</span>
                <span>2.89</span>
              </div>
              <div className="flex justify-between">
                <span>E-liquid excise</span>
                <span>1.50</span>
              </div>
            </>
          ) : (
            <div className="flex justify-between">
              <span>Tax</span>
              <span>4.39</span>
            </div>
          )}
          <div className="flex justify-between text-xs font-bold">
            <span>Total</span>
            <span>$39.37</span>
          </div>
          <div className="flex justify-between">
            <span>Card ****4242</span>
            <span>39.37</span>
          </div>
        </div>
        {receipt.show_barcode && (
          <div
            className="mt-4 flex h-10 items-end justify-center gap-px"
            aria-hidden
          >
            {saleNumber.split("").flatMap((c, i) =>
              [2, 1, 3].map((w, j) => (
                <span
                  key={`${i}-${j}`}
                  className="h-full bg-slate-800"
                  style={{
                    width: ((c.charCodeAt(0) + j) % 3) + w > 3 ? 2 : 1,
                  }}
                />
              )),
            )}
          </div>
        )}
        {receipt.return_policy && (
          <p className="mt-3 whitespace-pre-line text-[10px] text-slate-600">
            {receipt.return_policy}
          </p>
        )}
        {receipt.footer && (
          <p className="mt-3 whitespace-pre-line text-center">
            {receipt.footer}
          </p>
        )}
      </div>
    </div>
  );
}
