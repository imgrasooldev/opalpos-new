"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SelectInput, TextArea, TextInput } from "@/components/form-bits";
import { blockEnterSubmit } from "@/components/form-validation";
import { Icon } from "@/components/icons";
import { Thumb } from "@/components/item-bits";
import { NoAccess } from "@/components/no-access";
import {
  draftPacks,
  newPack,
  PackEditor,
  packProblem,
  packsToSave,
  type DraftPack,
} from "@/components/pack-editor";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import {
  isPiece,
  makeBarcode,
  qty,
  shrinkImage,
  type Brand,
  type Category,
  type ItemLabel,
  type ItemOption,
  type Location,
  type ModifierGroup,
  type PriceList,
  type PriceType,
  type Product,
  type Tax,
  type Unit,
} from "@/lib/catalog";
import type { Supplier } from "@/lib/stock-docs";

type Shelf = [rack: string, row: string, position: string];

/** Kept as one text, e.g. "A2 / 1 / 3"; what is skipped in the middle is a dash. */
function shelfText(shelf: Shelf): string {
  const parts = shelf.map((x) => x.trim());
  while (parts.length && !parts[parts.length - 1]) parts.pop();
  return parts.map((x) => x || "-").join(" / ");
}

function readShelf(text: string): Shelf {
  const [rack = "", row = "", ...rest] = text
    .split(" / ")
    .map((x) => (x === "-" ? "" : x));
  return [rack, row, rest.join(" / ")];
}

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
  available: boolean;
  age_restricted: boolean;
  image: string | null;
  thumbnail: string | null;
  /** The picture was changed here, so it has to be sent. */
  image_new: boolean;
  /** How many there are at the start, per location: only for a new variant. */
  start: Record<string, string>;
  /** On hand per location, for an existing variant (read only here). */
  stock: Record<string, string>;
  prices: Record<string, string>;
  packs: DraftPack[];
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
  alternate_name: string;
  color: string;
  price_type: PriceType;
  show_on_pos: boolean;
  is_revenue: boolean;
  minimum_age: string;
  auto_availability: boolean;
  more_category_ids: string[];
  label_ids: string[];
  modifier_group_ids: string[];
  /** Rack, row and position at each location. */
  shelves: Record<string, Shelf>;
  shelves_differ: boolean;
  shelf_new: boolean;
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
    available: true,
    age_restricted: false,
    image: null,
    thumbnail: null,
    image_new: false,
    start: {},
    stock: {},
    prices: {},
    packs: [],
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
    alternate_name: "",
    color: "",
    price_type: "fixed",
    show_on_pos: true,
    is_revenue: true,
    minimum_age: "",
    auto_availability: false,
    more_category_ids: [],
    label_ids: [],
    modifier_group_ids: [],
    shelves: {},
    shelves_differ: false,
    shelf_new: false,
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
    alternate_name: p.alternate_name ?? "",
    color: p.color ?? "",
    price_type: p.price_type ?? "fixed",
    show_on_pos: p.show_on_pos ?? true,
    is_revenue: p.is_revenue ?? true,
    minimum_age: p.minimum_age ? String(p.minimum_age) : "",
    auto_availability: p.auto_availability ?? false,
    more_category_ids: p.more_category_ids ?? [],
    label_ids: p.label_ids ?? [],
    modifier_group_ids: p.modifier_group_ids ?? [],
    shelves: Object.fromEntries(
      p.variants.flatMap((v) =>
        Object.entries(v.shelves ?? {}).map(([k, x]) => [k, readShelf(x)]),
      ),
    ),
    shelves_differ:
      new Set(
        p.variants.map((v) =>
          JSON.stringify(Object.entries(v.shelves ?? {}).sort()),
        ),
      ).size > 1,
    shelf_new: false,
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
      available: v.available ?? true,
      age_restricted: v.age_restricted ?? false,
      image: v.image ?? null,
      thumbnail: v.thumbnail ?? null,
      image_new: false,
      start: {},
      stock: v.stock,
      prices: Object.fromEntries(
        Object.entries(v.prices).map(([k, x]) => [k, num(x)]),
      ),
      packs: draftPacks(v.packs),
    })),
  };
}

