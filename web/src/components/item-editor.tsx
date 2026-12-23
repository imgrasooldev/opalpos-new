"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState, type ReactNode } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import {
  SelectInput,
  TextArea,
  TextInput,
  Toggle,
} from "@/components/form-bits";
import { blockEnterSubmit } from "@/components/form-validation";
import { Icon } from "@/components/icons";
import { Thumb } from "@/components/item-bits";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import {
  makeBarcode,
  qty,
  shrinkImage,
  type Brand,
  type Category,
  type ItemOption,
  type Location,
  type PriceList,
  type Product,
  type Tax,
  type Unit,
} from "@/lib/catalog";
import type { Supplier } from "@/lib/stock-docs";

type DraftVariant = {
  key: string;
  id: string | null;
  option_values: string[];
  sku: string;
  barcode: string;
  price: string;
  cost: string;
  volume_ml: string;
  reorder_point: string;
  supplier_code: string;
  is_active: boolean;
  /** Starting stock for a new variant, at the chosen location. */
  start: string;
  /** On hand per location, for an existing variant (read only here). */
  stock: Record<string, string>;
  prices: Record<string, string>;
};

type Draft = {
  name: string;
  description: string;
  category_id: string;
  brand_id: string;
  unit_id: string;
  supplier_id: string;
  image: string | null;
  thumbnail: string | null;
  options: { name: string; values: string[] }[];
  age_restricted: boolean;
  track_stock: boolean;
  tax_mode: "all" | "some" | "none";
  tax_ids: string[];
  all_locations: boolean;
  branch_ids: string[];
  is_active: boolean;
  variants: DraftVariant[];
};

let counter = 0;
const newKey = () => `v${(counter += 1)}`;

function blankVariant(values: string[] = []): DraftVariant {
  return {
    key: newKey(),
    id: null,
    option_values: values,
    sku: "",
    barcode: "",
    price: "",
    cost: "",
    volume_ml: "",
    reorder_point: "",
    supplier_code: "",
    is_active: true,
    start: "",
    stock: {},
    prices: {},
  };
}

function emptyDraft(): Draft {
  return {
    name: "",
    description: "",
    category_id: "",
    brand_id: "",
    unit_id: "",
    supplier_id: "",
    image: null,
    thumbnail: null,
    options: [],
    age_restricted: true,
    track_stock: true,
    tax_mode: "all",
    tax_ids: [],
    all_locations: true,
    branch_ids: [],
    is_active: true,
    variants: [blankVariant()],
  };
}

const num = (value: string | null) =>
  value === null ? "" : String(Number(value));

function fromProduct(p: Product): Draft {
  return {
    name: p.name,
    description: p.description ?? "",
    category_id: p.category_id ?? "",
    brand_id: p.brand_id ?? "",
    unit_id: p.unit_id ?? "",
    supplier_id: p.supplier_id ?? "",
    image: p.image,
    thumbnail: p.thumbnail,
    options: p.option_names.map((name, i) => ({
      name,
      values: [...new Set(p.variants.map((v) => v.option_values[i]))],
    })),
    age_restricted: p.age_restricted,
    track_stock: p.track_stock,
    tax_mode: p.tax_ids === null ? "all" : p.tax_ids.length ? "some" : "none",
    tax_ids: p.tax_ids ?? [],
    all_locations: p.all_locations,
    branch_ids: p.branch_ids,
    is_active: p.is_active,
    variants: p.variants.map((v) => ({
      key: newKey(),
      id: v.id,
      option_values: v.option_values,
      sku: v.sku ?? "",
      barcode: v.barcode ?? "",
      price: num(v.price),
      cost: v.cost === null ? "" : num(v.cost),
      volume_ml: v.volume_ml === null ? "" : num(v.volume_ml),
      reorder_point: v.reorder_point === null ? "" : num(v.reorder_point),
      supplier_code: v.supplier_code ?? "",
      is_active: v.is_active,
      start: "",
      stock: v.stock,
      prices: Object.fromEntries(
        Object.entries(v.prices).map(([k, x]) => [k, num(x)]),
      ),
    })),
  };
}

/** Every combination of the option values, in order. */
function combos(options: Draft["options"]): string[][] {
  const used = options.filter((o) => o.name.trim() && o.values.length);
  return used.reduce<string[][]>(
    (rows, option) =>
      rows.flatMap((row) => option.values.map((v) => [...row, v])),
    [[]],
  );
}

/** New variant list for new options; variants with the same values keep their data. */
function rebuild(draft: Draft, options: Draft["options"]): Draft {
  const used = options.filter((o) => o.name.trim() && o.values.length);
  if (!used.length) {
    const keep = draft.variants[0] ?? blankVariant();
    return { ...draft, options, variants: [{ ...keep, option_values: [] }] };
  }
  const old = new Map(
    draft.variants.map((v) => [
      v.option_values.join("\u0000").toLowerCase(),
      v,
    ]),
  );
  const template = draft.variants[0];
  const variants = combos(used).map((values) => {
    const found = old.get(values.join("\u0000").toLowerCase());
    if (found) return { ...found, option_values: values };
    // A new combination starts with the first variant's price and cost.
    return {
      ...blankVariant(values),
      price: template?.price ?? "",
      cost: template?.cost ?? "",
      volume_ml: template?.volume_ml ?? "",
      reorder_point: template?.reorder_point ?? "",
    };
  });
  // When the first option is added to a single item, its existing variant takes the first combination.
  if (
    draft.options.every((o) => !o.values.length) &&
    draft.variants[0]?.id &&
    variants.length
  ) {
    variants[0] = {
      ...draft.variants[0],
      option_values: variants[0].option_values,
    };
  }
  return { ...draft, options, variants };
}

