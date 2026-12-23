"use client";

import { CatalogList } from "@/components/catalog-list";
import { TextArea, TextInput } from "@/components/form-bits";
import type { ItemOption } from "@/lib/catalog";

export default function OptionsPage() {
  return (
    <CatalogList<ItemOption>
      path="item-options"
      active="/items/options"
      title="Variations"
      subtitle="Ready-made variation lists, e.g. Flavor or Nicotine strength. Pick them when you add a product with variants."
      noun="variation"
      empty="No variations yet. Add e.g. Flavor (Mango, Mint, Tobacco) or Nicotine (0mg, 3mg, 6mg)."
      columns={[
        {
          label: "Values",
          value: (row) => row.values.join(", "),
          render: (row) => (
            <div className="flex max-w-xl flex-wrap gap-1.5">
              {row.values.slice(0, 12).map((v) => (
                <span
                  key={v}
                  className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-navy"
                >
                  {v}
                </span>
              ))}
              {row.values.length > 12 && (
                <span className="text-xs text-muted">
                  +{row.values.length - 12} more
                </span>
              )}
            </div>
          ),
        },
      ]}
      deleteMessage={() =>
        "Items that already use it keep their variants. You just can't pick it for new items."
      }
      form={(row) => (
        <>
          <TextInput
            label="Option name"
            name="name"
            defaultValue={row?.name}
            required
            maxLength={40}
            autoFocus
            placeholder="e.g. Flavor"
          />
          <TextArea
            label="Values"
            name="values"
            defaultValue={row?.values.join("\n")}
            required
            rows={6}
            placeholder={"Mango\nMint\nTobacco"}
            hint="One per line (or separated by commas)."
          />
        </>
      )}
      toBody={(form) => ({
        name: String(form.get("name") ?? "").trim(),
        values: String(form.get("values") ?? "")
          .split(/[\n,]/)
          .map((v) => v.trim())
          .filter(Boolean),
      })}
    />
  );
}
