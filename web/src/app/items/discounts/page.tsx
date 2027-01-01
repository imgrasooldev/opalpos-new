"use client";

import { CatalogList } from "@/components/catalog-list";
import { SelectInput, TextInput } from "@/components/form-bits";
import { money, type SavedDiscount } from "@/lib/catalog";

const words = (row: SavedDiscount) =>
  row.kind === "percent" ? `${Number(row.value)}%` : money(row.value);

export default function DiscountsPage() {
  return (
    <CatalogList<SavedDiscount>
      path="discounts"
      active="/items/discounts"
      title="Checkout discounts"
      subtitle="Discounts the cashier picks by name while selling. For ones that apply by themselves, use Sales > Discounts."
      noun="discount"
      empty="No discounts yet. Add e.g. Military 10%."
      columns={[{ label: "Takes off", render: words }]}
      deleteMessage={() => "Cashiers can't pick it any more. Past sales stay."}
      form={(row) => (
        <>
          <TextInput
            label="Name"
            name="name"
            defaultValue={row?.name}
            required
            maxLength={60}
            autoFocus
            placeholder="e.g. Military"
          />
          <div className="grid grid-cols-2 gap-4">
            <SelectInput
              label="Kind"
              name="kind"
              defaultValue={row?.kind ?? "percent"}
              options={[
                ["percent", "Percent (%)"],
                ["amount", "Amount ($)"],
              ]}
            />
            <TextInput
              label="Takes off"
              name="value"
              type="number"
              min="0.01"
              step="0.01"
              required
              defaultValue={row ? String(Number(row.value)) : ""}
              placeholder="10"
            />
          </div>
        </>
      )}
      toBody={(form) => ({
        name: String(form.get("name") ?? "").trim(),
        kind: String(form.get("kind")),
        value: String(form.get("value") ?? "").trim(),
      })}
    />
  );
}
