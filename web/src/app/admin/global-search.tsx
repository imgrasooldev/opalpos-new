"use client";

import {
  GlobalSearch as Search,
  SHOW_PART_EVENT,
  type SearchKinds,
} from "@/components/global-search";

import type { AdminPage } from "./admin-kit";

export { SHOW_PART_EVENT };

const KINDS: SearchKinds = {
  shop: ["Shops", "store"],
  person: ["People", "user"],
  invoice: ["Invoices", "receipt"],
  ticket: ["Tickets", "mail"],
};

/** Header search: admin pages, shops, owners and staff, invoices, tickets. Ctrl+K focuses it. */
export function GlobalSearch({ pages }: { pages: AdminPage[] }) {
  return (
    <Search
      pages={pages}
      endpoint="/api/admin/search"
      kinds={KINDS}
      placeholder="Search pages, shops, people, invoices…"
      title="A page (billing, audit log…), or a name, email, phone, store address, invoice or #ticket"
    />
  );
}
