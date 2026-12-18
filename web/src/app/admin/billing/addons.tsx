"use client";

import { useCallback, useEffect, useState } from "react";

import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";
import { priceLabel, type AdminAddon, type ShopAddon } from "@/lib/addons";

import { sendAdmin } from "../admin-kit";

type GetJson = <T>(path: string) => Promise<T | null>;

const BUTTON =
  "rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40";

/** Plans page: every add-on, its monthly price, and how many shops have it. */
export function AddonPrices({
  getJson,
  canEdit,
}: {
  getJson: GetJson;
  canEdit: boolean;
}) {
  const feedback = useFeedback();
  const [addons, setAddons] = useState<AdminAddon[] | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [price, setPrice] = useState("");

  const load = useCallback(
    () => getJson<AdminAddon[]>("addons").then((list) => setAddons(list ?? [])),
    [getJson],
  );
  useEffect(() => {
    load();
  }, [load]);

  async function save(addon: AdminAddon, body: Partial<AdminAddon>) {
    const { error } = await sendAdmin("PATCH", `addons/${addon.code}`, body);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${addon.name} saved`);
    setEditing(null);
    await load();
  }

  return (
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
            <Icon name="sparkles" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="font-semibold text-navy">
              {addon.name}
              {!addon.is_active && (
                <span className="ml-2 rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-semibold text-slate-600">
                  Not offered
                </span>
              )}
            </p>
            <p className="text-xs text-muted">{addon.description}</p>
            <p className="mt-0.5 text-xs text-muted">
              {addon.shops} shop{addon.shops === 1 ? "" : "s"} on ·{" "}
              {addon.paying} paying
            </p>
          </div>
          {editing === addon.code ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const cents = Math.round(Number(price) * 100);
                if (!Number.isFinite(cents) || cents < 0) return;
                save(addon, { price_monthly_cents: cents });
              }}
              className="flex items-center gap-2"
            >
              <span className="text-sm text-muted">$</span>
              <input
                autoFocus
                inputMode="decimal"
                aria-label={`${addon.name} price per month`}
                value={price}
                onChange={(e) =>
                  setPrice(e.target.value.replace(/[^\d.]/g, ""))
                }
                className="h-9 w-24 rounded-lg border border-slate-200 px-2 text-sm"
              />
              <span className="text-xs text-muted">/month</span>
              <button className={BUTTON}>Save</button>
              <button
                type="button"
                onClick={() => setEditing(null)}
                className={BUTTON}
              >
                Cancel
              </button>
            </form>
          ) : (
            <>
              <span className="text-sm font-semibold tabular-nums text-navy">
                {priceLabel(addon.price_monthly_cents)}
              </span>
              {canEdit && (
                <div className="flex gap-2">
                  <button
                    onClick={() => {
                      setPrice((addon.price_monthly_cents / 100).toString());
                      setEditing(addon.code);
                    }}
                    className={BUTTON}
                  >
                    Change price
                  </button>
                  <button
                    onClick={() => save(addon, { is_active: !addon.is_active })}
                    className={BUTTON}
                  >
                    {addon.is_active ? "Stop offering" : "Offer again"}
                  </button>
                </div>
              )}
            </>
          )}
        </li>
      ))}
    </ul>
  );
}

/** A shop's page: which add-ons it has; turn one on (paid or free) or off. */
export function ShopAddonsCard({
  businessId,
  getJson,
}: {
  businessId: string;
  getJson: GetJson;
}) {
  const feedback = useFeedback();
  const [addons, setAddons] = useState<ShopAddon[] | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    getJson<ShopAddon[]>(`addons/shops/${businessId}`).then(
      (list) => active && setAddons(list ?? []),
    );
    return () => {
      active = false;
    };
  }, [businessId, getJson]);

  async function set(addon: ShopAddon, on: boolean, free: boolean) {
    setBusy(true);
    const { data, error } = await sendAdmin<ShopAddon[]>(
      "PUT",
      `addons/shops/${businessId}/${addon.code}`,
      { on, free },
    );
    setBusy(false);
    if (error || !data) {
      feedback.toast(error ?? "Couldn't save", "error");
      return;
    }
    setAddons(data);
    feedback.toast(`${addon.name} ${on ? (free ? "on, free" : "on") : "off"}`);
  }

  return (
    <ul className="space-y-3">
      {!addons && <li className="h-10 animate-pulse rounded-lg bg-slate-100" />}
      {addons?.map((addon) => (
        <li key={addon.code} className="flex flex-wrap items-center gap-3">
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-navy">{addon.name}</p>
            <p className="text-xs text-muted">
              {addon.is_on
                ? addon.free
                  ? "On · free"
                  : `On · ${priceLabel(addon.price_monthly_cents)}`
                : addon.in_trial
                  ? "In the free trial"
                  : "Off"}
            </p>
          </div>
          {addon.is_on ? (
            <>
              <button
                disabled={busy}
                onClick={() => set(addon, true, !addon.free)}
                className={BUTTON}
              >
                {addon.free ? "Charge for it" : "Make free"}
              </button>
              <button
                disabled={busy}
                onClick={() => set(addon, false, false)}
                className={`${BUTTON} text-rose-600`}
              >
                Turn off
              </button>
            </>
          ) : (
            <>
              <button
                disabled={busy}
                onClick={() => set(addon, true, false)}
                className={BUTTON}
              >
                Turn on
              </button>
              <button
                disabled={busy}
                onClick={() => set(addon, true, true)}
                className={BUTTON}
              >
                Give free
              </button>
            </>
          )}
        </li>
      ))}
    </ul>
  );
}
