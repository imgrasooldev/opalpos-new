"use client";

import { useEffect, useState } from "react";

import { SelectInput, TextInput, Toggle } from "@/components/form-bits";
import { useShop } from "@/components/shop-shell";
import type { Category, ProductRow } from "@/lib/catalog";
import { DAYS, dealText, type Offer, type OfferKind } from "@/lib/offers";

type Named = { id: string; name: string };

const number = (text: string) => text.replace(/[^\d.]/g, "");

/** The add / edit discount fields. Sends everything as JSON in one hidden field ("offer"). */
export function OfferForm({ offer }: { offer: Offer | null }) {
  const { request } = useShop();
  const [kind, setKind] = useState<OfferKind>(offer?.kind ?? "bundle");
  const [value, setValue] = useState(offer ? `${Number(offer.value)}` : "");
  const [buy, setBuy] = useState(String(offer?.buy_qty ?? 2));
  const [get, setGet] = useState(String(offer?.get_qty || 1));
  const [name, setName] = useState<string | null>(offer?.name ?? null);
  const [applies, setApplies] = useState<Offer["applies_to"]>(
    offer?.applies_to ?? "categories",
  );
  const [targets, setTargets] = useState<Named[]>(offer?.targets ?? []);
  const [places, setPlaces] = useState<string[] | null>(
    offer?.branch_ids ?? null,
  );
  const [from, setFrom] = useState(offer?.starts_on ?? "");
  const [to, setTo] = useState(offer?.ends_on ?? "");
  const [days, setDays] = useState<number[]>(offer?.days ?? []);
  const [hours, setHours] = useState<[string, string] | null>(
    offer?.from_time && offer.to_time ? [offer.from_time, offer.to_time] : null,
  );
  const [active, setActive] = useState(offer?.is_active ?? true);
  const [categories, setCategories] = useState<Category[]>([]);
  const [locations, setLocations] = useState<Named[]>([]);

  useEffect(() => {
    let live = true;
    Promise.all([
      request<Category[]>("GET", "categories"),
      request<Named[]>("GET", "branches"),
    ]).then(([cats, branches]) => {
      if (!live) return;
      setCategories(cats.data ?? []);
      setLocations(branches.data ?? []);
    });
    return () => {
      live = false;
    };
  }, [request]);

  const deal = {
    kind,
    value: value || "0",
    buy_qty: Number(buy) || 0,
    get_qty: Number(get) || 0,
  };
  // The deal itself is the name until they type another one.
  const suggested = Number(value) > 0 ? dealText(deal) : "";
  const title = name ?? suggested;
  const percent = kind === "percent" || kind === "buy_get";
  const toggleTarget = (item: Named) =>
    setTargets((list) =>
      list.some((t) => t.id === item.id)
        ? list.filter((t) => t.id !== item.id)
        : [...list, item],
    );

  return (
    <>
      <input
        type="hidden"
        name="offer"
        value={JSON.stringify({
          ...deal,
          buy_qty: kind === "bundle" || kind === "buy_get" ? deal.buy_qty : 1,
          get_qty: kind === "buy_get" ? deal.get_qty : 0,
          name: title.trim(),
          applies_to: applies,
          target_ids: applies === "all" ? [] : targets.map((t) => t.id),
          branch_ids: places,
          starts_on: from || null,
          ends_on: to || null,
          days,
          from_time: hours?.[0] || null,
          to_time: hours?.[1] || null,
          is_active: active,
        })}
      />
      <SelectInput
        label="Deal"
        value={kind}
        onChange={(e) => {
          const next = e.target.value as OfferKind;
          setKind(next);
          setValue(next === "buy_get" ? "100" : "");
        }}
        options={[
          ["bundle", "Several for one price (2 for $30)"],
          ["buy_get", "Buy some, get some free (buy 2, get 1)"],
          ["percent", "Percent off"],
          ["amount", "Dollars off each item"],
        ]}
      />
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
        {(kind === "bundle" || kind === "buy_get") && (
          <TextInput
            label={kind === "bundle" ? "How many" : "Buy"}
            inputMode="numeric"
            value={buy}
            onChange={(e) => setBuy(e.target.value.replace(/\D/g, ""))}
            required
            maxLength={3}
          />
        )}
        {kind === "buy_get" && (
          <TextInput
            label="Get"
            inputMode="numeric"
            value={get}
            onChange={(e) => setGet(e.target.value.replace(/\D/g, ""))}
            required
            maxLength={3}
          />
        )}
        <TextInput
          label={
            kind === "bundle"
              ? "Price for all ($)"
              : kind === "buy_get"
                ? "At % off"
                : percent
                  ? "Percent off (%)"
                  : "Off each ($)"
          }
          hint={kind === "buy_get" ? "100 = free" : undefined}
          inputMode="decimal"
          value={value}
          onChange={(e) => setValue(number(e.target.value))}
          required
          placeholder={kind === "bundle" ? "30" : percent ? "10" : "2"}
        />
      </div>
      <TextInput
        label="Name on the receipt"
        value={title}
        onChange={(e) => setName(e.target.value)}
        required
        minLength={2}
        maxLength={60}
        placeholder="e.g. 2 for $30"
      />

      <SelectInput
        label="For"
        value={applies}
        onChange={(e) => {
          setApplies(e.target.value as Offer["applies_to"]);
          setTargets([]);
        }}
        options={[
          ["categories", "Chosen categories"],
          ["products", "Chosen products"],
          ["all", "All products"],
        ]}
      />
      {applies === "categories" && (
        <Chips
          label="Categories (their sub-categories count too)"
          items={categories}
          picked={targets.map((t) => t.id)}
          onToggle={toggleTarget}
          empty="No categories yet. Add them in Products > Categories."
        />
      )}
      {applies === "products" && (
        <ProductPicker picked={targets} onToggle={toggleTarget} />
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        <TextInput
          label="First day (optional)"
          type="date"
          value={from}
          onChange={(e) => setFrom(e.target.value)}
        />
        <TextInput
          label="Last day (optional)"
          type="date"
          value={to}
          min={from || undefined}
          onChange={(e) => setTo(e.target.value)}
        />
      </div>
      <Chips
        label="Days (none chosen = every day)"
        items={DAYS.map((d, i) => ({ id: String(i), name: d }))}
        picked={days.map(String)}
        onToggle={({ id }) =>
          setDays((list) =>
            list.includes(Number(id))
              ? list.filter((d) => d !== Number(id))
              : [...list, Number(id)].sort(),
          )
        }
      />
      <div className="divide-y divide-slate-100">
        <Toggle
          label="Only at certain hours"
          description="Like a happy hour from 4 to 6 PM."
          checked={hours !== null}
          onChange={(on) => setHours(on ? ["16:00", "18:00"] : null)}
        />
        {hours && (
          <div className="grid grid-cols-2 gap-4 py-3">
            <TextInput
              label="From"
              type="time"
              required
              value={hours[0]}
              onChange={(e) => setHours([e.target.value, hours[1]])}
            />
            <TextInput
              label="To"
              type="time"
              required
              value={hours[1]}
              onChange={(e) => setHours([hours[0], e.target.value])}
            />
          </div>
        )}
        <Toggle
          label="All locations"
          description="Also at locations you add later."
          checked={places === null}
          onChange={(all) => setPlaces(all ? null : [])}
        />
        {places !== null && (
          <div className="py-3">
            <Chips
              label="Only at"
              items={locations}
              picked={places}
              onToggle={({ id }) =>
                setPlaces((list) =>
                  list?.includes(id)
                    ? list.filter((p) => p !== id)
                    : [...(list ?? []), id],
                )
              }
            />
          </div>
        )}
        <Toggle
          label="On"
          description="Turn off to stop giving it without deleting it."
          checked={active}
          onChange={setActive}
        />
      </div>
    </>
  );
}

function Chips({
  label,
  items,
  picked,
  onToggle,
  empty,
}: {
  label: string;
  items: Named[];
  picked: string[];
  onToggle: (item: Named) => void;
  empty?: string;
}) {
  return (
    <fieldset>
      <legend className="text-xs font-semibold text-muted">{label}</legend>
      <div className="mt-1.5 flex max-h-44 flex-wrap gap-2 overflow-y-auto p-0.5">
        {items.map((item) => {
          const on = picked.includes(item.id);
          return (
            <button
              key={item.id}
              type="button"
              aria-pressed={on}
              onClick={() => onToggle({ id: item.id, name: item.name })}
              className={`rounded-lg px-3 py-2 text-xs font-semibold ring-1 ${
                on
                  ? "bg-accent text-white ring-accent"
                  : "text-navy ring-slate-200 hover:bg-slate-50"
              }`}
            >
              {item.name}
            </button>
          );
        })}
        {items.length === 0 && empty && (
          <p className="text-xs text-muted">{empty}</p>
        )}
      </div>
    </fieldset>
  );
}

/** Search products and tap to add; the chosen ones stay on top. */
function ProductPicker({
  picked,
  onToggle,
}: {
  picked: Named[];
  onToggle: (item: Named) => void;
}) {
  const { request } = useShop();
  const [text, setText] = useState("");
  const [found, setFound] = useState<Named[]>([]);

  useEffect(() => {
    let live = true;
    const timer = setTimeout(async () => {
      const { data } = await request<{ items: ProductRow[] }>(
        "GET",
        `products?search=${encodeURIComponent(text.trim())}&page_size=12`,
      );
      if (live) setFound(data?.items ?? []);
    }, 250);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [text, request]);

  const ids = picked.map((p) => p.id);
  return (
    <div className="space-y-2">
      <TextInput
        label="Find products"
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && e.preventDefault()}
        placeholder="Name, SKU or barcode"
      />
      <Chips
        label={picked.length ? `${picked.length} chosen` : "Tap to choose"}
        items={[...picked, ...found.filter((f) => !ids.includes(f.id))]}
        picked={ids}
        onToggle={onToggle}
        empty="No products found."
      />
    </div>
  );
}
