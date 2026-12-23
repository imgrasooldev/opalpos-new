"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { useFeedback } from "@/components/feedback";
import { SaveButton, SelectInput, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";

import { formatMoney, sendAdmin } from "../admin-kit";
import { exportOf, TablePager, useLocalPages } from "@/components/data-table";

/** Promo codes, OpalPOS credit and refunds (admin). */

export type Coupon = {
  id: string;
  code: string;
  description: string | null;
  percent_off: number | null;
  amount_off_cents: number | null;
  duration_months: number | null;
  max_redemptions: number | null;
  times_redeemed: number;
  redeem_by: string | null;
  is_active: boolean;
  created_by: string;
  created_at: string;
  usable: boolean;
};

type Discount = {
  code: string;
  percent_off: number | null;
  amount_off_cents: number | null;
  months_left: number | null;
  applied_by: string;
  created_at: string;
};

type CreditEntry = {
  id: string;
  amount_cents: number;
  reason: string;
  created_by: string;
  created_at: string;
};

type Extras = {
  discount: Discount | null;
  credit_cents: number;
  credits: CreditEntry[];
};

type GetJson = <T>(path: string) => Promise<T | null>;

export function offLabel(
  percent: number | null,
  amountCents: number | null,
  months: number | null,
) {
  const off =
    percent !== null
      ? `${percent}% off`
      : `${formatMoney(amountCents ?? 0)} off`;
  if (months === null) return `${off} every month`;
  return `${off} for ${months} month${months === 1 ? "" : "s"}`;
}

function toCents(value: FormDataEntryValue | null) {
  const text = String(value ?? "").replace(/[$,\s]/g, "");
  if (!text) return null;
  return Math.round(Number(text) * 100);
}

function day(iso: string) {
  return new Date(`${iso.slice(0, 10)}T00:00:00`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

export function Dialog({
  title,
  onSubmit,
  onClose,
  error,
  busy,
  label,
  children,
}: {
  title: string;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onClose: () => void;
  error: string | null;
  busy: boolean;
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-overlay p-4">
      <form
        onSubmit={onSubmit}
        className="max-h-[90vh] w-full max-w-lg space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-xl"
      >
        <h2 className="text-lg font-bold text-navy">{title}</h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        {children}
        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-muted hover:bg-slate-100"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>{label}</SaveButton>
        </div>
      </form>
    </div>
  );
}

// ---- Coupons tab ----

export function CouponsPanel({ getJson }: { getJson: GetJson }) {
  const feedback = useFeedback();
  const [coupons, setCoupons] = useState<Coupon[] | null>(null);
  const list = useLocalPages("coupons", coupons);
  const [adding, setAdding] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    getJson<Coupon[]>("billing/coupons").then(
      (rows) => active && setCoupons(rows ?? []),
    );
    return () => {
      active = false;
    };
  }, [getJson, version]);

  async function toggle(coupon: Coupon) {
    const { error } = await sendAdmin("PATCH", `billing/coupons/${coupon.id}`, {
      is_active: !coupon.is_active,
    });
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(coupon.is_active ? "Coupon turned off" : "Coupon turned on");
    setVersion((v) => v + 1);
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-4">
        <p className="text-sm text-muted">
          Promo codes take a percent or a dollar amount off the plan price on
          monthly invoices. Shops enter them on their Plan page, or you apply
          them from the business page.
        </p>
        <button
          type="button"
          onClick={() => setAdding(true)}
          className="inline-flex h-10 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90"
        >
          <Icon name="plus" className="h-4 w-4" />
          New coupon
        </button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase tracking-wide text-muted">
            <tr>
              <th className="px-6 py-3 font-semibold">Code</th>
              <th className="px-6 py-3 font-semibold">Discount</th>
              <th className="px-6 py-3 font-semibold">Used</th>
              <th className="px-6 py-3 font-semibold">Ends</th>
              <th className="px-6 py-3 font-semibold">Status</th>
              <th className="px-6 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {coupons === null && (
              <tr>
                <td colSpan={6} className="px-6 py-8 text-center text-muted">
                  Loading…
                </td>
              </tr>
            )}
            {coupons?.length === 0 && (
              <tr>
                <td colSpan={6} className="px-6 py-8 text-center text-muted">
                  No coupons yet. Make one, for example WELCOME50: 50% off for 3
                  months.
                </td>
              </tr>
            )}
            {list.rows?.map((coupon) => (
              <tr key={coupon.id} className="align-top">
                <td className="px-6 py-3">
                  <span className="rounded-md bg-slate-100 px-2 py-1 font-mono text-xs font-bold text-navy">
                    {coupon.code}
                  </span>
                  {coupon.description && (
                    <p className="mt-1 text-xs text-muted">
                      {coupon.description}
                    </p>
                  )}
                </td>
                <td className="px-6 py-3 font-medium text-navy">
                  {offLabel(
                    coupon.percent_off,
                    coupon.amount_off_cents,
                    coupon.duration_months,
                  )}
                </td>
                <td className="px-6 py-3 text-muted">
                  {coupon.times_redeemed}
                  {coupon.max_redemptions !== null &&
                    ` of ${coupon.max_redemptions}`}
                </td>
                <td className="px-6 py-3 text-muted">
                  {coupon.redeem_by ? day(coupon.redeem_by) : "No end date"}
                </td>
                <td className="px-6 py-3">
                  <span
                    className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                      coupon.usable
                        ? "bg-teal/10 text-teal"
                        : "bg-slate-100 text-slate-500"
                    }`}
                  >
                    {coupon.usable
                      ? "Active"
                      : coupon.is_active
                        ? "Used up / ended"
                        : "Off"}
                  </span>
                </td>
                <td className="px-6 py-3 text-right">
                  <button
                    type="button"
                    onClick={() => toggle(coupon)}
                    className="text-sm font-semibold text-accent hover:underline"
                  >
                    {coupon.is_active ? "Turn off" : "Turn on"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <TablePager
        {...list.pager}
        exportAs={exportOf<Coupon>(
          "coupons",
          [
            ["Code", (c) => c.code],
            ["Description", (c) => c.description],
            [
              "Discount",
              (c) =>
                offLabel(c.percent_off, c.amount_off_cents, c.duration_months),
            ],
            ["Used", (c) => c.times_redeemed],
            ["Limit", (c) => c.max_redemptions],
            ["Ends", (c) => c.redeem_by?.slice(0, 10)],
            ["Active", (c) => c.usable],
          ],
          () => coupons,
        )}
      />
      {adding && (
        <CouponDialog
          onClose={() => setAdding(false)}
          onDone={() => {
            setAdding(false);
            setVersion((v) => v + 1);
          }}
        />
      )}
    </div>
  );
}

function CouponDialog({
  onClose,
  onDone,
}: {
  onClose: () => void;
  onDone: () => void;
}) {
  const feedback = useFeedback();
  const [kind, setKind] = useState<"percent" | "amount">("percent");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const number = (name: string) => {
      const text = String(form.get(name) ?? "").trim();
      return text ? Number(text) : null;
    };
    const months = String(form.get("duration") ?? "");
    setBusy(true);
    setError(null);
    const { error: failed } = await sendAdmin("POST", "billing/coupons", {
      code: String(form.get("code") ?? "").trim(),
      description: String(form.get("description") ?? "").trim() || null,
      percent_off: kind === "percent" ? number("percent") : null,
      amount_off_cents: kind === "amount" ? toCents(form.get("amount")) : null,
      duration_months: months === "forever" ? null : Number(months),
      max_redemptions: number("max"),
      redeem_by: String(form.get("redeem_by") ?? "") || null,
    });
    setBusy(false);
    if (failed) {
      setError(failed);
      return;
    }
    feedback.toast("Coupon made");
    onDone();
  }

  return (
    <Dialog
      title="New coupon"
      onSubmit={submit}
      onClose={onClose}
      error={error}
      busy={busy}
      label="Make coupon"
    >
      <TextInput
        label="Code"
        name="code"
        required
        minLength={3}
        maxLength={30}
        pattern="[A-Za-z0-9][A-Za-z0-9_\-]{2,29}"
        placeholder="WELCOME50"
        hint="Letters, numbers, - and _. Shops type it in any case."
      />
      <TextInput
        label="Note (optional)"
        name="description"
        maxLength={200}
        placeholder="Trade show, December"
      />
      <div className="flex rounded-xl bg-slate-100 p-1">
        {(
          [
            ["percent", "Percent off"],
            ["amount", "Dollar amount off"],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setKind(key)}
            className={`h-8 flex-1 rounded-lg text-sm font-semibold ${
              kind === key ? "bg-white text-navy shadow-sm" : "text-muted"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        {kind === "percent" ? (
          <TextInput
            label="Percent off"
            name="percent"
            type="number"
            min={1}
            max={100}
            required
            placeholder="50"
            hint="100 = free"
          />
        ) : (
          <TextInput
            label="Amount off ($)"
            name="amount"
            inputMode="decimal"
            required
            pattern="\$?[0-9]+(\.[0-9]{1,2})?"
            placeholder="20.00"
          />
        )}
        <SelectInput
          label="For"
          name="duration"
          defaultValue="3"
          options={[
            ["1", "1 month"],
            ["2", "2 months"],
            ["3", "3 months"],
            ["6", "6 months"],
            ["12", "12 months"],
            ["forever", "Every month (forever)"],
          ]}
        />
        <TextInput
          label="Most uses (optional)"
          name="max"
          type="number"
          min={1}
          placeholder="No limit"
        />
        <TextInput
          label="Last day to use (optional)"
          name="redeem_by"
          type="date"
        />
      </div>
    </Dialog>
  );
}

// ---- Refund a payment ----

export function RefundDialog({
  payment,
  onClose,
  onDone,
}: {
  payment: {
    id: string;
    business_name: string;
    amount_cents: number;
    refunded_cents: number;
    method: string;
  };
  onClose: () => void;
  onDone: () => void;
}) {
  const feedback = useFeedback();
  const left = payment.amount_cents - payment.refunded_cents;
  const fromCredit = payment.method === "credit";
  const [toCredit, setToCredit] = useState(fromCredit);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    const { error: failed } = await sendAdmin(
      "POST",
      `billing/payments/${payment.id}/refunds`,
      {
        amount_cents: toCents(form.get("amount")),
        reason: String(form.get("reason") ?? "").trim(),
        to_credit: toCredit,
      },
    );
    setBusy(false);
    if (failed) {
      setError(failed);
      return;
    }
    feedback.toast("Refund recorded");
    onDone();
  }

  return (
    <Dialog
      title={`Refund ${payment.business_name}`}
      onSubmit={submit}
      onClose={onClose}
      error={error}
      busy={busy}
      label="Record refund"
    >
      <p className="text-sm text-muted">
        Up to {formatMoney(left)} of this {formatMoney(payment.amount_cents)}{" "}
        payment can be refunded.
      </p>
      <TextInput
        label="Amount ($)"
        name="amount"
        inputMode="decimal"
        required
        defaultValue={(left / 100).toFixed(2)}
        pattern="\$?[0-9]+(\.[0-9]{1,2})?"
      />
      <TextInput
        label="Reason"
        name="reason"
        required
        minLength={2}
        maxLength={200}
        placeholder="Charged twice"
      />
      <fieldset className="space-y-2">
        <legend className="text-xs font-semibold text-muted">
          Give it back
        </legend>
        {(
          [
            [
              false,
              "To the card / bank",
              "Send the money back yourself; this records it.",
            ],
            [true, "As OpalPOS credit", "Used on the shop's next invoices."],
          ] as const
        ).map(([value, label, hint]) => (
          <label
            key={label}
            className={`flex cursor-pointer items-start gap-3 rounded-xl p-3 ring-1 ${
              toCredit === value
                ? "bg-accent/5 ring-accent/40"
                : "ring-slate-200"
            } ${fromCredit && !value ? "cursor-not-allowed opacity-50" : ""}`}
          >
            <input
              type="radio"
              name="to"
              checked={toCredit === value}
              disabled={fromCredit && !value}
              onChange={() => setToCredit(value)}
              className="mt-1"
            />
            <span>
              <span className="block text-sm font-semibold text-navy">
                {label}
              </span>
              <span className="text-xs text-muted">{hint}</span>
            </span>
          </label>
        ))}
      </fieldset>
    </Dialog>
  );
}

// ---- Business page: promo code and credit ----

export function ShopSavingsCard({
  businessId,
  getJson,
}: {
  businessId: string;
  getJson: GetJson;
}) {
  const feedback = useFeedback();
  const [extras, setExtras] = useState<Extras | null>(null);
  const [dialog, setDialog] = useState<"" | "code" | "credit">("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    () => getJson<Extras>(`billing/shops/${businessId}/extras`).then(setExtras),
    [businessId, getJson],
  );

  useEffect(() => {
    load();
  }, [load]);

  async function removeCode() {
    const ok = await feedback.confirm({
      title: `Remove ${extras?.discount?.code}?`,
      message: "Next invoices will be at the full plan price.",
      confirmLabel: "Remove code",
      danger: true,
    });
    if (!ok) return;
    const { data, error: failed } = await sendAdmin<Extras>(
      "DELETE",
      `billing/shops/${businessId}/discount`,
    );
    if (failed) feedback.toast(failed, "error");
    else setExtras(data);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    const { data, error: failed } =
      dialog === "code"
        ? await sendAdmin<Extras>(
            "POST",
            `billing/shops/${businessId}/discount`,
            {
              code: String(form.get("code") ?? "").trim(),
            },
          )
        : await sendAdmin<Extras>(
            "POST",
            `billing/shops/${businessId}/credit`,
            {
              amount_cents:
                (toCents(form.get("amount")) ?? 0) *
                (form.get("take") === "1" ? -1 : 1),
              reason: String(form.get("reason") ?? "").trim(),
            },
          );
    setBusy(false);
    if (failed) {
      setError(failed);
      return;
    }
    setExtras(data);
    setDialog("");
    feedback.toast(dialog === "code" ? "Promo code applied" : "Credit saved");
  }

  if (!extras) return null;
  const discount = extras.discount;
  return (
    <div className="space-y-3">
      <div className="space-y-2 rounded-xl p-3 ring-1 ring-slate-200">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">
            Promo code
          </p>
          {discount ? (
            <>
              <p className="mt-1 font-mono text-sm font-bold text-navy">
                {discount.code}
              </p>
              <p className="text-xs text-muted">
                {offLabel(
                  discount.percent_off,
                  discount.amount_off_cents,
                  discount.months_left,
                )}
                {discount.months_left !== null && " left"} · by{" "}
                {discount.applied_by}
              </p>
            </>
          ) : (
            <p className="mt-1 text-sm text-muted">None</p>
          )}
        </div>
        <div className="flex gap-4 text-sm font-semibold">
          {discount && (
            <button
              type="button"
              onClick={removeCode}
              className="text-rose-600 hover:underline"
            >
              Remove
            </button>
          )}
          <button
            type="button"
            onClick={() => {
              setError(null);
              setDialog("code");
            }}
            className="text-accent hover:underline"
          >
            {discount ? "Change" : "Apply"}
          </button>
        </div>
      </div>
      <div className="space-y-2 rounded-xl p-3 ring-1 ring-slate-200">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">
            OpalPOS credit
          </p>
          <p className="mt-1 text-sm font-bold text-navy">
            {formatMoney(extras.credit_cents)}
          </p>
          {extras.credits[0] && (
            <p className="text-xs text-muted">
              Last: {extras.credits[0].amount_cents > 0 ? "+" : "−"}
              {formatMoney(Math.abs(extras.credits[0].amount_cents))},{" "}
              {extras.credits[0].reason}
            </p>
          )}
        </div>
        <button
          type="button"
          onClick={() => {
            setError(null);
            setDialog("credit");
          }}
          className="text-sm font-semibold text-accent hover:underline"
        >
          Add / remove
        </button>
      </div>

      {dialog === "code" && (
        <Dialog
          title="Apply a promo code"
          onSubmit={submit}
          onClose={() => setDialog("")}
          error={error}
          busy={busy}
          label="Apply"
        >
          <TextInput
            label="Code"
            name="code"
            required
            minLength={3}
            maxLength={30}
            autoFocus
            placeholder="WELCOME50"
            hint="Taken off the plan price on the next monthly invoices. Replaces the code the shop has now."
          />
        </Dialog>
      )}
      {dialog === "credit" && (
        <Dialog
          title="OpalPOS credit"
          onSubmit={submit}
          onClose={() => setDialog("")}
          error={error}
          busy={busy}
          label="Save"
        >
          <p className="text-sm text-muted">
            Credit pays the shop&apos;s next invoices by itself. Now:{" "}
            <b>{formatMoney(extras.credit_cents)}</b>.
          </p>
          <SelectInput
            label="Action"
            name="take"
            options={[
              ["0", "Add credit"],
              ["1", "Take credit away (correction)"],
            ]}
          />
          <TextInput
            label="Amount ($)"
            name="amount"
            inputMode="decimal"
            required
            pattern="\$?[0-9]+(\.[0-9]{1,2})?"
            placeholder="25.00"
          />
          <TextInput
            label="Reason"
            name="reason"
            required
            minLength={2}
            maxLength={200}
            placeholder="Sorry for the outage on Dec 3"
          />
        </Dialog>
      )}
    </div>
  );
}
