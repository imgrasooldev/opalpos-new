"use client";

import { useEffect, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { SelectInput, TextInput, Toggle } from "@/components/form-bits";
import { can, type Shop } from "@/components/shop-shell";
import type { Category, VariantHit } from "@/lib/catalog";

/** From a scanner rather than typed words: one piece, mostly digits. */
export function looksScanned(text: string): boolean {
  return (
    /^[A-Za-z0-9._/-]{4,40}$/.test(text) &&
    text.replace(/\D/g, "").length * 2 >= text.length
  );
}

type Known = { id: string; name: string; is_active: boolean };

/** A code or words that no item has: add the item without leaving the page. */
export function NewItemDialog({
  shop,
  text,
  branchId,
  askStock = false,
  onClose,
  onCreated,
}: {
  shop: Shop;
  text: string;
  branchId?: string | null;
  /** Where nothing else brings the stock in (the register). */
  askStock?: boolean;
  onClose: () => void;
  onCreated: (hit: VariantHit) => void;
}) {
  const { request, me } = shop;
  const scanned = looksScanned(text);
  const [name, setName] = useState(scanned ? "" : text);
  const [barcode, setBarcode] = useState(scanned ? text : "");
  const [price, setPrice] = useState("");
  const [cost, setCost] = useState("");
  const [stock, setStock] = useState("");
  const [category, setCategory] = useState("");
  const [aged, setAged] = useState(true);
  const [categories, setCategories] = useState<Category[]>([]);
  // undefined = still looking for it among the archived and hidden ones.
  const [known, setKnown] = useState<Known | null | undefined>(
    scanned ? undefined : null,
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const withStock = askStock && branchId && can(me, "inventory.adjust");

  useEffect(() => {
    // First, so that a dialog below this one stays open.
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.stopImmediatePropagation();
      onClose();
    };
    document.addEventListener("keydown", onKey, true);
    return () => document.removeEventListener("keydown", onKey, true);
  }, [onClose]);

  useEffect(() => {
    let live = true;
    request<Category[]>("GET", "categories").then(
      ({ data }) => live && setCategories(data ?? []),
    );
    if (scanned) {
      const query = new URLSearchParams({ search: text, status: "all" });
      request<{ items: Known[] }>("GET", `products?${query}`).then(
        ({ data }) => {
          if (!live) return;
          const lower = text.toLowerCase();
          setKnown(
            data?.items.find((p) => !p.name.toLowerCase().includes(lower)) ??
              null,
          );
        },
      );
    }
    return () => {
      live = false;
    };
  }, [request, scanned, text]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    // The page's own form around it must not be sent.
    event.stopPropagation();
    setBusy(true);
    setError(null);
    const code = barcode.trim();
    const { data, error: problem } = await request<{ id: string }>(
      "POST",
      "products",
      {
        name: name.trim(),
        category_id: category || null,
        age_restricted: aged,
        variants: [
          {
            barcode: code || null,
            price: price.trim(),
            cost: cost.trim() || null,
            ...(withStock && Number(stock) > 0
              ? { stock: { [branchId]: stock.trim() } }
              : {}),
          },
        ],
      },
    );
    if (!data) {
      setBusy(false);
      setError(problem ?? "Couldn't add the product.");
      return;
    }
    const query = new URLSearchParams({
      search: code || name.trim(),
      limit: "50",
    });
    if (branchId) query.set("branch_id", branchId);
    const found = await request<VariantHit[]>("GET", `variants?${query}`);
    const hit = found.data?.find((h) => h.product_id === data.id);
    setBusy(false);
    if (hit) onCreated(hit);
    else setError("It was added. Close this and search for it by name.");
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[80] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="New product"
      onKeyDown={(e) => e.key === "Enter" && e.stopPropagation()}
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <form
        onSubmit={submit}
        className="dialog-in relative max-h-[92vh] w-full max-w-lg space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
      >
        <div>
          <h2 className="text-lg font-bold text-navy">
            {known ? "This barcode is in use" : "New product"}
          </h2>
          {!known && (
            <p className="text-xs text-muted">
              {scanned
                ? `No product has the barcode ${text} yet. Add it here and carry on.`
                : "Add it here and carry on."}
            </p>
          )}
        </div>

        {known ? (
          <>
            <p className="text-sm text-navy">
              <b>{known.name}</b> has the barcode {text}, but{" "}
              {known.is_active
                ? "it can't be used here: it is hidden from the register, its stock isn't tracked, or that variation is archived."
                : "it is archived. Make it active to use it."}
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={onClose}
                className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
              >
                Close
              </button>
              <a
                href={`/items/${known.id}`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex h-10 items-center rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90"
              >
                Open the product
              </a>
            </div>
          </>
        ) : (
          <>
            {error && (
              <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
                {error}
              </p>
            )}
            <TextInput
              label="Product name"
              required
              autoFocus
              maxLength={200}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <div className="grid grid-cols-2 gap-4">
              <TextInput
                label="Selling price ($)"
                type="number"
                min="0"
                step="0.01"
                required
                placeholder="0.00"
                value={price}
                onChange={(e) => setPrice(e.target.value)}
              />
              <TextInput
                label="Purchase price ($, optional)"
                type="number"
                min="0"
                step="0.01"
                placeholder="0.00"
                value={cost}
                onChange={(e) => setCost(e.target.value)}
              />
              <TextInput
                label="Barcode"
                pattern="[A-Za-z0-9._\/\-]+"
                title="Letters, numbers, dot, dash, slash or underscore only"
                maxLength={40}
                value={barcode}
                onChange={(e) => setBarcode(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && e.preventDefault()}
              />
              <SelectInput
                label="Category"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                options={[
                  ["", "None"],
                  ...categories
                    .filter((c) => !c.parent_id)
                    .flatMap((c) => [
                      c,
                      ...categories.filter((s) => s.parent_id === c.id),
                    ])
                    .map((c): [string, string] => [
                      c.id,
                      c.parent_id ? `   ${c.name}` : c.name,
                    ]),
                ]}
              />
              {withStock && (
                <TextInput
                  label="Quantity in stock (optional)"
                  type="number"
                  min="0"
                  step="1"
                  placeholder="0"
                  value={stock}
                  onChange={(e) => setStock(e.target.value)}
                />
              )}
            </div>
            <Toggle
              label="Age verification"
              description="Check the customer's ID when it is sold."
              checked={aged}
              onChange={setAged}
            />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <a
                href={`/items/new${barcode.trim() ? `?barcode=${encodeURIComponent(barcode.trim())}` : ""}`}
                target="_blank"
                rel="noreferrer"
                className="text-xs font-semibold text-accent hover:underline"
              >
                Has flavors or sizes? Open the full form
              </a>
              <div className="ml-auto flex gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={busy || known === undefined}
                  className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
                >
                  {busy ? "Adding…" : "Add product"}
                </button>
              </div>
            </div>
          </>
        )}
      </form>
    </div>,
    document.body,
  );
}
