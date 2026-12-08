"use client";

import { useEffect, useState } from "react";

import type { BusinessPage } from "./admin-kit";

export type ShopRef = { id: string; name: string };

/** Search shops by name and pick one (or several with `multiple`). */
export function ShopPicker({
  label,
  value,
  onChange,
  getJson,
  multiple = false,
}: {
  label: string;
  value: ShopRef[];
  onChange: (shops: ShopRef[]) => void;
  getJson: <T>(path: string) => Promise<T | null>;
  multiple?: boolean;
}) {
  const [search, setSearch] = useState("");
  const [results, setResults] = useState<ShopRef[]>([]);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    let active = true;
    const timer = setTimeout(() => {
      const query = new URLSearchParams({ page_size: "8" });
      if (search.trim()) query.set("search", search.trim());
      getJson<BusinessPage>(`businesses?${query}`).then((page) => {
        if (active) {
          setResults(
            (page?.items ?? []).map((row) => ({ id: row.id, name: row.name })),
          );
        }
      });
    }, 200);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [search, open, getJson]);

  function pick(shop: ShopRef) {
    if (multiple) {
      if (!value.some((s) => s.id === shop.id)) onChange([...value, shop]);
      setSearch("");
    } else {
      onChange([shop]);
      setOpen(false);
      setSearch("");
    }
  }

  const single = !multiple ? value[0] : null;

  return (
    <div className="relative">
      <span className="text-xs font-semibold text-muted">{label}</span>
      {multiple && value.length > 0 && (
        <div className="mt-1.5 flex flex-wrap gap-2">
          {value.map((shop) => (
            <span
              key={shop.id}
              className="inline-flex items-center gap-1.5 rounded-full bg-accent/10 py-1 pl-3 pr-1.5 text-xs font-semibold text-accent"
            >
              {shop.name}
              <button
                type="button"
                aria-label={`Remove ${shop.name}`}
                onClick={() => onChange(value.filter((s) => s.id !== shop.id))}
                className="flex h-5 w-5 items-center justify-center rounded-full hover:bg-accent/20"
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}
      <input
        value={open ? search : (single?.name ?? search)}
        onChange={(event) => {
          setSearch(event.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        placeholder={multiple ? "Search shops to add…" : "Search shops…"}
        className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
      />
      {open && results.length > 0 && (
        <ul className="absolute z-20 mt-1 max-h-60 w-full overflow-auto rounded-xl bg-white py-1 shadow-lg ring-1 ring-slate-200">
          {results.map((shop) => (
            <li key={shop.id}>
              <button
                type="button"
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => pick(shop)}
                className="flex w-full items-center justify-between px-3 py-2 text-left text-sm text-navy hover:bg-slate-50"
              >
                {shop.name}
                {value.some((s) => s.id === shop.id) && (
                  <span className="text-xs text-accent">Added</span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
