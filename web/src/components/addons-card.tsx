"use client";

import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { Icon, type IconName } from "@/components/icons";
import type { useShop } from "@/components/shop-shell";
import { priceLabel, type ShopAddon } from "@/lib/addons";

const ICONS: Record<string, IconName> = {
  rewards: "sparkles",
  tips: "card",
  card_machines: "card",
};

/** Plan & billing: add-ons over the plan; the owner turns them on and off. */
export function AddonsCard({
  request,
  isOwner,
}: {
  request: ReturnType<typeof useShop>["request"];
  isOwner: boolean;
}) {
  const feedback = useFeedback();
  const [addons, setAddons] = useState<ShopAddon[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    request<ShopAddon[]>("GET", "addons").then(
      ({ data }) => active && setAddons(data ?? []),
    );
    return () => {
      active = false;
    };
  }, [request]);

  async function flip(addon: ShopAddon) {
    const on = !addon.is_on;
    const ok = await feedback.confirm({
      title: on ? `Turn on ${addon.name}?` : `Turn off ${addon.name}?`,
      message: on
        ? addon.free
          ? "It's free for your shop."
          : `${priceLabel(addon.price_monthly_cents)} is added to your monthly invoice from the next one.`
        : addon.in_trial
          ? "You keep it until your free trial ends."
          : "It stops working right away and is left off your next invoices.",
      confirmLabel: on ? "Turn on" : "Turn off",
      danger: !on,
    });
    if (!ok) return;
    setBusy(addon.code);
    const { data, error } = await request<ShopAddon[]>(
      "PUT",
      `addons/${addon.code}`,
      { on },
    );
    setBusy(null);
    if (error || !data) {
      feedback.toast(error ?? "Couldn't save", "error");
      return;
    }
    setAddons(data);
    feedback.toast(`${addon.name} ${on ? "is on" : "is off"}`);
  }

  const trial = addons?.some((a) => a.in_trial);

  return (
    <Card
      title="Add-ons"
      subtitle={
        trial
          ? "Extras over your plan. You can try all of them during the free trial; turn on the ones you want to keep."
          : "Extras over your plan, added to your monthly invoice."
      }
      flush
    >
      <ul className="divide-y divide-slate-100">
        {!addons && (
          <li className="px-6 py-4">
            <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
          </li>
        )}
        {addons?.map((addon) => (
          <li
            key={addon.code}
            className="flex flex-wrap items-center gap-4 px-6 py-4"
          >
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
              <Icon name={ICONS[addon.code] ?? "sparkles"} />
            </span>
            <div className="min-w-0 flex-1">
              <p className="font-semibold text-navy">{addon.name}</p>
              <p className="text-xs text-muted">{addon.description}</p>
            </div>
            <span className="text-sm font-semibold tabular-nums text-navy">
              {addon.free ? "Free" : priceLabel(addon.price_monthly_cents)}
            </span>
            <span
              className={`rounded-full px-2.5 py-1 text-xs font-semibold ${addon.is_on ? "bg-teal/10 text-teal" : addon.in_trial ? "bg-amber-50 text-amber-700" : "bg-slate-100 text-slate-600"}`}
            >
              {addon.is_on ? "On" : addon.in_trial ? "In trial" : "Off"}
            </span>
            {isOwner && (addon.available || addon.is_on) && (
              <button
                disabled={busy === addon.code}
                onClick={() => flip(addon)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 disabled:opacity-40 ${addon.is_on ? "text-rose-600 ring-slate-200 hover:bg-slate-50" : "bg-accent text-white ring-accent hover:bg-accent/90"}`}
              >
                {addon.is_on ? "Turn off" : "Turn on"}
              </button>
            )}
          </li>
        ))}
      </ul>
      {!isOwner && (
        <p className="border-t border-slate-100 px-6 py-3 text-xs text-muted">
          Only the shop owner can turn add-ons on or off.
        </p>
      )}
    </Card>
  );
}
