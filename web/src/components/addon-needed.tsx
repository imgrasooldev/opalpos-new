"use client";

import Link from "next/link";

import { Card } from "@/components/app-shell";
import { Icon } from "@/components/icons";
import { priceLabel, type ShopAddon } from "@/lib/addons";

/** Shown on a page whose feature is an add-on the shop hasn't turned on. */
export function AddonNeeded({ addon }: { addon: ShopAddon }) {
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-4">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-amber-50 text-amber-700">
          <Icon name="sparkles" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-navy">{addon.name} is an add-on</p>
          <p className="text-sm text-muted">
            {addon.description} {priceLabel(addon.price_monthly_cents)}, added
            to your monthly invoice.
          </p>
        </div>
        <Link
          href="/settings/plan"
          className="rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white hover:bg-accent/90"
        >
          See add-ons
        </Link>
      </div>
    </Card>
  );
}
