"use client";

import Link from "next/link";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

import { Icon } from "@/components/icons";
import { Thumb } from "@/components/item-bits";
import { can, type Shop } from "@/components/shop-shell";
import {
  money,
  priceRange,
  qty,
  type Location,
  type Product,
  type ProductRow,
  type ProductSales,
  type Variant,
} from "@/lib/catalog";

const DAY = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
});

/** Bars of what sold, oldest day first. `each` = days in one bar. */
export function SalesBars({
  daily,
  each = 1,
  className,
}: {
  daily: string[];
  each?: number;
  className: string;
}) {
  const bars = Array.from({ length: Math.ceil(daily.length / each) }, (_, i) =>
    daily
      .slice(i * each, (i + 1) * each)
      .reduce((sum, n) => sum + Number(n), 0),
  );
  const most = Math.max(...bars, 0);
  const today = new Date();
  const dayAt = (i: number) => {
    const day = new Date(today);
    day.setDate(today.getDate() - (daily.length - 1 - i));
    return DAY.format(day);
  };
  return (
    <span className={`flex items-end gap-px ${className}`} aria-hidden>
      {bars.map((n, i) => (
        <span
          key={i}
          title={each === 1 ? `${dayAt(i)}: ${qty(n)} sold` : undefined}
          className={`min-h-[2px] flex-1 rounded-t-[1px] ${n > 0 ? "bg-accent" : "bg-slate-300"}`}
          style={{ height: most > 0 ? `${(Math.max(n, 0) / most) * 100}%` : 0 }}
        />
      ))}
    </span>
  );
}

const marginOf = (v: Variant): number | null =>
  v.cost !== null && Number(v.price) > 0
    ? ((Number(v.price) - Number(v.cost)) / Number(v.price)) * 100
    : null;

const percent = (n: number | null) => (n === null ? "—" : `${n.toFixed(0)}%`);