const opt = (v: string) => (v.trim() === "" ? null : v.trim());

export function ItemEditor({ productId }: { productId: string | null }) {
  const shop = useShop();
  const { me, request } = shop;
  const router = useRouter();
  const feedback = useFeedback();
  const [draft, setDraft] = useState<Draft | null>(
    productId ? null : emptyDraft(),
  );
  const [saved, setSaved] = useState<string>("");
  const [missing, setMissing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lists, setLists] = useState<{
    categories: Category[];
    brands: Brand[];
    units: Unit[];
    options: ItemOption[];
    priceLists: PriceList[];
    taxes: Tax[];
    locations: Location[];
    suppliers: Supplier[] | null; // null = can't see suppliers
  } | null>(null);
  const [startAt, setStartAt] = useState("");
  const canEdit = can(me, productId ? "products.edit" : "products.add");
  const canDelete = can(me, "products.delete");
  const canStock = can(me, "inventory.adjust");

  useEffect(() => {
    if (!me || !can(me, "products.view")) return;
    let live = true;
    Promise.all([
      request<Category[]>("GET", "categories"),
      request<Brand[]>("GET", "brands"),
      request<Unit[]>("GET", "units"),
      request<ItemOption[]>("GET", "item-options"),
      request<PriceList[]>("GET", "price-lists"),
      request<Tax[]>("GET", "taxes"),
      request<Location[]>("GET", "branches"),
      can(me, "purchases.view")
        ? request<Supplier[]>("GET", "suppliers")
        : Promise.resolve(null),
      productId
        ? request<Product>("GET", `products/${productId}`)
        : Promise.resolve(null),
    ]).then(([c, b, u, o, pl, t, l, sup, p]) => {
      if (!live) return;
      const locations = (l.data ?? []).filter((x) => x.is_active);
      setLists({
        categories: c.data ?? [],
        brands: b.data ?? [],
        units: u.data ?? [],
        options: o.data ?? [],
        priceLists: pl.data ?? [],
        taxes: t.data ?? [],
        locations,
        suppliers: sup ? (sup.data ?? []) : null,
      });
      setStartAt(locations[0]?.id ?? "");
      if (p) {
        if (!p.data) {
          setMissing(true);
          return;
        }
        const loaded = fromProduct(p.data);
        setDraft(loaded);
        setSaved(JSON.stringify(loaded));
      } else {
        setSaved(JSON.stringify(emptyDraft()));
      }
    });
    return () => {
      live = false;
    };
  }, [me, request, productId]);

  const dirty =
    draft !== null && saved !== "" && JSON.stringify(draft) !== saved;

  // Ask before leaving with unsaved changes.
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const unit = lists?.units.find((u) => u.id === draft?.unit_id);
  const hasOptions = (draft?.options ?? []).some(
    (o) => o.name.trim() && o.values.length,
  );

  function patch(change: Partial<Draft>) {
    setDraft((d) => (d ? { ...d, ...change } : d));
  }

  function patchVariant(key: string, change: Partial<DraftVariant>) {
    setDraft((d) =>
      d
        ? {
            ...d,
            variants: d.variants.map((v) =>
              v.key === key ? { ...v, ...change } : v,
            ),
          }
        : d,
    );
  }

  async function pickImage(file: File | undefined) {
    if (!file) return;
    try {
      const [image, thumbnail] = await Promise.all([
        shrinkImage(file, 600),
        shrinkImage(file, 96, 0.8),
      ]);
      patch({ image, thumbnail });
    } catch (problem) {
      feedback.toast((problem as Error).message, "error");
    }
  }

  async function save(another = false) {
    if (!draft) return;
    setError(null);
    if (!draft.name.trim()) {
      setError("Give the item a name.");
      return;
    }
    if (draft.variants.some((v) => v.price.trim() === "")) {
      setError(hasOptions ? "Every variant needs a price." : "Enter a price.");
      return;
    }
    const used = draft.options.filter((o) => o.name.trim() && o.values.length);
    const body = {
      name: draft.name.trim(),
      description: opt(draft.description),
      category_id: draft.category_id || null,
      brand_id: draft.brand_id || null,
      unit_id: draft.unit_id || null,
      image: draft.image,
      thumbnail: draft.thumbnail,
      option_names: used.map((o) => o.name.trim()),
      age_restricted: draft.age_restricted,
      track_stock: draft.track_stock,
      tax_ids:
        draft.tax_mode === "all"
          ? null
          : draft.tax_mode === "none"
            ? []
            : draft.tax_ids,
      all_locations: draft.all_locations,
      branch_ids: draft.all_locations ? [] : draft.branch_ids,
      ...(lists?.suppliers ? { supplier_id: draft.supplier_id || null } : {}),
      is_active: draft.is_active,
      variants: draft.variants.map((v) => ({
        id: v.id,
        option_values: used.length ? v.option_values : [],
        sku: opt(v.sku),
        barcode: opt(v.barcode),
        price: v.price.trim(),
        cost: opt(v.cost),
        volume_ml: opt(v.volume_ml),
        reorder_point: opt(v.reorder_point),
        ...(lists?.suppliers ? { supplier_code: opt(v.supplier_code) } : {}),
        is_active: v.is_active,
        stock:
          !v.id && opt(v.start) && startAt ? { [startAt]: v.start.trim() } : {},
        prices: Object.fromEntries(
          Object.entries(v.prices).filter(([, price]) => price.trim() !== ""),
        ),
      })),
    };
    setBusy(true);
    const result = productId
      ? await request<Product>("PUT", `products/${productId}`, body)
      : await request<Product>("POST", "products", body);
    setBusy(false);
    if (result.error || !result.data) {
      setError(result.error ?? "Couldn't save the item.");
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    feedback.toast(`${body.name} ${productId ? "saved" : "added"}`);
    if (another) {
      const next = emptyDraft();
      setDraft(next);
      setSaved(JSON.stringify(next));
      window.scrollTo({ top: 0 });
      return;
    }
    if (productId) {
      const loaded = fromProduct(result.data);
      setDraft(loaded);
      setSaved(JSON.stringify(loaded));
    } else {
      setSaved(JSON.stringify(draft));
      router.push("/items");
    }
  }

  async function remove() {
    if (!productId || !draft) return;
    const ok = await feedback.confirm({
      title: `Delete ${draft.name}?`,
      message:
        "Its variants, stock counts and stock history are deleted too. To keep the history, archive it instead (turn off Active).",
      confirmLabel: "Delete item",
      danger: true,
    });
    if (!ok) return;
    const { error: problem } = await request("DELETE", `products/${productId}`);
    if (problem) {
      feedback.toast(problem, "error");
      return;
    }
    feedback.toast(`${draft.name} deleted`);
    setSaved(JSON.stringify(draft));
    router.push("/items");
  }

  const title = productId ? draft?.name || "Product" : "Add product";

  return (
    <ShopShell
      shop={shop}
      active="/items"
      title={title}
      subtitle={
        productId
          ? "Details, variants, prices and where it's sold."
          : "A new item for your library."
      }
      breadcrumb={["Products", "All products", productId ? "Edit" : "Add"]}
      actions={
        <Link
          href="/items"
          className="h-10 rounded-xl bg-white px-4 py-2.5 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
        >
          Back to items
        </Link>
      }
    >
      {me && !can(me, "products.view") ? (
        <NoAccess what="items" />
      ) : missing ? (
        <Card>
          <p className="font-semibold text-navy">
            This item doesn&apos;t exist anymore.
          </p>
        </Card>
      ) : !draft || !lists ? (
        <div className="space-y-6">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-48 animate-pulse rounded-2xl bg-white" />
          ))}
        </div>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            save(false);
          }}
          onKeyDown={blockEnterSubmit}
        >
          <fieldset disabled={!canEdit} className="min-w-0 space-y-6">
            {error && (
              <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm font-medium text-rose-600">
                {error}
              </p>
            )}

            <Card title="Details">
              <div className="grid gap-6 lg:grid-cols-[1fr_200px]">
                <div className="space-y-4">
                  <TextInput
                    label="Item name"
                    value={draft.name}
                    onChange={(e) => patch({ name: e.target.value })}
                    required
                    maxLength={200}
                    autoFocus={!productId}
                    placeholder="e.g. Geek Bar Pulse 15000"
                  />
                  <div className="grid gap-4 sm:grid-cols-3">
                    <SelectInput
                      label="Category"
                      value={draft.category_id}
                      onChange={(e) => patch({ category_id: e.target.value })}
                      options={[
                        ["", "None"],
                        ...lists.categories
                          .filter((c) => !c.parent_id)
                          .flatMap((c) => [
                            c,
                            ...lists.categories.filter(
                              (s) => s.parent_id === c.id,
                            ),
                          ])
                          .map(
                            (c) =>
                              [c.id, c.parent_id ? `   ${c.name}` : c.name] as [
                                string,
                                string,
                              ],
                          ),
                      ]}
                    />
                    <SelectInput
                      label="Brand"
                      value={draft.brand_id}
                      onChange={(e) => patch({ brand_id: e.target.value })}
                      options={[
                        ["", "None"],
                        ...lists.brands.map(
                          (b) => [b.id, b.name] as [string, string],
                        ),
                      ]}
                    />
                    {lists.suppliers && (
                      <SelectInput
                        label="Supplier"
                        value={draft.supplier_id}
                        onChange={(e) => patch({ supplier_id: e.target.value })}
                        options={[
                          ["", "None"],
                          ...lists.suppliers
                            .filter(
                              (x) => x.is_active || x.id === draft.supplier_id,
                            )
                            .map((x) => [x.id, x.name] as [string, string]),
                        ]}
                        hint="Reorders go on this supplier's purchase order"
                      />
                    )}
                    {lists.suppliers &&
                      draft.supplier_id &&
                      draft.variants.length === 1 && (
                        <TextInput
                          label="Supplier code"
                          value={draft.variants[0].supplier_code}
                          maxLength={60}
                          onChange={(e) =>
                            patchVariant(draft.variants[0].key, {
                              supplier_code: e.target.value,
                            })
                          }
                          placeholder="Their item number"
                        />
                      )}
                    <SelectInput
                      label="Sold by"
                      value={
                        lists.units.find((u) => u.id === draft.unit_id)
                          ?.abbreviation === "ea"
                          ? ""
                          : draft.unit_id
                      }
                      onChange={(e) => patch({ unit_id: e.target.value })}
                      options={[
                        ["", "Each"],
                        ...lists.units
                          .filter((u) => u.abbreviation !== "ea")
                          .map(
                            (u) =>
                              [u.id, `${u.name} (${u.abbreviation})`] as [
                                string,
                                string,
                              ],
                          ),
                      ]}
                    />
                  </div>
                  <TextArea
                    label="Description (optional)"
                    value={draft.description}
                    onChange={(e) => patch({ description: e.target.value })}
                    maxLength={4000}
                    placeholder="Shown on the online store later; not on receipts."
                  />
                </div>
                <div>
                  <span className="text-xs font-semibold text-muted">
                    Picture
                  </span>
                  <label className="mt-1.5 flex aspect-square cursor-pointer flex-col items-center justify-center overflow-hidden rounded-2xl border-2 border-dashed border-slate-200 bg-slate-50 text-center hover:border-accent">
                    {draft.image ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={draft.image}
                        alt=""
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      <span className="px-4 text-xs text-muted">
                        <Icon name="plus" className="mx-auto mb-1 h-5 w-5" />
                        Add a picture
                      </span>
                    )}
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      className="sr-only"
                      onChange={(e) => pickImage(e.target.files?.[0])}
                    />
                  </label>
                  {draft.image && (
                    <button
                      type="button"
                      onClick={() => patch({ image: null, thumbnail: null })}
                      className="mt-2 text-xs font-semibold text-rose-600 hover:underline"
                    >
                      Remove picture
                    </button>
                  )}
                </div>
              </div>
            </Card>

            <Card
              title="Variations"
              subtitle="Flavor, nicotine strength, size, colour… Each combination becomes a variant with its own price, SKU and stock."
            >
              <OptionsEditor
                options={draft.options}
                library={lists.options}
                onChange={(options) =>
                  setDraft((d) => (d ? rebuild(d, options) : d))
                }
              />
            </Card>

            <Card
              title={
                hasOptions
                  ? `Variants (${draft.variants.length})`
                  : "Price and stock"
              }
              toolbar={
                !productId &&
                draft.track_stock &&
                lists.locations.length > 1 && (
                  <label className="flex items-center gap-2 text-xs font-semibold text-muted">
                    Starting stock at
                    <select
                      value={startAt}
                      onChange={(e) => setStartAt(e.target.value)}
                      className="h-9 rounded-lg border border-slate-200 px-2 text-sm text-navy"
                    >
                      {lists.locations.map((l) => (
                        <option key={l.id} value={l.id}>
                          {l.name}
                        </option>
                      ))}
                    </select>
                  </label>
                )
              }
            >
              {hasOptions ? (
                <VariantTable
                  draft={draft}
                  decimals={Boolean(unit?.allow_decimal)}
                  onChange={patchVariant}
                  onRemove={(key) =>
                    setDraft((d) =>
                      d
                        ? {
                            ...d,
                            variants: d.variants.filter((v) => v.key !== key),
                          }
                        : d,
                    )
                  }
                  onFillDown={(field) =>
                    setDraft((d) =>
                      d
                        ? {
                            ...d,
                            variants: d.variants.map((v) => ({
                              ...v,
                              [field]: d.variants[0][field],
                            })),
                          }
                        : d,
                    )
                  }
                />
              ) : (
                <SingleVariant
                  variant={draft.variants[0]}
                  trackStock={draft.track_stock}
                  decimals={Boolean(unit?.allow_decimal)}
                  canStock={canStock}
                  onChange={(change) =>
                    patchVariant(draft.variants[0].key, change)
                  }
                />
              )}
              {productId && draft.track_stock && (
                <p className="mt-4 text-xs text-muted">
                  To change stock on hand, use{" "}
                  <Link
                    href="/inventory"
                    className="font-semibold text-accent hover:underline"
                  >
                    Inventory → Stock
                  </Link>{" "}
                  (received, recount, damaged…), so every change is kept in the
                  history.
                </p>
              )}
            </Card>

            {lists.priceLists.length > 0 && (
              <Card
                title="Price lists"
                subtitle="Leave empty to sell at the normal price on that list."
              >
                <PriceListTable
                  draft={draft}
                  lists={lists.priceLists}
                  onChange={(key, listId, value) =>
                    setDraft((d) =>
                      d
                        ? {
                            ...d,
                            variants: d.variants.map((v) =>
                              v.key === key
                                ? {
                                    ...v,
                                    prices: { ...v.prices, [listId]: value },
                                  }
                                : v,
                            ),
                          }
                        : d,
                    )
                  }
                />
              </Card>
            )}

            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="Tax">
                <div className="space-y-2">
                  {(
                    [
                      [
                        "all",
                        "Every tax the shop charges",
                        "Usual. New taxes you add later apply too.",
                      ],
                      [
                        "some",
                        "Only some taxes",
                        "E.g. sales tax but not the excise tax.",
                      ],
                      ["none", "Not taxed", "E.g. gift cards."],
                    ] as const
                  ).map(([mode, label, hint]) => (
                    <label
                      key={mode}
                      className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 ${
                        draft.tax_mode === mode
                          ? "border-accent bg-accent/5"
                          : "border-slate-200"
                      }`}
                    >
                      <input
                        type="radio"
                        name="tax_mode"
                        checked={draft.tax_mode === mode}
                        onChange={() => patch({ tax_mode: mode })}
                        className="mt-0.5 h-4 w-4 accent-accent"
                      />
                      <span>
                        <span className="block text-sm font-semibold text-navy">
                          {label}
                        </span>
                        <span className="block text-xs text-muted">{hint}</span>
                      </span>
                    </label>
                  ))}
                  {draft.tax_mode === "some" && (
                    <Chips
                      items={lists.taxes.map((t) => [t.id, t.name])}
                      picked={draft.tax_ids}
                      onChange={(tax_ids) => patch({ tax_ids })}
                      empty={
                        <>
                          No taxes yet.{" "}
                          <Link
                            href="/settings/taxes"
                            className="font-semibold text-accent"
                          >
                            Add taxes
                          </Link>
                        </>
                      }
                    />
                  )}
                </div>
              </Card>

              <Card title="Settings">
                <div className="divide-y divide-slate-100">
                  <Toggle
                    label="Age restricted (21+)"
                    description="The POS asks for an ID check before selling it."
                    checked={draft.age_restricted}
                    onChange={(age_restricted) => patch({ age_restricted })}
                    disabled={!canEdit}
                  />
                  <Toggle
                    label="Track stock"
                    description="Count stock on hand and warn when it runs low. Off for services."
                    checked={draft.track_stock}
                    onChange={(track_stock) => patch({ track_stock })}
                    disabled={!canEdit}
                  />
                  <Toggle
                    label="Sold at every location"
                    description="Also locations you add later."
                    checked={draft.all_locations}
                    onChange={(all_locations) => patch({ all_locations })}
                    disabled={!canEdit}
                  />
                  {!draft.all_locations && (
                    <div className="py-3">
                      <Chips
                        items={lists.locations.map((l) => [l.id, l.name])}
                        picked={draft.branch_ids}
                        onChange={(branch_ids) => patch({ branch_ids })}
                        empty="No locations."
                      />
                    </div>
                  )}
                  {productId && (
                    <Toggle
                      label="Active"
                      description="Off = archived: hidden from the POS and lists, history kept."
                      checked={draft.is_active}
                      onChange={(is_active) => patch({ is_active })}
                      disabled={!canEdit}
                    />
                  )}
                </div>
              </Card>
            </div>

            {canEdit && (
              <div className="sticky bottom-4 z-20 flex flex-wrap items-center justify-between gap-3 theme-dark rounded-2xl bg-raised px-5 py-3 ring-1 ring-slate-200 shadow-2xl">
                <div className="flex items-center gap-3">
                  <Thumb
                    src={draft.thumbnail}
                    name={draft.name || "New"}
                    size="h-9 w-9"
                  />
                  <p className="text-sm font-semibold">
                    {dirty
                      ? "Unsaved changes"
                      : productId
                        ? "All changes saved"
                        : "New item"}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {productId && canDelete && (
                    <button
                      type="button"
                      onClick={remove}
                      className="h-9 rounded-xl px-4 text-sm font-semibold text-rose-600 ring-1 ring-slate-300 hover:bg-slate-50"
                    >
                      Delete
                    </button>
                  )}
                  {!productId && (
                    <button
                      type="button"
                      onClick={(event) => {
                        // Same browser checks as Save before saving.
                        if (event.currentTarget.form?.reportValidity())
                          save(true);
                      }}
                      disabled={busy}
                      className="h-9 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-300 hover:bg-slate-50 disabled:opacity-50"
                    >
                      Save and add another
                    </button>
                  )}
                  <button
                    type="submit"
                    disabled={busy || (!!productId && !dirty)}
                    className="h-9 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
                  >
                    {busy ? "Saving…" : productId ? "Save" : "Add product"}
                  </button>
                </div>
              </div>
            )}
          </fieldset>
        </form>
      )}
    </ShopShell>
  );
}

function Chips({
  items,
  picked,
  onChange,
  empty,
}: {
  items: [string, string][];
  picked: string[];
  onChange: (ids: string[]) => void;
  empty: ReactNode;
}) {
  if (!items.length) return <p className="text-xs text-muted">{empty}</p>;
  return (
    <div className="flex flex-wrap gap-2">
      {items.map(([id, name]) => {
        const on = picked.includes(id);
        return (
          <button
            key={id}
            type="button"
            aria-pressed={on}
            onClick={() =>
              onChange(on ? picked.filter((x) => x !== id) : [...picked, id])
            }
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ${
              on
                ? "bg-accent text-white ring-accent"
                : "text-navy ring-slate-200 hover:bg-slate-50"
            }`}
          >
            {name}
          </button>
        );
      })}
    </div>
  );
}

