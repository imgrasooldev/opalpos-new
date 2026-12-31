/** Shapes of the item library and inventory API (backend app/modules/catalog and app/modules/inventory). */

export type Category = {
  id: string;
  name: string;
  parent_id: string | null;
  color: string | null;
  products: number;
  sort_order?: number;
};
export type Brand = {
  id: string;
  name: string;
  note: string | null;
  products: number;
};
export type Unit = {
  id: string;
  name: string;
  abbreviation: string;
  allow_decimal: boolean;
  products: number;
};
/** Extras added to an item when it is sold, e.g. extra coal. */
export type Modifier = {
  id: string;
  name: string;
  /** On receipts instead of the name. */
  alternate_name: string | null;
  price: string;
  available: boolean;
};
export type ModifierPick = {
  id: string;
  name: string;
  min_required: number;
  /** null = any number. */
  max_allowed: number | null;
  /** Ask by itself when the item is added to a sale. */
  show_by_default: boolean;
  modifiers: Modifier[];
};
export type ModifierGroup = ModifierPick & { products: number };
export type ItemLabel = {
  id: string;
  name: string;
  show_in_reports: boolean;
  products: number;
};
/** A discount the cashier picks by name. */
export type SavedDiscount = {
  id: string;
  name: string;
  kind: "percent" | "amount";
  value: string;
};
export type PriceType = "fixed" | "variable" | "per_unit";

export type ItemOption = { id: string; name: string; values: string[] };
export type PriceList = {
  id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  items: number;
  branch_ids: string[];
  locations: string[];
};
export type Location = { id: string; name: string; is_active: boolean };
export type Tax = {
  id: string;
  name: string;
  kind: string;
  is_active: boolean;
};

/** So many of an item together (a carton of 10); units 1 = just another barcode. */
export type Pack = {
  name: string | null;
  units: number;
  barcode: string | null;
};

/** The packs one can buy or count in, one for each size. */
export function boxes(packs: Pack[] | undefined): Pack[] {
  return (packs ?? []).filter(
    (p, i, all) =>
      p.units > 1 && all.findIndex((x) => x.units === p.units) === i,
  );
}

export type Variant = {
  id: string;
  option_values: string[];
  name: string;
  sku: string | null;
  barcode: string | null;
  price: string;
  cost: string | null;
  volume_ml: string | null;
  reorder_point: string | null;
  supplier_code?: string | null;
  is_active: boolean;
  available?: boolean;
  age_restricted?: boolean;
  image?: string | null;
  thumbnail?: string | null;
  /** Location id -> where it sits, e.g. "A2 / 1 / 3". */
  shelves?: Record<string, string>;
  stock: Record<string, string>;
  prices: Record<string, string>;
  packs?: Pack[];
};

export type Product = {
  id: string;
  name: string;
  description: string | null;
  category_id: string | null;
  brand_id: string | null;
  unit_id: string | null;
  image: string | null;
  thumbnail: string | null;
  option_names: string[];
  age_restricted: boolean;
  track_stock: boolean;
  tax_ids: string[] | null;
  all_locations: boolean;
  branch_ids: string[];
  supplier_id?: string | null;
  is_active: boolean;
  /** Missing from an API not updated yet. */
  alternate_name?: string | null;
  color?: string | null;
  price_type?: PriceType;
  show_on_pos?: boolean;
  is_revenue?: boolean;
  minimum_age?: number | null;
  auto_availability?: boolean;
  more_category_ids?: string[];
  label_ids?: string[];
  modifier_group_ids?: string[];
  variants: Variant[];
};

export type ProductRow = {
  id: string;
  name: string;
  thumbnail: string | null;
  category: string | null;
  brand: string | null;
  sku: string | null;
  variants: number;
  price_min: string;
  price_max: string;
  /** Only for people who can edit products. Missing from an API not updated yet. */
  cost_min?: string | null;
  cost_max?: string | null;
  all_locations?: boolean;
  branch_ids?: string[];
  stock: string | null;
  low_stock: boolean;
  age_restricted: boolean;
  is_active: boolean;
  variable_price?: boolean;
  show_on_pos?: boolean;
  available?: boolean;
  minimum_age?: number | null;
};

/** How many products need something, for the cards above the list. */
export type ProductCounts = {
  all: number;
  low: number;
  out: number;
  no_price: number;
  no_barcode: number;
};

