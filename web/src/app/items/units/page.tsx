"use client";

import { CatalogList, CheckRow, count } from "@/components/catalog-list";
import { TextInput } from "@/components/form-bits";
import type { Unit } from "@/lib/catalog";

export default function UnitsPage() {
  return (
    <CatalogList<Unit>
      path="units"
      active="/items/units"
      title="Units"
      subtitle="How an item is counted and sold. Most items are sold by the Piece."
      noun="unit"
      empty="No units."
      columns={[
        { label: "Short name", render: (row) => row.abbreviation },
        {
          label: "Decimals",
          render: (row) => (
            <span className="text-muted">
              {row.allow_decimal ? "Allowed (e.g. 1.5)" : "Whole numbers"}
            </span>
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
        `${count(row.products, "item")} will be counted as Piece.`
      }
      form={(row) => (
        <>
          <TextInput
            label="Name"
            name="name"
            defaultValue={row?.name}
            required
            maxLength={40}
            autoFocus
            placeholder="e.g. Gram"
          />
          <TextInput
            label="Short name"
            name="abbreviation"
            defaultValue={row?.abbreviation}
            required
            maxLength={10}
            placeholder="e.g. g"
            hint="Shown next to quantities and on receipts."
          />
          <CheckRow
            name="allow_decimal"
            label="Allow decimals"
            description="For items sold by weight or volume, e.g. 3.5 g of loose leaf."
            defaultChecked={row?.allow_decimal}
          />
        </>
      )}
      toBody={(form) => ({
        name: String(form.get("name") ?? "").trim(),
        abbreviation: String(form.get("abbreviation") ?? "").trim(),
        allow_decimal: form.get("allow_decimal") === "on",
      })}
    />
  );
}
