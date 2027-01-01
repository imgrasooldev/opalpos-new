"use client";

import { useState } from "react";

import { Icon } from "@/components/icons";
import type { Pack } from "@/lib/catalog";

/** A carton (how many it holds, maybe its barcode) or another barcode of the item. */
export type DraftPack = {
  key: string;
  kind: "pack" | "barcode";
  name: string;
  units: string;
  barcode: string;
};

let counter = 0;

export function newPack(part: Partial<DraftPack> = {}): DraftPack {
  return {
    key: `p${(counter += 1)}`,
    kind: "pack",
    name: "Carton",
    units: "",
    barcode: "",
    ...part,
  };
}

export function draftPacks(packs: Pack[] | undefined): DraftPack[] {
  return (packs ?? []).map((p) =>
    newPack({
      kind: p.units > 1 ? "pack" : "barcode",
      name: p.name ?? "",
      units: p.units > 1 ? String(p.units) : "",
      barcode: p.barcode ?? "",
    }),
  );
}

/** What to save; rows left empty are dropped. */
export function packsToSave(packs: DraftPack[]): Pack[] {
  return packs
    .filter((p) => (p.kind === "pack" ? p.units.trim() : p.barcode.trim()))
    .map((p) => ({
      name: p.kind === "pack" ? p.name.trim() || null : null,
      units: p.kind === "pack" ? Number(p.units) : 1,
      barcode: p.barcode.trim() || null,
    }));
}

/** A carton with a barcode but no quantity can't be saved. */
export function packProblem(packs: DraftPack[]): string | null {
  return packs.some(
    (p) =>
      p.kind === "pack" &&
      (p.units.trim() ? !(Number(p.units) >= 2) : p.barcode.trim()),
  )
    ? "Enter how many are in each carton or pack (2 or more)."
    : null;
}

const CELL =
  "h-9 w-full rounded-lg border border-slate-200 bg-white px-2 text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/10";
const LINK =
  "inline-flex items-center gap-1 text-xs font-semibold text-accent hover:underline";

export function PackEditor({
  rows,
  onChange,
  open,
  onOpen,
}: {
  /** The item, or each of its variations. */
  rows: { key: string; name: string; packs: DraftPack[] }[];
  onChange: (key: string, packs: DraftPack[]) => void;
  /** The list of variations: folded away until it is asked for. */
  open: boolean;
  onOpen: (open: boolean) => void;
}) {
  const [all, setAll] = useState("10");
  const many = rows.length > 1;
  const filled = rows.filter((row) => row.packs.length).length;

  return (
    <div className="space-y-3">
      {many && (
        <div className="flex flex-wrap items-center gap-2 text-xs font-semibold text-navy">
          <span>Each one comes in a carton of</span>
          <input
            type="number"
            min="2"
            max="100000"
            aria-label="How many in a carton"
            value={all}
            onChange={(e) => setAll(e.target.value)}
            className={`${CELL} max-w-16`}
          />
          <button
            type="button"
            disabled={!(Number(all) >= 2)}
            onClick={() =>
              rows.forEach((row) => {
                if (!row.packs.some((p) => Number(p.units) === Number(all)))
                  onChange(row.key, [...row.packs, newPack({ units: all })]);
              })
            }
            className="h-9 rounded-lg px-3 text-xs font-semibold text-accent ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-50"
          >
            Add to all
          </button>
        </div>
      )}
      {many && (
        <button
          type="button"
          aria-expanded={open}
          onClick={() => onOpen(!open)}
          className={LINK}
        >
          {open ? "Close the list" : "Set for each variation"}
          {filled > 0 && ` (${filled} of ${rows.length} have one)`}
        </button>
      )}
      {(open || !many) && (
        <div className="max-h-[50vh] divide-y divide-slate-100 overflow-y-auto">
          {rows.map((row) => {
            const set = (key: string, part: Partial<DraftPack>) =>
              onChange(
                row.key,
                row.packs.map((p) => (p.key === key ? { ...p, ...part } : p)),
              );
            return (
              <div
                key={row.key}
                className="space-y-2 py-3 first:pt-0 last:pb-0"
              >
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                  {many && (
                    <span className="min-w-20 text-xs font-semibold text-navy">
                      {row.name}
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={() => onChange(row.key, [...row.packs, newPack()])}
                    className={LINK}
                  >
                    <Icon name="plus" className="h-3.5 w-3.5" />
                    Carton or pack
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      onChange(row.key, [
                        ...row.packs,
                        newPack({ kind: "barcode", name: "" }),
                      ])
                    }
                    className={LINK}
                  >
                    <Icon name="plus" className="h-3.5 w-3.5" />
                    Another barcode
                  </button>
                </div>
                {row.packs.map((p) => (
                  <div
                    key={p.key}
                    className="grid max-w-2xl grid-cols-[1fr_5rem_1.5fr_2rem] items-center gap-2"
                  >
                    {p.kind === "pack" ? (
                      <>
                        <input
                          aria-label={`Pack name, ${row.name}`}
                          maxLength={40}
                          placeholder="e.g. Carton"
                          value={p.name}
                          onChange={(e) => set(p.key, { name: e.target.value })}
                          className={CELL}
                        />
                        <input
                          type="number"
                          min="2"
                          max="100000"
                          step="1"
                          aria-label={`How many in it, ${row.name}`}
                          placeholder="10"
                          value={p.units}
                          onChange={(e) =>
                            set(p.key, { units: e.target.value })
                          }
                          className={CELL}
                        />
                      </>
                    ) : (
                      <span className="col-span-2 text-sm text-muted">
                        Another barcode
                      </span>
                    )}
                    <input
                      aria-label={`${p.kind === "pack" ? "Barcode of the pack" : "Other barcode"}, ${row.name}`}
                      pattern="[A-Za-z0-9._\/\-]+"
                      title="Letters, numbers, dot, dash, slash or underscore only"
                      maxLength={40}
                      placeholder={
                        p.kind === "pack" ? "Its barcode (optional)" : "Scan it"
                      }
                      value={p.barcode}
                      onChange={(e) => set(p.key, { barcode: e.target.value })}
                      onKeyDown={(e) => e.key === "Enter" && e.preventDefault()}
                      className={CELL}
                    />
                    <button
                      type="button"
                      aria-label={`Remove from ${row.name}`}
                      onClick={() =>
                        onChange(
                          row.key,
                          row.packs.filter((x) => x.key !== p.key),
                        )
                      }
                      className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                    >
                      <Icon name="trash" className="h-4 w-4" />
                    </button>
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

/** "Single" or one of the item's packs, by how many it holds. */
export function PackSelect({
  packs,
  units,
  label,
  onChange,
}: {
  packs: Pack[];
  units: number;
  label: string;
  onChange: (pack: Pack | null) => void;
}) {
  return (
    <select
      aria-label={label}
      value={units}
      onChange={(e) =>
        onChange(packs.find((p) => p.units === Number(e.target.value)) ?? null)
      }
      className="h-9 w-full rounded-lg border border-slate-200 bg-white px-2 text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/10"
    >
      <option value={1}>Single</option>
      {packs.map((p) => (
        <option key={p.units} value={p.units}>
          {p.name} ({p.units})
        </option>
      ))}
    </select>
  );
}
