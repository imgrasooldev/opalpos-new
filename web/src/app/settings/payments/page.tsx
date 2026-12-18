"use client";

import { useEffect, useState } from "react";

import { AddonNeeded } from "@/components/addon-needed";

import { Card } from "@/components/app-shell";
import { SelectInput, Toggle } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import {
  SaveBar,
  SettingsFrame,
  useSettingsSection,
  type ShopSettings,
} from "@/components/settings-frame";
import { useShop } from "@/components/shop-shell";
import type { ShopAddon } from "@/lib/addons";

type Payments = ShopSettings["payments"];
const BUILT_IN = ["cash", "card", "check", "gift_card", "store_credit"];
const HINTS: Record<string, string> = {
  cash: "Opens the cash drawer and shows change due.",
  card: "Credit and debit cards through your card reader.",
  check: "Records the check number.",
  gift_card: "Your shop's gift cards.",
  store_credit: "Credit from returns, kept on the customer's account.",
};

export default function PaymentsPage() {
  const shop = useShop();
  const section = useSettingsSection(shop, "payments");
  const { request } = shop;
  const [tipsAddon, setTipsAddon] = useState<ShopAddon | null>(null);
  const [newMethod, setNewMethod] = useState("");
  const [newCash, setNewCash] = useState("");
  const p = section.draft;
  const locked = !section.canEdit;
  const set = (change: Partial<Payments>) =>
    p && section.set({ ...p, ...change });

  useEffect(() => {
    let active = true;
    request<ShopAddon[]>("GET", "addons").then(({ data }) => {
      if (active) setTipsAddon(data?.find((a) => a.code === "tips") ?? null);
    });
    return () => {
      active = false;
    };
  }, [request]);
  const tipsOff = tipsAddon !== null && !tipsAddon.usable;

  function move(index: number, by: number) {
    if (!p) return;
    const list = [...p.methods];
    const [item] = list.splice(index, 1);
    list.splice(index + by, 0, item);
    set({ methods: list });
  }

  function addMethod() {
    const name = newMethod.trim();
    if (!p || !name) return;
    const base = `custom_${name
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_|_$/g, "")}`.slice(0, 30);
    let key = base;
    for (let i = 2; p.methods.some((m) => m.key === key); i += 1)
      key = `${base.slice(0, 27)}_${i}`;
    set({ methods: [...p.methods, { key, name, enabled: true }] });
    setNewMethod("");
  }

  function addCash() {
    const value = Math.round(Number(newCash));
    if (!p || !value || value < 1 || value > 1000) return;
    set({
      quick_cash: [...new Set([...p.quick_cash, value])].sort((a, b) => a - b),
    });
    setNewCash("");
  }

  return (
    <SettingsFrame
      shop={shop}
      active="/settings/payments"
      title="Payments"
      subtitle="How customers can pay, the quick cash buttons and tips."
    >
      <Card
        title="Payment types"
        subtitle="Shown at checkout in this order. Built-in types can be turned off."
      >
        {!p ? (
          <div className="h-48 animate-pulse rounded-xl bg-slate-100" />
        ) : (
          <>
            <ul className="divide-y divide-slate-100">
              {p.methods.map((m, i) => (
                <li key={m.key} className="flex items-center gap-3 py-3">
                  <div className="flex flex-col">
                    <button
                      type="button"
                      aria-label={`Move ${m.name} up`}
                      disabled={locked || i === 0}
                      onClick={() => move(i, -1)}
                      className="text-slate-400 hover:text-navy disabled:opacity-30"
                    >
                      <Icon name="chevronDown" className="h-4 w-4 rotate-180" />
                    </button>
                    <button
                      type="button"
                      aria-label={`Move ${m.name} down`}
                      disabled={locked || i === p.methods.length - 1}
                      onClick={() => move(i, 1)}
                      className="text-slate-400 hover:text-navy disabled:opacity-30"
                    >
                      <Icon name="chevronDown" className="h-4 w-4" />
                    </button>
                  </div>
                  <div className="min-w-0 flex-1">
                    <Toggle
                      label={m.name}
                      description={
                        HINTS[m.key] ??
                        "Your own payment type, e.g. Zelle or Venmo."
                      }
                      checked={m.enabled}
                      disabled={locked}
                      onChange={(enabled) =>
                        set({
                          methods: p.methods.map((x) =>
                            x.key === m.key ? { ...x, enabled } : x,
                          ),
                        })
                      }
                    />
                  </div>
                  {!BUILT_IN.includes(m.key) && !locked && (
                    <button
                      type="button"
                      aria-label={`Remove ${m.name}`}
                      onClick={() =>
                        set({
                          methods: p.methods.filter((x) => x.key !== m.key),
                        })
                      }
                      className="rounded-lg p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                    >
                      <Icon name="trash" className="h-4 w-4" />
                    </button>
                  )}
                </li>
              ))}
            </ul>
            {!locked && p.methods.length < 15 && (
              <div className="mt-3 flex gap-2">
                <input
                  value={newMethod}
                  maxLength={30}
                  onChange={(e) => setNewMethod(e.target.value)}
                  onKeyDown={(e) =>
                    e.key === "Enter" && (e.preventDefault(), addMethod())
                  }
                  placeholder="Add your own, e.g. Zelle"
                  aria-label="New payment type"
                  className="h-10 w-full max-w-xs rounded-xl border border-slate-200 px-3 text-sm"
                />
                <button
                  type="button"
                  onClick={addMethod}
                  className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                >
                  Add
                </button>
              </div>
            )}
          </>
        )}
      </Card>

      <Card
        title="Cash"
        subtitle="Quick buttons on the cash screen, besides “Exact amount”"
      >
        {p && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              {p.quick_cash.map((amount) => (
                <span
                  key={amount}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-100 px-3 py-1.5 text-sm font-semibold text-navy"
                >
                  ${amount}
                  {!locked && (
                    <button
                      type="button"
                      aria-label={`Remove $${amount}`}
                      onClick={() =>
                        set({
                          quick_cash: p.quick_cash.filter((a) => a !== amount),
                        })
                      }
                      className="text-slate-400 hover:text-rose-600"
                    >
                      ×
                    </button>
                  )}
                </span>
              ))}
              {!locked && p.quick_cash.length < 8 && (
                <span className="inline-flex items-center gap-1">
                  <input
                    type="number"
                    min={1}
                    max={1000}
                    value={newCash}
                    onChange={(e) => setNewCash(e.target.value)}
                    onKeyDown={(e) =>
                      e.key === "Enter" && (e.preventDefault(), addCash())
                    }
                    placeholder="$"
                    aria-label="New quick cash amount"
                    className="h-9 w-20 rounded-lg border border-slate-200 px-2 text-sm"
                  />
                  <button
                    type="button"
                    onClick={addCash}
                    className="h-9 rounded-lg px-3 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                  >
                    Add
                  </button>
                </span>
              )}
            </div>
            <SelectInput
              label="Cash rounding"
              value={p.cash_rounding}
              disabled={locked}
              onChange={(e) =>
                set({
                  cash_rounding: e.target.value as Payments["cash_rounding"],
                })
              }
              options={[
                ["none", "No rounding (exact cents)"],
                ["nickel", "Round cash totals to the nearest 5¢"],
              ]}
              hint="Pennies are no longer made in the US; many shops round cash sales to 5¢. Card sales are never rounded."
              className="max-w-md"
            />
          </div>
        )}
      </Card>

      <Card
        title="Tips"
        subtitle="Ask customers for a tip on the card reader or customer screen"
      >
        {tipsOff && tipsAddon && (
          <div className="mb-4">
            <AddonNeeded addon={tipsAddon} />
          </div>
        )}
        {p && (
          <div className="space-y-2">
            <Toggle
              label="Ask for tips"
              checked={p.tips.enabled && !tipsOff}
              disabled={locked || (tipsOff && !p.tips.enabled)}
              onChange={(enabled) => set({ tips: { ...p.tips, enabled } })}
            />
            {p.tips.enabled && (
              <>
                <div className="flex flex-wrap items-end gap-3">
                  {[0, 1, 2].map((i) => (
                    <label key={i} className="block">
                      <span className="text-xs font-semibold text-muted">
                        Option {i + 1} (%)
                      </span>
                      <input
                        type="number"
                        min={1}
                        max={100}
                        value={p.tips.percents[i] ?? ""}
                        disabled={locked}
                        onChange={(e) => {
                          const list = [...p.tips.percents];
                          const value = Number(e.target.value);
                          if (value) list[i] = value;
                          else list.splice(i, 1);
                          set({
                            tips: { ...p.tips, percents: list.filter(Boolean) },
                          });
                        }}
                        className="mt-1.5 block h-10 w-24 rounded-xl border border-slate-200 px-3 text-sm"
                      />
                    </label>
                  ))}
                </div>
                <Toggle
                  label="Allow a custom tip amount"
                  checked={p.tips.allow_custom}
                  disabled={locked}
                  onChange={(allow_custom) =>
                    set({ tips: { ...p.tips, allow_custom } })
                  }
                />
              </>
            )}
          </div>
        )}
      </Card>

      <SaveBar
        dirty={section.dirty}
        busy={section.busy}
        onSave={section.save}
        onReset={section.reset}
      />
    </SettingsFrame>
  );
}
