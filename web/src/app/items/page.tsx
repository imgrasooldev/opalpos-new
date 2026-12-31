"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import {
  allShopRows,
  exportOf,
  TablePager,
  usePageSize,
} from "@/components/data-table";
import { count } from "@/components/catalog-list";
import { useFeedback } from "@/components/feedback";
import { SelectInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { Thumb } from "@/components/item-bits";
import { looksScanned } from "@/components/new-item";
import { NoAccess } from "@/components/no-access";
import { ProductPanel, SalesBars } from "@/components/product-panel";
import { RowMenu, type RowAction } from "@/components/row-menu";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import {
  priceRange,
  qty,
  type Brand,
  type Category,
  type ItemLabel,
  type Location,
  type ModifierGroup,
  type Page,
  type ProductCounts,
  type ProductRow,
  type ProductSales,
} from "@/lib/catalog";
import { readAsCsv } from "@/lib/spreadsheet";
import { num, type ExportColumn } from "@/lib/export";

const FILTER =
  "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";

const COLUMNS: ExportColumn<ProductRow>[] = [
  ["Product", (r) => r.name],
  ["Brand", (r) => r.brand],
  ["Category", (r) => r.category],
  ["SKU", (r) => r.sku],
  ["Variants", (r) => r.variants],
  ["Purchase price from", (r) => num(r.cost_min)],
  ["Purchase price to", (r) => num(r.cost_max)],
  ["Price from", (r) => num(r.price_min)],
  ["Price to", (r) => num(r.price_max)],
  ["In stock", (r) => num(r.stock)],
  ["Low stock", (r) => r.low_stock],
  ["Age restricted", (r) => r.age_restricted],
  ["Available", (r) => r.available ?? true],
  ["Show on POS", (r) => r.show_on_pos ?? true],
  ["Active", (r) => r.is_active],
];

/** Columns that can be switched off, for this person on this computer. */
const OPTIONAL = {
  category: "Category",
  locations: "Sold at",
  cost: "Purchase price",
  price: "Selling price",
  stock: "In stock",
  sales: "Sold, 30 days",
  sku: "SKU",
} as const;
type Column = keyof typeof OPTIONAL;
const HIDDEN_KEY = "opal-product-columns-off";

function savedHidden(): Column[] {
  try {
    const list: unknown = JSON.parse(
      localStorage.getItem(HIDDEN_KEY) ?? '["sku"]',
    );
    return Array.isArray(list)
      ? list.filter((c): c is Column => typeof c === "string" && c in OPTIONAL)
      : [];
  } catch {
    return [];
  }
}

/** Above the list: what still needs work. A click shows those products. */
const CARDS: [keyof ProductCounts, string, string][] = [
  ["all", "All products", "bg-accent"],
  ["low", "Low stock", "bg-amber-500"],
  ["out", "Out of stock", "bg-rose-500"],
  ["no_price", "No price", "bg-slate-500"],
  ["no_barcode", "No barcode", "bg-slate-300"],
];

type Filters = {
  search: string;
  category_id: string;
  brand_id: string;
  branch_id: string;
  status: "active" | "archived" | "all";
  stock: "all" | "unavailable" | keyof ProductCounts;
  label_id: string;
  modifier_group_id: string;
  sort: string;
  page: number;
};

const START: Filters = {
  search: "",
  category_id: "",
  brand_id: "",
  branch_id: "",
  status: "active",
  stock: "all",
  label_id: "",
  modifier_group_id: "",
  sort: "name",
  page: 1,
};

function query(filters: Filters, pageSize: number): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== "" && value !== null) params.set(key, String(value));
  }
  params.set("page_size", String(pageSize));
  return params.toString();
}

