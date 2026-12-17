/** Shapes of the item library and inventory API (backend app/modules/catalog and app/modules/inventory). */

export type Category = {
  id: string;
  name: string;
  parent_id: string | null;
  color: string | null;
  products: number;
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
  stock: Record<string, string>;
  prices: Record<string, string>;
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
  stock: string | null;
  low_stock: boolean;
  age_restricted: boolean;
  is_active: boolean;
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
