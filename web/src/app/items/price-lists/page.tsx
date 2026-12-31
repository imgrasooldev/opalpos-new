"use client";

import Link from "next/link";

import { Card } from "@/components/app-shell";
import { CatalogList, CheckRow, count } from "@/components/catalog-list";
import { TextInput } from "@/components/form-bits";
import { SetPrices } from "@/components/set-prices";
import type { PriceList } from "@/lib/catalog";

export default function PriceListsPage() {
  return (
    <CatalogList<PriceList>
      path="price-lists"
      active="/items/price-lists"
      title="Selling price groups"
      subtitle="Other prices for the same items: for a store (e.g. a pricier area) or for customers (Wholesale, VIP)."
      noun="price group"
      empty="No selling price groups. Add one for a store with its own prices, or for wholesale buyers."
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
          value: (row) => row.items,
        },
        {
          label: "Used at",
          render: (row) =>
            row.locations.length ? (
              <span className="text-navy">{row.locations.join(", ")}</span>
            ) : (
              <span className="text-muted">Customers only</span>
            ),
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
      rowAction={(row, reload) => (
        <>
          <Link
            href={`/items/price-lists/${row.id}`}
            className="whitespace-nowrap rounded-lg bg-accent px-3 py-1.5 text-xs font-semibold text-white hover:bg-accent/90"
          >
            Prices
          </Link>
          <SetPrices list={row} onDone={reload} />
        </>
      )}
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
            description="Off: locations, customers and groups using it go back to normal prices."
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
        <Card title="How selling price groups work">
          <ol className="list-decimal space-y-1 pl-5 text-sm text-muted">
            <li>
              <span className="font-semibold text-navy">Add a group,</span> e.g.
              Wholesale, or one named after a store.
            </li>
            <li>
              <span className="font-semibold text-navy">Give it prices:</span>{" "}
              &quot;Prices&quot; opens every item to type them in; &quot;Set by
              %&quot; fills them all, e.g. 15% lower than normal. Items with no
              price in the group sell at their normal price.
            </li>
            <li>
              <span className="font-semibold text-navy">
                Choose who gets it:
              </span>{" "}
              a store (Settings → Locations → Edit), a customer group (Customers
              → Groups → Edit) or one customer (their page).
            </li>
          </ol>
          <p className="mt-3 text-sm text-muted">
            At checkout a customer&apos;s own group comes first, then their
            customer group&apos;s, then the store&apos;s. Shelf labels use the
            store&apos;s.
          </p>
        </Card>
      }
    />
  );
}
