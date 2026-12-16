"use client";

import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";

import { sendAdmin, timeAgo, type SubscriptionStatus } from "./admin-kit";

export type OnboardingStep = {
  key: string;
  label: string;
  done: boolean;
  done_at: string | null;
};

export type ShopOnboarding = {
  id: string;
  name: string;
  status: SubscriptionStatus;
  created_at: string;
  done: number;
  total: number;
  percent: number;
  stuck: boolean;
  next_step: string | null;
  steps: OnboardingStep[];
  last_nudged_at: string | null;
};

export function Progress({ shop }: { shop: ShopOnboarding }) {
  const tone =
    shop.done === shop.total
      ? "bg-teal"
      : shop.stuck
        ? "bg-amber-500"
        : "bg-accent";
  return (
    <div className="min-w-32">
      <div className="flex items-baseline justify-between text-xs">
        <span className="font-semibold text-navy">
          {shop.done} of {shop.total}
        </span>
        <span className="text-muted">{shop.percent}%</span>
      </div>
      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-100">
        <div
          className={`h-full rounded-full ${tone}`}
          style={{ width: `${Math.max(shop.percent, 3)}%` }}
        />
      </div>
    </div>
  );
}

/** Email the owner the steps left. The API allows one a day per shop. */
export function useRemind(onSent: (shop: ShopOnboarding) => void) {
  const feedback = useFeedback();
  const [busy, setBusy] = useState<string | null>(null);

  async function remind(shop: ShopOnboarding) {
    const ok = await feedback.confirm({
      title: `Email ${shop.name} a setup reminder?`,
      message: `The owner gets the ${shop.total - shop.done} steps left, with a link to each.`,
      confirmLabel: "Send email",
    });
    if (!ok) return;
    setBusy(shop.id);
    const { data, error } = await sendAdmin<ShopOnboarding>(
      "POST",
      `businesses/${shop.id}/onboarding/remind`,
    );
    setBusy(null);
    if (error || !data) {
      feedback.toast(error ?? "Could not send.", "error");
      return;
    }
    feedback.toast("Reminder sent to the owner.");
    onSent(data);
  }

  return { remind, busy };
}

export function RemindButton({
  shop,
  busy,
  onRemind,
}: {
  shop: ShopOnboarding;
  busy: boolean;
  onRemind: () => void;
}) {
  const [now] = useState(() => Date.now());
  if (shop.done === shop.total) return null;
  const recent =
    shop.last_nudged_at &&
    now - new Date(shop.last_nudged_at).getTime() < 86_400_000;
  return (
    <div className="text-right">
      <button
        type="button"
        disabled={busy || Boolean(recent)}
        onClick={onRemind}
        className="inline-flex h-8 items-center gap-1.5 whitespace-nowrap rounded-lg px-3 text-xs font-semibold text-accent ring-1 ring-accent/30 hover:bg-accent/5 disabled:cursor-not-allowed disabled:opacity-50"
      >
        <Icon name="mail" className="h-3.5 w-3.5" />
        {busy ? "Sending…" : "Remind"}
      </button>
      {shop.last_nudged_at && (
        <p className="mt-1 text-[11px] text-muted">
          Sent {timeAgo(shop.last_nudged_at)}
        </p>
      )}
    </div>
  );
}

/** Business page: the setup checklist of one shop. */
export function SetupProgressCard({
  shop,
  canRemind,
  onChange,
}: {
  shop: ShopOnboarding | null;
  canRemind: boolean;
  onChange: (shop: ShopOnboarding) => void;
}) {
  const { remind, busy } = useRemind(onChange);
  return (
    <Card title="Setup progress" subtitle="What the shop has set up so far.">
      {!shop ? (
        <div className="h-32 animate-pulse rounded-xl bg-slate-100" />
      ) : (
        <div className="space-y-4">
          <Progress shop={shop} />
          <ul className="space-y-2 text-sm">
            {shop.steps.map((step) => (
              <li key={step.key} className="flex items-start gap-2">
                <span
                  className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full ${
                    step.done
                      ? "bg-teal text-white"
                      : "ring-1 ring-inset ring-slate-300"
                  }`}
                >
                  {step.done && <Icon name="check" className="h-3 w-3" />}
                </span>
                <span className={step.done ? "text-muted" : "text-navy"}>
                  {step.label}
                </span>
              </li>
            ))}
          </ul>
          {shop.stuck && (
            <p className="rounded-xl bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-700">
              Signed up {timeAgo(shop.created_at)} and not finished.
            </p>
          )}
          {canRemind && (
            <RemindButton
              shop={shop}
              busy={busy === shop.id}
              onRemind={() => remind(shop)}
            />
          )}
        </div>
      )}
    </Card>
  );
}

/** Loads and shows one shop's setup checklist (business page). */
export function ShopSetupProgress({
  businessId,
  getJson,
  canRemind,
}: {
  businessId: string;
  getJson: <T>(path: string) => Promise<T | null>;
  canRemind: boolean;
}) {
  const [shop, setShop] = useState<ShopOnboarding | null>(null);
  useEffect(() => {
    let active = true;
    getJson<ShopOnboarding>(`businesses/${businessId}/onboarding`).then(
      (r) => active && setShop(r),
    );
    return () => {
      active = false;
    };
  }, [businessId, getJson]);
  return (
    <SetupProgressCard shop={shop} canRemind={canRemind} onChange={setShop} />
  );
}