function OptionsEditor({
  options,
  library,
  onChange,
}: {
  options: Draft["options"];
  library: ItemOption[];
  onChange: (options: Draft["options"]) => void;
}) {
  const [typing, setTyping] = useState<Record<number, string>>({});

  function addValues(index: number, text: string) {
    const fresh = text
      .split(",")
      .map((v) => v.trim())
      .filter(Boolean);
    if (!fresh.length) return;
    const current = options[index].values;
    const lower = new Set(current.map((v) => v.toLowerCase()));
    const values = [
      ...current,
      ...fresh.filter((v) => !lower.has(v.toLowerCase())),
    ];
    onChange(options.map((o, i) => (i === index ? { ...o, values } : o)));
    setTyping((t) => ({ ...t, [index]: "" }));
  }

  function setName(index: number, name: string) {
    const known = library.find(
      (o) => o.name.toLowerCase() === name.trim().toLowerCase(),
    );
    onChange(
      options.map((o, i) =>
        i === index
          ? {
              name,
              values: o.values.length || !known ? o.values : known.values,
            }
          : o,
      ),
    );
  }

  return (
    <div className="space-y-4">
      {options.length === 0 && (
        <p className="text-sm text-muted">
          This item has no options: one price, one SKU, one stock count.
        </p>
      )}
      <datalist id="option-names">
        {library.map((o) => (
          <option key={o.id} value={o.name} />
        ))}
      </datalist>
      {options.map((option, index) => {
        const suggestions =
          library
            .find(
              (o) => o.name.toLowerCase() === option.name.trim().toLowerCase(),
            )
            ?.values.filter(
              (v) =>
                !option.values.some((x) => x.toLowerCase() === v.toLowerCase()),
            ) ?? [];
        return (
          <div key={index} className="rounded-xl border border-slate-200 p-4">
            <div className="flex items-end gap-3">
              <TextInput
                label={`Option ${index + 1}`}
                list="option-names"
                value={option.name}
                onChange={(e) => setName(index, e.target.value)}
                placeholder={
                  ["e.g. Flavor", "e.g. Nicotine", "e.g. Size"][index]
                }
                maxLength={40}
                className="w-56"
              />
              <label className="block flex-1">
                <span className="text-xs font-semibold text-muted">Values</span>
                <input
                  value={typing[index] ?? ""}
                  onChange={(e) =>
                    setTyping((t) => ({ ...t, [index]: e.target.value }))
                  }
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === ",") {
                      e.preventDefault();
                      addValues(index, typing[index] ?? "");
                    }
                  }}
                  onBlur={() => addValues(index, typing[index] ?? "")}
                  placeholder="Type a value and press Enter"
                  className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
                />
              </label>
              <button
                type="button"
                onClick={() => onChange(options.filter((_, i) => i !== index))}
                aria-label={`Remove option ${index + 1}`}
                className="mb-1 rounded-lg p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
              >
                <Icon name="trash" className="h-4 w-4" />
              </button>
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {option.values.map((value) => (
                <span
                  key={value}
                  className="inline-flex items-center gap-1 rounded-full bg-accent/10 py-1 pl-3 pr-1.5 text-xs font-semibold text-navy"
                >
                  {value}
                  <button
                    type="button"
                    aria-label={`Remove ${value}`}
                    onClick={() =>
                      onChange(
                        options.map((o, i) =>
                          i === index
                            ? {
                                ...o,
                                values: o.values.filter((v) => v !== value),
                              }
                            : o,
                        ),
                      )
                    }
                    className="rounded-full px-1 text-slate-400 hover:text-rose-600"
                  >
                    ×
                  </button>
                </span>
              ))}
              {suggestions.slice(0, 20).map((value) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => addValues(index, value)}
                  className="rounded-full px-3 py-1 text-xs font-semibold text-muted ring-1 ring-dashed ring-slate-300 hover:text-navy"
                >
                  + {value}
                </button>
              ))}
            </div>
          </div>
        );
      })}
      {options.length < 3 && (
        <button
          type="button"
          onClick={() => onChange([...options, { name: "", values: [] }])}
          className="inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold text-accent ring-1 ring-accent/30 hover:bg-accent/5"
        >
          <Icon name="plus" className="h-4 w-4" />
          Add option
        </button>
      )}
    </div>
  );
}

