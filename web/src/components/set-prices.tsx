"use client";

import { useState } from "react";

import { CheckRow, count, ListDialog } from "@/components/catalog-list";
import { useFeedback } from "@/components/feedback";
import { SelectInput, TextInput } from "@/components/form-bits";
import { useShop } from "@/components/shop-shell";
import type { Category } from "@/lib/catalog";

/** Fills a selling price group from the normal prices, all items or one category. */
export function SetPrices({
  list,
  onDone,
  className = "rounded-lg px-3 py-1.5 text-xs",
}: {
  list: { id: string; name: string; items: number };
  onDone: () => void;
  className?: string;
}) {
  const { request } = useShop();
  const feedback = useFeedback();
  const [open, setOpen] = useState(false);
  const [categories, setCategories] = useState<Category[]>([]);

  async function start() {
    setOpen(true);
    const { data } = await request<Category[]>("GET", "categories");
    setCategories(data ?? []);
  }

  return (
    <>
      <button
        type="button"
        onClick={start}
        className={`whitespace-nowrap bg-white font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 ${className}`}
      >
        Set by %
      </button>
      {open && (
        <ListDialog
          title={`Set ${list.name} prices by %`}
          onClose={() => setOpen(false)}
          submit={async (form) => {
            const typed = Number(form.get("percent"));
            const { data, error } = await request<{ variants: number }>(
              "POST",
              `price-lists/${list.id}/fill`,
              {
                percent: String(
                  form.get("way") === "lower" && typed ? -typed : typed,
                ),
                category_id: String(form.get("category_id") ?? "") || null,
                only_missing: form.get("only_missing") === "on",
              },
            );
            if (error) return error;
            setOpen(false);
            feedback.toast(
              data?.variants
                ? `${count(data.variants, "price")} set in ${list.name}`
                : "Nothing to set: those items have no normal price yet, or have one here already.",
            );
            onDone();
            return null;
          }}
        >
          <div className="grid grid-cols-2 gap-3">
            <TextInput
              label="Percent (%)"
              name="percent"
              type="number"
              min="0"
              max="500"
              step="0.01"
              defaultValue="10"
              required
              autoFocus
            />
            <SelectInput
              label="Than the normal price"
              name="way"
              options={[
                ["lower", "Lower"],
                ["higher", "Higher"],
              ]}
            />
          </div>
          <SelectInput
            label="Items"
            name="category_id"
            options={[
              ["", "All items"],
              ...categories
                .filter((c) => !c.parent_id)
                .flatMap((c) => [
                  c,
                  ...categories.filter((s) => s.parent_id === c.id),
                ])
                .map(
                  (c) =>
                    [c.id, c.parent_id ? `   ${c.name}` : c.name] as [
                      string,
                      string,
                    ],
                ),
            ]}
            hint="Items with no price yet ($0) and archived items are left out."
          />
          <CheckRow
            name="only_missing"
            label="Keep prices already set"
            description="Fill only the items that have none."
            defaultChecked={list.items > 0}
          />
        </ListDialog>
      )}
    </>
  );
}
