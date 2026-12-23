import { money } from "@/lib/catalog";
import { num, type ExportColumn } from "@/lib/export";

/** The OpalPOS product library: ready-made products shops copy from. */
export type LibraryRow = {
  id: string;
  name: string;
  category: string | null;
  brand: string | null;
  thumbnail: string | null;
  is_active: boolean;
  age_restricted: boolean;
  variants: number;
  detail: string;
  price_min: string | null;
  price_max: string | null;
  /** This shop already has it. */
  added: boolean;
  /** Admin: how many shops took it. */
  shops: number;
};

export type LibraryFilters = {
  categories: string[];
  brands: string[];
  total: number;
};

export type LibraryProduct = {
  id: string;
  name: string;
  description: string | null;
  category: string | null;
  brand: string | null;
  unit: string | null;
  image: string | null;
  thumbnail: string | null;
  option_names: string[];
  age_restricted: boolean;
  track_stock: boolean;
  is_active: boolean;
  variants: {
    id: string;
    option_values: string[];
    sku: string | null;
    barcode: string | null;
    price: string | null;
    volume_ml: string | null;
  }[];
};

/** "$19.99", "$19.99 – $24.99", or "" without a suggested price. */
export const LIBRARY_EXPORT: ExportColumn<LibraryRow>[] = [
  ["Product", (r) => r.name],
  ["Brand", (r) => r.brand],
  ["Category", (r) => r.category],
  ["Variants", (r) => r.variants],
  ["Details", (r) => r.detail],
  ["Suggested price from", (r) => num(r.price_min)],
  ["Suggested price to", (r) => num(r.price_max)],
  ["21+", (r) => r.age_restricted],
];

export function priceRange(row: LibraryRow): string {
  if (row.price_min === null) return "";
  return row.price_min === row.price_max
    ? money(row.price_min)
    : `${money(row.price_min)} – ${money(row.price_max)}`;
}
