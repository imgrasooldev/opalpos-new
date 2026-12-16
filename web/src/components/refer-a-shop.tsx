"use client";

import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";

type Referrals = {
  enabled: boolean;
  code: string;
  link: string;
  reward_cents: number;
  signed_up: number;
  rewarded: number;
  earned_cents: number;
  shops: {
    name: string;
    status: "signed_up" | "rewarded";
    joined_at: string;
    reward_cents: number;
  }[];
};

type Request = <T>(
  method: "GET",
  path: string,
) => Promise<{ data: T | null; error: string | null }>;

const dollars = (cents: number) =>
  (cents / 100).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: cents % 100 ? 2 : 0,
  });

/** Plan page (owners): share a link; both shops get credit after the new shop's first payment. */
export function ReferAShopCard({ request }: { request: Request }) {
  const feedback = useFeedback();
  const [data, setData] = useState<Referrals | null>(null);

  useEffect(() => {
    let active = true;
    request<Referrals>("GET", "referrals").then(
      ({ data }) => active && setData(data),
    );
    return () => {
      active = false;
    };
  }, [request]);

  if (!data || !data.enabled) return null;

  async function copy() {
    if (!data) return;
    try {
      await navigator.clipboard.writeText(data.link);
      feedback.toast("Link copied.");
    } catch {
      feedback.toast("Could not copy. Select the link and copy it.", "error");
    }
  }

  const reward = dollars(data.reward_cents);
  return (
    <Card
      title="Refer a shop"
      subtitle={
        data.reward_cents > 0
          ? `Know another shop owner? When they join with your link and pay their first bill, you both get ${reward} credit.`
          : "Know another shop owner? Share your link."
      }
    >
      <div className="flex flex-col gap-2 sm:flex-row">
        <input
          readOnly
          value={data.link}
          onFocus={(event) => event.currentTarget.select()}
          className="h-10 min-w-0 flex-1 rounded-xl border border-slate-200 bg-slate-50 px-3 font-mono text-sm text-navy outline-none"
        />
        <button
          type="button"
          onClick={copy}
          className="h-10 shrink-0 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90"
        >
          Copy link
        </button>
      </div>
      <p className="mt-2 text-xs text-muted">
        Your code: <span className="font-mono text-navy">{data.code}</span>
      </p>

      <div className="mt-5 grid grid-cols-3 gap-3 text-center">
        {[
          ["Joined", String(data.signed_up)],
          ["Rewarded", String(data.rewarded)],
          ["Credit earned", dollars(data.earned_cents)],
        ].map(([label, value]) => (
          <div key={label} className="rounded-xl bg-slate-50 px-3 py-3">
            <p className="text-lg font-bold text-navy">{value}</p>
            <p className="text-xs text-muted">{label}</p>
          </div>
        ))}
      </div>

      {data.shops.length > 0 && (
        <ul className="mt-4 divide-y divide-slate-100 text-sm">
          {data.shops.map((s) => (
            <li
              key={`${s.name}-${s.joined_at}`}
              className="flex items-center justify-between gap-3 py-2"
            >
              <span className="min-w-0 truncate text-navy">{s.name}</span>
              <span
                className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold ${
                  s.status === "rewarded"
                    ? "bg-teal/10 text-teal"
                    : "bg-slate-100 text-slate-500"
                }`}
              >
                {s.status === "rewarded"
                  ? `+${dollars(s.reward_cents)}`
                  : "Waiting for first payment"}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
