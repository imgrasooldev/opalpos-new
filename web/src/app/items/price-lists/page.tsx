"use client";

import { useState } from "react";

import { Card } from "@/components/app-shell";
import {
  CatalogList,
  CheckRow,
  count,
  ListDialog,
} from "@/components/catalog-list";
import { useFeedback } from "@/components/feedback";
import { SelectInput, TextInput } from "@/components/form-bits";
import { useShop } from "@/components/shop-shell";
import type { Category, PriceList } from "@/lib/catalog";

export default function PriceListsPage() {
  return (
    <CatalogList<PriceList>
      path="price-lists"
      active="/items/price-lists"
      title="Price lists"
      subtitle="Other prices for the same items: for a location (e.g. a pricier area) or for customers (Wholesale, Staff)."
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
      rowAction={(row, reload) => <SetPrices list={row} reload={reload} />}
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
        <Card title="How price lists work">
          <p className="text-sm text-muted">
            &quot;Set prices&quot; fills a list at once, e.g. 15% lower than
            normal. Change single prices in the item&apos;s page (Price lists
            section). Items without a price on the list sell at their normal
            price.
          </p>
          <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-muted">
            <li>
              <span className="font-semibold text-navy">For a location:</span>{" "}
              choose the list in Settings → Locations → Edit (&quot;Prices at
              this location&quot;). Everything sold there, and its shelf labels,
              use the list&apos;s prices.
            </li>
            <li>
              <span className="font-semibold text-navy">For a customer:</span>{" "}
              choose the list in the customer&apos;s page. It comes before the
              location&apos;s list.
            </li>
            <li>
              <span className="font-semibold text-navy">
                For a customer group:
              </span>{" "}
              choose it in Customers → Groups (e.g. VIP). Everyone in the group
              gets those prices when they are added to the sale.
            </li>
          </ul>
        </Card>
      }
    />
  );
}

/** Fills the list from the normal prices, all items or one category. */
function SetPrices({
  list,
  reload,
}: {
  list: PriceList;
  reload: () => Promise<void>;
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
        className="whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
      >
        Set prices
      </button>
      {open && (
        <ListDialog
          title={`Set prices on ${list.name}`}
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
                ? `${count(data.variants, "price")} set on ${list.name}`
                : "Nothing to set: those items have no normal price yet, or are on the list already.",
            );
            await reload();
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
            label="Keep prices already on the list"
            description="Fill only the items that have none."
            defaultChecked={list.items > 0}
          />
        </ListDialog>
      )}
    </>
  );
}