export default function ItemsPage() {
  const shop = useShop();
  const { me, request } = shop;
  const router = useRouter();
  const feedback = useFeedback();
  const [filters, setFilters] = useState<Filters>(START);
  const [pageSize, setPageSize] = usePageSize("products", 50);
  const [typed, setTyped] = useState("");
  const [page, setPage] = useState<Page<ProductRow> | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [brands, setBrands] = useState<Brand[]>([]);
  const [labels, setLabels] = useState<ItemLabel[]>([]);
  const [groups, setGroups] = useState<ModifierGroup[]>([]);
  const [locations, setLocations] = useState<Location[]>([]);
  const [picked, setPicked] = useState<string[]>([]);
  // The whole list the filters show, not only the ticked rows of this page.
  const [everything, setEverything] = useState(false);
  const [pricing, setPricing] = useState(false);
  const [importing, setImporting] = useState(false);
  const [counts, setCounts] = useState<ProductCounts | null>(null);
  /** What sold lately, by product; one that isn't here sold none. */
  const [sales, setSales] = useState<Record<string, ProductSales> | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const closePanel = useCallback(() => setOpenId(null), []);
  /** Goes up when something in the list was changed here. */
  const [version, setVersion] = useState(0);
  const [hidden, setHidden] = useState<Column[]>(["sku"]);
  const canView = can(me, "products.view");
  const canAdd = can(me, "products.add");
  const canEdit = can(me, "products.edit");
  const canDelete = can(me, "products.delete");
  const canStock = can(me, "inventory.adjust");
  const canSeeStock = can(me, "inventory.view");
  const canSales = can(me, "reports.view");

  // After the first paint: the server doesn't know what this computer hides.
  useEffect(() => {
    const timer = setTimeout(() => setHidden(savedHidden()));
    return () => clearTimeout(timer);
  }, []);

  function toggleColumn(column: Column) {
    const next = hidden.includes(column)
      ? hidden.filter((c) => c !== column)
      : [...hidden, column];
    setHidden(next);
    localStorage.setItem(HIDDEN_KEY, JSON.stringify(next));
  }

  useEffect(() => {
    if (!me || !canView) return;
    Promise.all([
      request<Category[]>("GET", "categories"),
      request<Brand[]>("GET", "brands"),
      request<Location[]>("GET", "branches"),
      request<ItemLabel[]>("GET", "labels"),
      request<ModifierGroup[]>("GET", "modifier-groups"),
    ]).then(([c, b, l, lb, mg]) => {
      setLabels(lb.data ?? []);
      setGroups(mg.data ?? []);
      setCategories(c.data ?? []);
      setBrands(b.data ?? []);
      setLocations((l.data ?? []).filter((x) => x.is_active));
    });
  }, [me, canView, request]);

  const load = useCallback(async () => {
    const { data } = await request<Page<ProductRow>>(
      "GET",
      `products?${query(filters, pageSize)}`,
    );
    setPage(data ?? { items: [], total: 0, page: 1, page_size: pageSize });
    setVersion((n) => n + 1);
  }, [request, filters, pageSize]);

  // The cards follow every filter except the one they set themselves.
  const countQuery = new URLSearchParams(
    Object.entries(filters)
      .filter(([k, v]) => v && !["stock", "sort", "page"].includes(k))
      .map(([k, v]) => [k, String(v)]),
  ).toString();
  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    request<ProductCounts>("GET", `products/counts?${countQuery}`).then(
      ({ data }) => {
        if (live) setCounts(data);
      },
    );
    return () => {
      live = false;
    };
  }, [me, canView, request, countQuery, version]);

  const showSales = canSales && !hidden.includes("sales");
  const shownIds = (page?.items ?? []).map((r) => r.id).join(",");
  const branchId = filters.branch_id;
  useEffect(() => {
    if (!showSales || !shownIds) return;
    let live = true;
    const ids = shownIds.split(",");
    const parts = Array.from({ length: Math.ceil(ids.length / 100) }, (_, i) =>
      ids.slice(i * 100, (i + 1) * 100),
    );
    (async () => {
      const found: Record<string, ProductSales> = {};
      // One after the other: "All" rows of a big shop is dozens of these.
      for (const part of parts) {
        const params = new URLSearchParams(part.map((id) => ["ids", id]));
        if (branchId) params.set("branch_id", branchId);
        const { data } = await request<ProductSales[]>(
          "GET",
          `products/sales?${params}`,
        );
        if (!live) return;
        for (const row of data ?? []) found[row.product_id] = row;
      }
      setSales(found);
    })();
    return () => {
      live = false;
    };
  }, [showSales, shownIds, branchId, request]);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    request<Page<ProductRow>>(
      "GET",
      `products?${query(filters, pageSize)}`,
    ).then(({ data }) => {
      if (live)
        setPage(data ?? { items: [], total: 0, page: 1, page_size: pageSize });
    });
    return () => {
      live = false;
    };
  }, [me, canView, request, filters, pageSize]);

  // Search as you type, a moment after the last key.
  useEffect(() => {
    const timer = setTimeout(
      () =>
        setFilters((f) =>
          f.search === typed ? f : { ...f, search: typed, page: 1 },
        ),
      300,
    );
    return () => clearTimeout(timer);
  }, [typed]);

  function pick(ids: string[]) {
    setPicked(ids);
    setEverything(false);
  }

  function set<K extends keyof Filters>(key: K, value: Filters[K]) {
    pick([]);
    setFilters((f) => ({
      ...f,
      [key]: value,
      page: key === "page" ? (value as number) : 1,
    }));
  }

  /** Archive, restore or delete one product, from its own menu. */
  async function changeOne(
    row: ProductRow,
    action: "archive" | "activate" | "delete",
  ) {
    if (action === "delete") {
      const ok = await feedback.confirm({
        title: `Delete ${row.name}?`,
        message:
          "Its variants, stock counts and stock history are deleted too. To keep the history, archive it instead.",
        confirmLabel: "Delete",
        danger: true,
      });
      if (!ok) return;
      const { error } = await request("DELETE", `products/${row.id}`);
      if (error) return feedback.toast(error, "error");
      feedback.toast(`${row.name} deleted`);
    } else {
      const { data, error } = await request<{ unpriced: number }>(
        "POST",
        "products/bulk",
        { ids: [row.id], action },
      );
      if (!data)
        return feedback.toast(error ?? "Could not save. Try again.", "error");
      if (data.unpriced > 0)
        return feedback.toast(
          `Set a price for ${row.name} first, then restore it.`,
          "error",
        );
      feedback.toast(
        `${row.name} ${action === "archive" ? "archived" : "restored"}`,
      );
    }
    pick(picked.filter((id) => id !== row.id));
    await load();
  }

  function actionsOf(row: ProductRow): RowAction[] {
    const page = `/items/${row.id}`;
    const list: (RowAction | false)[] = [
      { label: canEdit ? "Edit" : "View", icon: "pencil", href: page },
      canStock &&
        row.stock !== null && {
          label: "Add stock",
          icon: "plus",
          href: `${page}/stock`,
        },
      canSeeStock &&
        row.stock !== null && {
          label: "Stock history",
          icon: "history",
          href: `/inventory/history?product_id=${row.id}`,
        },
      {
        label: "Print labels",
        icon: "receipt",
        href: `/items/labels?products=${row.id}`,
      },
      canAdd && {
        label: "Duplicate",
        icon: "copy",
        href: `/items/new?copy=${row.id}`,
      },
      canEdit && {
        label: row.is_active ? "Archive" : "Restore",
        icon: row.is_active ? "box" : "check",
        apart: true,
        onPick: () => changeOne(row, row.is_active ? "archive" : "activate"),
      },
      canDelete && {
        label: "Delete",
        icon: "trash",
        danger: true,
        apart: !canEdit,
        onPick: () => changeOne(row, "delete"),
      },
    ];
    return list.filter((action) => action !== false);
  }

  async function bulk(action: string, value: string | null = null) {
    if (action === "delete") {
      const ok = await feedback.confirm({
        title: `Delete ${count(picked.length, "item")}?`,
        message:
          "Their variants, stock counts and stock history are deleted too. To keep the history, archive them instead.",
        confirmLabel: "Delete",
        danger: true,
      });
      if (!ok) return;
    }
    const problem = await send({ action, value });
    if (problem) feedback.toast(problem, "error");
  }

  /** One change for every picked product. Returns what went wrong, if anything. */
  async function send(body: Record<string, unknown>): Promise<string | null> {
    const { data, error } = await request<{
      changed: number;
      unpriced: number;
      only_location?: number;
    }>("POST", "products/bulk", {
      ...body,
      ...(everything
        ? {
            match: {
              search: filters.search || null,
              category_id: filters.category_id || null,
              brand_id: filters.brand_id || null,
              branch_id: filters.branch_id || null,
              status: filters.status,
              stock: filters.stock,
              label_id: filters.label_id || null,
              modifier_group_id: filters.modifier_group_id || null,
            },
          }
        : { ids: picked }),
    });
    if (!data) return error ?? "Could not save. Please try again.";
    if (data.unpriced > 0) {
      feedback.toast(
        `${count(data.changed, "item")} updated. ${count(data.unpriced, "item")} still archived: set a price first.`,
        "error",
      );
    } else if (data.only_location) {
      feedback.toast(
        `${count(data.changed, "item")} updated. ${count(data.only_location, "item")} not changed: it is their only location. Archive them to stop selling them.`,
        "error",
      );
    } else {
      feedback.toast(`${count(data.changed, "item")} updated`);
    }
    pick([]);
    await load();
    return null;
  }

  async function exportCsv() {
    const response = await fetch("/api/shop/products/export");
    if (!response.ok) {
      feedback.toast("Couldn't export the items.", "error");
      return;
    }
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = `items-${new Date().toISOString().slice(0, 10)}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  const rows = page?.items ?? [];
  const allPicked = rows.length > 0 && rows.every((r) => picked.includes(r.id));
  const total = page?.total ?? 0;
  const chosen = everything ? total : picked.length;
  const columns = (Object.keys(OPTIONAL) as Column[]).filter(
    (c) =>
      (c !== "cost" || canEdit) &&
      (c !== "sales" || canSales) &&
      (c !== "locations" || locations.length > 1),
  );
  const shows = (column: Column) =>
    columns.includes(column) && !hidden.includes(column);
  const span = 3 + columns.filter(shows).length;
  /** "All", or the names of the locations that sell it. */
  const soldAt = (row: ProductRow) =>
    (row.all_locations ?? true)
      ? "All"
      : locations
          .filter((l) => row.branch_ids?.includes(l.id))
          .map((l) => l.name)
          .join(", ") || "—";
  const openAt = rows.findIndex((r) => r.id === openId);
  const openRow = rows[openAt] ?? null;
  const goTo = (at: number) =>
    rows[at]
      ? () => {
          setOpenId(rows[at].id);
          document
            .getElementById(`product-${rows[at].id}`)
            ?.scrollIntoView({ block: "nearest" });
        }
      : null;
  const filtered =
    filters.search ||
    filters.category_id ||
    filters.brand_id ||
    filters.label_id ||
    filters.modifier_group_id ||
    filters.stock !== "all";

  return (
    <ShopShell
      shop={shop}
      active="/items"
      title="Products"
      subtitle="Everything you sell, with variants, prices and stock."
      breadcrumb={["Products", "All products"]}
      actions={
        canView && (
          <div className="flex flex-wrap gap-2">
            {canEdit && canAdd && (
              <button
                onClick={() => setImporting(true)}
                className="h-10 rounded-xl bg-white px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
              >
                Import
              </button>
            )}
            <button
              onClick={exportCsv}
              className="h-10 rounded-xl bg-white px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
            >
              Export for import
            </button>
            {canAdd && (
              <Link
                href="/items/library"
                className="inline-flex h-10 items-center rounded-xl bg-white px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
              >
                Add from library
              </Link>
            )}
            {canAdd && (
              <Link
                href="/items/new"
                className="inline-flex h-10 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
              >
                <Icon name="plus" className="h-4 w-4" />
                Add product
              </Link>
            )}
          </div>
        )
      }
    >
      {me && !canView ? (
        <NoAccess what="items" />
      ) : (
        <div className="space-y-4">
          <div className="-mx-4 flex gap-2.5 overflow-x-auto px-4 py-0.5 sm:mx-0 sm:grid sm:grid-cols-5 sm:overflow-visible sm:px-0">
            {CARDS.map(([kind, label, color]) => (
              <button
                key={kind}
                type="button"
                aria-pressed={filters.stock === kind}
                onClick={() => set("stock", kind)}
                className={`flex shrink-0 items-center gap-3 rounded-xl bg-white px-4 py-2.5 text-left transition ${
                  filters.stock === kind
                    ? "ring-2 ring-accent"
                    : "ring-1 ring-slate-200 hover:ring-slate-300"
                }`}
              >
                <span className={`h-8 w-1.5 shrink-0 rounded-full ${color}`} />
                <span className="min-w-0">
                  <span className="block text-lg font-bold leading-tight tabular-nums text-navy">
                    {counts ? counts[kind].toLocaleString("en-US") : "—"}
                  </span>
                  <span className="block truncate text-xs font-semibold text-muted">
                    {label}
                  </span>
                </span>
              </button>
            ))}
          </div>
          <Card flush>
            {/* One line on a wide screen: a long brand name must not widen its list. */}
            <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-6 py-4 xl:flex-nowrap [&>select]:max-w-48 [&>select]:truncate xl:[&>select]:w-0 xl:[&>select]:min-w-0 xl:[&>select]:flex-1">
              <label className="relative min-w-[220px] flex-1 xl:min-w-[180px] xl:flex-[2]">
                <Icon
                  name="search"
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                />
                <input
                  value={typed}
                  onChange={(e) => {
                    setTyped(e.target.value);
                    setEverything(false);
                  }}
                  placeholder="Search by name, SKU or barcode"
                  aria-label="Search items"
                  className={`${FILTER} w-full pl-9`}
                />
              </label>
              <select
                aria-label="Category"
                value={filters.category_id}
                onChange={(e) => set("category_id", e.target.value)}
                className={FILTER}
              >
                <option value="">All categories</option>
                {categories
                  .filter((c) => !c.parent_id)
                  .flatMap((c) => [
                    c,
                    ...categories.filter((s) => s.parent_id === c.id),
                  ])
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.parent_id ? `   ${c.name}` : c.name}
                    </option>
                  ))}
              </select>
              <select
                aria-label="Brand"
                value={filters.brand_id}
                onChange={(e) => set("brand_id", e.target.value)}
                className={FILTER}
              >
                <option value="">All brands</option>
                {brands.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
              {locations.length > 1 && (
                <select
                  aria-label="Location"
                  value={filters.branch_id}
                  onChange={(e) => set("branch_id", e.target.value)}
                  className={FILTER}
                >
                  <option value="">All locations</option>
                  {locations.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name}
                    </option>
                  ))}
                </select>
              )}
              <select
                aria-label="Stock"
                value={filters.stock}
                onChange={(e) =>
                  set("stock", e.target.value as Filters["stock"])
                }
                className={FILTER}
              >
                <option value="all">Any stock</option>
                <option value="low">Low stock</option>
                <option value="out">Out of stock</option>
                <option value="no_price">No price</option>
                <option value="no_barcode">No barcode</option>
                <option value="unavailable">Unavailable</option>
              </select>
              {labels.length > 0 && (
                <select
                  aria-label="Label"
                  value={filters.label_id}
                  onChange={(e) => set("label_id", e.target.value)}
                  className={FILTER}
                >
                  <option value="">All labels</option>
                  {labels.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name}
                    </option>
                  ))}
                </select>
              )}
              {groups.length > 0 && (
                <select
                  aria-label="Modifier group"
                  value={filters.modifier_group_id}
                  onChange={(e) => set("modifier_group_id", e.target.value)}
                  className={FILTER}
                >
                  <option value="">All modifier groups</option>
                  {groups.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.name}
                    </option>
                  ))}
                </select>
              )}
              <select
                aria-label="Sort"
                value={filters.sort}
                onChange={(e) => set("sort", e.target.value)}
                className={FILTER}
              >
                <option value="name">Name A–Z</option>
                <option value="-name">Name Z–A</option>
                <option value="price">Price, low first</option>
                <option value="-price">Price, high first</option>
                <option value="stock">Stock, low first</option>
                <option value="-stock">Stock, high first</option>
                {canSales && (
                  <>
                    <option value="-sold">Best sellers first</option>
                    <option value="sold">Slowest sellers first</option>
                  </>
                )}
                <option value="-updated">Recently changed</option>
              </select>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-3">
              <div className="flex rounded-xl bg-slate-100 p-1 text-sm font-semibold">
                {(["active", "archived", "all"] as const).map((s) => (
                  <button
                    key={s}
                    onClick={() => set("status", s)}
                    aria-pressed={filters.status === s}
                    className={`rounded-lg px-3 py-1.5 capitalize ${
                      filters.status === s
                        ? "bg-white text-navy shadow"
                        : "text-muted"
                    }`}
                  >
                    {s}
                  </button>
                ))}
                {canSeeStock && (
                  <Link
                    href="/inventory"
                    className="rounded-lg px-3 py-1.5 text-muted hover:text-navy"
                  >
                    Stock report
                  </Link>
                )}
              </div>
              {picked.length > 0 ? (
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="font-semibold text-navy">
                    {chosen.toLocaleString("en-US")} selected
                  </span>
                  {allPicked && !everything && total > rows.length && (
                    <button
                      onClick={() => setEverything(true)}
                      className="font-semibold text-accent hover:underline"
                    >
                      Select all {total.toLocaleString("en-US")}
                    </button>
                  )}
                  {canEdit && (
                    <>
                      <button onClick={() => setPricing(true)} className={BULK}>
                        Set price
                      </button>
                      <select
                        aria-label="Move to category"
                        value=""
                        onChange={(e) =>
                          e.target.value &&
                          bulk(
                            "set_category",
                            e.target.value === "none" ? null : e.target.value,
                          )
                        }
                        className={FILTER}
                      >
                        <option value="">Set category…</option>
                        <option value="none">No category</option>
                        {categories.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.name}
                          </option>
                        ))}
                      </select>
                      {locations.length > 1 && (
                        <select
                          aria-label="Change location"
                          value=""
                          onChange={(e) => {
                            const [action, value] = e.target.value.split(":");
                            if (action) bulk(action, value);
                          }}
                          className={FILTER}
                        >
                          <option value="">Location…</option>
                          {(
                            [
                              ["Add to location", "add_location"],
                              ["Remove from location", "remove_location"],
                            ] as const
                          ).map(([title, action]) => (
                            <optgroup key={action} label={title}>
                              {locations.map((l) => (
                                <option key={l.id} value={`${action}:${l.id}`}>
                                  {l.name}
                                </option>
                              ))}
                            </optgroup>
                          ))}
                        </select>
                      )}
                      <select
                        aria-label="More changes"
                        value=""
                        onChange={(e) => {
                          const [action, value] = e.target.value.split(":");
                          if (action) bulk(action, value ?? null);
                        }}
                        className={FILTER}
                      >
                        <option value="">More…</option>
                        <option value="available">Mark available</option>
                        <option value="unavailable">Mark unavailable</option>
                        <option value="show_on_pos">Show on POS</option>
                        <option value="hide_on_pos">Hide on POS</option>
                        {(
                          [
                            [
                              "Add modifier group",
                              "add_modifier_group",
                              groups,
                            ],
                            [
                              "Remove modifier group",
                              "remove_modifier_group",
                              groups,
                            ],
                            ["Add label", "add_label", labels],
                            ["Remove label", "remove_label", labels],
                          ] as const
                        ).map(
                          ([title, action, rows]) =>
                            rows.length > 0 && (
                              <optgroup key={action} label={title}>
                                {rows.map((r) => (
                                  <option
                                    key={r.id}
                                    value={`${action}:${r.id}`}
                                  >
                                    {r.name}
                                  </option>
                                ))}
                              </optgroup>
                            ),
                        )}
                      </select>
                      {filters.status !== "archived" && (
                        <button
                          onClick={() => bulk("archive")}
                          className={BULK}
                        >
                          Archive
                        </button>
                      )}
                      {filters.status !== "active" && (
                        <button
                          onClick={() => bulk("activate")}
                          className={BULK}
                        >
                          Restore
                        </button>
                      )}
                    </>
                  )}
                  {!everything && (
                    <button
                      disabled={picked.length > 50}
                      title={
                        picked.length > 50
                          ? "Up to 50 products at once"
                          : undefined
                      }
                      onClick={() =>
                        router.push(
                          `/items/labels?products=${picked.join(",")}`,
                        )
                      }
                      className={BULK}
                    >
                      Print labels
                    </button>
                  )}
                  {canDelete && !everything && (
                    <button
                      onClick={() => bulk("delete")}
                      className={`${BULK} text-rose-600`}
                    >
                      Delete
                    </button>
                  )}
                </div>
              ) : (
                <div className="flex items-center gap-3">
                  <p className="text-sm text-muted">
                    {page ? count(page.total, "item") : "Loading…"}
                  </p>
                  <ColumnPicker
                    columns={columns}
                    shows={shows}
                    onToggle={toggleColumn}
                  />
                </div>
              )}
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] text-left text-sm [&_tr>*:last-child]:pr-6">
                <thead className="border-y border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                  <tr>
                    <th className="w-10 py-3 pl-6">
                      {canEdit && (
                        <input
                          type="checkbox"
                          aria-label="Select all on this page"
                          checked={allPicked}
                          onChange={(e) =>
                            pick(e.target.checked ? rows.map((r) => r.id) : [])
                          }
                          className="h-4 w-4 accent-accent"
                        />
                      )}
                    </th>
                    <th className="py-3 pl-3 pr-1">Actions</th>
                    <th className="px-2.5 py-3">Item</th>
                    {columns.filter(shows).map((c) => (
                      <th
                        key={c}
                        className={`px-2.5 py-3 ${NUMBERS.includes(c) ? "text-right" : ""}`}
                      >
                        {OPTIONAL[c]}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {!page &&
                    [0, 1, 2].map((i) => (
                      <tr key={i}>
                        <td colSpan={span} className="px-6 py-3">
                          <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                        </td>
                      </tr>
                    ))}
                  {page && rows.length === 0 && (
                    <tr>
                      <td colSpan={span} className="px-6 py-14 text-center">
                        <p className="font-semibold text-navy">
                          {filtered ? "No items match" : "No items yet"}
                        </p>
                        <p className="mt-1 text-sm text-muted">
                          {filtered
                            ? "Try another search or filter."
                            : "Pick ready-made products from the library, import your list, or add your own."}
                        </p>
                        {canAdd && looksScanned(typed.trim()) && (
                          <Link
                            href={`/items/new?barcode=${encodeURIComponent(typed.trim())}`}
                            className="mt-4 inline-flex h-10 items-center rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90"
                          >
                            Add a product with this barcode
                          </Link>
                        )}
                      </td>
                    </tr>
                  )}
                  {rows.map((row) => (
                    <tr
                      key={row.id}
                      id={`product-${row.id}`}
                      onClick={() => setOpenId(row.id)}
                      className={`cursor-pointer ${
                        openId === row.id
                          ? "bg-accent/10 shadow-[inset_3px_0_0_var(--accent)]"
                          : "hover:bg-slate-50"
                      } ${row.is_active ? "" : "opacity-60"}`}
                    >
                      <td
                        className="py-3 pl-6"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {canEdit && (
                          <input
                            type="checkbox"
                            aria-label={`Select ${row.name}`}
                            checked={everything || picked.includes(row.id)}
                            onChange={(e) =>
                              pick(
                                e.target.checked
                                  ? [...picked, row.id]
                                  : picked.filter((id) => id !== row.id),
                              )
                            }
                            className="h-4 w-4 accent-accent"
                          />
                        )}
                      </td>
                      <td className="py-3 pl-3 pr-1">
                        {/* The row opens the product; the menu doesn't. */}
                        <span
                          className="inline-flex"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <RowMenu
                            label={`Actions for ${row.name}`}
                            actions={actionsOf(row)}
                          />
                        </span>
                      </td>
                      <td className="px-2.5 py-3">
                        <div className="flex items-center gap-3">
                          <Thumb src={row.thumbnail} name={row.name} />
                          <div className="min-w-0">
                            <button
                              type="button"
                              className="block max-w-full truncate text-left font-semibold text-navy"
                            >
                              {row.name}
                            </button>
                            <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs text-muted">
                              <span className="empty:hidden">
                                {row.variants > 1
                                  ? count(row.variants, "variant")
                                  : row.sku
                                    ? `SKU ${row.sku}`
                                    : (row.brand ?? "")}
                                {row.variants > 1 && row.brand
                                  ? ` · ${row.brand}`
                                  : ""}
                              </span>
                              {row.low_stock && Number(row.stock) > 0 && (
                                <Badge tone="amber">Low</Badge>
                              )}
                              {row.stock !== null && Number(row.stock) <= 0 && (
                                <Badge tone="rose">Out</Badge>
                              )}
                              {row.available === false && (
                                <Badge tone="rose">Unavailable</Badge>
                              )}
                              {row.show_on_pos === false && (
                                <Badge tone="slate">Hidden</Badge>
                              )}
                              {row.age_restricted && (
                                <Badge tone="slate">
                                  {`${row.minimum_age ?? 21}+`}
                                </Badge>
                              )}
                              {!row.is_active && (
                                <Badge tone="slate">Archived</Badge>
                              )}
                            </div>
                          </div>
                        </div>
                      </td>
                      {shows("category") && (
                        <td className="px-2.5 py-3 text-muted">
                          {row.category ?? "—"}
                        </td>
                      )}
                      {shows("locations") && (
                        <td className="px-2.5 py-3 text-muted">
                          <span
                            title={soldAt(row)}
                            className="block max-w-24 truncate"
                          >
                            {soldAt(row)}
                          </span>
                        </td>
                      )}
                      {shows("cost") && (
                        <td className="whitespace-nowrap px-2.5 py-3 text-right tabular-nums text-muted">
                          {row.cost_min && row.cost_max
                            ? priceRange(row.cost_min, row.cost_max)
                            : "—"}
                        </td>
                      )}
                      {shows("price") && (
                        <td className="whitespace-nowrap px-2.5 py-3 text-right tabular-nums">
                          {row.variable_price
                            ? "Variable"
                            : priceRange(row.price_min, row.price_max)}
                        </td>
                      )}
                      {shows("stock") && (
                        <td className="px-2.5 py-3 text-right tabular-nums">
                          {row.stock === null ? (
                            <span className="text-xs text-muted">
                              Not tracked
                            </span>
                          ) : (
                            <span
                              className={
                                Number(row.stock) <= 0
                                  ? "font-semibold text-rose-600"
                                  : row.low_stock
                                    ? "font-semibold text-amber-600"
                                    : ""
                              }
                            >
                              {qty(row.stock)}
                            </span>
                          )}
                        </td>
                      )}
                      {shows("sales") && (
                        <td className="px-2.5 py-3">
                          {sales ? (
                            <span className="flex items-end justify-end gap-2">
                              <SalesBars
                                daily={sales[row.id]?.daily ?? NO_SALES}
                                each={3}
                                className="h-5 w-12"
                              />
                              <span className="min-w-6 text-right tabular-nums">
                                {qty(sales[row.id]?.sold ?? 0)}
                              </span>
                            </span>
                          ) : (
                            <span className="ml-auto block h-5 w-16 animate-pulse rounded bg-slate-100" />
                          )}
                        </td>
                      )}
                      {shows("sku") && (
                        <td className="px-2.5 py-3 text-muted">
                          {row.sku ?? "—"}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {page && (
              <TablePager
                page={filters.page}
                pageSize={pageSize}
                total={page.total}
                onPage={(next) => set("page", next)}
                onPageSize={setPageSize}
                exportAs={exportOf("products", COLUMNS, () =>
                  allShopRows<ProductRow>(
                    request,
                    `products?${query(filters, pageSize)}`,
                  ),
                )}
              />
            )}
          </Card>
        </div>
      )}

      {openRow && (
        <ProductPanel
          shop={shop}
          row={openRow}
          locations={locations}
          branchId={branchId}
          version={version}
          onMove={{ up: goTo(openAt - 1), down: goTo(openAt + 1) }}
          onClose={closePanel}
        />
      )}

      {pricing && (
        <PriceDialog
          items={chosen}
          someUnpriced={rows.some(
            (r) => picked.includes(r.id) && Number(r.price_min) === 0,
          )}
          someArchived={
            everything
              ? filters.status !== "active"
              : rows.some((r) => picked.includes(r.id) && !r.is_active)
          }
          onClose={() => setPricing(false)}
          onSave={(body) => send({ action: "set_price", ...body })}
        />
      )}

      {importing && (
        <ImportDialog
          locations={locations}
          onClose={() => setImporting(false)}
          onDone={async () => {
            await load();
          }}
          send={(body) =>
            request<{ created: number; updated: number; errors: string[] }>(
              "POST",
              "products/import",
              body,
            )
          }
        />
      )}
    </ShopShell>
  );
}

const BULK =
  "h-9 rounded-xl bg-white px-3 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40";

const NUMBERS: Column[] = ["cost", "price", "stock", "sales"];
const NO_SALES: string[] = Array(30).fill("0");

/** Which columns the list shows. */
function ColumnPicker({
  columns,
  shows,
  onToggle,
}: {
  columns: Column[];
  shows: (column: Column) => boolean;
  onToggle: (column: Column) => void;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (event: PointerEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) =>
      event.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className={`${BULK} inline-flex items-center gap-1.5`}
      >
        Columns
        <Icon name="chevronDown" className="h-3.5 w-3.5" />
      </button>
      {open && (
        <div className="fade-in absolute right-0 top-full z-20 mt-1 w-48 rounded-xl bg-white p-1.5 shadow-2xl ring-1 ring-slate-200">
          {columns.map((c) => (
            <label
              key={c}
              className="flex h-9 cursor-pointer items-center gap-2.5 rounded-lg px-3 text-sm font-medium text-navy hover:bg-slate-100"
            >
              <input
                type="checkbox"
                checked={shows(c)}
                onChange={() => onToggle(c)}
                className="h-4 w-4 accent-accent"
              />
              {OPTIONAL[c]}
            </label>
          ))}
        </div>
      )}
    </div>
  );
}

function Badge({
  tone,
  children,
}: {
  tone: "amber" | "rose" | "slate";
  children: string;
}) {
  const tones = {
    amber: "bg-amber-100 text-amber-800",
    rose: "bg-rose-100 text-rose-700",
    slate: "bg-slate-100 text-navy",
  };
  return (
    <span
      className={`rounded-full px-1.5 py-px text-[11px] font-semibold ${tones[tone]}`}
    >
      {children}
    </span>
  );
}

/** One price for every variant of the picked products. */
function PriceDialog({
  items,
  someUnpriced,
  someArchived,
  onClose,
  onSave,
}: {
  items: number;
  someUnpriced: boolean;
  someArchived: boolean;
  onClose: () => void;
  onSave: (body: {
    price: string;
    only_unpriced: boolean;
    activate: boolean;
  }) => Promise<string | null>;
}) {
  const [price, setPrice] = useState("");
  const [onlyUnpriced, setOnlyUnpriced] = useState(someUnpriced);
  const [activate, setActivate] = useState(someArchived);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!/^\d+(\.\d{1,2})?$/.test(price.trim()) || Number(price) <= 0) {
      return setError("Type a price above $0, like 9.99.");
    }
    setBusy(true);
    setError(null);
    const problem = await onSave({
      price: price.trim(),
      only_unpriced: onlyUnpriced,
      activate,
    });
    setBusy(false);
    if (problem) return setError(problem);
    onClose();
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Set price"
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <form
        onSubmit={save}
        className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-2xl"
      >
        <div>
          <h2 className="text-lg font-bold text-navy">
            Set price for {items.toLocaleString("en-US")}{" "}
            {items === 1 ? "item" : "items"}
          </h2>
          <p className="mt-1 text-sm text-muted">
            Every variant gets this price. You can change single items later.
          </p>
        </div>
        <label className="block text-sm font-semibold text-navy">
          Price
          <span className="relative mt-1.5 block">
            <span className="absolute left-3 top-1/2 -translate-y-1/2 text-muted">
              $
            </span>
            <input
              autoFocus
              inputMode="decimal"
              value={price}
              onChange={(e) => setPrice(e.target.value)}
              placeholder="9.99"
              className={`${FILTER} w-full pl-7 font-normal`}
            />
          </span>
        </label>
        <label className="flex items-start gap-3 text-sm text-navy">
          <input
            type="checkbox"
            checked={onlyUnpriced}
            onChange={(e) => setOnlyUnpriced(e.target.checked)}
            className="mt-0.5 h-4 w-4 accent-accent"
          />
          <span>
            Only where the price is $0
            <span className="block text-xs text-muted">
              Prices already set stay as they are.
            </span>
          </span>
        </label>
        {someArchived && (
          <label className="flex items-start gap-3 text-sm text-navy">
            <input
              type="checkbox"
              checked={activate}
              onChange={(e) => setActivate(e.target.checked)}
              className="mt-0.5 h-4 w-4 accent-accent"
            />
            <span>
              Put them on sale
              <span className="block text-xs text-muted">
                Archived items that get this price show on the register.
              </span>
            </span>
          </label>
        )}
        {error && (
          <p className="rounded-xl bg-rose-50 px-3 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-3">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy}
            className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
          >
            {busy ? "Saving…" : "Set price"}
          </button>
        </div>
      </form>
    </div>,
    document.body,
  );
}

const TEMPLATE =
  "Item name,Option 1 name,Option 1 value,SKU,Barcode,Price,Cost,Category,Brand,Unit,Reorder point,E-liquid ml,Age restricted,Track stock,Stock\n" +
  "Geek Bar Pulse,Flavor,Mango,GB-MANGO,,19.99,9.00,Disposables,Geek Bar,Each,5,16,yes,yes,12\n" +
  "Geek Bar Pulse,Flavor,Mint,GB-MINT,,19.99,9.00,Disposables,Geek Bar,Each,5,16,yes,yes,8\n" +
  "Zippo lighter,,,ZIP-1,041689000011,24.99,12.50,Accessories,Zippo,Each,2,,no,yes,4\n";

function ImportDialog({
  locations,
  onClose,
  onDone,
  send,
}: {
  locations: Location[];
  onClose: () => void;
  onDone: () => Promise<void>;
  send: (body: { csv: string; branch_id: string | null }) => Promise<{
    data: { created: number; updated: number; errors: string[] } | null;
    error: string | null;
  }>;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [branch, setBranch] = useState(locations[0]?.id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<{
    created: number;
    updated: number;
    errors: string[];
  } | null>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  function template() {
    // With several locations: a stock column for each, instead of one "Stock".
    const cell = (text: string) => `"${text.replaceAll('"', '""')}"`;
    const lines = TEMPLATE.trimEnd().split("\n");
    const csv =
      locations.length < 2
        ? TEMPLATE
        : lines
            .map((line, i) => {
              const cut = line.lastIndexOf(",");
              const cells = locations.map((l, at) =>
                i === 0
                  ? cell(`Stock: ${l.name}`)
                  : at === 0
                    ? line.slice(cut + 1)
                    : "0",
              );
              return `${line.slice(0, cut)},${cells.join(",")}`;
            })
            .join("\n");
    const url = URL.createObjectURL(
      new Blob(["\ufeff", csv], { type: "text/csv" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "opalpos-items-template.csv";
    link.click();
    URL.revokeObjectURL(url);
  }

  async function start() {
    if (!file) return;
    if (file.size > 4_500_000) {
      setError(
        "The file is too big. Split it into files under 4.5 MB (about 5,000 rows).",
      );
      return;
    }
    setBusy(true);
    setError(null);
    let csv: string;
    try {
      csv = await readAsCsv(file);
    } catch (problem) {
      setBusy(false);
      setError(
        problem instanceof Error ? problem.message : "Could not read the file.",
      );
      return;
    }
    const { data, error: problem } = await send({
      csv,
      branch_id: branch || null,
    });
    setBusy(false);
    if (problem) {
      setError(problem);
      return;
    }
    setResult(data);
    await onDone();
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <div className="dialog-in relative max-h-[90vh] w-full max-w-lg space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl">
        <h2 className="text-lg font-bold text-navy">Import products</h2>
        {result ? (
          <>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-teal/10 p-4">
                <p className="text-2xl font-bold text-navy">{result.created}</p>
                <p className="text-xs text-muted">new items</p>
              </div>
              <div className="rounded-xl bg-accent/10 p-4">
                <p className="text-2xl font-bold text-navy">{result.updated}</p>
                <p className="text-xs text-muted">variants updated</p>
              </div>
            </div>
            {result.errors.length > 0 && (
              <div className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">
                <p className="font-semibold">Skipped rows</p>
                <ul className="mt-1 list-disc space-y-0.5 pl-5">
                  {result.errors.map((e) => (
                    <li key={e}>{e}</li>
                  ))}
                </ul>
              </div>
            )}
            <div className="flex justify-end">
              <button
                onClick={onClose}
                className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90"
              >
                Done
              </button>
            </div>
          </>
        ) : (
          <>
            <p className="text-sm text-muted">
              An Excel or CSV file with one row per variant. Rows whose SKU or
              barcode is already in OpalPOS update that item&apos;s price, cost
              and stock; the rest become new items. Rows with the same item name
              become one item with variants.{" "}
              <button
                onClick={template}
                className="font-semibold text-accent hover:underline"
              >
                Download the template
              </button>
            </p>
            <p className="text-xs text-muted">
              You can add these columns too: Alternate name, More categories,
              Labels, Modifier groups (make the groups first), Price type, Show
              on POS, Available, Automatic availability, Revenue, Minimum age,
              Colour. Several in one cell: put ; between them.
            </p>
            {error && (
              <p className="rounded-xl bg-rose-50 px-3 py-3 text-sm text-rose-600">
                {error}
              </p>
            )}
            <label className="block rounded-xl border-2 border-dashed border-slate-200 p-5 text-center hover:border-accent">
              <input
                type="file"
                accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                className="sr-only"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
              <span className="text-sm font-semibold text-navy">
                {file ? file.name : "Choose an Excel or CSV file"}
              </span>
              <span className="mt-1 block text-xs text-muted">
                Up to 5,000 rows. In Excel, the first sheet is used.
              </span>
            </label>
            {locations.length > 1 && (
              <SelectInput
                label='A "Stock" column goes to'
                value={branch}
                onChange={(e) => setBranch(e.target.value)}
                options={locations.map((l) => [l.id, l.name])}
                hint='Or use one column per location, named "Stock: Location name" (as in the export).'
              />
            )}
            <div className="flex justify-end gap-3">
              <button
                onClick={onClose}
                className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                onClick={start}
                disabled={!file || busy}
                className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
              >
                {busy ? "Importing…" : "Import"}
              </button>
            </div>
          </>
        )}
      </div>
    </div>,
    document.body,
  );
}