/** A new product like this one. Codes belong to one product, so they stay empty. */
function copyOf(p: Product): Draft {
  const draft = fromProduct(p);
  return {
    ...draft,
    name: `${p.name.slice(0, 140)} (copy)`,
    shelves: draft.shelves_differ ? {} : draft.shelves,
    shelves_differ: false,
    variants: draft.variants.map((v) => ({
      ...v,
      id: null,
      sku: "",
      barcode: "",
      supplier_code: "",
      image_new: v.image !== null,
      stock: {},
      packs: v.packs
        .filter((pack) => pack.kind === "pack")
        .map((pack) => ({ ...pack, barcode: "" })),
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
  const variants = combos(used).map((values) => {
    const found = old.get(values.join("\u0000").toLowerCase());
    if (found) return { ...found, option_values: values };
    return similar(draft, values);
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

/** How many of the variations ask for an ID, by the product's switch or their own tick. */
function ageChecked(draft: Draft): number {
  return draft.variants.filter((v) => draft.age_restricted || v.age_restricted)
    .length;
}

/** The product's switch: every variation follows it. */
function ageForAll(draft: Draft, on: boolean): Draft {
  return {
    ...draft,
    age_restricted: on,
    variants: draft.variants.map((v) => ({ ...v, age_restricted: on })),
  };
}

/** One variation's tick: the others stay as they are, also when the product's switch was on. */
function ageForOne(draft: Draft, key: string, on: boolean): Draft {
  return {
    ...draft,
    age_restricted: false,
    variants: draft.variants.map((v) => ({
      ...v,
      age_restricted:
        v.key === key ? on : draft.age_restricted || v.age_restricted,
    })),
  };
}

/** A new row like the first one: usually the same prices. */
function similar(draft: Draft, values: string[]): DraftVariant {
  const first = draft.variants[0];
  return {
    ...blankVariant(values),
    price: first?.price ?? "",
    cost: first?.cost ?? "",
    volume_ml: first?.volume_ml ?? "",
    reorder_point: first?.reorder_point ?? "",
    age_restricted: first?.age_restricted ?? false,
    // The same cartons, each with a barcode of its own.
    packs: (first?.packs ?? [])
      .filter((p) => p.kind === "pack")
      .map((p) => newPack({ name: p.name, units: p.units })),
  };
}

/** Rows changed in the table; with one option its values follow them. */
function withRows(draft: Draft, variants: DraftVariant[]): Draft {
  if (draft.options.length !== 1) return { ...draft, variants };
  const values = variants.map((v) => v.option_values[0]);
  return { ...draft, variants, options: [{ ...draft.options[0], values }] };
}

/** "Mango, Mint, Grape" typed in one row: a row for each. */
function splitRow(draft: Draft, key: string): Draft {
  const row = draft.variants.find((v) => v.key === key);
  const text = row?.option_values[0] ?? "";
  if (!text.includes(",")) return draft;
  const taken = new Set(
    draft.variants
      .filter((v) => v.key !== key)
      .map((v) => v.option_values[0].trim().toLowerCase()),
  );
  const names: string[] = [];
  for (const name of text.split(",").map((x) => x.trim().slice(0, 40))) {
    if (!name || taken.has(name.toLowerCase())) continue;
    taken.add(name.toLowerCase());
    names.push(name);
  }
  return withRows(
    draft,
    draft.variants.flatMap((v) =>
      v.key !== key
        ? [v]
        : names.length
          ? [
              { ...v, option_values: [names[0]] },
              ...names.slice(1).map((name) => similar(draft, [name])),
            ]
          : [{ ...v, option_values: [""] }],
    ),
  );
}

/** The Save buttons in the title bar belong to this form. */
const FORM = "item-form";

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
  const [topButtons, setTopButtons] = useState<HTMLElement | null>(null);
  const [topSeen, setTopSeen] = useState(true);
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
    modifierGroups: ModifierGroup[];
    labels: ItemLabel[];
    suppliers: Supplier[] | null; // null = can't see suppliers
  } | null>(null);
  const [tab, setTab] = useState<string | null>(null);
  /** Cartons of each variation, one by one. */
  const [packsOpen, setPacksOpen] = useState(false);
  const [startAt, setStartAt] = useState("");
  const canEdit = can(me, productId ? "products.edit" : "products.add");
  const canDelete = can(me, "products.delete");
  const canStock = can(me, "inventory.adjust");

  useEffect(() => {
    if (!me || !can(me, "products.view")) return;
    let live = true;
    // Adding: "?copy=" starts from another product, "?barcode=" from a scan that found nothing.
    const start = new URLSearchParams(productId ? "" : window.location.search);
    const from = productId ?? start.get("copy");
    Promise.all([
      request<Category[]>("GET", "categories"),
      request<Brand[]>("GET", "brands"),
      request<Unit[]>("GET", "units"),
      request<ItemOption[]>("GET", "item-options"),
      request<PriceList[]>("GET", "price-lists"),
      request<Tax[]>("GET", "taxes"),
      request<Location[]>("GET", "branches"),
      request<ModifierGroup[]>("GET", "modifier-groups"),
      request<ItemLabel[]>("GET", "labels"),
      can(me, "purchases.view")
        ? request<Supplier[]>("GET", "suppliers")
        : Promise.resolve(null),
      from
        ? request<Product>("GET", `products/${encodeURIComponent(from)}`)
        : Promise.resolve(null),
    ]).then(([c, b, u, o, pl, t, l, mg, lb, sup, p]) => {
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
        modifierGroups: mg.data ?? [],
        labels: lb.data ?? [],
        suppliers: sup ? (sup.data ?? []) : null,
      });
      if (p && !p.data) {
        setMissing(true);
        return;
      }
      if (p?.data && !productId) {
        setSaved(JSON.stringify(emptyDraft()));
        setDraft(copyOf(p.data));
      } else if (p?.data) {
        const loaded = fromProduct(p.data);
        setDraft(loaded);
        setSaved(JSON.stringify(loaded));
      } else {
        setSaved(JSON.stringify(emptyDraft()));
        const code = start.get("barcode");
        if (code)
          setDraft((d) =>
            d
              ? {
                  ...d,
                  variants: d.variants.map((v, i) =>
                    i ? v : { ...v, barcode: code.slice(0, 40) },
                  ),
                }
              : d,
          );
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

  const aged = draft ? ageChecked(draft) : 0;
  const variableItem = (draft?.options.length ?? 0) > 0;
  // Where it is sold; a quantity box for each, or for the picked one when there are many.
  const places = (lists?.locations ?? []).filter(
    (l) => draft?.all_locations || draft?.branch_ids.includes(l.id),
  );
  const quantityAt =
    places.length <= 3
      ? places
      : [places.find((l) => l.id === startAt) ?? places[0]];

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

  /** A picture of one variation: small, there can be a hundred of them. */
  async function pickVariantImage(key: string, file: File | null) {
    if (!file) {
      patchVariant(key, { image: null, thumbnail: null, image_new: true });
      return;
    }
    try {
      const [image, thumbnail] = await Promise.all([
        shrinkImage(file, 320, 0.8),
        shrinkImage(file, 96, 0.8),
      ]);
      patchVariant(key, { image, thumbnail, image_new: true });
    } catch (problem) {
      feedback.toast((problem as Error).message, "error");
    }
  }

  async function changeType(type: string) {
    if (!draft) return;
    if (type === "variable") {
      setDraft({
        ...draft,
        options: [{ name: "Flavor", values: [""] }],
        variants: [{ ...draft.variants[0], option_values: [""] }],
      });
      return;
    }
    if (
      draft.variants.filter((v) => v.id).length > 1 &&
      !(await feedback.confirm({
        title: "Make it a single product?",
        message:
          "Only the first variation stays. The others go when you save, with their stock counts and history.",
        confirmLabel: "Make it single",
        danger: true,
      }))
    ) {
      return;
    }
    setDraft((d) => (d ? rebuild(d, []) : d));
  }

  /** A new category or brand, without leaving the page. */
  async function addTo(
    path: "categories" | "brands",
    name: string,
  ): Promise<string | null> {
    const { data, error: problem } = await request<Category & Brand>(
      "POST",
      path,
      { name },
    );
    if (!data) return problem ?? "Couldn't add it.";
    setLists((l) => (l ? { ...l, [path]: [...l[path], data] } : l));
    patch(path === "brands" ? { brand_id: data.id } : { category_id: data.id });
    return null;
  }

  async function save(another = false) {
    if (!draft) return;
    setError(null);
    if (!draft.name.trim()) {
      setError("Give the item a name.");
      return;
    }
    if (variableItem && !hasOptions) {
      setError("Add a variation, or set Product type to Single.");
      return;
    }
    if (!draft.all_locations && !draft.branch_ids.length) {
      setError(
        "Pick at least one location under Sold at, or turn on Sold at every location.",
      );
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    if (
      hasOptions &&
      draft.variants.some((v) => v.option_values.some((x) => !x.trim()))
    ) {
      setError("Every variation needs a name, e.g. Mango.");
      return;
    }
    if (
      draft.variants.some((v) => v.option_values.some((x) => x.length > 40))
    ) {
      setError("Keep each variation's name to 40 letters.");
      return;
    }
    const variable = draft.price_type === "variable";
    if (!variable && draft.variants.some((v) => v.price.trim() === "")) {
      setError(
        hasOptions ? "Every variation needs a price." : "Enter a price.",
      );
      return;
    }
    if (draft.price_type === "per_unit" && !unit?.allow_decimal) {
      setError("Pick the unit it is measured in under Sold by, e.g. Gram.");
      return;
    }
    const used = draft.options.filter((o) => o.name.trim() && o.values.length);
    const problem = draft.variants
      .map((v) => packProblem(v.packs))
      .find(Boolean);
    if (problem) {
      setPacksOpen(true);
      setError(problem);
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    // All of them = the product itself, so one added later is checked too.
    const everyAge = ageChecked(draft) === draft.variants.length;
    const body = {
      name: draft.name.trim(),
      description: opt(draft.description),
      category_id: draft.category_id || null,
      brand_id: draft.brand_id || null,
      unit_id: draft.unit_id || null,
      image: draft.image,
      thumbnail: draft.thumbnail,
      option_names: used.map((o) => o.name.trim()),
      age_restricted: everyAge,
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
      alternate_name: opt(draft.alternate_name),
      color: draft.color || null,
      price_type: draft.price_type,
      show_on_pos: draft.show_on_pos,
      is_revenue: draft.is_revenue,
      minimum_age: draft.minimum_age ? Number(draft.minimum_age) : null,
      auto_availability: draft.auto_availability,
      more_category_ids: draft.more_category_ids.filter(
        (id) => id !== draft.category_id,
      ),
      label_ids: draft.label_ids,
      modifier_group_ids: draft.modifier_group_ids,
      variants: draft.variants.map((v) => ({
        id: v.id,
        option_values: used.length ? v.option_values.map((x) => x.trim()) : [],
        sku: opt(v.sku),
        barcode: opt(v.barcode),
        price: v.price.trim() || "0",
        cost: opt(v.cost),
        volume_ml: opt(v.volume_ml),
        reorder_point: opt(v.reorder_point),
        ...(lists?.suppliers ? { supplier_code: opt(v.supplier_code) } : {}),
        is_active: v.is_active,
        available: v.available,
        age_restricted: !everyAge && v.age_restricted,
        packs: packsToSave(v.packs),
        ...(v.image_new ? { image: v.image, thumbnail: v.thumbnail } : {}),
        ...(draft.shelf_new || !v.id
          ? {
              shelves: Object.fromEntries(
                Object.entries(draft.shelves).map(([at, shelf]) => [
                  at,
                  shelfText(shelf),
                ]),
              ),
            }
          : {}),
        stock:
          v.id || !draft.track_stock
            ? {}
            : Object.fromEntries(
                Object.entries(v.start).filter(
                  ([at, quantity]) =>
                    quantity.trim() !== "" && places.some((l) => l.id === at),
                ),
              ),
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

  // The bottom bar shows only once the buttons at the top are out of sight.
  useEffect(() => {
    if (!topButtons) return;
    const watch = new IntersectionObserver(
      ([entry]) => setTopSeen(entry.isIntersecting),
      { rootMargin: "-72px 0px 0px 0px" }, // under the page's own bar
    );
    watch.observe(topButtons);
    return () => watch.disconnect();
  }, [topButtons]);

  const title = productId ? draft?.name || "Product" : "Add product";

  /** Open it (or close it again) and bring it into view. */
  function openTab(key: string) {
    setTab(tab === key ? null : key);
    requestAnimationFrame(() =>
      document
        .getElementById("more-details")
        ?.scrollIntoView({ block: "nearest", behavior: "smooth" }),
    );
  }

  /** Key, name, and whether something is filled in there. */
  const tabs: [string, string, boolean][] =
    draft && lists
      ? [
          ...(lists.priceLists.length
            ? [
                [
                  "prices",
                  "Price lists",
                  draft.variants.some((v) =>
                    Object.values(v.prices).some(Boolean),
                  ),
                ] as [string, string, boolean],
              ]
            : []),
          [
            "groups",
            "Modifiers & labels",
            draft.modifier_group_ids.length +
              draft.more_category_ids.length +
              draft.label_ids.length >
              0,
          ],
          ["description", "Description", draft.description !== ""],
        ]
      : [];

  const packEditor = draft && (
    <PackEditor
      rows={draft.variants.map((v) => ({
        key: v.key,
        name:
          v.option_values.filter(Boolean).join(" / ") ||
          draft.name ||
          "This product",
        packs: v.packs,
      }))}
      onChange={(key, packs) => patchVariant(key, { packs })}
      open={packsOpen}
      onOpen={setPacksOpen}
    />
  );

  const optionsEditor = draft && lists && (
    <OptionsEditor
      options={draft.options}
      library={lists.options}
      onChange={(options) => setDraft((d) => (d ? rebuild(d, options) : d))}
    />
  );

  const taxFields = draft && (
    <>
      <SelectInput
        label="Tax"
        value={draft.tax_mode}
        onChange={(e) =>
          patch({ tax_mode: e.target.value as Draft["tax_mode"] })
        }
        options={[
          ["all", "Every tax"],
          ["some", "Only some taxes"],
          ["none", "Not taxed"],
        ]}
      />
      {aged > 0 && (
        <TextInput
          label="Minimum age"
          title="Empty = the age in Settings > Age verification."
          type="number"
          min="16"
          max="99"
          value={draft.minimum_age}
          onChange={(e) => patch({ minimum_age: e.target.value })}
          placeholder="Default"
        />
      )}
    </>
  );

  const taxPicker = draft && lists && (
    <Reveal open={draft.tax_mode === "some"}>
      <div className="mt-3 border-t border-slate-100 pt-3">
        <p className="mb-1.5 text-xs font-semibold text-muted">Taxes it gets</p>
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
      </div>
    </Reveal>
  );

  const alternateName = draft && (
    <TextInput
      label="Alternate name"
      title="Printed instead of the item name when Settings > Receipts says so."
      value={draft.alternate_name}
      onChange={(e) => patch({ alternate_name: e.target.value })}
      maxLength={200}
      placeholder="A shorter name for receipts"
    />
  );

  const buttons = canEdit && draft && lists && (
    <div className="flex flex-wrap gap-2">
      {productId && canDelete && (
        <button
          type="button"
          form={FORM}
          onClick={remove}
          className="h-9 rounded-xl px-4 text-sm font-semibold text-rose-600 ring-1 ring-slate-300 hover:bg-slate-50"
        >
          Delete
        </button>
      )}
      {!productId && (
        <button
          type="button"
          form={FORM}
          onClick={(event) => {
            // Same browser checks as Save before saving.
            if (event.currentTarget.form?.reportValidity()) save(true);
          }}
          disabled={busy}
          className="h-9 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-300 hover:bg-slate-50 disabled:opacity-50"
        >
          Save and add another
        </button>
      )}
      <button
        type="submit"
        form={FORM}
        disabled={busy || (!!productId && !dirty)}
        className="h-9 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
      >
        {busy ? "Saving…" : productId ? "Save" : "Save product"}
      </button>
    </div>
  );

  return (
    <ShopShell
      shop={shop}
      active="/items"
      slim
      title={title}
      breadcrumb={["Products", "All products", productId ? "Edit" : "Add"]}
      actions={
        <div ref={setTopButtons} className="flex flex-wrap gap-2">
          <Link
            href="/items"
            className="inline-flex h-9 items-center rounded-xl bg-white px-4 text-sm font-semibold text-navy ring-1 ring-slate-300 hover:bg-slate-50"
          >
            {productId ? "Back to items" : "Cancel"}
          </Link>
          {buttons}
        </div>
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
          id={FORM}
          onSubmit={(event) => {
            event.preventDefault();
            save(false);
          }}
          onKeyDown={blockEnterSubmit}
        >
          <fieldset disabled={!canEdit} className="dense min-w-0 space-y-3">
            {error && (
              <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm font-medium text-rose-600">
                {error}
              </p>
            )}

            <div className="@container">
              <div className="grid items-start gap-3 lg:grid-cols-[minmax(0,1fr)_15.5rem] lg:grid-rows-[auto_auto_1fr]">
                <Box title="Basic details" className="h-full">
                  <div className="grid grid-cols-2 gap-x-3 gap-y-2.5 sm:grid-cols-4">
                    <div className="col-span-2">
                      <TextInput
                        label="Item name"
                        value={draft.name}
                        onChange={(e) => patch({ name: e.target.value })}
                        required
                        maxLength={200}
                        autoFocus={!productId}
                        placeholder="e.g. Geek Bar Pulse 15000"
                      />
                    </div>
                    <SelectInput
                      label="Product type"
                      value={variableItem ? "variable" : "single"}
                      onChange={(e) => changeType(e.target.value)}
                      options={[
                        ["single", "Single product"],
                        ["variable", "Has variations"],
                      ]}
                    />
                    {lists.suppliers && (
                      <SelectInput
                        label="Supplier"
                        title="Reorders go on this supplier's purchase order"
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
                      />
                    )}
                    <WithAdd
                      noun="category"
                      canAdd={can(me, "products.edit")}
                      onAdd={(name) => addTo("categories", name)}
                    >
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
                                [
                                  c.id,
                                  c.parent_id ? `   ${c.name}` : c.name,
                                ] as [string, string],
                            ),
                        ]}
                      />
                    </WithAdd>
                    <WithAdd
                      noun="brand"
                      canAdd={can(me, "products.edit")}
                      onAdd={(name) => addTo("brands", name)}
                    >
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
                    </WithAdd>
                    <SelectInput
                      label="Sold by"
                      value={
                        isPiece(
                          lists.units.find((u) => u.id === draft.unit_id)
                            ?.abbreviation,
                        )
                          ? ""
                          : draft.unit_id
                      }
                      onChange={(e) => {
                        const picked = lists.units.find(
                          (u) => u.id === e.target.value,
                        );
                        patch({
                          unit_id: e.target.value,
                          ...(draft.price_type === "variable"
                            ? {}
                            : {
                                price_type: picked?.allow_decimal
                                  ? "per_unit"
                                  : "fixed",
                              }),
                        });
                      }}
                      options={[
                        ["", "Piece (pcs)"],
                        ...lists.units
                          .filter((u) => !isPiece(u.abbreviation))
                          .map(
                            (u) =>
                              [u.id, `${u.name} (${u.abbreviation})`] as [
                                string,
                                string,
                              ],
                          ),
                      ]}
                    />
                    <SelectInput
                      label="Price type"
                      value={draft.price_type}
                      onChange={(e) => {
                        const price_type = e.target.value as PriceType;
                        const measure = lists.units.find(
                          (u) => u.allow_decimal,
                        );
                        patch({
                          price_type,
                          ...(price_type === "per_unit" && !unit?.allow_decimal
                            ? { unit_id: measure?.id ?? "" }
                            : price_type === "fixed" && unit?.allow_decimal
                              ? { unit_id: "" }
                              : {}),
                        });
                      }}
                      options={[
                        ["fixed", "Fixed"],
                        ["variable", "Variable: typed at checkout"],
                        ["per_unit", "Per unit: weight or measure"],
                      ]}
                    />
                  </div>
                </Box>

                <Box title="Picture" className="flex h-full flex-col">
                  <label className="flex min-h-24 flex-1 cursor-pointer flex-col items-center justify-center overflow-hidden rounded-2xl border-2 border-dashed border-slate-200 bg-slate-50 text-center hover:border-accent">
                    {draft.image ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={draft.image}
                        alt=""
                        className="h-28 w-full object-contain"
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
                </Box>

                {variableItem ? (
                  <Box
                    title="Variations"
                    note={
                      hasOptions ? String(draft.variants.length) : undefined
                    }
                    aside={draft.options.length === 1 && optionsEditor}
                    // Beside the settings only where every column fits.
                    className="lg:col-span-2 @min-[72rem]:col-span-1"
                  >
                    {!productId && draft.track_stock && places.length > 3 && (
                      <div className="mb-3 max-w-xs">
                        <SelectInput
                          label="Quantity at"
                          value={quantityAt[0]?.id ?? ""}
                          onChange={(e) => setStartAt(e.target.value)}
                          options={places.map((l) => [l.id, l.name])}
                        />
                      </div>
                    )}
                    {draft.options.length > 1 && (
                      <div className="mb-3">{optionsEditor}</div>
                    )}
                    {hasOptions ? (
                      <VariantTable
                        draft={draft}
                        decimals={Boolean(unit?.allow_decimal)}
                        onChange={patchVariant}
                        onRemove={(key) =>
                          setDraft((d) =>
                            d
                              ? withRows(
                                  d,
                                  d.variants.filter((v) => v.key !== key),
                                )
                              : d,
                          )
                        }
                        onRename={(key, value) =>
                          setDraft((d) =>
                            d
                              ? withRows(
                                  d,
                                  d.variants.map((v) =>
                                    v.key === key
                                      ? { ...v, option_values: [value] }
                                      : v,
                                  ),
                                )
                              : d,
                          )
                        }
                        onAdd={() =>
                          setDraft((d) =>
                            d
                              ? withRows(d, [...d.variants, similar(d, [""])])
                              : d,
                          )
                        }
                        onSplit={(key) =>
                          setDraft((d) => (d ? splitRow(d, key) : d))
                        }
                        suggestions={
                          lists.options.find(
                            (o) =>
                              o.name.toLowerCase() ===
                              draft.options[0]?.name.trim().toLowerCase(),
                          )?.values ?? []
                        }
                        quantityAt={quantityAt}
                        onPicture={pickVariantImage}
                        onAge={(key, on) =>
                          setDraft((d) => (d ? ageForOne(d, key, on) : d))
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
                      <p className="text-sm text-muted">
                        Add the first value above, e.g. Mango.
                      </p>
                    )}
                    {productId && draft.track_stock && (
                      <p className="mt-4 text-xs text-muted">
                        {canStock && (
                          <>
                            <Link
                              href={`/items/${productId}/stock`}
                              className="font-semibold text-accent hover:underline"
                            >
                              Add stock
                            </Link>{" "}
                            that came in, or use{" "}
                          </>
                        )}
                        <Link
                          href="/inventory"
                          className="font-semibold text-accent hover:underline"
                        >
                          Inventory → Stock
                        </Link>{" "}
                        for a recount or damage. Every change is kept in the
                        history.
                      </p>
                    )}
                  </Box>
                ) : (
                  <SingleVariant
                    variant={draft.variants[0]}
                    trackStock={draft.track_stock}
                    decimals={Boolean(unit?.allow_decimal)}
                    noPrice={draft.price_type === "variable"}
                    onChange={(change) =>
                      patchVariant(draft.variants[0].key, change)
                    }
                    taxFields={taxFields}
                    taxPicker={taxPicker}
                    supplierCode={Boolean(lists.suppliers && draft.supplier_id)}
                    packs={packEditor}
                    stock={
                      <StockTable
                        locations={lists.locations}
                        sold={places}
                        variant={draft.variants[0]}
                        decimals={Boolean(unit?.allow_decimal)}
                        shelves={draft.shelves}
                        onStart={(start) =>
                          patchVariant(draft.variants[0].key, { start })
                        }
                        onShelves={(shelves) =>
                          patch({ shelves, shelf_new: true })
                        }
                      />
                    }
                    stockNote={
                      <>
                        {productId && draft.track_stock && (
                          <p className="mt-4 text-xs text-muted">
                            {canStock && (
                              <>
                                <Link
                                  href={`/items/${productId}/stock`}
                                  className="font-semibold text-accent hover:underline"
                                >
                                  Add stock
                                </Link>{" "}
                                that came in, or use{" "}
                              </>
                            )}
                            <Link
                              href="/inventory"
                              className="font-semibold text-accent hover:underline"
                            >
                              Inventory → Stock
                            </Link>{" "}
                            for a recount or damage. Every change is kept in the
                            history.
                          </p>
                        )}
                      </>
                    }
                  />
                )}

                <div
                  className={`grid gap-3 ${
                    variableItem
                      ? "@min-[72rem]:col-start-2 @min-[72rem]:row-span-2 @min-[72rem]:row-start-2 lg:order-1 @min-[72rem]:order-none"
                      : "lg:col-start-2 lg:row-span-2 lg:row-start-2"
                  }`}
                >
                  <Box title="Settings">
                    <div className="space-y-2.5">
                      <Switch
                        label={
                          variableItem && aged && aged < draft.variants.length
                            ? `Age verification (${aged} of ${draft.variants.length})`
                            : "Age verification"
                        }
                        note="Ask for an ID before selling it."
                        checked={aged === draft.variants.length}
                        onChange={(on) =>
                          setDraft((d) => (d ? ageForAll(d, on) : d))
                        }
                      />
                      <Switch
                        label="Track stock"
                        note="Count stock on hand and warn when it runs low. Off for services."
                        checked={draft.track_stock}
                        onChange={(track_stock) => patch({ track_stock })}
                      />
                      <Switch
                        label="Sold at every location"
                        note="Also locations you add later."
                        checked={draft.all_locations}
                        onChange={(all_locations) =>
                          // Starts with none: the ones that sell it are tapped.
                          patch({ all_locations, branch_ids: [] })
                        }
                      />
                      <Switch
                        label="Show on POS"
                        note="Off = not among the items on the Sell screen, e.g. out of season. Its stock is still counted."
                        checked={draft.show_on_pos}
                        onChange={(show_on_pos) => patch({ show_on_pos })}
                      />
                      {!hasOptions && (
                        <Switch
                          label="Available"
                          note="Off = can't be sold for now; the POS shows it greyed out."
                          checked={draft.variants[0].available}
                          onChange={(available) =>
                            patchVariant(draft.variants[0].key, { available })
                          }
                        />
                      )}
                      <div>
                        <Reveal open={draft.track_stock}>
                          <div className="pb-2.5">
                            <Switch
                              label="Unavailable when out of stock"
                              note="Can't be sold at a location while none are left there. Off = the cashier is only warned."
                              checked={draft.auto_availability}
                              onChange={(auto_availability) =>
                                patch({ auto_availability })
                              }
                            />
                          </div>
                        </Reveal>
                        <Switch
                          label="Counts as revenue"
                          note="Off for money that isn't yours, e.g. gift cards or donations: kept out of net sales."
                          checked={draft.is_revenue}
                          onChange={(is_revenue) => patch({ is_revenue })}
                        />
                      </div>
                      <div className="flex items-center gap-2">
                        <Switch
                          label="Own POS button colour"
                          note="Off = its category's colour."
                          checked={draft.color !== ""}
                          onChange={(on) =>
                            patch({ color: on ? "#3056D3" : "" })
                          }
                        />
                        {draft.color && (
                          <input
                            type="color"
                            aria-label="POS button colour"
                            value={draft.color}
                            onChange={(e) =>
                              patch({ color: e.target.value.toUpperCase() })
                            }
                            className="h-6 w-10 cursor-pointer rounded border border-slate-200 bg-white p-0.5"
                          />
                        )}
                      </div>
                      {productId && (
                        <Switch
                          label="Active"
                          note="Off = archived: hidden from the POS and lists, history kept."
                          checked={draft.is_active}
                          onChange={(is_active) => patch({ is_active })}
                        />
                      )}
                    </div>
                    <Reveal open={!draft.all_locations}>
                      <div className="mt-3 border-t border-slate-100 pt-3">
                        <p className="mb-1.5 text-xs font-semibold text-muted">
                          Sold at
                          {!draft.branch_ids.length && (
                            <span className="font-normal">
                              {" "}
                              · tap where it is sold
                            </span>
                          )}
                        </p>
                        <Chips
                          items={lists.locations.map((l) => [l.id, l.name])}
                          picked={draft.branch_ids}
                          onChange={(branch_ids) => patch({ branch_ids })}
                          empty="No locations."
                        />
                      </div>
                    </Reveal>
                  </Box>
                  {!variableItem && <Box>{alternateName}</Box>}
                </div>

                <div className="grid min-w-0 gap-3">
                  {variableItem && (
                    <div className="grid items-start gap-3 md:grid-cols-2">
                      <div className="grid min-w-0 gap-3">
                        <Box title="Cartons and extra barcodes">
                          {packEditor}
                        </Box>
                        <Reveal
                          open={draft.track_stock && places.length > 0}
                          className="-mt-3"
                        >
                          <div className="pt-3">
                            <Box title="Rack">
                              {draft.shelves_differ && (
                                <p className="mb-2 text-xs text-muted">
                                  Its variations sit in different places. What
                                  you type here is for all of them; for one, use
                                  Inventory → Stock.
                                </p>
                              )}
                              <RackList
                                locations={lists.locations}
                                sold={places}
                                shelves={draft.shelves}
                                onChange={(shelves) =>
                                  patch({ shelves, shelf_new: true })
                                }
                              />
                            </Box>
                          </div>
                        </Reveal>
                      </div>
                      <Box title="Tax and receipt">
                        <div className="grid grid-cols-2 gap-x-3 gap-y-2.5">
                          {taxFields}
                          <div className="col-span-2">{alternateName}</div>
                        </div>
                        {taxPicker}
                      </Box>
                    </div>
                  )}
                  <Card flush>
                    <div
                      role="tablist"
                      aria-label="More details, not needed to save"
                      className="flex flex-wrap items-center gap-1.5 px-6 py-3"
                    >
                      <span className="mr-2 text-sm font-bold text-navy">
                        More details
                      </span>
                      {tabs.map(([key, label, filled]) => (
                        <button
                          key={key}
                          type="button"
                          role="tab"
                          id={`tab-${key}`}
                          aria-selected={tab === key}
                          aria-controls="more-details"
                          onClick={() => openTab(key)}
                          className={`inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-xs font-semibold ${
                            tab === key
                              ? "bg-accent text-white"
                              : "text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                          }`}
                        >
                          {label}
                          {filled && (
                            <span
                              title="Filled in"
                              className={`h-1.5 w-1.5 rounded-full ${tab === key ? "bg-white" : "bg-accent"}`}
                            />
                          )}
                        </button>
                      ))}
                    </div>
                    {tab && (
                      <div
                        role="tabpanel"
                        id="more-details"
                        aria-labelledby={`tab-${tab}`}
                        className="scroll-mb-24 scroll-mt-40 border-t border-slate-100 p-6"
                      >
                        {tab === "description" && (
                          <TextArea
                            label="Description"
                            value={draft.description}
                            onChange={(e) =>
                              patch({ description: e.target.value })
                            }
                            maxLength={4000}
                            placeholder="Shown on the online store later; not on receipts."
                          />
                        )}
                        {tab === "prices" && (
                          <Panel note="Leave empty to sell at the normal price on that list.">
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
                                                prices: {
                                                  ...v.prices,
                                                  [listId]: value,
                                                },
                                              }
                                            : v,
                                        ),
                                      }
                                    : d,
                                )
                              }
                            />
                          </Panel>
                        )}

                        {tab === "groups" && (
                          <div className="grid gap-6 lg:grid-cols-3">
                            <Panel
                              title="Modifier groups"
                              note="Extras the cashier can add to it, each with its own price."
                            >
                              <Chips
                                items={lists.modifierGroups.map((g) => [
                                  g.id,
                                  g.name,
                                ])}
                                picked={draft.modifier_group_ids}
                                onChange={(modifier_group_ids) =>
                                  patch({ modifier_group_ids })
                                }
                                empty={
                                  <>
                                    No modifier groups yet.{" "}
                                    <Link
                                      href="/items/modifiers"
                                      className="font-semibold text-accent"
                                    >
                                      Add one
                                    </Link>
                                  </>
                                }
                              />
                            </Panel>
                            <Panel
                              title="Also in categories"
                              note="Its main category, at the top, is the one in reports."
                            >
                              <Chips
                                items={lists.categories
                                  .filter((c) => c.id !== draft.category_id)
                                  .map((c) => [c.id, c.name])}
                                picked={draft.more_category_ids}
                                onChange={(more_category_ids) =>
                                  patch({ more_category_ids })
                                }
                                empty="No other categories."
                              />
                            </Panel>
                            <Panel
                              title="Labels"
                              note="To find and report on it."
                            >
                              <Chips
                                items={lists.labels.map((l) => [l.id, l.name])}
                                picked={draft.label_ids}
                                onChange={(label_ids) => patch({ label_ids })}
                                empty={
                                  <>
                                    No labels yet.{" "}
                                    <Link
                                      href="/items/item-labels"
                                      className="font-semibold text-accent"
                                    >
                                      Add one
                                    </Link>
                                  </>
                                }
                              />
                            </Panel>
                          </div>
                        )}
                      </div>
                    )}
                  </Card>
                </div>
              </div>
            </div>

            {canEdit && !topSeen && (
              <div className="sticky bottom-4 z-20 flex flex-wrap items-center justify-between gap-3 theme-dark rounded-2xl bg-raised px-5 py-2 ring-1 ring-slate-200 shadow-2xl">
                <div className="hidden items-center gap-3 sm:flex">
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
                {buttons}
              </div>
            )}
          </fieldset>
        </form>
      )}
    </ShopShell>
  );
}

/** One card of the form. */
function Box({
  title,
  note,
  aside,
  className = "",
  children,
}: {
  title?: string;
  note?: string;
  aside?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section
      className={`min-w-0 rounded-2xl bg-white px-5 py-4 shadow-[0_8px_30px_rgba(15,23,42,0.06)] ring-1 ring-slate-200/70 ${className}`}
    >
      {title && (
        <div className="mb-2.5 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <h2 className="text-sm font-bold text-navy">
            {title}
            {note && (
              <span className="ml-2 text-xs font-medium text-muted">
                {note}
              </span>
            )}
          </h2>
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}

/** Opens and closes smoothly instead of making the page jump. What is closed can't be filled in. */
function Reveal({
  open,
  className = "",
  children,
}: {
  open: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={`reveal min-w-0 ${className}`} data-open={open}>
      <fieldset disabled={!open} className="min-w-0">
        {children}
      </fieldset>
    </div>
  );
}

/** On or off, one line; what it does shows when the mouse is on it. */
function Switch({
  label,
  note,
  checked,
  onChange,
}: {
  label: string;
  note: string;
  checked: boolean;
  onChange: (on: boolean) => void;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      title={note}
      onClick={() => onChange(!checked)}
      className="flex w-full items-center justify-between gap-3 text-left text-xs font-semibold text-navy"
    >
      {label}
      <span
        className={`relative h-5 w-9 shrink-0 rounded-full transition ${checked ? "bg-accent" : "bg-slate-300"}`}
      >
        <span
          className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-all ${checked ? "left-[18px]" : "left-0.5"}`}
        />
      </span>
    </button>
  );
}

/** A part of an open tab under More details. */
function Panel({
  title,
  note,
  children,
}: {
  title?: string;
  note: string;
  children: ReactNode;
}) {
  return (
    <div className="min-w-0">
      {title && <h3 className="text-sm font-bold text-navy">{title}</h3>}
      <p className="mb-3 text-xs text-muted">{note}</p>
      {children}
    </div>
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
  // With one option its values are the rows of the table.
  const one = options.length === 1;

  function addValues(index: number, text: string) {
    const fresh = text
      .split(",")
      .map((v) => v.trim())
      .filter(Boolean);
    if (!fresh.length) return;
    const current = options[index].values.filter(Boolean);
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
    <div
      className={
        one ? "flex flex-wrap items-center gap-x-4 gap-y-2" : "space-y-3"
      }
    >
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
          <div
            key={index}
            className={one ? "" : "rounded-xl border border-slate-200 p-4"}
          >
            <div className="flex items-end gap-3">
              <label
                className={
                  one
                    ? "flex items-center gap-2 whitespace-nowrap"
                    : "block w-56"
                }
              >
                <span className="text-xs font-semibold text-muted">
                  {one ? "What is different?" : `Option ${index + 1}`}
                </span>
                <input
                  list="option-names"
                  value={option.name}
                  onChange={(e) => setName(index, e.target.value)}
                  placeholder={
                    ["e.g. Flavor", "e.g. Nicotine", "e.g. Size"][index]
                  }
                  maxLength={40}
                  className={one ? `${CELL} max-w-36` : FIELD_BIG}
                />
              </label>
              {!one && (
                <>
                  {" "}
                  <label className="block flex-1">
                    <span className="text-xs font-semibold text-muted">
                      Values
                    </span>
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
                    onClick={() =>
                      onChange(options.filter((_, i) => i !== index))
                    }
                    aria-label={`Remove option ${index + 1}`}
                    className="mb-1 rounded-lg p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                  >
                    <Icon name="trash" className="h-4 w-4" />
                  </button>
                </>
              )}
            </div>
            {!one && (
              <div className="mt-3 flex flex-wrap gap-1.5">
                {option.values.filter(Boolean).map((value) => (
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
            )}
          </div>
        );
      })}
      {options.length < 3 && (
        <button
          type="button"
          onClick={() => onChange([...options, { name: "", values: [] }])}
          className={`inline-flex items-center gap-1.5 text-xs font-semibold text-accent hover:underline `}
        >
          <Icon name="plus" className="h-4 w-4" />
          {one ? "Add a second one, e.g. Nicotine" : "Add option"}
        </button>
      )}
    </div>
  );
}

const CELL =
  "h-9 w-full rounded-lg border border-slate-200 bg-white px-2 text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/10";

const COPY =
  "block whitespace-nowrap text-[10px] font-semibold normal-case text-accent hover:underline";

/** What is left of the selling price, in percent, as in the reports. */
function marginOf(v: DraftVariant): string {
  const price = Number(v.price);
  if (!v.cost || !(price > 0)) return "";
  return String(Math.round(((price - Number(v.cost)) / price) * 1000) / 10);
}

function stockTotal(stock: Record<string, string>): number {
  return Object.values(stock).reduce((sum, q) => sum + Number(q), 0);
}

function VariantTable({
  draft,
  decimals,
  onChange,
  onRemove,
  onFillDown,
  onRename,
  onAdd,
  onSplit,
  onPicture,
  onAge,
  suggestions,
  quantityAt,
}: {
  draft: Draft;
  decimals: boolean;
  onChange: (key: string, change: Partial<DraftVariant>) => void;
  onRemove: (key: string) => void;
  onFillDown: (field: "price" | "cost" | "reorder_point" | "volume_ml") => void;
  /** With one option the values are typed in the rows. */
  onRename: (key: string, value: string) => void;
  onAdd: () => void;
  onSplit: (key: string) => void;
  onPicture: (key: string, file: File | null) => void;
  onAge: (key: string, on: boolean) => void;
  suggestions: string[];
  quantityAt: Location[];
}) {
  const oneOption = draft.options.length === 1;
  const saved = draft.variants.some((v) => v.id);
  const fresh = draft.variants.some((v) => !v.id);
  // Rarely used ones stay out of the way, unless they hold something.
  const [wide, setWide] = useState(() =>
    draft.variants.some(
      (v) => v.reorder_point || v.volume_ml || v.supplier_code || !v.available,
    ),
  );
  const fill = (field: "price" | "cost" | "reorder_point" | "volume_ml") =>
    draft.variants.length > 1 && (
      <button
        type="button"
        onClick={() => onFillDown(field)}
        title="Copy the first row to every variant"
        className={COPY}
      >
        copy down
      </button>
    );
  /** The same margin on each one's own purchase price. */
  function copyMargin() {
    const [first, ...others] = draft.variants;
    for (const v of others) {
      const price = priceFor(v.cost, marginOf(first));
      if (price) onChange(v.key, { price });
    }
  }

  return (
    <>
      <div className="relative -mx-5 max-h-[60vh] overflow-auto">
        <table
          className={`w-full text-left text-sm ${wide ? "min-w-[1180px]" : "min-w-[900px]"}`}
        >
          <thead className="sticky top-0 z-10 border-y border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
            <tr>
              <th className="py-2.5 pl-5 pr-2">
                {oneOption ? draft.options[0].name || "Variation" : "Variation"}
              </th>
              <th className="w-28 min-w-24 px-1.5 py-2">
                Purchase price {fill("cost")}
              </th>
              {draft.price_type !== "variable" && (
                <th className="w-20 whitespace-nowrap px-1.5 py-2">
                  Margin %{" "}
                  {draft.variants.length > 1 && marginOf(draft.variants[0]) && (
                    <button
                      type="button"
                      onClick={copyMargin}
                      title="The first row's margin for every variation that has a purchase price"
                      className={COPY}
                    >
                      copy down
                    </button>
                  )}
                </th>
              )}
              <th className="w-28 min-w-[6.25rem] px-1.5 py-2">
                Selling price {fill("price")}
              </th>
              <th className="w-20 px-1.5 py-2">Age check</th>
              {saved && draft.track_stock && (
                <th className="w-20 px-1.5 py-2">In stock</th>
              )}
              {fresh &&
                draft.track_stock &&
                quantityAt.map((l) => (
                  <th
                    key={l.id}
                    className="fade-in w-24 min-w-[4.25rem] px-1.5 py-2"
                  >
                    {quantityAt.length > 1 ? "Qty" : "Quantity"}
                    {(quantityAt.length > 1 || !draft.all_locations) && (
                      <span
                        className="block max-w-[4.25rem] truncate font-normal normal-case"
                        title={l.name}
                      >
                        {l.name}
                      </span>
                    )}
                  </th>
                ))}
              <th className="w-52 min-w-[8.75rem] px-1.5 py-2">Barcode</th>
              <th className="w-32 min-w-[4.5rem] px-1.5 py-2">SKU</th>
              <th className="w-16 px-1.5 py-2">Image</th>
              {wide && (
                <>
                  {draft.supplier_id && (
                    <th className="w-32 px-1.5 py-2">Supplier code</th>
                  )}
                  <th className="w-24 px-1.5 py-2">
                    Low at {fill("reorder_point")}
                  </th>
                  <th className="w-20 px-1.5 py-2">ml {fill("volume_ml")}</th>
                  <th className="w-20 px-1.5 py-2">Available</th>
                </>
              )}
              <th className="w-10 px-2 py-2" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {draft.variants.map((v) => (
              <tr key={v.key} className={v.is_active ? "" : "opacity-50"}>
                <td className="min-w-32 py-2 pl-5 pr-1.5 font-semibold text-navy">
                  {oneOption ? (
                    <input
                      aria-label="Variation name"
                      list="variation-names"
                      autoFocus={!v.option_values[0]}
                      value={v.option_values[0] ?? ""}
                      maxLength={2000}
                      onChange={(e) => onRename(v.key, e.target.value)}
                      onBlur={() => onSplit(v.key)}
                      onKeyDown={(e) => {
                        if (e.key !== "Enter") return;
                        e.preventDefault();
                        if (v.option_values[0]?.includes(",")) onSplit(v.key);
                        else if (v.option_values[0]?.trim()) onAdd();
                      }}
                      placeholder="Mango, Mint, Grape"
                      className={CELL}
                    />
                  ) : (
                    v.option_values.join(" / ")
                  )}
                </td>
                <td className="px-1.5 py-2">
                  <MoneyInput
                    value={v.cost}
                    onChange={(cost) => onChange(v.key, { cost })}
                    label="Purchase price"
                  />
                </td>
                {draft.price_type !== "variable" && (
                  <td className="px-1.5 py-2">
                    <MarginInput
                      variant={v}
                      onPrice={(price) => onChange(v.key, { price })}
                    />
                  </td>
                )}
                <td className="px-1.5 py-2">
                  <MoneyInput
                    value={v.price}
                    onChange={(price) => onChange(v.key, { price })}
                    label="Selling price"
                    required={draft.price_type !== "variable"}
                  />
                </td>
                <td className="px-1.5 py-2 text-center">
                  <input
                    type="checkbox"
                    aria-label={`${v.option_values.join(" / ") || "Variation"} needs an ID check`}
                    title="Ask for an ID when this variation is sold"
                    checked={draft.age_restricted || v.age_restricted}
                    onChange={(e) => onAge(v.key, e.target.checked)}
                    className="h-4 w-4 accent-accent"
                  />
                </td>
                {saved && draft.track_stock && (
                  <td className="px-1.5 py-2 tabular-nums">
                    {v.id ? (
                      <span className="text-muted">
                        {qty(stockTotal(v.stock))}
                      </span>
                    ) : (
                      <span className="text-slate-400">New</span>
                    )}
                  </td>
                )}
                {fresh &&
                  draft.track_stock &&
                  quantityAt.map((l) => (
                    <td key={l.id} className="fade-in px-1.5 py-2">
                      {!v.id && (
                        <input
                          type="number"
                          aria-label={`Quantity of ${v.option_values.join(" / ") || "variation"} at ${l.name}`}
                          min="0"
                          max="10000000"
                          step={decimals ? "0.001" : "1"}
                          placeholder="0"
                          value={v.start[l.id] ?? ""}
                          onChange={(e) =>
                            onChange(v.key, {
                              start: { ...v.start, [l.id]: e.target.value },
                            })
                          }
                          className={CELL}
                        />
                      )}
                    </td>
                  ))}
                <td className="px-1.5 py-2">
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
                <td className="px-1.5 py-2">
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
                <td className="px-1.5 py-2">
                  <VariantPicture
                    src={v.thumbnail}
                    name={v.option_values.join(" / ") || "variation"}
                    onPick={(file) => onPicture(v.key, file)}
                  />
                </td>
                {wide && (
                  <>
                    {draft.supplier_id && (
                      <td className="px-1.5 py-2">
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
                    <td className="px-1.5 py-2">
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
                    <td className="px-1.5 py-2">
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
                    <td className="px-1.5 py-2 text-center">
                      <input
                        type="checkbox"
                        aria-label={`${v.option_values.join(" / ")} available`}
                        checked={v.available}
                        onChange={(e) =>
                          onChange(v.key, { available: e.target.checked })
                        }
                        className="h-4 w-4 accent-accent"
                      />
                    </td>
                  </>
                )}
                <td className="py-2 pl-1 pr-3 text-right">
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
      {oneOption && (
        <datalist id="variation-names">
          {suggestions
            .filter(
              (x) => !draft.variants.some((v) => v.option_values[0] === x),
            )
            .map((x) => (
              <option key={x} value={x} />
            ))}
        </datalist>
      )}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        {oneOption ? (
          <button
            type="button"
            onClick={onAdd}
            className="inline-flex h-9 items-center gap-2 rounded-xl px-4 text-sm font-semibold text-accent ring-1 ring-slate-200 hover:bg-slate-50"
          >
            <Icon name="plus" className="h-4 w-4" />
            Add variation
          </button>
        ) : (
          <span />
        )}
        <button
          type="button"
          onClick={() => setWide(!wide)}
          className="text-xs font-semibold text-accent hover:underline"
        >
          {wide
            ? "Fewer columns"
            : "More columns: low stock alert, ml, available"}
        </button>
      </div>
    </>
  );
}

/** The picture of one variation; empty = the product's picture. */
function VariantPicture({
  src,
  name,
  onPick,
}: {
  src: string | null;
  name: string;
  onPick: (file: File | null) => void;
}) {
  return (
    <span className="flex items-center gap-1">
      <label
        title="Picture of this variation"
        className="flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center overflow-hidden rounded-lg border border-dashed border-slate-300 bg-slate-50 text-slate-400 hover:border-accent"
      >
        {src ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={src} alt="" className="h-full w-full object-cover" />
        ) : (
          <Icon name="plus" className="h-4 w-4" />
        )}
        <input
          type="file"
          aria-label={`Picture of ${name}`}
          accept="image/png,image/jpeg,image/webp"
          className="sr-only"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) onPick(file);
            e.target.value = "";
          }}
        />
      </label>
      {src && (
        <button
          type="button"
          aria-label={`Remove the picture of ${name}`}
          onClick={() => onPick(null)}
          className="px-1 text-slate-400 hover:text-rose-600"
        >
          ×
        </button>
      )}
    </span>
  );
}

const SHELF = ["Rack", "Row", "Position"];

/** Rack, row and position at one location. */
function ShelfInputs({
  at,
  shelves,
  onChange,
}: {
  at: Location;
  shelves: Record<string, Shelf>;
  onChange: (shelves: Record<string, Shelf>) => void;
}) {
  const shelf: Shelf = shelves[at.id] ?? ["", "", ""];
  return SHELF.map((label, i) => (
    <input
      key={label}
      aria-label={`${label} at ${at.name}`}
      placeholder={label}
      maxLength={18}
      value={shelf[i]}
      onChange={(e) =>
        onChange({
          ...shelves,
          [at.id]: shelf.map((x, n) => (n === i ? e.target.value : x)) as Shelf,
        })
      }
      className={CELL}
    />
  ));
}

function RackList({
  locations,
  sold,
  shelves,
  onChange,
}: {
  locations: Location[];
  /** The ones that sell it: the others have no row. */
  sold: Location[];
  shelves: Record<string, Shelf>;
  onChange: (shelves: Record<string, Shelf>) => void;
}) {
  return (
    <div className="-mb-2 max-h-[40vh] overflow-y-auto">
      {locations.map((l) => (
        <Reveal key={l.id} open={sold.includes(l)}>
          <div className="mb-2 grid grid-cols-[minmax(0,1.3fr)_repeat(3,minmax(0,1fr))] items-center gap-1.5">
            <span
              className="truncate text-xs font-semibold text-navy"
              title={l.name}
            >
              {l.name}
            </span>
            <ShelfInputs at={l} shelves={shelves} onChange={onChange} />
          </div>
        </Reveal>
      ))}
    </div>
  );
}

/** How many there are at each location, and where they sit. */
function StockTable({
  locations,
  sold,
  variant,
  decimals,
  shelves,
  onStart,
  onShelves,
}: {
  locations: Location[];
  /** The ones that sell it: the others have no row. */
  sold: Location[];
  variant: DraftVariant;
  decimals: boolean;
  shelves: Record<string, Shelf>;
  onStart: (start: Record<string, string>) => void;
  onShelves: (shelves: Record<string, Shelf>) => void;
}) {
  const row =
    "grid grid-cols-[minmax(0,1.5fr)_repeat(4,minmax(0,1fr))] items-center gap-2";
  return (
    <div className="max-h-[40vh] overflow-y-auto">
      <div className={`${row} text-xs font-semibold text-muted`}>
        <span>Store</span>
        <span>{variant.id ? "In stock" : "Quantity"}</span>
        {SHELF.map((label) => (
          <span key={label}>{label}</span>
        ))}
      </div>
      <Reveal open={!sold.length}>
        <p className="pt-1.5 text-xs text-muted">
          Pick where it is sold, under Settings, to fill in its stock.
        </p>
      </Reveal>
      {locations.map((l) => (
        <Reveal key={l.id} open={sold.includes(l)}>
          <div className={`${row} pt-1.5`}>
            <span
              className="truncate text-xs font-semibold text-navy"
              title={l.name}
            >
              {l.name}
            </span>
            {variant.id ? (
              <span className="text-sm font-semibold text-navy tabular-nums">
                {qty(Number(variant.stock[l.id] ?? 0))}
              </span>
            ) : (
              <input
                type="number"
                aria-label={`Quantity at ${l.name}`}
                min="0"
                max="10000000"
                step={decimals ? "0.001" : "1"}
                placeholder="0"
                value={variant.start[l.id] ?? ""}
                onChange={(e) =>
                  onStart({ ...variant.start, [l.id]: e.target.value })
                }
                className={CELL}
              />
            )}
            <ShelfInputs at={l} shelves={shelves} onChange={onShelves} />
          </div>
        </Reveal>
      ))}
    </div>
  );
}

/** A picker with a + that adds a new one by name. */
function WithAdd({
  noun,
  canAdd,
  onAdd,
  children,
}: {
  noun: string;
  canAdd: boolean;
  onAdd: (name: string) => Promise<string | null>;
  children: ReactNode;
}) {
  const [name, setName] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function add() {
    if (!name?.trim()) return;
    setBusy(true);
    const problem = await onAdd(name.trim());
    setBusy(false);
    setError(problem);
    if (!problem) setName(null);
  }

  return (
    <div className="col-span-2 sm:col-span-1">
      <div className="flex items-end gap-2">
        <div className="min-w-0 flex-1">{children}</div>
        {canAdd && (
          <button
            type="button"
            aria-label={`New ${noun}`}
            title={`New ${noun}`}
            aria-expanded={name !== null}
            onClick={() => {
              setName(name === null ? "" : null);
              setError(null);
            }}
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-accent ring-1 ring-slate-200 hover:bg-slate-50"
          >
            <Icon name="plus" className="h-4 w-4" />
          </button>
        )}
      </div>
      {name !== null && (
        <div className="mt-2 flex gap-2">
          <input
            autoFocus
            aria-label={`Name of the new ${noun}`}
            value={name}
            maxLength={80}
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key !== "Enter") return;
              e.preventDefault();
              add();
            }}
            placeholder={`New ${noun}`}
            className={CELL}
          />
          <button
            type="button"
            disabled={busy || !name.trim()}
            onClick={add}
            className="h-9 shrink-0 rounded-lg bg-accent px-3 text-sm font-semibold text-white disabled:opacity-50"
          >
            Add
          </button>
        </div>
      )}
      {error && <p className="mt-1 text-xs text-rose-600">{error}</p>}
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

/** The selling price that leaves this much of it, in percent; null = can't be worked out. */
function priceFor(cost: string, margin: string): string | null {
  const share = Number(margin);
  if (!margin.trim() || !(Number(cost) > 0) || !(share >= 0 && share < 100))
    return null;
  return (Number(cost) / (1 - share / 100)).toFixed(2);
}

/** Follows the two prices; typing in it sets the selling price. */
function MarginInput({
  variant,
  onPrice,
  big = false,
}: {
  variant: DraftVariant;
  onPrice: (price: string) => void;
  big?: boolean;
}) {
  const [typed, setTyped] = useState<string | null>(null);
  const known = Number(variant.cost) > 0;
  return (
    <input
      aria-label="Margin %"
      inputMode="decimal"
      value={typed ?? marginOf(variant)}
      disabled={!known}
      onChange={(e) => {
        const value = e.target.value.replace(/[^\d.]/g, "");
        setTyped(value);
        const price = priceFor(variant.cost, value);
        if (price) onPrice(price);
      }}
      onBlur={() => setTyped(null)}
      placeholder={big ? (known ? "e.g. 40" : "Cost first") : "%"}
      title={
        known
          ? "Sets the selling price"
          : "Type the purchase price first, then the margin sets the selling price"
      }
      className={`${big ? FIELD_BIG : CELL} disabled:bg-slate-50 disabled:text-muted`}
    />
  );
}

const FIELD_BIG =
  "mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";

function SingleVariant({
  variant,
  trackStock,
  decimals,
  noPrice,
  onChange,
  taxFields,
  taxPicker,
  supplierCode,
  packs,
  stock,
  stockNote,
}: {
  variant: DraftVariant;
  trackStock: boolean;
  decimals: boolean;
  /** The cashier types it. */
  noPrice: boolean;
  onChange: (change: Partial<DraftVariant>) => void;
  taxFields: ReactNode;
  taxPicker: ReactNode;
  /** It has a supplier: ask for their number. */
  supplierCode: boolean;
  packs: ReactNode;
  stock: ReactNode;
  stockNote: ReactNode;
}) {
  return (
    <div className="grid min-w-0 gap-3">
      <div className="grid gap-3 md:grid-cols-2">
        <Box title="Price">
          <div className="grid grid-cols-3 gap-x-3 gap-y-2.5">
            <label className="block">
              <span className="text-xs font-semibold text-muted">
                Purchase price
              </span>
              <MoneyInput
                big
                value={variant.cost}
                onChange={(cost) => onChange({ cost })}
                label="Purchase price"
              />
            </label>
            {!noPrice && (
              <label className="block">
                <span className="text-xs font-semibold text-muted">
                  Margin %
                </span>
                <MarginInput
                  big
                  variant={variant}
                  onPrice={(price) => onChange({ price })}
                />
              </label>
            )}
            <label className="block">
              <span className="text-xs font-semibold text-muted">
                {noPrice ? "Usual price (optional)" : "Selling price"}
              </span>
              <MoneyInput
                big
                value={variant.price}
                onChange={(price) => onChange({ price })}
                label="Price"
                required={!noPrice}
              />
            </label>
            <TextInput
              label="E-liquid (ml)"
              title="For per-ml excise tax"
              max="10000"
              type="number"
              min="0.01"
              step="0.01"
              value={variant.volume_ml}
              onChange={(e) => onChange({ volume_ml: e.target.value })}
              placeholder="e.g. 30"
            />
            {taxFields}
          </div>
          {taxPicker}
        </Box>
        <Box title="Barcode">
          <div className="grid grid-cols-3 gap-x-3 gap-y-2.5">
            <label className="col-span-2 block">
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
            <TextInput
              label="SKU"
              pattern="[A-Za-z0-9._\/\-]+"
              title="Letters, numbers, dot, dash, slash or underscore only"
              value={variant.sku}
              maxLength={40}
              onChange={(e) => onChange({ sku: e.target.value })}
              placeholder="Your code"
            />
            {supplierCode && (
              <TextInput
                label="Supplier code"
                className="col-span-3"
                value={variant.supplier_code}
                maxLength={60}
                onChange={(e) => onChange({ supplier_code: e.target.value })}
                placeholder="Their item number"
              />
            )}
          </div>
          <p
            className="mb-1.5 mt-3 text-xs font-semibold text-muted"
            title="Stock stays in singles; scanning a carton adds what it holds."
          >
            Cartons and extra barcodes
          </p>
          {packs}
        </Box>
      </div>
      <Reveal open={trackStock} className="-mt-3">
        <div className="pt-3">
          <Box title="Stock by store">
            <div className="grid gap-x-6 gap-y-3 sm:grid-cols-[minmax(0,1fr)_9rem]">
              {stock}
              <TextInput
                label="Low stock alert at"
                title="Per location"
                max="10000000"
                type="number"
                min="0"
                step={decimals ? "0.001" : "1"}
                value={variant.reorder_point}
                onChange={(e) => onChange({ reorder_point: e.target.value })}
                placeholder="e.g. 5"
              />
            </div>
            {stockNote}
          </Box>
        </div>
      </Reveal>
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
    <div className="-mx-6 max-h-[50vh] overflow-auto">
      <table className="w-full text-left text-sm">
        <thead className="sticky top-0 z-10 border-y border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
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
