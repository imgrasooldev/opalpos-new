"use client";

import { Card } from "@/components/app-shell";
import { CatalogList, CheckRow, count } from "@/components/catalog-list";
import { TextInput } from "@/components/form-bits";
import type { PriceList } from "@/lib/catalog";

export default function PriceListsPage() {
  return (
    <CatalogList<PriceList>
      path="price-lists"
      active="/items/price-lists"
      title="Price lists"
      subtitle="Other prices for the same items, e.g. Wholesale or Staff."
      noun="price list"
      empty="No price lists. Add one for wholesale buyers or staff prices."
      columns={[
        {
          label: "Description",
          render: (row) => (
            <span className="text-muted">{row.description ?? ""}</span>
          ),
        },
        {
          label: "Items priced",
          className: "text-right tabular-nums",
          render: (row) => count(row.items, "variant"),
        },
        {
          label: "Status",
          render: (row) => (
            <span
              className={`text-xs font-semibold ${row.is_active ? "text-teal" : "text-muted"}`}
            >
              {row.is_active ? "Active" : "Off"}
            </span>
          ),
        },
      ]}
      deleteMessage={(row) =>
        `Its prices for ${count(row.items, "variant")} are deleted too. Normal prices don't change.`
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
            placeholder="e.g. Wholesale"
          />
          <TextInput
            label="Description (optional)"
            name="description"
            defaultValue={row?.description ?? ""}
            maxLength={255}
            placeholder="e.g. For shops buying 10 boxes or more"
          />
          <CheckRow
            name="is_active"
            label="Active"
            description="Off: it can't be chosen at checkout."
            defaultChecked={row?.is_active ?? true}
          />
        </>
      )}
      toBody={(form) => ({
        name: String(form.get("name") ?? "").trim(),
        description: String(form.get("description") ?? "").trim() || null,
        is_active: form.get("is_active") === "on",
      })}
      extra={
        <Card title="How price lists work">
          <p className="text-sm text-muted">
            Set each item&apos;s price on a list in the item&apos;s page (Price
            lists section). Items without a price on the list sell at their
            normal price. At checkout you&apos;ll pick the list for a customer.
          </p>
        </Card>
      }
    />
  );
}
