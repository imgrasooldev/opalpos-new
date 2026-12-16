"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton } from "@/components/form-bits";
import { Icon } from "@/components/icons";

type Savings = {
  discount: { code: string; applied_by: string } | null;
  summary: string | null;
  credit_cents: number;
};

type Request = <T>(
  method: "GET" | "POST",
  path: string,
  body?: unknown,
) => Promise<{ data: T | null; error: string | null }>;

function dollars(cents: number) {
  return (cents / 100).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
  });
}

/** Plan page: enter a promo code, and see the running one and the OpalPOS credit. */
export function PromoCodeCard({ request }: { request: Request }) {
  const feedback = useFeedback();
  const [savings, setSavings] = useState<Savings | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    request<Savings>("GET", "subscription/discount").then(
      ({ data }) => active && setSavings(data),
    );
    return () => {
      active = false;
    };
  }, [request]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const code = String(new FormData(form).get("code") ?? "").trim();
    setBusy(true);
    setError(null);
    const { data, error: failed } = await request<Savings>(
      "POST",
      "subscription/discount",
      { code },
    );
    setBusy(false);
    if (failed) {
      setError(failed);
      return;
    }
    setSavings(data);
    form.reset();
    feedback.toast("Promo code applied");
  }

  if (!savings) return null;
  return (
    <Card title="Promo code & credit" subtitle="Savings on your OpalPOS bills">
      <div className="space-y-4">
        {savings.discount ? (
          <div className="flex items-center gap-3 rounded-xl bg-teal/5 p-3 ring-1 ring-teal/20">
            <Icon name="sparkles" className="h-5 w-5 shrink-0 text-teal" />
            <div>
              <p className="font-mono text-sm font-bold text-navy">
                {savings.discount.code}
              </p>
              <p className="text-xs text-muted">
                {savings.summary}
                {savings.summary?.includes("for ") ? " left" : ""}
              </p>
            </div>
          </div>
        ) : null}
        {savings.credit_cents > 0 && (
          <p className="text-sm text-navy">
            OpalPOS credit: <b>{dollars(savings.credit_cents)}</b>
            <span className="block text-xs text-muted">
              Used on your next invoices by itself.
            </span>
          </p>
        )}
        <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
          <label className="block min-w-48 flex-1">
            <span className="text-xs font-semibold text-muted">
              {savings.discount ? "Have another code?" : "Have a promo code?"}
            </span>
            <input
              name="code"
              required
              minLength={3}
              maxLength={30}
              pattern="[A-Za-z0-9][A-Za-z0-9_\-]{2,29}"
              placeholder="Enter code"
              className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 font-mono text-sm uppercase text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
            />
          </label>
          <SaveButton busy={busy}>Apply</SaveButton>
        </form>
        {error && <p className="text-sm text-rose-600">{error}</p>}
      </div>
    </Card>
  );
}
