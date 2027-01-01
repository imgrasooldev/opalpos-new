"use client";

import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SelectInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { VariantPicker } from "@/components/item-bits";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { code128 } from "@/lib/barcode";
import { money, type Product, type VariantHit } from "@/lib/catalog";

type LabelItem = Pick<
  VariantHit,
  | "variant_id"
  | "product_name"
  | "variant_name"
  | "sku"
  | "barcode"
  | "price"
  | "stock"
>;
type Line = { hit: LabelItem; copies: number };
type Place = {
  id: string;
  name: string;
  is_active: boolean;
  price_list_id: string | null;
};

/** Common US label stock: thermal rolls (one label per printed page) and the Avery 5160 Letter sheet. */
const TEMPLATES = {
  roll_2x1: { name: "Thermal roll 2 × 1 in", w: 2, h: 1, sheet: null },
  roll_225x125: {
    name: "Thermal roll 2.25 × 1.25 in (Zebra, Rollo)",
    w: 2.25,
    h: 1.25,
    sheet: null,
  },
  dymo_30252: {
    name: "Dymo 30252 · 3.5 × 1.125 in",
    w: 3.5,
    h: 1.125,
    sheet: null,
  },
  avery_5160: {
    name: "Avery 5160 sheet · 30 per Letter page",
    w: 2.625,
    h: 1,
    sheet: { cols: 3, rows: 10, top: 0.5, side: 0.1875, gap: 0.125 },
  },
} as const;
type TemplateKey = keyof typeof TEMPLATES;

/** From the product list at once. */
const MOST_PRODUCTS = 50;

const SHOW = {
  shop: "Shop name",
  name: "Item name",
  variant: "Variant",
  price: "Price",
  barcode: "Barcode",
} as const;
type Show = Record<keyof typeof SHOW, boolean>;

