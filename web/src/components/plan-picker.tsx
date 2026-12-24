"use client";

import { Icon } from "@/components/icons";

export type PlanChoice = {
  id: string;
  code: string;
  name: string;
  price_monthly_cents: number;
  max_branches: number | null;
  max_users: number | null;
  max_products: number | null;
  is_public: boolean;
};

function price(cents: number) {
  return (cents / 100).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: cents % 100 ? 2 : 0,
  });
}

function upTo(limit: number | null, one: string, many: string) {
  if (limit === null) return `Unlimited ${many}`;
  return `${limit === 1 ? "" : "Up to "}${limit.toLocaleString("en-US")} ${limit === 1 ? one : many}`;
}

/** Does this plan have room for that many stores? */
export function fits(plan: PlanChoice, stores: number) {
  return plan.max_branches === null || plan.max_branches >= stores;
}

/** The usual trial plan if it has room for the stores, else the cheapest plan that does. */
export function suggestPlan(
  plans: PlanChoice[],
  trialPlanId: string | null,
  stores = 1,
): string | null {
  const room = plans.filter((plan) => fits(plan, stores));
  const usual = room.find((plan) => plan.id === trialPlanId);
  const cheapest = [...room].sort(
    (a, b) => a.price_monthly_cents - b.price_monthly_cents,
  )[0];
  return (usual ?? cheapest)?.id ?? null;
}

/** One plan to pick, with its price and limits. Plans too small for the stores can't be picked. */
export function PlanPicker({
  plans,
  value,
  onChange,
  stores = 1,
}: {
  plans: PlanChoice[];
  value: string | null;
  onChange: (id: string) => void;
  stores?: number;
}) {
  return (
    <div role="radiogroup" aria-label="Plan" className="space-y-2.5">
      {plans.map((plan) => {
        const room = fits(plan, stores);
        const picked = room && plan.id === value;
        return (
          <label
            key={plan.id}
            className={`flex items-center gap-3 rounded-xl p-4 transition focus-within:ring-2 focus-within:ring-accent ${
              picked
                ? "bg-accent/5 ring-2 ring-accent"
                : room
                  ? "cursor-pointer bg-white ring-1 ring-slate-200 hover:ring-slate-300"
                  : "cursor-not-allowed bg-slate-50 ring-1 ring-slate-200"
            }`}
          >
            <input
              type="radio"
              name="plan"
              value={plan.id}
              checked={picked}
              disabled={!room}
              onChange={() => onChange(plan.id)}
              className="sr-only"
            />
            <span
              aria-hidden
              className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full ${
                picked ? "bg-accent text-white" : "ring-1 ring-slate-300"
              }`}
            >
              {picked && <Icon name="check" className="h-3 w-3" />}
            </span>
            <span className="min-w-0 flex-1">
              <span
                className={`block text-sm font-bold ${room ? "text-navy" : "text-muted"}`}
              >
                {plan.name}
                {!plan.is_public && (
                  <span className="ml-2 text-xs font-medium text-muted">
                    Hidden from shops
                  </span>
                )}
              </span>
              <span className="mt-0.5 block text-xs text-muted">
                {upTo(plan.max_branches, "store", "stores")} ·{" "}
                {upTo(plan.max_users, "user", "users")} ·{" "}
                {upTo(plan.max_products, "product", "products")}
              </span>
              {room && plan.price_monthly_cents === 0 && (
                <span className="mt-0.5 block text-xs font-semibold text-teal">
                  Stays free after the trial
                </span>
              )}
              {!room && (
                <span className="mt-0.5 block text-xs font-semibold text-rose-600">
                  Too small for {stores} stores
                </span>
              )}
            </span>
            <span className="shrink-0 text-right">
              <span
                className={`block text-base font-bold ${room ? "text-navy" : "text-muted"}`}
              >
                {price(plan.price_monthly_cents)}
              </span>
              <span className="block text-xs text-muted">a month</span>
            </span>
          </label>
        );
      })}
    </div>
  );
}
