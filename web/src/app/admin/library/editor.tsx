"use client";

import { useEffect, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { TextInput, Toggle } from "@/components/form-bits";
import { Thumb } from "@/components/item-bits";
import { shrinkImage } from "@/lib/catalog";
import type { LibraryFilters, LibraryProduct } from "@/lib/library";

import { sendAdmin } from "../admin-kit";

type Row = {
  values: string[];
  sku: string;
  barcode: string;
  price: string;
  ml: string;
};
const EMPTY: Row = { values: [], sku: "", barcode: "", price: "", ml: "" };
const CELL =
  "h-9 w-full min-w-[84px] rounded-lg border border-slate-200 px-2 text-sm text-navy outline-none focus:border-accent";

export function LibraryEditor({
  productId,
  facets,
  getJson,
  onClose,
  onSaved,
}: {
  /** null: a new product. */
  productId: string | null;
  facets: LibraryFilters | null;
  getJson: <T>(path: string) => Promise<T | null>;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [product, setProduct] = useState<LibraryProduct | null>(null);
  const [options, setOptions] = useState<string[]>([]);
  const [rows, setRows] = useState<Row[]>([EMPTY]);
  const [picture, setPicture] = useState<[string, string] | null>(null);
  const [age, setAge] = useState(true);
  const [visible, setVisible] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const ready = productId === null || product !== null;

  useEffect(() => {
    if (!productId) return;
    let live = true;
    getJson<LibraryProduct>(`library/${productId}`).then((p) => {
      if (!live) return;
      if (!p) return setError("Could not open this product.");
      setProduct(p);
      setOptions(p.option_names);
      setRows(
        p.variants.map((v) => ({
          values: v.option_values,
          sku: v.sku ?? "",
          barcode: v.barcode ?? "",
          price: v.price ?? "",
          ml: v.volume_ml ?? "",
        })),
      );
      setPicture(p.image ? [p.image, p.thumbnail ?? p.image] : null);
      setAge(p.age_restricted);
      setVisible(p.is_active);
    });
    return () => {
      live = false;
    };
  }, [productId, getJson]);

  const edit = (at: number, change: Partial<Row>) =>
    setRows((all) => all.map((r, i) => (i === at ? { ...r, ...change } : r)));

  async function choose(file: File | undefined) {
    if (!file) return;
    try {
      setPicture(
        await Promise.all([shrinkImage(file, 600), shrinkImage(file, 96, 0.8)]),
      );
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (key: string) => String(form.get(key) ?? "").trim() || null;
    setBusy(true);
    setError(null);
    const { error: problem } = await sendAdmin(
      productId ? "PUT" : "POST",
      productId ? `library/${productId}` : "library",
      {
        name: text("name"),
        category: text("category"),
        brand: text("brand"),
        unit: text("unit"),
        description: text("description"),
        image: picture?.[0] ?? null,
        thumbnail: picture?.[1] ?? null,
        option_names: options.map((o) => o.trim()),
        age_restricted: age,
        track_stock: product?.track_stock ?? true,
        is_active: visible,
        variants: rows.map((r) => ({
          option_values: options.map((_, i) => (r.values[i] ?? "").trim()),
          sku: r.sku.trim() || null,
          barcode: r.barcode.trim() || null,
          price: r.price.trim() || null,
          volume_ml: r.ml.trim() || null,
        })),
      },
    );
    setBusy(false);
    if (problem) return setError(problem);
    onSaved();
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label={productId ? "Edit library product" : "New library product"}
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <div className="dialog-in relative max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl">
        <h2 className="text-lg font-bold text-navy">
          {productId ? "Edit library product" : "New library product"}
        </h2>
        {!ready ? (
          <div className="mt-4 h-48 animate-pulse rounded-xl bg-slate-100" />
        ) : (
          <form onSubmit={save} className="mt-4 space-y-5">
            <div className="flex items-center gap-4">
              <Thumb
                src={picture?.[1] ?? null}
                name={product?.name ?? "+"}
                size="h-16 w-16"
              />
              <label className="cursor-pointer text-sm font-semibold text-accent hover:underline">
                {picture ? "Change picture" : "Add picture"}
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  className="sr-only"
                  onChange={(e) => choose(e.target.files?.[0])}
                />
              </label>
              {picture && (
                <button
                  type="button"
                  onClick={() => setPicture(null)}
                  className="text-sm font-semibold text-muted hover:text-rose-600"
                >
                  Remove
                </button>
              )}
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <TextInput
                label="Name"
                name="name"
                required
                maxLength={200}
                defaultValue={product?.name}
                placeholder="e.g. Rolling papers 1 1/4"
              />
              <TextInput
                label="Brand"
                name="brand"
                maxLength={80}
                list="library-brands"
                defaultValue={product?.brand ?? ""}
              />
              <TextInput
                label="Category"
                name="category"
                maxLength={80}
                list="library-categories"
                defaultValue={product?.category ?? ""}
                placeholder="e.g. Disposables"
              />
              <TextInput
                label="Unit"
                name="unit"
                maxLength={40}
                defaultValue={product?.unit ?? "Piece"}
              />
            </div>
            <datalist id="library-brands">
              {facets?.brands.map((b) => (
                <option key={b} value={b} />
              ))}
            </datalist>
            <datalist id="library-categories">
              {facets?.categories.map((c) => (
                <option key={c} value={c} />
              ))}
            </datalist>
            <TextInput
              label="Description (optional)"
              name="description"
              maxLength={4000}
              defaultValue={product?.description ?? ""}
            />

            <div>
              <div className="flex flex-wrap items-center gap-4 text-sm">
                <p className="font-semibold text-navy">
                  {options.length ? "Variants" : "Price and barcode"}
                </p>
                {options.length < 3 && (
                  <button
                    type="button"
                    onClick={() =>
                      setOptions([...options, options.length ? "" : "Flavor"])
                    }
                    className="font-semibold text-accent hover:underline"
                  >
                    + Add variation
                  </button>
                )}
                {options.length > 0 && (
                  <button
                    type="button"
                    onClick={() => {
                      setOptions(options.slice(0, -1));
                      if (options.length === 1) setRows(rows.slice(0, 1));
                    }}
                    className="font-semibold text-muted hover:text-rose-600"
                  >
                    Remove last variation
                  </button>
                )}
              </div>
              <div className="mt-2 overflow-x-auto">
                <table className="w-full text-left text-xs text-muted">
                  <thead>
                    <tr>
                      {options.map((name, i) => (
                        <th key={i} className="pb-1 pr-2">
                          <input
                            aria-label={`Variation ${i + 1} name`}
                            required
                            value={name}
                            maxLength={40}
                            onChange={(e) =>
                              setOptions(
                                options.map((o, at) =>
                                  at === i ? e.target.value : o,
                                ),
                              )
                            }
                            placeholder="Flavor"
                            className={`${CELL} font-semibold`}
                          />
                        </th>
                      ))}
                      <th className="pb-1 pr-2">Barcode</th>
                      <th className="pb-1 pr-2">SKU</th>
                      <th className="pb-1 pr-2">Suggested $</th>
                      <th className="pb-1 pr-2">E-liquid ml</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row, at) => (
                      <tr key={at}>
                        {options.map((name, i) => (
                          <td key={i} className="py-1 pr-2">
                            <input
                              aria-label={`${name || "Value"} ${at + 1}`}
                              required
                              maxLength={40}
                              value={row.values[i] ?? ""}
                              onChange={(e) =>
                                edit(at, {
                                  values: options.map((_, n) =>
                                    n === i
                                      ? e.target.value
                                      : (row.values[n] ?? ""),
                                  ),
                                })
                              }
                              className={CELL}
                            />
                          </td>
                        ))}
                        {(
                          [
                            ["barcode", "Barcode"],
                            ["sku", "SKU"],
                            ["price", "Suggested price"],
                            ["ml", "E-liquid ml"],
                          ] as const
                        ).map(([key, label]) => (
                          <td key={key} className="py-1 pr-2">
                            <input
                              aria-label={`${label} ${at + 1}`}
                              value={row[key]}
                              maxLength={40}
                              inputMode={
                                key === "price" || key === "ml"
                                  ? "decimal"
                                  : undefined
                              }
                              onChange={(e) =>
                                edit(at, { [key]: e.target.value })
                              }
                              className={CELL}
                            />
                          </td>
                        ))}
                        <td>
                          {rows.length > 1 && (
                            <button
                              type="button"
                              aria-label={`Remove variant ${at + 1}`}
                              onClick={() =>
                                setRows(rows.filter((_, i) => i !== at))
                              }
                              className="px-1 text-lg text-slate-400 hover:text-rose-600"
                            >
                              ×
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {options.length > 0 && (
                <button
                  type="button"
                  onClick={() =>
                    setRows([
                      ...rows,
                      {
                        ...EMPTY,
                        price: rows.at(-1)?.price ?? "",
                        ml: rows.at(-1)?.ml ?? "",
                      },
                    ])
                  }
                  className="mt-2 text-sm font-semibold text-accent hover:underline"
                >
                  + Add variant
                </button>
              )}
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <Toggle
                label="Needs an ID check (21+)"
                checked={age}
                onChange={setAge}
              />
              <Toggle
                label="Shops can see it"
                checked={visible}
                onChange={setVisible}
              />
            </div>
            {error && (
              <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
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
                {busy ? "Saving…" : "Save"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>,
    document.body,
  );
}
