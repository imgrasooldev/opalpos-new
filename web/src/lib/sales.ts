/** Sales and returns on a register (see backend app/modules/sales). */

export type Discount = { kind: "amount" | "percent"; value: string };

export type CartLine = {
  variant_id: string;
  quantity: string;
  discount?: Discount | null;
};

export type PickedModifier = { modifier_id: string; quantity: number };

/** Added to each one of the line; its price is inside the line's unit_price. */
export type LineModifier = {
  name: string;
  receipt_name: string | null;
  price: string;
  quantity: number;
};

/** "Extra coal x2 ($1.00)": the price of one, when it isn't free. */
export function modifierWords(m: LineModifier, alternate = false): string {
  const name = (alternate && m.receipt_name) || m.name;
  const many = m.quantity > 1 ? ` x${m.quantity}` : "";
  return `${name}${many}${Number(m.price) ? ` ($${Number(m.price).toFixed(2)})` : ""}`;
}

export type TaxPart = { name: string; amount: string };

/** An automatic discount and what it took off. */
export type OfferPart = { name: string; amount: string };

export type QuoteLine = {
  variant_id: string;
  product_name: string;
  variant_name: string;
  sku: string | null;
  quantity: string;
  unit_price: string;
  discount: string;
  tax: string;
  total: string;
  age_restricted: boolean;
  track_stock: boolean;
  on_hand: string | null;
  /** Automatic discounts on this line, by name (missing from an API not updated yet). */
  offers?: string[];
  modifiers?: LineModifier[];
  minimum_age?: number | null;
};

export type Quote = {
  lines: QuoteLine[];
  subtotal: string;
  /** Everything taken off, automatic discounts (offers) included. */
  discount: string;
  offers?: OfferPart[];
  tax: string;
  taxes: TaxPart[];
  tip: string;
  total: string;
  /** All-cash total (rounded to the nickel if the shop does that). */
  cash_total: string;
  needs_age_check: boolean;
  minimum_age: number;
  customer_name: string | null;
  /** Reward points (add-on on and a customer on the sale). */
  rewards_on: boolean;
  points_balance: number | null;
  points_used: number;
  reward: string;
  points_earned: number;
};

export type RewardRules = {
  points_per_dollar: number;
  reward_points: number;
  reward_value: string;
  show_on_receipt: boolean;
};

export type PaymentIn = {
  method: string;
  amount: string;
  tendered?: string | null;
  reference?: string | null;
  /** Paid on this register's card machine. */
  card_payment_id?: string | null;
};

export type SaleLine = {
  id: string;
  variant_id: string | null;
  product_name: string;
  variant_name: string;
  sku: string | null;
  quantity: string;
  unit_price: string;
  discount: string;
  tax: string;
  total: string;
  cost: string | null;
  returned: string;
  restock: boolean;
  modifiers?: LineModifier[];
  receipt_name?: string | null;
};

export type Payment = {
  method: string;
  name: string;
  amount: string;
  tendered: string | null;
  change: string;
  reference: string | null;
};

export type ReceiptShop = {
  name: string;
  location: string;
  address: string[];
  phone: string | null;
  logo: string | null;
  header: string;
  footer: string;
  return_policy: string;
  show_logo: boolean;
  show_address: boolean;
  show_phone: boolean;
  show_cashier: boolean;
  show_tax_breakdown: boolean;
  show_barcode: boolean;
  use_alternate_names?: boolean;
};

export type Sale = {
  id: string;
  kind: "sale" | "return";
  code: string;
  created_at: string;
  branch_id: string;
  branch_name: string;
  register_name: string | null;
  cashier: string | null;
  customer_id: string | null;
  customer_name: string | null;
  customer_email: string | null;
  original_id: string | null;
  original_code: string | null;
  returns: string[];
  subtotal: string;
  discount: string;
  offers?: OfferPart[];
  tax: string;
  taxes: TaxPart[];
  tip: string;
  rounding: string;
  total: string;
  age_check: string | null;
  approved_by: string | null;
  note: string | null;
  points_used: number;
  points_earned: number;
  reward: string;
  points_balance: number | null;
  lines: SaleLine[];
  payments: Payment[];
  receipt: ReceiptShop;
};

export type SaleRow = {
  id: string;
  kind: "sale" | "return";
  code: string;
  created_at: string;
  branch_name: string;
  cashier: string | null;
  customer_name: string | null;
  items: string;
  total: string;
  methods: string[];
  has_returns: boolean;
};

export type SalePage = {
  items: SaleRow[];
  total: number;
  net: string;
  count_sales: number;
  count_returns: number;
};

export type PaymentSettings = {
  methods: { key: string; name: string; enabled: boolean }[];
  quick_cash: number[];
  cash_rounding: "none" | "nickel";
  tips: { enabled: boolean; percents: number[]; allow_custom: boolean };
};

export type AgeCheckSettings = {
  enabled: boolean;
  minimum_age: number;
  when: "every_sale" | "restricted_items";
  allow_manual_entry: boolean;
  remember_verified_customers: boolean;
};

/** Discounts given by hand and rewards: what automatic discounts (offers) didn't take off. */
export function otherDiscount(of: {
  discount: string;
  offers?: OfferPart[];
}): number {
  return (
    (cents(of.discount) -
      (of.offers ?? []).reduce((s, o) => s + cents(o.amount), 0)) /
    100
  );
}

/** Cents as a number, so sums don't drift. */
export function cents(value: string | number): number {
  return Math.round(Number(value || 0) * 100);
}

export function dollars(value: number): string {
  return (value / 100).toFixed(2);
}

export function when(value: string): string {
  return new Date(value).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

/** A cart on hold (GET /register/held). */
export type HeldSale = {
  id: string;
  name: string | null;
  customer_id: string | null;
  customer_name: string | null;
  summary: string;
  item_count: string;
  total: string;
  cashier: string | null;
  register_name: string | null;
  created_at: string;
  cart: {
    lines: {
      variant_id: string;
      quantity: string;
      discount: Discount | null;
      price?: string | null;
      modifiers?: PickedModifier[];
    }[];
    customer_id: string | null;
    discount: Discount | null;
    tip: string;
    redeem_points?: number;
  };
};

/** "just now", "12 min ago", "3 h ago", or the date. */
export function ago(value: string): string {
  const minutes = Math.floor((Date.now() - new Date(value).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 24 * 60) return `${Math.floor(minutes / 60)} h ago`;
  return when(value);
}
