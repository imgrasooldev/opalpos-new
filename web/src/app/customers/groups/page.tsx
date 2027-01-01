"use client";

import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { CatalogList, count } from "@/components/catalog-list";
import { SelectInput, TextInput } from "@/components/form-bits";
import { useShop } from "@/components/shop-shell";
import type { PriceList } from "@/lib/catalog";
import type { Group } from "@/lib/customers";

export default function GroupsPage() {
  const { request } = useShop();
  const [lists, setLists] = useState<PriceList[] | null>(null);
  useEffect(() => {
    // Without products.view there are none to choose; the group keeps the one it has.
    request<PriceList[]>("GET", "price-lists").then(({ data }) =>
      setLists(data),
    );
  }, [request]);
  return (
    <CatalogList<Group>
      path="customer-groups"
      active="/customers/groups"
      section="Customers"
      module="customers"
      title="Groups"
      subtitle="Sort customers into groups, e.g. VIP, Wholesale buyers or Vape club."
      noun="group"
      empty="No groups yet. Add one, then pick customers in the list and choose Add to group."
      columns={[
        {
          label: "Customers",
          className: "text-right tabular-nums",
          render: (row) => count(row.members, "customer"),
          value: (row) => row.members,
        },
        {
          label: "Prices",
          render: (row) =>
            row.price_list ?? <span className="text-muted">Normal</span>,
        },
      ]}
      deleteMessage={(row) =>
        `${count(row.members, "customer")} leave the group. The customers themselves aren't deleted.`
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
            placeholder="e.g. VIP"
          />
          {lists && (
            <SelectInput
              label="Selling price group"
              name="price_list_id"
              defaultValue={row?.price_list_id ?? ""}
              options={[
                ["", "Normal prices"],
                ...lists
                  .filter((l) => l.is_active || l.id === row?.price_list_id)
                  .map((l) => [l.id, l.name] as [string, string]),
              ]}
              hint="Everyone in the group gets these prices at checkout. A customer's own selling price group comes first."
            />
          )}
        </>
      )}
      toBody={(form) => ({
        name: String(form.get("name") ?? "").trim(),
        ...(form.has("price_list_id")
          ? { price_list_id: String(form.get("price_list_id")) || null }
          : {}),
      })}
      extra={
        <Card title="Using groups">
          <p className="text-sm text-muted">
            Filter the customer list by group, export a group for a mail-out,
            and give a group its own prices: make them in Products → Selling
            price groups, then choose them here. In two groups with prices? The
            lower one counts.
          </p>
        </Card>
      }
    />
  );
}
