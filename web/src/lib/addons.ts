/** Add-ons a shop can turn on over its plan (GET /addons). */

export type ShopAddon = {
  code: "rewards" | "tips" | "card_machines" | string;
  name: string;
  description: string | null;
  price_monthly_cents: number;
  is_on: boolean;
  free: boolean;
  in_trial: boolean;
  usable: boolean;
  available: boolean;
  started_at: string | null;
};

export type AdminAddon = {
  code: string;
  name: string;
  description: string | null;
  price_monthly_cents: number;
  is_active: boolean;
  sort_order: number;
  shops: number;
  paying: number;
};

export function priceLabel(cents: number) {
  if (cents <= 0) return "Free";
  return `${(cents / 100).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: cents % 100 ? 2 : 0,
  })}/month`;
}

/** Whether the shop can use an add-on now (unknown list = yes, so nothing flickers off). */
export function canUse(list: ShopAddon[] | null, code: string) {
  if (!list) return true;
  return list.find((a) => a.code === code)?.usable ?? false;
}
