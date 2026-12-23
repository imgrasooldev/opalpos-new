/** The sales report from GET /reports/sales (money as strings, like the API). */

export type Totals = {
  gross: string;
  discounts: string;
  returns: string;
  net: string;
  tax: string;
  tips: string;
  rounding: string;
  collected: string;
  cost: string | null;
  profit: string | null;
  margin: string | null;
  sales_count: number;
  returns_count: number;
  items_sold: string;
  average_sale: string;
};

export type ReportRow = {
  id?: string | null;
  name: string;
  sales_count: number;
  quantity: string;
  gross: string;
  discounts: string;
  returns: string;
  net: string;
  cost: string | null;
  profit: string | null;
};

export type ItemRow = {
  variant_id: string | null;
  name: string;
  sku: string | null;
  category: string;
  sold: string;
  returned: string;
  gross: string;
  discounts: string;
  returns: string;
  net: string;
  cost: string | null;
  profit: string | null;
};

export type SalesReport = {
  start: string;
  end: string;
  unit: "day" | "week" | "month";
  timezone: string;
  branch_id: string | null;
  show_cost: boolean;
  current: Totals;
  previous: Totals;
  points: { start: string; label: string; net: string; sales_count: number }[];
  hours: { hour: number; net: string; sales_count: number }[];
  payments: {
    name: string;
    count: number;
    taken: string;
    refunded: string;
    net: string;
  }[];
  taxes: { name: string; amount: string }[];
  tax_refunded: string;
  categories: ReportRow[];
  items: ItemRow[];
  staff: ReportRow[];
  locations: ReportRow[];
};

/** 9 AM, 12 PM, 5 PM. */
export function hourLabel(hour: number) {
  const h = hour % 12 || 12;
  return `${h} ${hour < 12 ? "AM" : "PM"}`;
}
