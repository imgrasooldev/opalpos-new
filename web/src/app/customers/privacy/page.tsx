"use client";

import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";

type Request = {
  id: string;
  kind: "access" | "delete" | "correct" | "opt_out";
  subject: string;
  status: "open" | "done" | "denied";
  received_at: string;
  completed_at: string | null;
  handled_by: string | null;
};

const KINDS: Record<Request["kind"], string> = {
  access: "Download their data",
  delete: "Delete their data",
  correct: "Correct their data",
  opt_out: "Opt out of sale/sharing",
};

const day = (iso: string) =>
  new Date(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });

export default function PrivacyRequestsPage() {
  const shop = useShop();
  const { me, request } = shop;
  const allowed = can(me, "customers.delete");
  const [rows, setRows] = useState<Request[] | null>(null);

  useEffect(() => {
    if (!me || !allowed) return;
    let live = true;
    request<Request[]>("GET", "privacy-requests").then(
      ({ data }) => live && setRows(data ?? []),
    );
    return () => {
      live = false;
    };
  }, [me, allowed, request]);

  return (
    <ShopShell
      shop={shop}
      active="/customers"
      title="Privacy requests"
      subtitle="Customers who asked to see or delete their data. Kept for 24 months, without their details."
      breadcrumb={["Customers", "Privacy requests"]}
    >
      {me && !allowed ? (
        <NoAccess what="privacy requests" />
      ) : (
        <Card flush>
          <ul className="divide-y divide-slate-100">
            {rows === null && (
              <li className="px-6 py-6">
                <div className="h-10 animate-pulse rounded-xl bg-slate-100" />
              </li>
            )}
            {rows?.length === 0 && (
              <li className="px-6 py-12 text-center text-sm text-muted">
                No requests yet. When a customer asks, open their page and use
                Download their data or Delete their personal data.
              </li>
            )}
            {rows?.map((r) => (
              <li
                key={r.id}
                className="flex flex-wrap items-center gap-x-4 gap-y-1 px-6 py-3 text-sm"
              >
                <span className="min-w-0 flex-1">
                  <span className="font-semibold text-navy">
                    {KINDS[r.kind]}
                  </span>
                  <span className="block text-xs text-muted">
                    {r.subject}
                    {r.handled_by && ` · by ${r.handled_by}`}
                  </span>
                </span>
                <span className="text-xs text-muted">{day(r.received_at)}</span>
                <span
                  className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                    r.status === "done"
                      ? "bg-teal/10 text-teal"
                      : r.status === "open"
                        ? "bg-amber-50 text-amber-700"
                        : "bg-slate-100 text-slate-600"
                  }`}
                >
                  {r.status === "done"
                    ? "Done"
                    : r.status === "open"
                      ? "Open"
                      : "Denied"}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </ShopShell>
  );
}
