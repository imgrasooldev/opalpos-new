"use client";

import { CatalogList, CheckRow, count } from "@/components/catalog-list";
import { TextInput } from "@/components/form-bits";
import type { ItemLabel } from "@/lib/catalog";

export default function LabelsPage() {
  return (
    <CatalogList<ItemLabel>
      path="labels"
      active="/items/item-labels"
      title="Labels"
      subtitle="Sort items across categories, e.g. Clearance or Staff pick. An item can have several."
      noun="label"
      empty="No labels yet. Add one, then put it on products."
      columns={[
        {
          label: "In reports",
          render: (row) => (
            <span className="text-muted">
              {row.show_in_reports ? "Yes" : "No"}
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
        `It comes off ${count(row.products, "item")}. The items stay.`
      }
      form={(row) => (
        <>
          <TextInput
            label="Name"
            name="name"
            defaultValue={row?.name}
            required
            maxLength={60}
            autoFocus
            placeholder="e.g. Clearance"
          />
          <CheckRow
            name="show_in_reports"
            label="Show in reports"
            description="Its sales get a line of their own in the sales report."
            defaultChecked={row?.show_in_reports ?? true}
          />
        </>
      )}
      toBody={(form) => ({
        name: String(form.get("name") ?? "").trim(),
        show_in_reports: form.get("show_in_reports") === "on",
      })}
    />
  );
}
