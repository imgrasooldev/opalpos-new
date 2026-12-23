"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { exportOf, TablePager, useLocalPages } from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import {
  SaveButton,
  SelectInput,
  TextInput,
  Toggle,
} from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { SettingsFrame } from "@/components/settings-frame";
import { can, useShop } from "@/components/shop-shell";

type Tax = {
  id: string;
  name: string;
  kind: "sales" | "excise";
  rate_type: "percent" | "per_unit" | "per_ml";
  rate: string;
  included_in_price: boolean;
  all_locations: boolean;
  branch_ids: string[];
  is_active: boolean;
};
type Location = { id: string; name: string; is_active: boolean };

function rateText(tax: Pick<Tax, "rate" | "rate_type">): string {
  const value = Number(tax.rate);
  if (tax.rate_type === "percent") return `${value}%`;
  const money = `$${value.toFixed(value < 1 ? 4 : 2).replace(/0{1,2}$/, "")}`;
  return tax.rate_type === "per_ml" ? `${money} per ml` : `${money} per item`;
}

export default function TaxesPage() {
  const shop = useShop();
  const { request, me } = shop;
  const feedback = useFeedback();
  const [taxes, setTaxes] = useState<Tax[] | null>(null);
  const [locations, setLocations] = useState<Location[]>([]);
  const [editing, setEditing] = useState<Tax | "new" | null>(null);
  const canEdit = can(me, "settings.edit");

  const load = useCallback(async () => {
    const [list, places] = await Promise.all([
      request<Tax[]>("GET", "taxes"),
      request<Location[]>("GET", "branches"),
    ]);
    setTaxes(list.data ?? []);
    setLocations(places.data ?? []);
  }, [request]);

  useEffect(() => {
    let live = true;
    Promise.all([
      request<Tax[]>("GET", "taxes"),
      request<Location[]>("GET", "branches"),
    ]).then(([list, places]) => {
      if (!live) return;
      setTaxes(list.data ?? []);
      setLocations(places.data ?? []);
    });
    return () => {
      live = false;
    };
  }, [request]);

  const list = useLocalPages("taxes", taxes);

  async function remove(tax: Tax) {
    const ok = await feedback.confirm({
      title: `Delete ${tax.name}?`,
      message:
        "New sales won't charge it. Past receipts keep the tax they were charged.",
      confirmLabel: "Delete tax",
      danger: true,
    });
    if (!ok) return;
    const { error } = await request("DELETE", `taxes/${tax.id}`);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${tax.name} deleted`);
    await load();
  }

  const where = (tax: Tax) =>
    tax.all_locations
      ? "All locations"
      : locations
          .filter((l) => tax.branch_ids.includes(l.id))
          .map((l) => l.name)
          .join(", ") || "No locations";

  return (
    <SettingsFrame
      shop={shop}
      active="/settings/taxes"
      title="Taxes"
      subtitle="Sales tax and excise tax charged at checkout."
      actions={
        canEdit && (
          <button
            onClick={() => setEditing("new")}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="plus" className="h-4 w-4" />
            Add tax
          </button>
        )
      }
    >
      <Card
        title={
          taxes
            ? `${taxes.length} tax${taxes.length === 1 ? "" : "es"}`
            : "Taxes"
        }
        subtitle="Products get these taxes by default; you can turn a tax off for a product later."
        flush
      >
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead className="border-y border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
              <tr>
                <th className="px-6 py-3">Name</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3 text-right">Rate</th>
                <th className="px-4 py-3">Locations</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-6 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {!taxes && (
                <tr>
                  <td colSpan={6} className="px-6 py-3">
                    <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
                  </td>
                </tr>
              )}
              {taxes?.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-6 py-10 text-center">
                    <p className="font-semibold text-navy">No taxes yet</p>
                    <p className="mt-1 text-sm text-muted">
                      Add your state and local sales tax, e.g. “Texas sales tax
                      8.25%”.
                    </p>
                  </td>
                </tr>
              )}
              {list.rows?.map((tax) => (
                <tr key={tax.id} className={tax.is_active ? "" : "text-muted"}>
                  <td className="px-6 py-3">
                    <p className="font-semibold text-navy">{tax.name}</p>
                    {tax.included_in_price && (
                      <p className="text-xs text-muted">Included in prices</p>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                        tax.kind === "excise"
                          ? "bg-active text-on-active"
                          : "bg-slate-100 text-navy"
                      }`}
                    >
                      {tax.kind === "excise" ? "Excise" : "Sales tax"}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {rateText(tax)}
                  </td>
                  <td className="max-w-[220px] truncate px-4 py-3">
                    {where(tax)}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`text-xs font-semibold ${tax.is_active ? "text-teal" : "text-muted"}`}
                    >
                      {tax.is_active ? "Active" : "Off"}
                    </span>
                  </td>
                  <td className="px-6 py-3">
                    {canEdit && (
                      <div className="flex justify-end gap-2">
                        <button
                          onClick={() => setEditing(tax)}
                          className="rounded-lg px-3 py-1.5 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                        >
                          Edit
                        </button>
                        <button
                          onClick={() => remove(tax)}
                          className="rounded-lg px-3 py-1.5 text-xs font-semibold text-rose-600 ring-1 ring-slate-200 hover:bg-slate-50"
                        >
                          Delete
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <TablePager
          {...list.pager}
          exportAs={exportOf<Tax>(
            "taxes",
            [
              ["Name", (t) => t.name],
              ["Type", (t) => (t.kind === "excise" ? "Excise" : "Sales tax")],
              ["Rate", rateText],
              ["Included in prices", (t) => t.included_in_price],
              ["Locations", where],
              ["Active", (t) => t.is_active],
            ],
            () => taxes,
          )}
        />
      </Card>

      <Card
        title="About vape excise taxes"
        subtitle="Many states tax e-cigarettes on top of sales tax"
      >
        <p className="text-sm text-muted">
          Add each one as an <strong className="text-navy">excise</strong> tax:
          a percent of the price, a fixed amount per item, or an amount per ml
          of e-liquid. Check your state&apos;s current rate; it changes often.
        </p>
      </Card>

      {editing && (
        <TaxDialog
          tax={editing === "new" ? null : editing}
          locations={locations}
          onClose={() => setEditing(null)}
          onSaved={async (message) => {
            setEditing(null);
            feedback.toast(message);
            await load();
          }}
          save={(body) =>
            editing === "new"
              ? request<Tax>("POST", "taxes", body)
              : request<Tax>("PATCH", `taxes/${editing.id}`, body)
          }
        />
      )}
    </SettingsFrame>
  );
}