export default function LabelsPage() {
  const shop = useShop();
  const { me, request } = shop;
  const [lines, setLines] = useState<Line[]>([]);
  const [template, setTemplate] = useState<TemplateKey>("roll_225x125");
  const [show, setShow] = useState<Show>({
    shop: false,
    name: true,
    variant: true,
    price: true,
    barcode: true,
  });
  const [shopName, setShopName] = useState("");
  const [places, setPlaces] = useState<Place[]>([]);
  // Labels show the price at this location (its price list, if it has one).
  const [branchId, setBranchId] = useState("");
  const canView = can(me, "products.view");
  const canEdit = can(me, "products.edit");
  const feedback = useFeedback();
  const [making, setMaking] = useState(false);

  useEffect(() => {
    if (!me || !canView) return;
    request<{ name: string }>("GET", "business").then(({ data }) =>
      setShopName(data?.name ?? ""),
    );
    request<Place[]>("GET", "branches").then(({ data }) => {
      const open = (data ?? []).filter((p) => p.is_active);
      setPlaces(open);
      setBranchId((current) => current || (open[0]?.id ?? ""));
    });
  }, [me, canView, request]);

  // Products picked in the list: "?products=id,id".
  useEffect(() => {
    if (!me || !canView) return;
    const ids = new URLSearchParams(window.location.search).get("products");
    if (!ids) return;
    let live = true;
    Promise.all([
      request<Place[]>("GET", "branches"),
      ...ids
        .split(",")
        .slice(0, MOST_PRODUCTS)
        .map((id) =>
          request<Product>("GET", `products/${encodeURIComponent(id)}`),
        ),
    ] as const).then(async ([branches, ...found]) => {
      // Price and stock at the first location, as the page starts with that one.
      const place = branches.data?.find((b) => b.is_active)?.id;
      const hits: LabelItem[] = found.flatMap(({ data }) =>
        data
          ? data.variants
              .filter((v) => v.is_active)
              .map((v) => ({
                variant_id: v.id,
                product_name: data.name,
                variant_name: v.name,
                sku: v.sku,
                barcode: v.barcode,
                price: v.price,
                stock:
                  data.track_stock && place ? (v.stock[place] ?? "0") : null,
              }))
          : [],
      );
      const prices: Record<string, string> = {};
      for (let i = 0; place && i < hits.length; i += 100) {
        const params = new URLSearchParams({ branch_id: place });
        hits
          .slice(i, i + 100)
          .forEach((h) => params.append("ids", h.variant_id));
        const { data } = await request<Record<string, string>>(
          "GET",
          `variants/prices?${params}`,
        );
        Object.assign(prices, data);
      }
      if (live)
        setLines(
          hits.map((h) => ({
            hit: { ...h, price: prices[h.variant_id] ?? h.price },
            copies: 1,
          })),
        );
    });
    return () => {
      live = false;
    };
  }, [me, canView, request]);

  async function changePlace(id: string) {
    setBranchId(id);
    if (!lines.length) return;
    const params = new URLSearchParams({ branch_id: id });
    lines.forEach((l) => params.append("ids", l.hit.variant_id));
    const { data } = await request<Record<string, string>>(
      "GET",
      `variants/prices?${params}`,
    );
    if (data)
      setLines((current) =>
        current.map((l) => ({
          ...l,
          hit: { ...l.hit, price: data[l.hit.variant_id] ?? l.hit.price },
        })),
      );
  }
  const pricesDiffer = places.length > 1 || places.some((p) => p.price_list_id);

  const t = TEMPLATES[template];
  const labels = lines.flatMap((line) =>
    Array.from({ length: line.copies }, () => line.hit),
  );
  const noCode = lines.filter((l) => !l.hit.barcode && !l.hit.sku);

  async function makeBarcodes() {
    setMaking(true);
    const { data, error } = await request<Record<string, string>>(
      "POST",
      "variants/barcodes",
      { ids: noCode.map((l) => l.hit.variant_id).slice(0, 1000) },
    );
    setMaking(false);
    if (error) return feedback.toast(error, "error");
    const made = Object.keys(data ?? {}).length;
    setLines((current) =>
      current.map((l) => ({
        ...l,
        hit: {
          ...l.hit,
          barcode: data?.[l.hit.variant_id] ?? l.hit.barcode,
        },
      })),
    );
    feedback.toast(
      made
        ? `${made} ${made === 1 ? "barcode" : "barcodes"} created`
        : "These items got a barcode meanwhile. Open this page again.",
    );
  }

  const pageCss = t.sheet
    ? `@page { size: letter; margin: ${t.sheet.top}in ${t.sheet.side}in; }`
    : `@page { size: ${t.w}in ${t.h}in; margin: 0; }`;

  return (
    <ShopShell
      shop={shop}
      active="/items/labels"
      title="Print labels"
      subtitle="Price and barcode labels for shelves and items."
      breadcrumb={["Products", "Print labels"]}
      actions={
        labels.length > 0 && (
          <button
            onClick={() => window.print()}
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="receipt" className="h-4 w-4" />
            Print {labels.length} label{labels.length === 1 ? "" : "s"}
          </button>
        )
      }
    >
      <style>{`
        ${pageCss}
        @media print {
          body * { visibility: hidden !important; }
          #label-print, #label-print * { visibility: visible !important; }
          #label-print { position: absolute; left: 0; top: 0; display: block !important; }
        }
      `}</style>
      {me && !canView ? (
        <NoAccess what="labels" />
      ) : (
        <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
          <div className="space-y-6">
            <Card
              title="Items"
              subtitle="Search or scan. One label per item in stock is a quick way to label a delivery."
            >
              <VariantPicker
                shop={shop}
                branchId={branchId || undefined}
                onPick={(hit) =>
                  setLines((current) =>
                    current.some((l) => l.hit.variant_id === hit.variant_id)
                      ? current.map((l) =>
                          l.hit.variant_id === hit.variant_id
                            ? { ...l, copies: l.copies + 1 }
                            : l,
                        )
                      : [...current, { hit, copies: 1 }],
                  )
                }
              />
              {noCode.length > 0 && (
                <div className="mt-3 flex flex-wrap items-center gap-3 rounded-xl bg-amber-50 px-4 py-2.5 text-xs text-amber-800">
                  <p className="min-w-48 flex-1">
                    {noCode.length === 1
                      ? `${noCode[0].hit.product_name} has no barcode, so its label has none.`
                      : `${noCode.length} of these have no barcode, so their labels have none.`}{" "}
                    {canEdit
                      ? "Create one here: it is saved on the item, and the register can scan it."
                      : "Someone who can edit products can create one."}
                  </p>
                  {canEdit && (
                    <button
                      type="button"
                      disabled={making}
                      onClick={makeBarcodes}
                      className="h-9 whitespace-nowrap rounded-lg bg-accent px-3 font-semibold text-white hover:bg-accent/90 disabled:opacity-60"
                    >
                      {making
                        ? "Creating…"
                        : noCode.length === 1
                          ? "Create barcode"
                          : `Create ${noCode.length} barcodes`}
                    </button>
                  )}
                </div>
              )}
              <div className="mt-4 overflow-hidden rounded-xl border border-slate-200">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                    <tr>
                      <th className="px-4 py-2.5">Item</th>
                      <th className="px-3 py-2.5">Code</th>
                      <th className="px-3 py-2.5 text-right">Price</th>
                      <th className="w-40 px-3 py-2.5">Labels</th>
                      <th className="w-10" />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {lines.length === 0 && (
                      <tr>
                        <td
                          colSpan={5}
                          className="px-4 py-8 text-center text-sm text-muted"
                        >
                          No items yet.
                        </td>
                      </tr>
                    )}
                    {lines.map((line) => (
                      <tr key={line.hit.variant_id}>
                        <td className="px-4 py-2">
                          <p className="font-semibold text-navy">
                            {line.hit.product_name}
                          </p>
                          {line.hit.variant_name && (
                            <p className="text-xs text-muted">
                              {line.hit.variant_name}
                            </p>
                          )}
                        </td>
                        <td className="px-3 py-2 text-xs text-muted">
                          {line.hit.barcode ?? line.hit.sku ?? "—"}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {money(line.hit.price)}
                        </td>
                        <td className="px-3 py-2">
                          <div className="flex items-center gap-1">
                            <input
                              aria-label={`Labels for ${line.hit.product_name}`}
                              type="number"
                              min="1"
                              max="500"
                              value={line.copies}
                              onChange={(e) => {
                                const copies = Math.max(
                                  1,
                                  Math.min(500, Number(e.target.value) || 1),
                                );
                                setLines((c) =>
                                  c.map((l) =>
                                    l.hit.variant_id === line.hit.variant_id
                                      ? { ...l, copies }
                                      : l,
                                  ),
                                );
                              }}
                              className="h-9 w-16 rounded-lg border border-slate-200 px-2 text-sm"
                            />
                            {line.hit.stock !== null &&
                              Number(line.hit.stock) > 0 && (
                                <button
                                  type="button"
                                  title="One label per item in stock"
                                  onClick={() =>
                                    setLines((c) =>
                                      c.map((l) =>
                                        l.hit.variant_id === line.hit.variant_id
                                          ? {
                                              ...l,
                                              copies: Math.min(
                                                500,
                                                Math.ceil(
                                                  Number(line.hit.stock),
                                                ),
                                              ),
                                            }
                                          : l,
                                      ),
                                    )
                                  }
                                  className="whitespace-nowrap text-[11px] font-semibold text-accent hover:underline"
                                >
                                  = stock
                                </button>
                              )}
                          </div>
                        </td>
                        <td className="pr-3">
                          <button
                            type="button"
                            aria-label={`Remove ${line.hit.product_name}`}
                            onClick={() =>
                              setLines((c) =>
                                c.filter(
                                  (l) =>
                                    l.hit.variant_id !== line.hit.variant_id,
                                ),
                              )
                            }
                            className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                          >
                            <Icon name="trash" className="h-4 w-4" />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>

          <div className="space-y-6">
            <Card title="Label">
              <div className="space-y-4">
                <SelectInput
                  label="Label size"
                  value={template}
                  onChange={(e) => setTemplate(e.target.value as TemplateKey)}
                  options={Object.entries(TEMPLATES).map(([key, x]) => [
                    key,
                    x.name,
                  ])}
                  hint="Set the same paper size in the print dialog, margins None, scale 100%."
                />
                {pricesDiffer && (
                  <SelectInput
                    label="Prices for"
                    value={branchId}
                    onChange={(e) => changePlace(e.target.value)}
                    options={places.map((p) => [p.id, p.name])}
                    hint="Locations with their own selling price group get their own prices."
                  />
                )}
                <div>
                  <span className="text-xs font-semibold text-muted">
                    Show on the label
                  </span>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {(Object.keys(SHOW) as (keyof Show)[]).map((key) => (
                      <button
                        key={key}
                        type="button"
                        aria-pressed={show[key]}
                        onClick={() =>
                          setShow((s) => ({ ...s, [key]: !s[key] }))
                        }
                        className={`rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ${
                          show[key]
                            ? "bg-accent text-white ring-accent"
                            : "text-navy ring-slate-200 hover:bg-slate-50"
                        }`}
                      >
                        {SHOW[key]}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <span className="text-xs font-semibold text-muted">
                    Preview
                  </span>
                  <div className="mt-2 flex justify-center rounded-xl bg-slate-100 p-6">
                    <div
                      className="theme-light bg-white shadow"
                      style={{ width: `${t.w}in`, height: `${t.h}in` }}
                    >
                      <Label
                        hit={
                          lines[0]?.hit ?? {
                            variant_id: "x",
                            product_id: "x",
                            product_name: "Geek Bar Pulse",
                            variant_name: "Mango",
                            sku: null,
                            barcode: "212345678901",
                            price: "19.99",
                            thumbnail: null,
                            unit: null,
                            allow_decimal: false,
                            track_stock: true,
                            stock: null,
                            reorder_point: null,
                          }
                        }
                        show={show}
                        shopName={shopName}
                        width={t.w}
                        height={t.h}
                      />
                    </div>
                  </div>
                </div>
              </div>
            </Card>
          </div>
        </div>
      )}

      <div id="label-print" className="hidden">
        {t.sheet ? (
          <div
            style={{
              display: "grid",
              gridTemplateColumns: `repeat(${t.sheet.cols}, ${t.w}in)`,
              gridAutoRows: `${t.h}in`,
              columnGap: `${t.sheet.gap}in`,
            }}
          >
            {labels.map((hit, i) => (
              <div
                key={i}
                style={{
                  width: `${t.w}in`,
                  height: `${t.h}in`,
                  breakAfter:
                    (i + 1) % (t.sheet!.cols * t.sheet!.rows) === 0
                      ? "page"
                      : "auto",
                }}
              >
                <Label
                  hit={hit}
                  show={show}
                  shopName={shopName}
                  width={t.w}
                  height={t.h}
                />
              </div>
            ))}
          </div>
        ) : (
          labels.map((hit, i) => (
            <div
              key={i}
              style={{
                width: `${t.w}in`,
                height: `${t.h}in`,
                breakAfter: "page",
                overflow: "hidden",
              }}
            >
              <Label
                hit={hit}
                show={show}
                shopName={shopName}
                width={t.w}
                height={t.h}
              />
            </div>
          ))
        )}
      </div>
    </ShopShell>
  );
}

function Label({
  hit,
  show,
  shopName,
  width,
  height,
}: {
  hit: LabelItem;
  show: Show;
  shopName: string;
  width: number;
  height: number;
}) {
  const code = hit.barcode ?? hit.sku;
  const small = height < 1.1;
  return (
    <div
      className="flex h-full w-full flex-col items-center justify-between overflow-hidden text-center text-black"
      style={{
        padding: "0.06in 0.08in",
        fontFamily: "Arial, Helvetica, sans-serif",
      }}
    >
      <div className="w-full leading-tight">
        {show.shop && shopName && (
          <p className="truncate" style={{ fontSize: small ? 6 : 7 }}>
            {shopName}
          </p>
        )}
        {show.name && (
          <p
            className="line-clamp-1 font-bold"
            style={{ fontSize: small ? 8 : width > 3 ? 11 : 9 }}
          >
            {hit.product_name}
          </p>
        )}
        {show.variant && hit.variant_name && (
          <p className="truncate" style={{ fontSize: small ? 7 : 8 }}>
            {hit.variant_name}
          </p>
        )}
      </div>
      {show.barcode && code && (
        <Barcode value={code} height={small ? 0.32 : 0.42} />
      )}
      {show.price && (
        <p
          className="font-bold leading-none"
          style={{ fontSize: small ? 11 : 14 }}
        >
          {money(hit.price)}
        </p>
      )}
    </div>
  );
}

function Barcode({ value, height }: { value: string; height: number }) {
  const { bars, width } = code128(value);
  return (
    <div className="w-full">
      <svg
        viewBox={`0 0 ${width} 40`}
        preserveAspectRatio="none"
        style={{ width: "100%", height: `${height}in`, display: "block" }}
        role="img"
        aria-label={`Barcode ${value}`}
      >
        {bars.map(([x, w]) => (
          <rect key={x} x={x} y={0} width={w} height={40} fill="#000" />
        ))}
      </svg>
      <p style={{ fontSize: 6, letterSpacing: 1 }}>{value}</p>
    </div>
  );
}
