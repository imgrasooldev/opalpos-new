"use client";

import { CatalogList, count } from "@/components/catalog-list";
import { TextArea, TextInput } from "@/components/form-bits";
import type { Brand } from "@/lib/catalog";

export default function BrandsPage() {
  return (
    <CatalogList<Brand>
      path="brands"
      active="/items/brands"
      title="Brands"
      subtitle="Who makes the item, e.g. Geek Bar, Naked 100, RAW. Used to filter items and in reports."
      noun="brand"
      empty="No brands yet."
      columns={[
        {
          label: "Note",
          render: (row) => <span className="text-muted">{row.note ?? ""}</span>,
        },
        {
          label: "Items",
          className: "text-right tabular-nums",
          render: (row) => count(row.products, "item"),
          value: (row) => row.products,
        },
      ]}
      deleteMessage={(row) =>
        `${count(row.products, "item")} will have no brand.`
      }
      form={(row) => (
        <>
          <TextInput
            label="Name"
            name="name"
            defaultValue={row?.name}
            required
            maxLength={80}
            autoFocus
            placeholder="e.g. Geek Bar"
          />
          <TextArea
            label="Note (optional)"
            name="note"
            defaultValue={row?.note ?? ""}
            maxLength={255}
            placeholder="e.g. who you buy it from"
          />
        </>
      )}
      toBody={(form) => ({
        name: String(form.get("name") ?? "").trim(),
        note: String(form.get("note") ?? "").trim() || null,
      })}
    />
  );
}