/** Units sold in the last 30 days; `daily` is oldest first, today last. */
export type ProductSales = {
  product_id: string;
  sold: string;
  daily: string[];
  variants: Record<string, string>;
};

export type Page<T> = {
  items: T[];
  total: number;
  page: number;
  page_size: number;
};

export type VariantHit = {
  variant_id: string;
  product_id: string;
  product_name: string;
  variant_name: string;
  sku: string | null;
  barcode: string | null;
  /** Price at the chosen location (its price list, if any). */
  price: string;
  /** The item's own price. */
  base_price: string;
  thumbnail: string | null;
  unit: string | null;
  allow_decimal: boolean;
  track_stock: boolean;
  stock: string | null;
  reorder_point: string | null;
  color?: string | null;
  price_type?: PriceType;
  /** false = can't be sold here now. */
  available?: boolean;
  modifier_groups?: ModifierPick[];
  packs?: Pack[];
  /** The pack (or other barcode) that was scanned: `units` of the item, not 1. */
  pack?: Pack | null;
};

export type StockRow = {
  variant_id: string;
  product_id: string;
  product_name: string;
  variant_name: string;
  sku: string | null;
  barcode: string | null;
  category: string | null;
  unit: string | null;
  on_hand: string;
  reorder_point: string | null;
  /** This location's own levels (only when one location is picked). */
  location_reorder_point?: string | null;
  restock_to?: string | null;
  incoming?: string;
  bin_location?: string | null;
  low: boolean;
  price: string;
  cost: string | null;
  value: string | null;
  by_location: Record<string, string>;
};

export type StockSummary = {
  tracked: number;
  out_of_stock: number;
  low_stock: number;
  units: string;
  value_at_cost: string | null;
  value_at_price: string;
};

export const REASONS: Record<string, string> = {
  received: "Stock received",
  returned: "Restock return",
  recount: "Inventory recount",
  damaged: "Damaged",
  theft: "Theft",
  lost: "Lost",
  expired: "Expired",
  initial: "Starting stock",
  import: "Import",
  transfer_out: "Transfer out",
  transfer_in: "Transfer in",
  count: "Stock count",
  purchase: "Purchase order",
};

const DOLLARS = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});

export function money(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return DOLLARS.format(Number(value));
}

/** "$9.00", or "$9.00 – $12.00" when the variants differ. */
export function priceRange(from: string, to: string): string {
  return Number(from) === Number(to)
    ? money(from)
    : `${money(from)} – ${money(to)}`;
}

/** The unit of an item sold one by one ("ea" is its older short name). */
export const isPiece = (short: string | null | undefined) =>
  short === "pcs" || short === "ea";

/** 12 or 12.5, never 12.000. */
export function qty(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return Number(value).toLocaleString("en-US", { maximumFractionDigits: 3 });
}

export function itemName(product: string, variant: string): string {
  return variant ? `${product} · ${variant}` : product;
}

/** Picture made small in the browser before it's sent: a JPEG / WebP data URL no wider or taller than `size`. */
export function shrinkImage(
  file: File,
  size: number,
  quality = 0.85,
): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Couldn't read the picture."));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () =>
        reject(new Error("That file isn't a picture we can use."));
      img.onload = () => {
        const scale = Math.min(1, size / Math.max(img.width, img.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.max(1, Math.round(img.width * scale));
        canvas.height = Math.max(1, Math.round(img.height * scale));
        const context = canvas.getContext("2d");
        if (!context) return reject(new Error("Couldn't read the picture."));
        context.fillStyle = "#ffffff";
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.drawImage(img, 0, 0, canvas.width, canvas.height);
        resolve(canvas.toDataURL("image/jpeg", quality));
      };
      img.src = reader.result as string;
    };
    reader.readAsDataURL(file);
  });
}

/** An in-store EAN-13 (starts with 2, the range for a shop's own codes) with its check digit. */
export function makeBarcode(): string {
  let digits = "2";
  for (let i = 0; i < 11; i += 1) digits += Math.floor(Math.random() * 10);
  const sum = digits
    .split("")
    .reduce((total, d, i) => total + Number(d) * (i % 2 === 0 ? 1 : 3), 0);
  return digits + ((10 - (sum % 10)) % 10);
}
