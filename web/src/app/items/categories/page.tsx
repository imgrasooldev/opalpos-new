"use client";

import { CatalogList, count } from "@/components/catalog-list";
import { SelectInput, TextInput } from "@/components/form-bits";
import type { Category } from "@/lib/catalog";

export default function CategoriesPage() {
  return (
    <CatalogList<Category>
      path="categories"
      active="/items/categories"
      title="Categories"
      subtitle="Group items for the POS, reports and filters. One level of sub-categories. The arrows set their order."
      noun="category"
      sameLevel={(a, b) => a.parent_id === b.parent_id}
      empty="No categories yet. Start with e.g. Disposables, E-liquids, Devices, Accessories."
      columns={[
        {
          label: "Inside",
          render: (row, rows) => (
            <span className="text-muted">
              {rows.find((c) => c.id === row.parent_id)?.name ?? "Top level"}
            </span>
          ),
        },
        {
          label: "POS colour",
          render: (row) =>
            row.color ? (
              <span className="inline-flex items-center gap-2 text-xs text-muted">
                <span
                  className="h-4 w-4 rounded"
                  style={{ background: row.color }}
                />
                {row.color}
              </span>
            ) : (
              <span className="text-xs text-slate-300">—</span>
            ),
        },
        {
          label: "Items",
          className: "text-right tabular-nums",
          render: (row) => count(row.products, "item"),
          value: (row) => row.products,
        },
      ]}
      deleteMessage={(row) =>
        `${count(row.products, "item")} will have no category. Its sub-categories move to the top level.`
      }
      form={(row, rows) => (
        <>
          <TextInput
            label="Name"
            name="name"
            defaultValue={row?.name}
            required
            maxLength={80}
            autoFocus
            placeholder="e.g. Disposables"
          />
          <SelectInput
            label="Inside"
            name="parent_id"
            defaultValue={row?.parent_id ?? ""}
            options={[
              ["", "Top level"],
              ...rows
                .filter((c) => !c.parent_id && c.id !== row?.id)
                .map((c) => [c.id, c.name] as [string, string]),
            ]}
            hint="Make it a sub-category, e.g. Salt nic inside E-liquids."
          />
          <label className="block">
            <span className="text-xs font-semibold text-muted">
              POS button colour
            </span>
            <input
              type="color"
              name="color"
              defaultValue={row?.color ?? "#3056D3"}
              className="mt-1.5 h-11 w-24 cursor-pointer rounded-xl border border-slate-200 bg-white p-1"
            />
          </label>
        </>
      )}
      toBody={(form) => ({
        name: String(form.get("name") ?? "").trim(),
        parent_id: (form.get("parent_id") as string) || null,
        color: (form.get("color") as string) || null,
      })}
    />
  );
}