function TaxDialog({
  tax,
  locations,
  onClose,
  onSaved,
  save,
}: {
  tax: Tax | null;
  locations: Location[];
  onClose: () => void;
  onSaved: (message: string) => Promise<void>;
  save: (body: Omit<Tax, "id">) => Promise<{ error: string | null }>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [kind, setKind] = useState<Tax["kind"]>(tax?.kind ?? "sales");
  const [rateType, setRateType] = useState<Tax["rate_type"]>(
    tax?.rate_type ?? "percent",
  );
  const [included, setIncluded] = useState(tax?.included_in_price ?? false);
  const [active, setActive] = useState(tax?.is_active ?? true);
  const [allLocations, setAllLocations] = useState(tax?.all_locations ?? true);
  const [picked, setPicked] = useState<string[]>(tax?.branch_ids ?? []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const name = ((form.get("name") as string) ?? "").trim();
    setBusy(true);
    setError(null);
    const result = await save({
      name,
      kind,
      rate_type: kind === "sales" ? "percent" : rateType,
      rate: ((form.get("rate") as string) ?? "").trim(),
      included_in_price: included,
      all_locations: allLocations,
      branch_ids: allLocations ? [] : picked,
      is_active: active,
    });
    setBusy(false);
    if (result.error) {
      setError(result.error);
      return;
    }
    await onSaved(tax ? `${name} saved` : `${name} added`);
  }

  const unit = kind === "sales" || rateType === "percent" ? "%" : "$";

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <form
        onSubmit={submit}
        className="dialog-in relative max-h-[90vh] w-full max-w-lg space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
      >
        <h2 className="text-lg font-bold text-navy">
          {tax ? "Edit tax" : "Add tax"}
        </h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <TextInput
          label="Tax name"
          name="name"
          defaultValue={tax?.name}
          required
          minLength={2}
          maxLength={60}
          autoFocus
          placeholder="e.g. Texas sales tax"
          hint="Printed on receipts"
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectInput
            label="Type"
            value={kind}
            onChange={(e) => setKind(e.target.value as Tax["kind"])}
            options={[
              ["sales", "Sales tax"],
              ["excise", "Excise tax (vape / tobacco)"],
            ]}
          />
          {kind === "excise" ? (
            <SelectInput
              label="Charged as"
              value={rateType}
              onChange={(e) => setRateType(e.target.value as Tax["rate_type"])}
              options={[
                ["percent", "Percent of price"],
                ["per_unit", "Fixed amount per item"],
                ["per_ml", "Amount per ml of e-liquid"],
              ]}
            />
          ) : (
            <span />
          )}
        </div>
        <TextInput
          label={`Rate (${unit})`}
          name="rate"
          type="number"
          inputMode="decimal"
          min="0.0001"
          max={unit === "%" ? "100" : "1000"}
          step="0.0001"
          defaultValue={tax ? Number(tax.rate).toString() : ""}
          required
          placeholder={unit === "%" ? "e.g. 8.25" : "e.g. 0.05"}
        />
        <div className="divide-y divide-slate-100">
          <Toggle
            label="Price includes this tax"
            description="Off (usual in the US): the tax is added on top of the price at checkout."
            checked={included}
            onChange={setIncluded}
          />
          <Toggle
            label="All locations"
            description="Also applies to locations you add later."
            checked={allLocations}
            onChange={setAllLocations}
          />
          {tax && (
            <Toggle
              label="Active"
              description="Turn off to stop charging it without deleting it."
              checked={active}
              onChange={setActive}
            />
          )}
        </div>
        {!allLocations && (
          <fieldset className="rounded-xl border border-slate-200 p-4">
            <legend className="px-1 text-xs font-semibold text-muted">
              Charge it at
            </legend>
            <div className="flex flex-wrap gap-2">
              {locations.map((l) => {
                const on = picked.includes(l.id);
                return (
                  <button
                    key={l.id}
                    type="button"
                    aria-pressed={on}
                    onClick={() =>
                      setPicked((list) =>
                        on ? list.filter((id) => id !== l.id) : [...list, l.id],
                      )
                    }
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ${
                      on
                        ? "bg-accent text-white ring-accent"
                        : "text-navy ring-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    {l.name}
                  </button>
                );
              })}
            </div>
          </fieldset>
        )}
        <div className="flex justify-end gap-3 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>
            {tax ? "Save changes" : "Add tax"}
          </SaveButton>
        </div>
      </form>
    </div>,
    document.body,
  );
}
