"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { exportOf, TablePager, useLocalPages } from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { TextArea, TextInput, Toggle } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop, type Shop } from "@/components/shop-shell";
import { HEAD, PRIMARY, SECONDARY } from "@/components/stock-docs";
import type { Supplier } from "@/lib/stock-docs";

export default function SuppliersPage() {
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const [rows, setRows] = useState<Supplier[] | null>(null);
  const list = useLocalPages("suppliers", rows);
  const [editing, setEditing] = useState<Supplier | "new" | null>(null);
  const canView = can(me, "purchases.view");
  const canEdit = can(me, "purchases.suppliers");

  const load = useCallback(async () => {
    const { data } = await request<Supplier[]>(
      "GET",
      "suppliers?include_inactive=true",
    );
    setRows(data ?? []);
  }, [request]);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    request<Supplier[]>("GET", "suppliers?include_inactive=true").then(
      ({ data }) => {
        if (live) setRows(data ?? []);
      },
    );
    return () => {
      live = false;
    };
  }, [me, canView, request]);

  return (
    <ShopShell
      shop={shop}
      active="/purchases/suppliers"
      title="Suppliers"
      subtitle="The distributors and brands you buy stock from."
      breadcrumb={["Purchasing", "Suppliers"]}
      actions={
        canEdit && (
          <button onClick={() => setEditing("new")} className={PRIMARY}>
            <Icon name="plus" className="h-4 w-4" />
            Add supplier
          </button>
        )
      }
    >
      {me && !canView ? (
        <NoAccess what="suppliers" />
      ) : (
        <Card flush>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className={HEAD}>
                <tr>
                  <th className="px-6 py-3">Supplier</th>
                  <th className="px-4 py-3">Contact</th>
                  <th className="px-4 py-3">Account no.</th>
                  <th className="px-4 py-3 text-right">Open orders</th>
                  <th className="px-6 py-3 text-right" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!rows && (
                  <tr>
                    <td colSpan={5} className="px-6 py-3">
                      <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                    </td>
                  </tr>
                )}
                {rows && rows.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-6 py-14 text-center">
                      <p className="font-semibold text-navy">
                        No suppliers yet
                      </p>
                      <p className="mt-1 text-sm text-muted">
                        Add the distributors you order from.
                      </p>
                    </td>
                  </tr>
                )}
                {list.rows?.map((s) => (
                  <tr key={s.id} className={s.is_active ? "" : "opacity-60"}>
                    <td className="px-6 py-3">
                      <p className="font-semibold text-navy">
                        {s.name}
                        {!s.is_active && (
                          <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-500">
                            Off
                          </span>
                        )}
                      </p>
                      {s.address && (
                        <p className="max-w-[280px] truncate text-xs text-muted">
                          {s.address}
                        </p>
                      )}
                    </td>
                    <td className="px-4 py-3 text-navy">
                      {s.contact_name ?? "—"}
                      <p className="text-xs text-muted">
                        {[s.phone, s.email].filter(Boolean).join(" · ")}
                      </p>
                    </td>
                    <td className="px-4 py-3 text-muted">
                      {s.account_number ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">
                      {s.open_orders > 0 ? (
                        <Link
                          href="/purchases"
                          className="font-semibold text-accent"
                        >
                          {s.open_orders}
                        </Link>
                      ) : (
                        "0"
                      )}
                    </td>
                    <td className="px-6 py-3 text-right">
                      {canEdit && (
                        <button
                          onClick={() => setEditing(s)}
                          className="rounded-lg px-3 py-1.5 text-xs font-semibold text-accent ring-1 ring-slate-200 hover:bg-slate-50"
                        >
                          Edit
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <TablePager
            {...list.pager}
            exportAs={exportOf<Supplier>(
              "suppliers",
              [
                ["Supplier", (s) => s.name],
                ["Contact", (s) => s.contact_name],
                ["Phone", (s) => s.phone],
                ["Email", (s) => s.email],
                ["Address", (s) => s.address],
                ["Account no.", (s) => s.account_number],
                ["Open orders", (s) => s.open_orders],
                ["Notes", (s) => s.notes],
                ["Active", (s) => s.is_active],
              ],
              () => rows,
            )}
          />
        </Card>
      )}
      {editing && (
        <SupplierDialog
          shop={shop}
          supplier={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onDone={async () => {
            setEditing(null);
            feedback.toast("Supplier saved");
            await load();
          }}
        />
      )}
    </ShopShell>
  );
}

function SupplierDialog({
  shop,
  supplier,
  onClose,
  onDone,
}: {
  shop: Shop;
  supplier: Supplier | null;
  onClose: () => void;
  onDone: () => Promise<void>;
}) {
  const [form, setForm] = useState({
    name: supplier?.name ?? "",
    contact_name: supplier?.contact_name ?? "",
    phone: supplier?.phone ?? "",
    email: supplier?.email ?? "",
    address: supplier?.address ?? "",
    account_number: supplier?.account_number ?? "",
    notes: supplier?.notes ?? "",
  });
  const [active, setActive] = useState(supplier?.is_active ?? true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  async function submit() {
    setBusy(true);
    setError(null);
    const body = Object.fromEntries(
      Object.entries(form).map(([k, v]) => [k, v.trim() || null]),
    ) as Record<string, string | boolean | null>;
    if (supplier) body.is_active = active;
    const { error: problem } = supplier
      ? await shop.request("PATCH", `suppliers/${supplier.id}`, body)
      : await shop.request("POST", "suppliers", body);
    setBusy(false);
    if (problem) {
      setError(problem);
      return;
    }
    await onDone();
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
    >
      <div
        className="absolute inset-0 bg-navy/40 backdrop-blur-sm"
        onClick={onClose}
      />
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
        className="dialog-in relative flex max-h-[92vh] w-full max-w-xl flex-col rounded-2xl bg-white shadow-2xl"
      >
        <div className="space-y-4 overflow-y-auto p-6">
          <h2 className="text-lg font-bold text-navy">
            {supplier ? "Edit supplier" : "Add supplier"}
          </h2>
          {error && (
            <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
              {error}
            </p>
          )}
          <TextInput
            label="Name"
            value={form.name}
            onChange={set("name")}
            maxLength={150}
            required
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <TextInput
              label="Contact person"
              value={form.contact_name}
              onChange={set("contact_name")}
              maxLength={120}
            />
            <TextInput
              label="Phone"
              value={form.phone}
              onChange={set("phone")}
              maxLength={30}
              placeholder="(212) 555-0123"
            />
            <TextInput
              label="Email"
              type="email"
              value={form.email}
              onChange={set("email")}
              maxLength={254}
            />
            <TextInput
              label="Your account no."
              value={form.account_number}
              onChange={set("account_number")}
              maxLength={60}
            />
          </div>
          <TextInput
            label="Address"
            value={form.address}
            onChange={set("address")}
            maxLength={500}
          />
          <TextArea
            label="Notes"
            value={form.notes}
            onChange={set("notes")}
            maxLength={1000}
            hint="e.g. Order cut-off Tuesday 2 pm, free shipping over $500"
          />
          {supplier && (
            <Toggle
              label="Active"
              description="Turned-off suppliers can't get new orders. Their old orders stay."
              checked={active}
              onChange={setActive}
            />
          )}
        </div>
        <div className="flex justify-end gap-3 border-t border-slate-100 px-6 py-4">
          <button type="button" onClick={onClose} className={SECONDARY}>
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy || !form.name.trim()}
            className={PRIMARY}
          >
            {busy ? "Saving…" : "Save"}
          </button>
        </div>
      </form>
    </div>,
    document.body,
  );
}