const CELL =
  "h-9 w-full rounded-lg border border-slate-200 bg-white px-2 text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/10";

function stockTotal(stock: Record<string, string>): number {
  return Object.values(stock).reduce((sum, q) => sum + Number(q), 0);
}

function VariantTable({
  draft,
  decimals,
  onChange,
  onRemove,
  onFillDown,
}: {
  draft: Draft;
  decimals: boolean;
  onChange: (key: string, change: Partial<DraftVariant>) => void;
  onRemove: (key: string) => void;
  onFillDown: (field: "price" | "cost" | "reorder_point" | "volume_ml") => void;
}) {
  const fill = (field: "price" | "cost" | "reorder_point" | "volume_ml") =>
    draft.variants.length > 1 && (
      <button
        type="button"
        onClick={() => onFillDown(field)}
        title="Copy the first row to every variant"
        className="ml-1 text-[10px] font-semibold normal-case text-accent hover:underline"
      >
        copy down
      </button>
    );
  return (
    <div className="-mx-6 overflow-x-auto">
      <table className="w-full min-w-[960px] text-left text-sm">
        <thead className="border-y border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
          <tr>
            <th className="px-6 py-2.5">Variant</th>
            <th className="w-28 px-2 py-2.5">Price {fill("price")}</th>
            <th className="w-28 px-2 py-2.5">Cost {fill("cost")}</th>
            <th className="w-32 px-2 py-2.5">SKU</th>
            {draft.supplier_id && (
              <th className="w-32 px-2 py-2.5">Supplier code</th>
            )}
            <th className="w-44 px-2 py-2.5">Barcode</th>
            <th className="w-24 px-2 py-2.5">Low at {fill("reorder_point")}</th>
            <th className="w-20 px-2 py-2.5">ml {fill("volume_ml")}</th>
            {draft.track_stock && <th className="w-24 px-2 py-2.5">Stock</th>}
            <th className="w-12 px-4 py-2.5" />
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {draft.variants.map((v) => (
            <tr key={v.key} className={v.is_active ? "" : "opacity-50"}>
              <td className="px-6 py-2 font-semibold text-navy">
                {v.option_values.join(" / ")}
              </td>
              <td className="px-2 py-2">
                <MoneyInput
                  value={v.price}
                  onChange={(price) => onChange(v.key, { price })}
                  label="Price"
                  required
                />
              </td>
              <td className="px-2 py-2">
                <MoneyInput
                  value={v.cost}
                  onChange={(cost) => onChange(v.key, { cost })}
                  label="Cost"
                />
              </td>
              <td className="px-2 py-2">
                <input
                  aria-label="SKU"
                  pattern="[A-Za-z0-9._\/\-]+"
                  title="Letters, numbers, dot, dash, slash or underscore only"
                  value={v.sku}
                  maxLength={40}
                  onChange={(e) => onChange(v.key, { sku: e.target.value })}
                  className={CELL}
                />
              </td>
              {draft.supplier_id && (
                <td className="px-2 py-2">
                  <input
                    aria-label="Supplier code"
                    value={v.supplier_code}
                    maxLength={60}
                    onChange={(e) =>
                      onChange(v.key, { supplier_code: e.target.value })
                    }
                    className={CELL}
                  />
                </td>
              )}
              <td className="px-2 py-2">
                <div className="flex gap-1">
                  <input
                    aria-label="Barcode"
                    pattern="[A-Za-z0-9._\/\-]+"
                    title="Letters, numbers, dot, dash, slash or underscore only"
                    value={v.barcode}
                    maxLength={40}
                    onChange={(e) =>
                      onChange(v.key, { barcode: e.target.value })
                    }
                    className={CELL}
                  />
                  {!v.barcode && (
                    <button
                      type="button"
                      title="Make a barcode for in-store labels"
                      onClick={() =>
                        onChange(v.key, { barcode: makeBarcode() })
                      }
                      className="shrink-0 rounded-lg px-2 text-xs font-semibold text-accent ring-1 ring-slate-200 hover:bg-slate-50"
                    >
                      New
                    </button>
                  )}
                </div>
              </td>
              <td className="px-2 py-2">
                <input
                  aria-label="Low stock at"
                  max="10000000"
                  type="number"
                  min="0"
                  step={decimals ? "0.001" : "1"}
                  value={v.reorder_point}
                  onChange={(e) =>
                    onChange(v.key, { reorder_point: e.target.value })
                  }
                  className={CELL}
                />
              </td>
              <td className="px-2 py-2">
                <input
                  aria-label="E-liquid ml"
                  max="10000"
                  type="number"
                  min="0.01"
                  step="0.01"
                  value={v.volume_ml}
                  onChange={(e) =>
                    onChange(v.key, { volume_ml: e.target.value })
                  }
                  className={CELL}
                />
              </td>
              {draft.track_stock && (
                <td className="px-2 py-2 tabular-nums">
                  {v.id ? (
                    <span className="text-muted">
                      {qty(stockTotal(v.stock))}
                    </span>
                  ) : (
                    <input
                      aria-label="Starting stock"
                      max="10000000"
                      type="number"
                      min="0"
                      step={decimals ? "0.001" : "1"}
                      value={v.start}
                      placeholder="0"
                      onChange={(e) =>
                        onChange(v.key, { start: e.target.value })
                      }
                      className={CELL}
                    />
                  )}
                </td>
              )}
              <td className="px-4 py-2 text-right">
                <button
                  type="button"
                  aria-label={`Remove ${v.option_values.join(" / ")}`}
                  title="Remove this variant"
                  disabled={draft.variants.length === 1}
                  onClick={() => onRemove(v.key)}
                  className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-30"
                >
                  <Icon name="trash" className="h-4 w-4" />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function MoneyInput({
  value,
  onChange,
  label,
  big = false,
  required = false,
}: {
  value: string;
  onChange: (value: string) => void;
  label: string;
  big?: boolean;
  required?: boolean;
}) {
  return (
    <div className="relative">
      <span
        className={`pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400 ${big ? "text-sm" : "text-xs"}`}
      >
        $
      </span>
      <input
        aria-label={label}
        type="number"
        inputMode="decimal"
        min="0"
        max="1000000"
        step="0.01"
        required={required}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="0.00"
        className={big ? `${FIELD_BIG} pl-6` : `${CELL} pl-5`}
      />
    </div>
  );
}

const FIELD_BIG =
  "mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";

function SingleVariant({
  variant,
  trackStock,
  decimals,
  canStock,
  onChange,
}: {
  variant: DraftVariant;
  trackStock: boolean;
  decimals: boolean;
  canStock: boolean;
  onChange: (change: Partial<DraftVariant>) => void;
}) {
  const margin = useMemo(() => {
    const price = Number(variant.price);
    const cost = Number(variant.cost);
    if (!variant.price || !variant.cost || price <= 0) return null;
    return Math.round(((price - cost) / price) * 100);
  }, [variant.price, variant.cost]);

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <label className="block">
        <span className="text-xs font-semibold text-muted">Price</span>
        <MoneyInput
          big
          value={variant.price}
          onChange={(price) => onChange({ price })}
          label="Price"
          required
        />
      </label>
      <label className="block">
        <span className="text-xs font-semibold text-muted">
          Cost{" "}
          {margin !== null && (
            <span className="font-normal">· {margin}% margin</span>
          )}
        </span>
        <MoneyInput
          big
          value={variant.cost}
          onChange={(cost) => onChange({ cost })}
          label="Cost"
        />
      </label>
      <TextInput
        label="SKU"
        pattern="[A-Za-z0-9._\/\-]+"
        title="Letters, numbers, dot, dash, slash or underscore only"
        value={variant.sku}
        maxLength={40}
        onChange={(e) => onChange({ sku: e.target.value })}
        placeholder="Your own code"
      />
      <label className="block">
        <span className="text-xs font-semibold text-muted">
          Barcode (UPC / EAN)
        </span>
        <div className="flex gap-2">
          <input
            aria-label="Barcode"
            pattern="[A-Za-z0-9._\/\-]+"
            title="Letters, numbers, dot, dash, slash or underscore only"
            value={variant.barcode}
            maxLength={40}
            onChange={(e) => onChange({ barcode: e.target.value })}
            placeholder="Scan the box"
            className={FIELD_BIG}
          />
          {!variant.barcode && (
            <button
              type="button"
              onClick={() => onChange({ barcode: makeBarcode() })}
              title="Make a barcode for in-store labels"
              className="mt-1.5 h-11 shrink-0 rounded-xl px-3 text-xs font-semibold text-accent ring-1 ring-slate-200 hover:bg-slate-50"
            >
              New
            </button>
          )}
        </div>
      </label>
      {trackStock && (
        <>
          {variant.id ? (
            <div>
              <span className="text-xs font-semibold text-muted">In stock</span>
              <p className="mt-1.5 flex h-11 items-center text-lg font-bold text-navy tabular-nums">
                {qty(stockTotal(variant.stock))}
                {canStock && (
                  <Link
                    href="/inventory"
                    className="ml-3 text-xs font-semibold text-accent hover:underline"
                  >
                    Adjust
                  </Link>
                )}
              </p>
            </div>
          ) : (
            <TextInput
              label="Starting stock"
              max="10000000"
              type="number"
              min="0"
              step={decimals ? "0.001" : "1"}
              value={variant.start}
              onChange={(e) => onChange({ start: e.target.value })}
              placeholder="0"
            />
          )}
          <TextInput
            label="Low stock alert at"
            max="10000000"
            type="number"
            min="0"
            step={decimals ? "0.001" : "1"}
            value={variant.reorder_point}
            onChange={(e) => onChange({ reorder_point: e.target.value })}
            placeholder="e.g. 5"
            hint="Per location"
          />
        </>
      )}
      <TextInput
        label="E-liquid (ml)"
        max="10000"
        type="number"
        min="0.01"
        step="0.01"
        value={variant.volume_ml}
        onChange={(e) => onChange({ volume_ml: e.target.value })}
        placeholder="e.g. 30"
        hint="For per-ml excise tax"
      />
    </div>
  );
}

function PriceListTable({
  draft,
  lists,
  onChange,
}: {
  draft: Draft;
  lists: PriceList[];
  onChange: (key: string, listId: string, value: string) => void;
}) {
  return (
    <div className="-mx-6 overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-y border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
          <tr>
            <th className="px-6 py-2.5">Variant</th>
            <th className="px-2 py-2.5">Normal price</th>
            {lists.map((l) => (
              <th key={l.id} className="w-36 px-2 py-2.5">
                {l.name}
                {!l.is_active && (
                  <span className="font-normal normal-case"> (off)</span>
                )}
                {l.locations?.length > 0 && (
                  <span className="block font-normal normal-case text-muted">
                    at {l.locations.join(", ")}
                  </span>
                )}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {draft.variants.map((v) => (
            <tr key={v.key}>
              <td className="px-6 py-2 font-semibold text-navy">
                {v.option_values.join(" / ") || draft.name || "This item"}
              </td>
              <td className="px-2 py-2 tabular-nums text-muted">
                {v.price ? `$${v.price}` : "—"}
              </td>
              {lists.map((l) => (
                <td key={l.id} className="px-2 py-2">
                  <MoneyInput
                    value={v.prices[l.id] ?? ""}
                    onChange={(value) => onChange(v.key, l.id, value)}
                    label={`${l.name} price`}
                  />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
