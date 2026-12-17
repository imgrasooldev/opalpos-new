/** Transfers between locations, stock counts, suppliers and purchase orders (see backend inventory / purchasing). */

export type ItemLine = {
  variant_id: string;
  product_name: string;
  variant_name: string;
  sku: string | null;
  barcode: string | null;
  unit: string | null;
};

export type TransferStatus = "draft" | "in_transit" | "received" | "cancelled";

export type Transfer = {
  id: string;
  number: string;
  status: TransferStatus;
  from_branch_id: string;
  from_name: string;
  to_branch_id: string;
  to_name: string;
  note: string | null;
  units: string;
  received_units: string | null;
  created_at: string;
  created_by: string | null;
  sent_at: string | null;
  sent_by: string | null;
  received_at: string | null;
  received_by: string | null;
  lines: (ItemLine & {
    quantity: string;
    received_quantity: string | null;
    from_on_hand: string;
  })[];
};

export type CountStatus = "open" | "done" | "cancelled";

export type StockCount = {
  id: string;
  number: string;
  name: string;
  status: CountStatus;
  branch_id: string;
  branch_name: string;
  note: string | null;
  items: number;
  counted_items: number;
  created_at: string;
  created_by: string | null;
  finished_at: string | null;
  finished_by: string | null;
  units_difference: string | null;
  value_difference: string | null;
  lines: (ItemLine & {
    counted: string | null;
    on_hand: string;
    difference: string | null;
    cost: string | null;
  })[];
};

export type Supplier = {
  id: string;
  name: string;
  contact_name: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  account_number: string | null;
  notes: string | null;
  is_active: boolean;
  open_orders: number;
};

export type OrderStatus =
  "draft" | "ordered" | "partial" | "received" | "closed" | "cancelled";

export type PurchaseOrder = {
  id: string;
  number: string;
  status: OrderStatus;
  supplier_id: string;
  supplier_name: string;
  branch_id: string;
  branch_name: string;
  expected_on: string | null;
  reference: string | null;
  note: string | null;
  shipping: string;
  subtotal: string;
  total: string;
  units: string;
  received_units: string;
  created_at: string;
  created_by: string | null;
  ordered_at: string | null;
  received_at: string | null;
  lines: (ItemLine & {
    quantity: string;
    unit_cost: string;
    received_quantity: string;
    line_total: string;
    on_hand: string;
  })[];
};

export type Suggestion = ItemLine & {
  on_hand: string;
  reorder_point: string;
  restock_to: string | null;
  suggested: string;
  unit_cost: string | null;
  on_order: string;
};

type Tone = "slate" | "amber" | "blue" | "green" | "rose";

export const TRANSFER_STATUS: Record<TransferStatus, [string, Tone]> = {
  draft: ["Draft", "slate"],
  in_transit: ["In transit", "amber"],
  received: ["Received", "green"],
  cancelled: ["Cancelled", "rose"],
};

export const COUNT_STATUS: Record<CountStatus, [string, Tone]> = {
  open: ["In progress", "amber"],
  done: ["Applied", "green"],
  cancelled: ["Cancelled", "rose"],
};

export const ORDER_STATUS: Record<OrderStatus, [string, Tone]> = {
  draft: ["Draft", "slate"],
  ordered: ["Ordered", "blue"],
  partial: ["Partly received", "amber"],
  received: ["Received", "green"],
  closed: ["Closed", "slate"],
  cancelled: ["Cancelled", "rose"],
};

export const TONE: Record<Tone, string> = {
  slate: "bg-slate-100 text-slate-600",
  amber: "bg-amber-50 text-amber-700",
  blue: "bg-accent/10 text-accent",
  green: "bg-teal/10 text-teal",
  rose: "bg-rose-50 text-rose-600",
};

export const WHEN = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeStyle: "short",
});

export function when(value: string | null): string {
  return value ? WHEN.format(new Date(value)) : "—";
}
