"use client";

import { code128 } from "@/lib/barcode";
import { itemName, money, qty } from "@/lib/catalog";
import { showPhone } from "@/lib/customers";
import { modifierWords, otherDiscount, when, type Sale } from "@/lib/sales";

/** Prints only the receipt, on an 80 mm roll (also fine on Letter paper). */
export function ReceiptPrintStyle() {
  return (
    <style>{`
      @media print {
        @page { size: 80mm auto; margin: 4mm; }
        body * { visibility: hidden !important; }
        #receipt-print, #receipt-print * { visibility: visible !important; }
        main { position: static !important; }
        #receipt-print { position: absolute; left: 0; top: 0; width: 72mm; box-shadow: none !important; border: 0 !important; }
      }
    `}</style>
  );
}

function Barcode({ text }: { text: string }) {
  const { bars, width } = code128(text);
  return (
    <svg
      viewBox={`0 0 ${width} 40`}
      className="mx-auto h-10 w-48"
      role="img"
      aria-label={`Barcode ${text}`}
    >
      {bars.map(([x, w]) => (
        <rect key={x} x={x} y={0} width={w} height={40} fill="#000" />
      ))}
    </svg>
  );
}

function Row({
  label,
  value,
  strong,
}: {
  label: string;
  value: string;
  strong?: boolean;
}) {
  return (
    <div
      className={`flex justify-between gap-3 ${strong ? "text-base font-bold" : ""}`}
    >
      <span>{label}</span>
      <span className="tabular-nums">{value}</span>
    </div>
  );
}

export function Receipt({ sale }: { sale: Sale }) {
  const r = sale.receipt;
  const refund = sale.kind === "return";
  return (
    <div
      id="receipt-print"
      className="theme-light mx-auto w-full max-w-[320px] space-y-3 rounded-xl border border-slate-200 bg-white p-5 font-mono text-[12px] leading-snug text-black"
    >
      <div className="text-center">
        {r.show_logo && r.logo && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={r.logo}
            alt=""
            className="mx-auto mb-2 h-12 object-contain"
          />
        )}
        <p className="text-sm font-bold">{r.name}</p>
        <p>{r.location}</p>
        {r.show_address && r.address.map((line) => <p key={line}>{line}</p>)}
        {r.show_phone && r.phone && <p>{showPhone(r.phone)}</p>}
        {r.header && <p className="mt-2 whitespace-pre-line">{r.header}</p>}
      </div>
      <div className="border-t border-dashed border-slate-400 pt-2">
        <p className="font-bold">
          {refund ? "RETURN" : "RECEIPT"} {sale.code}
        </p>
        <p>{when(sale.created_at)}</p>
        {sale.register_name && <p>Register: {sale.register_name}</p>}
        {r.show_cashier && sale.cashier && <p>Cashier: {sale.cashier}</p>}
        {sale.customer_name && <p>Customer: {sale.customer_name}</p>}
        {sale.original_code && <p>For sale {sale.original_code}</p>}
      </div>
      <div className="space-y-1.5 border-t border-dashed border-slate-400 pt-2">
        {sale.lines.map((line) => (
          <div key={line.id}>
            <p>
              {itemName(
                line.receipt_name || line.product_name,
                line.variant_name,
              )}
            </p>
            {line.modifiers?.map((m, i) => (
              <p key={i} className="pl-2">
                + {modifierWords(m, r.use_alternate_names)}
              </p>
            ))}
            <div className="flex justify-between pl-2">
              <span>
                {qty(line.quantity)} x {money(line.unit_price)}
              </span>
              <span className="tabular-nums">
                {money(Number(line.quantity) * Number(line.unit_price))}
              </span>
            </div>
            {Number(line.discount) > 0 && (
              <div className="flex justify-between pl-2">
                <span>Discount</span>
                <span>-{money(line.discount)}</span>
              </div>
            )}
            {refund && !line.restock && <p className="pl-2">(not restocked)</p>}
          </div>
        ))}
      </div>
      <div className="space-y-0.5 border-t border-dashed border-slate-400 pt-2">
        <Row label="Subtotal" value={money(sale.subtotal)} />
        {sale.offers?.map((o) => (
          <Row key={o.name} label={o.name} value={`-${money(o.amount)}`} />
        ))}
        {otherDiscount(sale) > 0 && (
          <Row label="Discounts" value={`-${money(otherDiscount(sale))}`} />
        )}
        {r.show_tax_breakdown
          ? sale.taxes.map((t) => (
              <Row key={t.name} label={t.name} value={money(t.amount)} />
            ))
          : Number(sale.tax) > 0 && <Row label="Tax" value={money(sale.tax)} />}
        {Number(sale.tip) > 0 && <Row label="Tip" value={money(sale.tip)} />}
        {Number(sale.rounding) !== 0 && (
          <Row label="Cash rounding" value={money(sale.rounding)} />
        )}
        <Row
          label={refund ? "REFUND" : "TOTAL"}
          value={money(sale.total)}
          strong
        />
      </div>
      <div className="space-y-0.5 border-t border-dashed border-slate-400 pt-2">
        {sale.payments.map((p, i) => (
          <div key={i}>
            <Row label={p.name} value={money(p.tendered ?? p.amount)} />
            {p.reference && <p className="text-[11px]">{p.reference}</p>}
            {Number(p.change) > 0 && (
              <Row label="Change" value={money(p.change)} />
            )}
          </div>
        ))}
      </div>
      {Number(sale.reward) > 0 && (
        <p className="text-center">
          Reward: {sale.points_used} points for {money(sale.reward)} off
        </p>
      )}
      {sale.points_balance !== null && sale.points_balance !== undefined && (
        <p className="text-center">
          {sale.points_earned > 0 && `Points earned: ${sale.points_earned} · `}
          Points balance: {sale.points_balance}
        </p>
      )}
      {sale.age_check && sale.age_check !== "known" && (
        <p className="text-center">ID checked</p>
      )}
      {r.return_policy && (
        <p className="whitespace-pre-line border-t border-dashed border-slate-400 pt-2 text-center">
          {r.return_policy}
        </p>
      )}
      {r.footer && (
        <p className="whitespace-pre-line text-center">{r.footer}</p>
      )}
      {r.show_barcode && <Barcode text={sale.code} />}
    </div>
  );
}
