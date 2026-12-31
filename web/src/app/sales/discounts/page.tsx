"use client";

import { Card } from "@/components/app-shell";
import { CatalogList, count } from "@/components/catalog-list";
import { OfferForm } from "@/components/offer-form";
import { money } from "@/lib/catalog";
import { dealText, whenText, type Offer } from "@/lib/offers";

const STATUS: Record<Offer["status"], [string, string]> = {
  on: ["On", "text-teal"],
  scheduled: ["Scheduled", "text-accent"],
  ended: ["Ended", "text-muted"],
  off: ["Off", "text-muted"],
};

function itemsText(offer: Offer): string {
  if (offer.applies_to === "all") return "All products";
  const names = offer.targets.map((t) => t.name);
  if (names.length === 0) return "Deleted items";
  return names.length > 3
    ? `${names.slice(0, 2).join(", ")} and ${names.length - 2} more`
    : names.join(", ");
}

export default function DiscountsPage() {
  return (
    <CatalogList<Offer>
      path="offers"
      active="/sales/discounts"
      section="Sales"
      title="Discounts"
      subtitle="Deals the register gives by itself, like 2 for $30 or 10% off this week."
      noun="discount"
      empty="No discounts yet. Add one, and the register takes it off by itself."
      columns={[
        {
          label: "Deal",
          className: "whitespace-nowrap",
          render: (row) => dealText(row),
        },
        {
          label: "For",
          render: (row) => itemsText(row),
          value: (row) =>
            row.applies_to === "all"
              ? "All products"
              : row.targets.map((t) => t.name).join(", "),
        },
        {
          label: "When",
          render: (row) => <span className="text-muted">{whenText(row)}</span>,
        },
        {
          label: "Locations",
          render: (row) =>
            row.branch_ids === null
              ? "All locations"
              : row.locations.join(", ") || "None",
        },
        {
          label: "Given",
          className: "text-right tabular-nums",
          render: (row) => (
            <>
              <span className="block whitespace-nowrap">
                {count(row.sales, "sale")}
              </span>
              {row.sales > 0 && (
                <span className="block whitespace-nowrap text-xs text-muted">
                  {money(row.saved)} off
                </span>
              )}
            </>
          ),
          value: (row) => row.sales,
        },
        {
          label: "Status",
          render: (row) => (
            <span className={`text-xs font-semibold ${STATUS[row.status][1]}`}>
              {STATUS[row.status][0]}
            </span>
          ),
        },
      ]}
      deleteMessage={() =>
        "New sales won't get it. Past sales and receipts keep what was taken off."
      }
      form={(row) => <OfferForm offer={row} />}
      toBody={(form) => JSON.parse(String(form.get("offer")))}
      extra={
        <Card title="How discounts work">
          <ul className="list-disc space-y-1.5 pl-5 text-sm text-muted">
            <li>
              The register takes them off by itself. The cashier does nothing,
              and no manager PIN is needed.
            </li>
            <li>
              Each item gets one discount: the one that saves the customer most.
            </li>
            <li>
              A discount the cashier gives on an item replaces the automatic
              one. Customers with their own selling price group (Wholesale,
              Staff) don&apos;t get them.
            </li>
            <li>
              Some states and cities don&apos;t allow discounts on tobacco or
              vape products. Check your local rules, and choose only the
              locations where it is allowed.
            </li>
          </ul>
        </Card>
      }
    />
  );
}