/** One product beside the list, which stays where it is. */
export function ProductPanel({
  shop,
  row,
  locations,
  branchId,
  version,
  onMove,
  onClose,
}: {
  shop: Shop;
  row: ProductRow;
  locations: Location[];
  /** The list is filtered to this location ("" = everywhere). */
  branchId: string;
  /** Changes when the list was changed, so this is read again. */
  version: number;
  /** To the one above (-1) or below (1); null when there is none. */
  onMove: { up: (() => void) | null; down: (() => void) | null };
  onClose: () => void;
}) {
  const { me, request } = shop;
  const panel = useRef<HTMLElement>(null);
  const [loaded, setLoaded] = useState<{
    id: string;
    product: Product | null;
    sales: ProductSales | null;
  } | null>(null);
  const canEdit = can(me, "products.edit");
  const canStock = can(me, "inventory.adjust");
  const canSales = can(me, "reports.view");
  const { up, down } = onMove;
  /** The product whose panel is sliding away; another one opened meanwhile stays. */
  const [leaving, setLeaving] = useState<string | null>(null);
  if (leaving && leaving !== row.id) setLeaving(null);
  const going = leaving === row.id;
  const close = useCallback(() => setLeaving(row.id), [row.id]);
  useEffect(() => {
    if (!going) return;
    const timer = setTimeout(onClose, 180);
    return () => clearTimeout(timer);
  }, [going, onClose]);

  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      const target = event.target as Element | null;
      if (!target || panel.current?.contains(target)) return;
      // A menu or a question on top belongs to what is open.
      if (target.closest("[role=menu], [aria-modal=true]")) return;
      // Another product's row shows that one here instead.
      const other = target.closest('tr[id^="product-"]');
      if (
        other &&
        other.id !== `product-${row.id}` &&
        !target.closest("input, [aria-haspopup]")
      )
        return;
      close();
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, [row.id, close]);

  useEffect(() => {
    let live = true;
    const params = new URLSearchParams({ ids: row.id });
    if (branchId) params.set("branch_id", branchId);
    Promise.all([
      request<Product>("GET", `products/${row.id}`),
      canSales
        ? request<ProductSales[]>("GET", `products/sales?${params}`)
        : Promise.resolve(null),
    ]).then(([product, sales]) => {
      if (live)
        setLoaded({
          id: row.id,
          product: product.data,
          sales: sales?.data?.[0] ?? null,
        });
    });
    return () => {
      live = false;
    };
  }, [request, row.id, branchId, canSales, version]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      // A menu, a dialog or a box to type in has the keys.
      if (
        target?.closest("input, select, textarea, [role=menu]") ||
        document.querySelector("[aria-modal=true], [role=menu]")
      )
        return;
      if (event.key === "Escape") close();
      const move =
        event.key === "ArrowUp" ? up : event.key === "ArrowDown" ? down : null;
      if (move) {
        event.preventDefault();
        move();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [close, up, down]);

  const ready = loaded?.id === row.id ? loaded : null;
  const product = ready?.product ?? null;
  const variants = product?.variants.filter((v) => v.is_active) ?? [];
  const single = variants.length === 1 && !product?.option_names.length;
  const places = locations.filter(
    (l) =>
      (!branchId || l.id === branchId) &&
      product &&
      // Also one that doesn't sell it any more but still has some: the list counts those.
      (product.all_locations ||
        product.branch_ids.includes(l.id) ||
        product.variants.some((v) => Number(v.stock[l.id] ?? 0) !== 0)),
  );
  const at = (v: Variant, place: Location) => Number(v.stock[place.id] ?? 0);
  const inAll = (v: Variant) => places.reduce((sum, l) => sum + at(v, l), 0);
  const total = variants.reduce((sum, v) => sum + inAll(v), 0);
  const margins = variants.map(marginOf).filter((m) => m !== null);
  const margin = margins.length
    ? margins.reduce((sum, m) => sum + m, 0) / margins.length
    : null;
  const sold = (id: string) => qty(ready?.sales?.variants[id] ?? 0);
  const only = single ? variants[0] : null;
  const typed = row.variable_price;

  const tiles: [string, string][] = [
    ["In stock", product?.track_stock ? qty(total) : "Not tracked"],
    ["Price", typed ? "Variable" : priceRange(row.price_min, row.price_max)],
  ];
  if (canEdit) tiles.push([single ? "Margin" : "Avg. margin", percent(margin)]);
  if (canSales) tiles.push(["Sold, 30 days", qty(ready?.sales?.sold ?? 0)]);

  /** Red when there is none, amber at the low stock alert. */
  const tone = (n: number, v: Variant) =>
    n <= 0
      ? "font-semibold text-rose-600"
      : v.reorder_point !== null && n <= Number(v.reorder_point)
        ? "font-semibold text-amber-600"
        : "";

  return createPortal(
    <aside
      ref={panel}
      aria-label={row.name}
      className={`${going ? "drawer-out" : "drawer-in"} fixed inset-y-0 right-0 z-[35] flex w-full max-w-[500px] flex-col bg-white shadow-2xl ring-1 ring-slate-200`}
    >
      <div className="flex items-start gap-3.5 px-5 pb-3 pt-5">
        <Thumb
          src={product?.image ?? row.thumbnail}
          name={row.name}
          size="h-[72px] w-[72px]"
        />
        <div className="min-w-0 flex-1">
          <h2 className="text-lg font-bold leading-tight text-navy">
            {row.name}
          </h2>
          <p className="mt-0.5 text-xs text-muted">
            {[
              row.category,
              row.brand,
              row.variants > 1 && `${row.variants} variants`,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            <Tag tone={row.is_active ? "good" : "plain"}>
              {row.is_active ? "On sale" : "Archived"}
            </Tag>
            {row.age_restricted && <Tag>{`${row.minimum_age ?? 21}+`}</Tag>}
            {row.show_on_pos === false && <Tag>Hidden on POS</Tag>}
          </div>
        </div>
        <div className="flex gap-1.5">
          <Round label="Product above" onClick={up}>
            <Icon name="chevronDown" className="h-4 w-4 rotate-180" />
          </Round>
          <Round label="Product below" onClick={down}>
            <Icon name="chevronDown" className="h-4 w-4" />
          </Round>
          <Round label="Close" onClick={close}>
            <span className="text-lg leading-none">×</span>
          </Round>
        </div>
      </div>

      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-5 pb-5">
        {!ready ? (
          [16, 40, 40].map((h, i) => (
            <div
              key={i}
              style={{ height: h * 4 }}
              className="animate-pulse rounded-xl bg-slate-100"
            />
          ))
        ) : !product ? (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            Couldn&apos;t open this product. Close it and try again.
          </p>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-2 sm:flex sm:[&>div]:flex-auto">
              {tiles.map(([label, value]) => (
                <div key={label} className="rounded-xl bg-slate-50 px-3 py-2">
                  <p className="whitespace-nowrap text-xs font-semibold text-muted">
                    {label}
                  </p>
                  <p
                    className={`whitespace-nowrap font-bold tabular-nums text-navy ${value.length > 9 ? "text-xs leading-6" : "text-base"}`}
                  >
                    {value}
                  </p>
                </div>
              ))}
            </div>

            {only ? (
              <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1.5 text-sm">
                {(
                  [
                    canEdit && [
                      "Purchase price",
                      only.cost === null ? "—" : money(only.cost),
                    ],
                    ["Barcode", only.barcode ?? "—"],
                    ["SKU", only.sku ?? "—"],
                  ] as (false | [string, string])[]
                ).map(
                  (line) =>
                    line && (
                      <div key={line[0]} className="contents">
                        <dt className="text-muted">{line[0]}</dt>
                        <dd className="text-right font-medium text-navy">
                          {line[1]}
                        </dd>
                      </div>
                    ),
                )}
              </dl>
            ) : (
              <Section title="Prices">
                <Table
                  heads={[
                    product.option_names.join(" / ") || "Variant",
                    canEdit && "Purchase",
                    "Selling",
                    canEdit && "Margin",
                    canSales && "Sold",
                  ]}
                  rows={variants.map((v) => ({
                    key: v.id,
                    cells: [
                      v.name,
                      canEdit && (v.cost === null ? "—" : money(v.cost)),
                      typed ? "Variable" : money(v.price),
                      canEdit && percent(marginOf(v)),
                      canSales && sold(v.id),
                    ],
                  }))}
                />
              </Section>
            )}

            {product.track_stock && places.length > 0 && (
              <Section title="Stock by store">
                {only ? (
                  <Table
                    heads={["Store", "In stock"]}
                    rows={places.map((l) => ({
                      key: l.id,
                      cells: [
                        l.name,
                        <span key="n" className={tone(at(only, l), only)}>
                          {qty(at(only, l))}
                        </span>,
                      ],
                    }))}
                  />
                ) : (
                  <Table
                    heads={[
                      product.option_names.join(" / ") || "Variant",
                      ...places.map((l) => l.name),
                      places.length > 1 && "Total",
                    ]}
                    rows={variants.map((v) => ({
                      key: v.id,
                      cells: [
                        v.name,
                        ...places.map((l) => (
                          <span key={l.id} className={tone(at(v, l), v)}>
                            {qty(at(v, l))}
                          </span>
                        )),
                        places.length > 1 && (
                          <b className={inAll(v) <= 0 ? "text-rose-600" : ""}>
                            {qty(inAll(v))}
                          </b>
                        ),
                      ],
                    }))}
                    foot={[
                      "Total",
                      ...places.map((l) =>
                        qty(variants.reduce((sum, v) => sum + at(v, l), 0)),
                      ),
                      places.length > 1 && qty(total),
                    ]}
                  />
                )}
              </Section>
            )}

            {canSales && (
              <Section title="Sales" side="last 30 days">
                {ready.sales ? (
                  <SalesBars daily={ready.sales.daily} className="h-14" />
                ) : (
                  <p className="text-sm text-muted">
                    None sold in the last 30 days.
                  </p>
                )}
              </Section>
            )}
          </>
        )}
      </div>

      <div className="flex gap-2 border-t border-slate-100 px-5 py-3.5">
        <Link
          href={`/items/${row.id}`}
          className="inline-flex h-10 flex-1 items-center justify-center rounded-xl bg-accent px-3 text-sm font-semibold text-white hover:bg-accent/90"
        >
          {canEdit ? "Edit" : "Open"}
        </Link>
        {canStock && row.stock !== null && (
          <Link href={`/items/${row.id}/stock`} className={SECOND}>
            Add stock
          </Link>
        )}
        <Link href={`/items/labels?products=${row.id}`} className={SECOND}>
          Print labels
        </Link>
      </div>
    </aside>,
    document.body,
  );
}

const SECOND =
  "inline-flex h-10 flex-1 items-center justify-center whitespace-nowrap rounded-xl bg-white px-3 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50";

function Tag({
  tone = "plain",
  children,
}: {
  tone?: "good" | "plain";
  children: string;
}) {
  return (
    <span
      className={`rounded-full px-2 py-px text-[11px] font-semibold ${
        tone === "good" ? "bg-teal/10 text-teal" : "bg-slate-100 text-navy"
      }`}
    >
      {children}
    </span>
  );
}

function Round({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick: (() => void) | null;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      disabled={!onClick}
      onClick={onClick ?? undefined}
      className="flex h-8 w-8 items-center justify-center rounded-lg text-muted ring-1 ring-slate-200 hover:bg-slate-50 hover:text-navy disabled:opacity-35"
    >
      {children}
    </button>
  );
}

function Section({
  title,
  side,
  children,
}: {
  title: string;
  side?: string;
  children: ReactNode;
}) {
  return (
    <section>
      <h3 className="mb-1.5 flex justify-between text-sm font-bold text-navy">
        {title}
        {side && <span className="text-xs font-normal text-muted">{side}</span>}
      </h3>
      {children}
    </section>
  );
}

type Cell = ReactNode | false;

/** A small table; `false` leaves a column out. */
function Table({
  heads,
  rows,
  foot,
}: {
  heads: (string | false)[];
  rows: { key: string; cells: Cell[] }[];
  foot?: Cell[];
}) {
  const side = (i: number) =>
    i === 0 ? "text-left font-semibold" : "text-right tabular-nums";
  const line = (cells: Cell[]) =>
    cells.map(
      (cell, i) =>
        cell !== false && (
          <td key={i} className={`px-2.5 py-1.5 ${side(i)}`}>
            {cell}
          </td>
        ),
    );
  return (
    <div className="overflow-x-auto rounded-lg">
      <table className="w-full text-[13px] text-navy">
        <thead className="bg-slate-50 text-xs text-muted">
          <tr>
            {heads.map(
              (head, i) =>
                head !== false && (
                  <th key={i} className={`px-2.5 py-1.5 ${side(i)}`}>
                    <span
                      title={head}
                      className={`block max-w-28 truncate ${i ? "ml-auto" : ""}`}
                    >
                      {head}
                    </span>
                  </th>
                ),
            )}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row) => (
            <tr key={row.key}>{line(row.cells)}</tr>
          ))}
        </tbody>
        {foot && (
          <tfoot className="border-t-2 border-slate-200 font-bold">
            <tr>{line(foot)}</tr>
          </tfoot>
        )}
      </table>
    </div>
  );
}
