"use client";

import { Card } from "@/components/app-shell";
import { CatalogList, count } from "@/components/catalog-list";
import { TextInput } from "@/components/form-bits";
import type { Group } from "@/lib/customers";

export default function GroupsPage() {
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
      ]}
      deleteMessage={(row) =>
        `${count(row.members, "customer")} leave the group. The customers themselves aren't deleted.`
      }
      form={(row) => (
        <TextInput
          label="Name"
          name="name"
          defaultValue={row?.name}
          required
          maxLength={60}
          autoFocus
          placeholder="e.g. VIP"
        />
      )}
      toBody={(form) => ({ name: String(form.get("name") ?? "").trim() })}
      extra={
        <Card title="Using groups">
          <p className="text-sm text-muted">
            Filter the customer list by group, export a group for a mail-out,
            and (with the POS) give a group its own price list or offers.
          </p>
        </Card>
      }
    />
  );
}
