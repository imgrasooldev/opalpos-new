"use client";

import { useState } from "react";

import { Card } from "@/components/app-shell";
import { Toggle } from "@/components/form-bits";
import {
  SaveBar,
  SettingsFrame,
  SettingsLocked,
  useSettingsSection,
  type ShopSettings,
} from "@/components/settings-frame";
import { can, useShop } from "@/components/shop-shell";

type Notifications = NonNullable<ShopSettings["notifications"]>;
type AlertKey = keyof Notifications;

const ALERTS: {
  key: AlertKey;
  label: string;
  description: string;
  amount?: string;
}[] = [
  {
    key: "daily_summary",
    label: "Daily summary",
    description:
      "After closing: sales, refunds, payment types and top products for each location.",
  },
  {
    key: "low_stock",
    label: "Low stock",
    description:
      "Once a day, the products that fell below their reorder point.",
  },
  {
    key: "large_refund",
    label: "Large refund",
    description: "Right away, when one refund is more than",
    amount: "over",
  },
  {
    key: "cash_difference",
    label: "Cash drawer difference",
    description: "When the counted drawer at closing is off by more than",
    amount: "over",
  },
];

export default function NotificationsPage() {
  const shop = useShop();
  const section = useSettingsSection(shop, "notifications");
  const n = section.draft;
  const allowed = can(shop.me, "settings.edit");

  function setAlert(key: AlertKey, change: Partial<Notifications[AlertKey]>) {
    if (!n) return;
    section.set({ ...n, [key]: { ...n[key], ...change } });
  }

  return (
    <SettingsFrame
      shop={shop}
      active="/settings/notifications"
      title="Notifications"
      subtitle="Emails that keep you up to date when you aren't in the shop."
    >
      <SettingsLocked shop={shop} />
      {allowed && (
        <>
          <Card
            title="Email alerts"
            subtitle="Sent from OpalPOS. They start once sales and inventory are live in your shop."
          >
            {!n ? (
              <div className="h-48 animate-pulse rounded-xl bg-slate-100" />
            ) : (
              <ul className="divide-y divide-slate-100">
                {ALERTS.map((alert) => {
                  const value = n[alert.key] as Notifications["large_refund"];
                  return (
                    <li key={alert.key} className="py-2">
                      <Toggle
                        label={alert.label}
                        description={
                          alert.amount
                            ? `${alert.description} $${Number(value.over)}.`
                            : alert.description
                        }
                        checked={value.enabled}
                        onChange={(enabled) => setAlert(alert.key, { enabled })}
                      />
                      {value.enabled && (
                        <div className="mb-3 space-y-3 rounded-xl bg-slate-50 p-4">
                          {alert.amount && (
                            <label className="block">
                              <span className="text-xs font-semibold text-muted">
                                Amount ($)
                              </span>
                              <input
                                type="number"
                                min={0}
                                step="0.01"
                                value={value.over}
                                onChange={(e) =>
                                  setAlert(alert.key, {
                                    over: e.target.value || "0",
                                  })
                                }
                                className="mt-1.5 block h-10 w-32 rounded-xl border border-slate-200 bg-white px-3 text-sm"
                              />
                            </label>
                          )}
                          <Recipients
                            list={value.recipients}
                            onChange={(recipients) =>
                              setAlert(alert.key, { recipients })
                            }
                          />
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>
          <SaveBar
            dirty={section.dirty}
            busy={section.busy}
            onSave={section.save}
            onReset={section.reset}
          />
        </>
      )}
    </SettingsFrame>
  );
}

function Recipients({
  list,
  onChange,
}: {
  list: string[];
  onChange: (list: string[]) => void;
}) {
  const [email, setEmail] = useState("");
  const valid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());

  function add() {
    const value = email.trim().toLowerCase();
    if (!valid || list.includes(value) || list.length >= 10) return;
    onChange([...list, value]);
    setEmail("");
  }

  return (
    <div>
      <span className="text-xs font-semibold text-muted">Send to</span>
      <div className="mt-1.5 flex flex-wrap items-center gap-2">
        {list.map((address) => (
          <span
            key={address}
            className="inline-flex items-center gap-1.5 rounded-lg bg-white px-2.5 py-1 text-xs font-semibold text-navy ring-1 ring-slate-200"
          >
            {address}
            <button
              type="button"
              aria-label={`Remove ${address}`}
              onClick={() => onChange(list.filter((a) => a !== address))}
              className="text-slate-400 hover:text-rose-600"
            >
              ×
            </button>
          </span>
        ))}
        {list.length < 10 && (
          <span className="inline-flex items-center gap-1">
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              onKeyDown={(e) =>
                e.key === "Enter" && (e.preventDefault(), add())
              }
              placeholder="name@example.com"
              aria-label="Add email address"
              className="h-9 w-56 rounded-lg border border-slate-200 bg-white px-2 text-sm"
            />
            <button
              type="button"
              onClick={add}
              disabled={!valid}
              className="h-9 rounded-lg bg-white px-3 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40"
            >
              Add
            </button>
          </span>
        )}
      </div>
      {list.length === 0 && (
        <p className="mt-1 text-xs text-rose-600">
          Add at least one email address.
        </p>
      )}
    </div>
  );
}
