"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { Icon, type IconName } from "@/components/icons";
import type { useShop } from "@/components/shop-shell";
import { priceLabel, type ShopAddon } from "@/lib/addons";

const ICONS: Record<string, IconName> = {
  rewards: "sparkles",
  tips: "coin",
  card_machines: "card",
};

/** Where an add-on is set up once the shop can use it. */
const SETTINGS: Record<string, string> = {
  rewards: "/settings/rewards",
  tips: "/settings/payments",
  card_machines: "/settings/card-machines",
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
    >
      <ul className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
        {!addons &&
          [0, 1, 2].map((i) => (
            <li key={i} className="h-52 animate-pulse rounded-2xl bg-slate-100" />
          ))}
        {addons?.map((addon) => {
          const settings = SETTINGS[addon.code];
          const canFlip = isOwner && (addon.available || addon.is_on);
          return (
            <li
              key={addon.code}
              className="flex flex-col overflow-hidden rounded-2xl bg-white ring-1 ring-slate-200 transition hover:shadow-[0_8px_24px_rgba(15,23,42,0.08)]"
            >
              <div className="flex flex-1 gap-4 p-5">
                <span className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-accent/10 text-accent">
                  <Icon
                    name={ICONS[addon.code] ?? "sparkles"}
                    className="h-8 w-8"
                  />
                </span>
                <div className="min-w-0">
                  <h3 className="text-base font-bold text-navy">
                    {addon.name}
                  </h3>
                  <p className="mt-0.5 text-sm font-semibold tabular-nums text-navy">
                    {addon.free ? "Free" : priceLabel(addon.price_monthly_cents)}
                  </p>
                  <p className="mt-2 text-sm text-muted">{addon.description}</p>
                </div>
              </div>
              <div className="flex min-h-14 items-center justify-between gap-3 border-t border-slate-100 bg-slate-50 px-5 py-3">
                <span
                  className={`flex items-center gap-1.5 text-xs font-semibold ${addon.is_on ? "text-teal" : addon.in_trial ? "text-amber-700" : "text-muted"}`}
                >
                  {addon.is_on && <Icon name="check" className="h-3.5 w-3.5" />}
                  {addon.is_on
                    ? "On"
                    : addon.in_trial
                      ? "Free in your trial"
                      : "Off"}
                </span>
                <span className="flex items-center gap-3">
                  {isOwner && addon.usable && settings && (
                    <Link
                      href={settings}
                      aria-label={`${addon.name} settings`}
                      className="text-xs font-semibold text-accent hover:underline"
                    >
                      Settings
                    </Link>
                  )}
                  {canFlip && (
                    <button
                      type="button"
                      disabled={busy === addon.code}
                      onClick={() => flip(addon)}
                      aria-label={`Turn ${addon.is_on ? "off" : "on"} ${addon.name}`}
                      className={`h-8 whitespace-nowrap rounded-lg px-3 text-xs font-semibold ring-1 disabled:opacity-40 ${addon.is_on ? "bg-white text-navy ring-slate-200 hover:bg-slate-100" : "bg-accent text-white ring-accent hover:bg-accent/90"}`}
                    >
                      {addon.is_on ? "Turn off" : "Turn on"}
                    </button>
                  )}
                </span>
              </div>
            </li>
          );
        })}
      </ul>
      {!isOwner && (
        <p className="mt-5 text-xs text-muted">
          Only the shop owner can turn add-ons on or off.
        </p>
      )}
    </Card>
  );
}
