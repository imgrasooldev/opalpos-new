"use client";

import { useEffect, useRef, useState } from "react";

import { Icon } from "@/components/icons";
import { looksScanned, NewItemDialog } from "@/components/new-item";
import { can, type Shop } from "@/components/shop-shell";
import { money, qty, type VariantHit } from "@/lib/catalog";

export function Thumb({
  src,
  name,
  size = "h-10 w-10",
}: {
  src: string | null;
  name: string;
  size?: string;
}) {
  if (src) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={src}
        alt=""
        className={`${size} shrink-0 rounded-lg object-cover ring-1 ring-slate-200`}
      />
    );
  }
  return (
    <span
      className={`${size} flex shrink-0 items-center justify-center rounded-lg bg-slate-100 text-sm font-bold text-muted`}
    >
      {name.slice(0, 2).toUpperCase()}
    </span>
  );
}

/**
 * Find an item by name, SKU or barcode. A barcode scanner types the code and presses Enter:
 * an exact match is added straight away, and a code no item has opens a form to add the item.
 */
export function VariantPicker({
  shop,
  branchId,
  onPick,
  placeholder = "Search items or scan a barcode",
  onlyTracked = false,
}: {
  shop: Shop;
  branchId?: string;
  onPick: (hit: VariantHit) => void;
  placeholder?: string;
  onlyTracked?: boolean;
}) {
  const { request } = shop;
  const [text, setText] = useState("");
  const [hits, setHits] = useState<VariantHit[]>([]);
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [adding, setAdding] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const canAdd = can(shop.me, "products.add");

  async function find(value: string): Promise<VariantHit[]> {
    const params = new URLSearchParams({ search: value, limit: "15" });
    if (branchId) params.set("branch_id", branchId);
    const { data } = await request<VariantHit[]>("GET", `variants?${params}`);
    return (data ?? []).filter((h) => !onlyTracked || h.track_stock);
  }

  useEffect(() => {
    const value = text.trim();
    if (!value) return;
    let live = true;
    const timer = setTimeout(async () => {
      const found = await find(value);
      if (live) {
        setHits(found);
        setOpen(true);
      }
    }, 250);
    return () => {
      live = false;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text, branchId]);

  useEffect(() => {
    const close = (event: MouseEvent) => {
      if (box.current && !box.current.contains(event.target as Node))
        setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  function pick(hit: VariantHit) {
    onPick(hit);
    setText("");
    setHits([]);
    setOpen(false);
    setNote(null);
  }

  async function onEnter() {
    const value = text.trim();
    if (!value) return;
    const found = await find(value);
    const exact = found.find(
      (h) =>
        h.pack ||
        h.barcode?.toLowerCase() === value.toLowerCase() ||
        h.sku?.toLowerCase() === value.toLowerCase(),
    );
    if (exact) pick(exact);
    else if (found.length === 1) pick(found[0]);
    else {
      setHits(found);
      setOpen(true);
      setNote(found.length ? null : `Nothing found for “${value}”.`);
      if (!found.length && canAdd && looksScanned(value)) setAdding(value);
    }
  }

  return (
    <div ref={box} className="relative">
      <Icon
        name="search"
        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
      />
      <input
        ref={input}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setNote(null);
          if (!e.target.value.trim()) {
            setHits([]);
            setOpen(false);
          }
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            void onEnter();
          }
        }}
        onFocus={() => hits.length && setOpen(true)}
        placeholder={placeholder}
        aria-label={placeholder}
        className="h-11 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
      />
      {note && (
        <p className="mt-1 text-xs text-rose-600">
          {note}{" "}
          {canAdd && (
            <button
              type="button"
              onClick={() => setAdding(text.trim())}
              className="font-semibold text-accent hover:underline"
            >
              Add it as a new product
            </button>
          )}
        </p>
      )}
      {adding && (
        <NewItemDialog
          shop={shop}
          text={adding}
          branchId={branchId}
          onClose={() => setAdding(null)}
          onCreated={(hit) => {
            setAdding(null);
            pick(hit);
            input.current?.focus();
          }}
        />
      )}
      {open && hits.length > 0 && (
        <ul className="absolute z-30 mt-1 max-h-80 w-full overflow-y-auto rounded-xl bg-white py-1 shadow-2xl ring-1 ring-slate-200">
          {hits.map((hit) => (
            <li key={hit.variant_id}>
              <button
                type="button"
                onClick={() => pick(hit)}
                className="flex w-full items-center gap-3 px-3 py-2 text-left hover:bg-slate-50"
              >
                <Thumb
                  src={hit.thumbnail}
                  name={hit.product_name}
                  size="h-8 w-8"
                />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-semibold text-navy">
                    {hit.product_name}
                    {hit.variant_name && (
                      <span className="font-normal text-muted">
                        {" "}
                        · {hit.variant_name}
                      </span>
                    )}
                  </span>
                  <span className="block text-xs text-muted">
                    {hit.pack && hit.pack.units > 1
                      ? `${hit.pack.name} of ${hit.pack.units}`
                      : [hit.sku, hit.barcode].filter(Boolean).join(" · ") ||
                        "No SKU"}
                  </span>
                </span>
                <span className="text-right text-xs">
                  <span className="block font-semibold text-navy">
                    {money(hit.price)}
                  </span>
                  <span className="block text-muted">
                    {hit.stock === null
                      ? "Not tracked"
                      : `${qty(hit.stock)} in stock`}
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
