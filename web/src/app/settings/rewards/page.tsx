"use client";

import { useEffect, useState } from "react";

import { AddonNeeded } from "@/components/addon-needed";
import { Card } from "@/components/app-shell";
import { TextInput, Toggle } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import {
  SaveBar,
  SettingsFrame,
  useSettingsSection,
  type ShopSettings,
} from "@/components/settings-frame";
import { useShop } from "@/components/shop-shell";
import type { ShopAddon } from "@/lib/addons";
import { money } from "@/lib/catalog";

type Rewards = ShopSettings["rewards"];

export default function RewardSettingsPage() {
  const shop = useShop();
  const { request } = shop;
  const section = useSettingsSection(shop, "rewards");
  const [addon, setAddon] = useState<ShopAddon | null>(null);
  const d = section.draft;
  const off = addon !== null && !addon.usable;
  const locked = !section.canEdit || off;
  const set = (change: Partial<Rewards>) =>
    d && section.set({ ...d, ...change });

  useEffect(() => {
    let active = true;
    request<ShopAddon[]>("GET", "addons").then(({ data }) => {
      if (active) setAddon(data?.find((a) => a.code === "rewards") ?? null);
    });
    return () => {
      active = false;
    };
  }, [request]);

  // An example: what a $20 sale earns and what 1 reward is worth.
  const example = d ? 20 * d.points_per_dollar : 0;

  return (
    <SettingsFrame
      shop={shop}
      active="/settings/rewards"
      title="Reward points"
      subtitle="Customers earn points on what they spend and use them for money off."
    >
      {off && addon && <AddonNeeded addon={addon} />}

      <Card>
        <div className="flex items-start gap-4">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
            <Icon name="sparkles" />
          </span>
          <p className="text-sm text-muted">
            Add the customer to the sale and they earn points on what they pay
            before tax. When they have enough, tap <b>Use points</b> on the
            register for money off. Returns take back the points their items
            earned. See and change a customer&apos;s points on their page.
          </p>
        </div>
      </Card>

      <Card title="Earning and spending">
        {!d ? (
          <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
        ) : (
          <div className="space-y-5 py-2">
            <div className="grid gap-4 sm:grid-cols-3">
              <TextInput
                label="Points per $1 spent"
                type="number"
                min={1}
                max={100}
                value={d.points_per_dollar}
                disabled={locked}
                onChange={(e) =>
                  set({ points_per_dollar: Number(e.target.value) || 1 })
                }
              />
              <TextInput
                label="Points for a reward"
                type="number"
                min={1}
                value={d.reward_points}
                disabled={locked}
                onChange={(e) =>
                  set({ reward_points: Number(e.target.value) || 1 })
                }
              />
              <TextInput
                label="Reward is worth ($)"
                type="number"
                min={0.01}
                step="0.01"
                value={d.reward_value}
                disabled={locked}
                onChange={(e) => set({ reward_value: e.target.value })}
              />
            </div>
            <p className="rounded-xl bg-slate-50 px-4 py-3 text-sm text-navy">
              A {money("20")} sale earns <b>{example} points</b>.{" "}
              {d.reward_points} points take{" "}
              <b>{money(d.reward_value || "0")}</b> off.
            </p>
            <Toggle
              label="Points on the receipt"
              description="Print the points earned and the customer's balance."
              checked={d.show_on_receipt}
              disabled={locked}
              onChange={(show_on_receipt) => set({ show_on_receipt })}
            />
          </div>
        )}
      </Card>

      {!off && (
        <SaveBar
          dirty={section.dirty}
          busy={section.busy}
          onSave={section.save}
          onReset={section.reset}
        />
      )}
    </SettingsFrame>
  );
}
