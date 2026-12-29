"use client";

import { useState } from "react";

import { CatalogList, CheckRow, count } from "@/components/catalog-list";
import { TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { money, type ModifierGroup } from "@/lib/catalog";

function rule(group: ModifierGroup): string {
  const { min_required: min, max_allowed: max } = group;
  if (min && max === min) return `Pick ${min}`;
  if (min) return `Pick ${min}${max ? ` to ${max}` : " or more"}`;
  return max ? `Up to ${max}` : "Any number";
}

export default function ModifiersPage() {
  return (
    <CatalogList<ModifierGroup>
      path="modifier-groups"
      active="/items/modifiers"
      title="Modifier groups"
      subtitle="Extras the cashier adds to an item, e.g. extra coal for a hookah. Put a group on items from the item's page, or on many at once in All products."
      noun="modifier group"
      wide
      sameLevel={() => true}
      empty="No modifier groups yet. Start with e.g. Hookah extras: Extra coal $1, Ice hose $3."
      columns={[
        {
          label: "Modifiers",
          render: (row) => (
            <span className="line-clamp-2 text-muted">
              {row.modifiers
                .map(
                  (m) =>
                    `${m.name}${Number(m.price) ? ` ${money(m.price)}` : ""}${m.available ? "" : " (unavailable)"}`,
                )
                .join(", ") || "None yet"}
            </span>
          ),
        },
        { label: "Customer picks", render: rule },
        {
          label: "Items",
          className: "text-right tabular-nums",
          render: (row) => count(row.products, "item"),
          value: (row) => row.products,
        },
      ]}
      deleteMessage={(row) =>
        `Its ${count(row.modifiers.length, "modifier")} are deleted and it comes off ${count(row.products, "item")}. Past sales stay as they are.`
      }
      form={(row) => (
        <>
          <TextInput
            label="Name"
            name="name"
            defaultValue={row?.name}
            required
            maxLength={80}
            autoFocus
            placeholder="e.g. Hookah extras"
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <TextInput
              label="Must pick at least"
              name="min_required"
              type="number"
              min="0"
              max="50"
              defaultValue={String(row?.min_required ?? 0)}
              hint="0 = the customer can skip it."
            />
            <TextInput
              label="Can pick at most"
              name="max_allowed"
              type="number"
              min="1"
              max="50"
              defaultValue={
                row?.max_allowed == null ? "" : String(row.max_allowed)
              }
              placeholder="Any number"
            />
          </div>
          <CheckRow
            name="show_by_default"
            label="Ask automatically"
            description="Opens by itself when the item is added to a sale. Off: the cashier taps Extras on the line. Required picks always open."
            defaultChecked={row?.show_by_default ?? true}
          />
          <ModifierRows group={row} />
        </>
      )}
      toBody={(form) => ({
        name: String(form.get("name") ?? "").trim(),
        min_required: Number(form.get("min_required") || 0),
        max_allowed: form.get("max_allowed")
          ? Number(form.get("max_allowed"))
          : null,
        show_by_default: form.get("show_by_default") === "on",
        modifiers: JSON.parse(String(form.get("modifiers"))),
      })}
    />
  );
}

type Row = {
  key: number;
  id: string | null;
  name: string;
  alternate_name: string;
  price: string;
  available: boolean;
};

const CELL =
  "h-10 w-full min-w-0 rounded-lg border border-slate-200 bg-white px-2.5 text-sm text-navy outline-none focus:border-accent";

/** The group's modifiers; sent with the form as one hidden field. */
function ModifierRows({ group }: { group: ModifierGroup | null }) {
  const [next, setNext] = useState(1000);
  const [rows, setRows] = useState<Row[]>(() =>
    group
      ? group.modifiers.map((m, key) => ({
          key,
          id: m.id,
          name: m.name,
          alternate_name: m.alternate_name ?? "",
          price: String(Number(m.price)),
          available: m.available,
        }))
      : [blank(999)],
  );

  function change(key: number, part: Partial<Row>) {
    setRows((all) => all.map((r) => (r.key === key ? { ...r, ...part } : r)));
  }

  function up(at: number) {
    setRows((all) => {
      const list = [...all];
      [list[at - 1], list[at]] = [list[at], list[at - 1]];
      return list;
    });
  }

  const body = rows
    .filter((r) => r.name.trim())
    .map((r) => ({
      id: r.id,
      name: r.name.trim(),
      alternate_name: r.alternate_name.trim() || null,
      price: r.price.trim() || "0",
      available: r.available,
    }));

  return (
    <fieldset className="space-y-2">
      <legend className="text-xs font-semibold text-muted">Modifiers</legend>
      <input type="hidden" name="modifiers" value={JSON.stringify(body)} />
      {rows.map((row, at) => (
        <div
          key={row.key}
          className="grid grid-cols-[1fr_6rem] items-center gap-2 rounded-xl border border-slate-200 p-2 sm:grid-cols-[1fr_1fr_6rem_auto]"
        >
          <input
            aria-label="Modifier name"
            value={row.name}
            maxLength={80}
            onChange={(e) => change(row.key, { name: e.target.value })}
            placeholder="e.g. Extra coal"
            className={CELL}
          />
          <input
            aria-label="Name on receipts"
            value={row.alternate_name}
            maxLength={80}
            onChange={(e) =>
              change(row.key, { alternate_name: e.target.value })
            }
            placeholder="Receipt name (optional)"
            className={`${CELL} max-sm:order-last max-sm:col-span-2`}
          />
          <span className="relative">
            <span className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-sm text-slate-400">
              $
            </span>
            <input
              aria-label="Price"
              type="number"
              min="0"
              max="1000000"
              step="0.01"
              value={row.price}
              onChange={(e) => change(row.key, { price: e.target.value })}
              placeholder="0.00"
              className={`${CELL} pl-6`}
            />
          </span>
          <span className="flex items-center gap-1 max-sm:col-span-2">
            <label className="flex items-center gap-1.5 px-1 text-xs text-navy">
              <input
                type="checkbox"
                checked={row.available}
                onChange={(e) =>
                  change(row.key, { available: e.target.checked })
                }
                className="h-4 w-4 accent-accent"
              />
              Available
            </label>
            <button
              type="button"
              aria-label={`Move ${row.name || "modifier"} up`}
              disabled={at === 0}
              onClick={() => up(at)}
              className="rounded-lg px-2 py-1.5 text-sm text-navy hover:bg-slate-50 disabled:opacity-30"
            >
              ↑
            </button>
            <button
              type="button"
              aria-label={`Remove ${row.name || "modifier"}`}
              onClick={() =>
                setRows((all) => all.filter((r) => r.key !== row.key))
              }
              className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
            >
              <Icon name="trash" className="h-4 w-4" />
            </button>
          </span>
        </div>
      ))}
      <button
        type="button"
        onClick={() => {
          setRows((all) => [...all, blank(next)]);
          setNext(next + 1);
        }}
        className="text-sm font-semibold text-accent hover:underline"
      >
        + Add a modifier
      </button>
    </fieldset>
  );
}

function blank(key: number): Row {
  return {
    key,
    id: null,
    name: "",
    alternate_name: "",
    price: "",
    available: true,
  };
}
