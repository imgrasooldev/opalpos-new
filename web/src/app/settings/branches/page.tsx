"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, SelectInput, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { SettingsFrame } from "@/components/settings-frame";
import { can, useShop } from "@/components/shop-shell";
import { US_STATE_OPTIONS } from "@/lib/us-states";

type Hours = { day: number; open: string; close: string; closed: boolean };
type Branch = {
  id: string;
  name: string;
  address: string | null;
  address_line2: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
  phone: string | null;
  hours: Hours[] | null;
  price_list_id: string | null;
  is_active: boolean;
  created_at: string;
};
type BranchBody = Omit<
  Branch,
  "id" | "is_active" | "created_at" | "price_list_id"
> & { price_list_id?: string | null };
type PriceList = { id: string; name: string; is_active: boolean };

const DAYS = [
  "Sunday",
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
];
const DEFAULT_HOURS: Hours[] = DAYS.map((_, day) => ({
  day,
  open: "09:00",
  close: "21:00",
  closed: false,
}));

function oneLine(branch: Branch): string {
  const cityLine = [
    branch.city,
    [branch.state, branch.postal_code].filter(Boolean).join(" "),
  ]
    .filter(Boolean)
    .join(", ");
  return [branch.address, branch.address_line2, cityLine]
    .filter(Boolean)
    .join(", ");
}

function time12(value: string): string {
  const [h, m] = value.split(":").map(Number);
  const suffix = h >= 12 && h < 24 ? "PM" : "AM";
  return `${h % 12 || 12}:${String(m).padStart(2, "0")} ${suffix}`;
}

function hoursSummary(hours: Hours[] | null): string {
  if (!hours) return "Hours not set";
  const open = hours.filter((h) => !h.closed);
  if (open.length === 0) return "Closed all week";
  const same = open.every(
    (h) => h.open === open[0].open && h.close === open[0].close,
  );
  const days = open.length === 7 ? "Every day" : `${open.length} days a week`;
  return same
    ? `${days}, ${time12(open[0].open)} – ${time12(open[0].close)}`
    : `${days}, hours vary`;
}

export default function LocationsPage() {
  const shop = useShop();
  const { request, me } = shop;
  const feedback = useFeedback();
  const [branches, setBranches] = useState<Branch[] | null>(null);
  const [editing, setEditing] = useState<Branch | "new" | null>(null);
  const canAdd = can(me, "branches.add");
  const canEdit = can(me, "branches.edit");
  // Price lists are part of Items; without that permission the field is hidden and left as it is.
  const seesPrices = can(me, "products.view");
  const [priceLists, setPriceLists] = useState<PriceList[]>([]);

  const load = useCallback(async () => {
    const { data } = await request<Branch[]>("GET", "branches");
    setBranches(data ?? []);
  }, [request]);

  useEffect(() => {
    let active = true;
    request<Branch[]>("GET", "branches").then(
      ({ data }) => active && setBranches(data ?? []),
    );
    if (seesPrices)
      request<PriceList[]>("GET", "price-lists").then(
        ({ data }) => active && setPriceLists(data ?? []),
      );
    return () => {
      active = false;
    };
  }, [request, seesPrices]);

  async function toggle(branch: Branch) {
    const turningOff = branch.is_active;
    const ok = await feedback.confirm({
      title: turningOff
        ? `Close ${branch.name}?`
        : `Open ${branch.name} again?`,
      message: turningOff
        ? "It stays in your reports, but staff can't pick it for new sales."
        : "Staff can pick this location again.",
      confirmLabel: turningOff ? "Close location" : "Open location",
      danger: turningOff,
    });
    if (!ok) return;
    const { error } = await request("PATCH", `branches/${branch.id}`, {
      is_active: !branch.is_active,
    });
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(
      turningOff ? `${branch.name} closed` : `${branch.name} is open`,
    );
    await load();
  }

  const activeCount = branches?.filter((b) => b.is_active).length ?? 0;

  return (
    <SettingsFrame
      shop={shop}
      active="/settings/branches"
      title="Locations"
      subtitle="Every store of your business, with its address and opening hours."
      actions={
        canAdd && (
          <button
            onClick={() => setEditing("new")}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="plus" className="h-4 w-4" />
            Add location
          </button>
        )
      }
    >
      <Card
        title={
          branches
            ? `${branches.length} location${branches.length === 1 ? "" : "s"}`
            : "Locations"
        }
        subtitle={branches ? `${activeCount} open` : undefined}
        flush
      >
        <ul className="divide-y divide-slate-100">
          {!branches &&
            [0, 1].map((i) => (
              <li key={i} className="px-6 py-4">
                <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
              </li>
            ))}
          {branches?.map((branch) => (
            <li
              key={branch.id}
              className="flex flex-wrap items-center gap-4 px-6 py-4"
            >
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
                <Icon name="store" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold text-navy">
                  {branch.name}
                </p>
                <p className="truncate text-xs text-muted">
                  {oneLine(branch) || "No address yet"}
                </p>
                <p className="mt-0.5 truncate text-xs text-muted">
                  {[
                    branch.phone,
                    hoursSummary(branch.hours),
                    priceLists.find((p) => p.id === branch.price_list_id)
                      ? `Prices: ${priceLists.find((p) => p.id === branch.price_list_id)?.name}`
                      : null,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </div>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${
                  branch.is_active
                    ? "bg-teal/10 text-teal"
                    : "bg-slate-100 text-muted"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${branch.is_active ? "bg-teal" : "bg-slate-400"}`}
                />
                {branch.is_active ? "Open" : "Closed"}
              </span>
              {canEdit && (
                <div className="flex gap-2">
                  <button
                    onClick={() => setEditing(branch)}
                    className="rounded-lg px-3 py-1.5 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                  >
                    Edit
                  </button>
                  <button
                    onClick={() => toggle(branch)}
                    disabled={branch.is_active && activeCount <= 1}
                    title={
                      branch.is_active && activeCount <= 1
                        ? "You need at least one open location"
                        : undefined
                    }
                    className="rounded-lg px-3 py-1.5 text-xs font-semibold text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40"
                  >
                    {branch.is_active ? "Close" : "Open"}
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </Card>

      {editing && (
        <LocationDialog
          branch={editing === "new" ? null : editing}
          priceLists={seesPrices ? priceLists : null}
          onClose={() => setEditing(null)}
          onSaved={async (message) => {
            setEditing(null);
            feedback.toast(message);
            await load();
          }}
          save={(body) =>
            editing === "new"
              ? request<Branch>("POST", "branches", body)
              : request<Branch>("PATCH", `branches/${editing.id}`, body)
          }
        />
      )}
    </SettingsFrame>
  );
}

function LocationDialog({
  branch,
  priceLists,
  onClose,
  onSaved,
  save,
}: {
  branch: Branch | null;
  priceLists: PriceList[] | null;
  onClose: () => void;
  onSaved: (message: string) => Promise<void>;
  save: (body: BranchBody) => Promise<{ error: string | null }>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hours, setHours] = useState<Hours[]>(branch?.hours ?? DEFAULT_HOURS);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  function setDay(day: number, change: Partial<Hours>) {
    setHours((list) =>
      list.map((h) => (h.day === day ? { ...h, ...change } : h)),
    );
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) =>
      ((form.get(name) as string | null) ?? "").trim();
    setBusy(true);
    setError(null);
    const name = text("name");
    const result = await save({
      name,
      address: text("address") || null,
      address_line2: text("address_line2") || null,
      city: text("city") || null,
      state: text("state") || null,
      postal_code: text("postal_code") || null,
      phone: text("phone") || null,
      hours,
      ...(priceLists ? { price_list_id: text("price_list_id") || null } : {}),
    });
    setBusy(false);
    if (result.error) {
      setError(result.error);
      return;
    }
    await onSaved(branch ? `${name} saved` : `${name} added`);
  }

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
        className="dialog-in relative max-h-[90vh] w-full max-w-2xl space-y-5 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
      >
        <h2 className="text-lg font-bold text-navy">
          {branch ? "Edit location" : "Add location"}
        </h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <div className="grid gap-4 sm:grid-cols-6">
          <TextInput
            label="Location name"
            name="name"
            maxLength={150}
            defaultValue={branch?.name}
            required
            minLength={2}
            autoFocus
            placeholder="e.g. Downtown"
            className="sm:col-span-3"
          />
          <TextInput
            label="Phone"
            name="phone"
            maxLength={30}
            type="tel"
            defaultValue={branch?.phone ?? ""}
            className="sm:col-span-3"
          />
          <TextInput
            label="Street address"
            name="address"
            maxLength={500}
            defaultValue={branch?.address ?? ""}
            placeholder="e.g. 1200 Congress Ave"
            className="sm:col-span-6"
          />
          <TextInput
            label="Apt, suite, unit (optional)"
            name="address_line2"
            maxLength={200}
            defaultValue={branch?.address_line2 ?? ""}
            className="sm:col-span-6"
          />
          <TextInput
            label="City"
            name="city"
            maxLength={100}
            defaultValue={branch?.city ?? ""}
            className="sm:col-span-3"
          />
          <SelectInput
            label="State"
            name="state"
            defaultValue={branch?.state ?? ""}
            options={[["", "Select…"], ...US_STATE_OPTIONS]}
            className="sm:col-span-2"
          />
          <TextInput
            label="ZIP code"
            name="postal_code"
            pattern="\d{5}(-\d{4})?"
            maxLength={10}
            title="5-digit ZIP, or ZIP+4 like 78701-1234"
            defaultValue={branch?.postal_code ?? ""}
            inputMode="numeric"
            className="sm:col-span-1"
          />
          {priceLists && (
            <SelectInput
              label="Selling price group at this location"
              name="price_list_id"
              defaultValue={branch?.price_list_id ?? ""}
              options={[
                ["", "Normal item prices"],
                ...priceLists
                  .filter((p) => p.is_active || p.id === branch?.price_list_id)
                  .map((p): [string, string] => [
                    p.id,
                    p.is_active ? p.name : `${p.name} (off)`,
                  ]),
              ]}
              hint="E.g. a store in a pricier area. Items in the group sell at its price here; the rest at their normal price. Make groups in Products → Selling price groups."
              className="sm:col-span-6"
            />
          )}
        </div>

        <fieldset className="rounded-xl border border-slate-200 p-4">
          <legend className="px-1 text-xs font-semibold text-muted">
            Opening hours
          </legend>
          <ul className="space-y-2">
            {hours.map((h) => (
              <li
                key={h.day}
                className="flex flex-wrap items-center gap-3 text-sm"
              >
                <span className="w-24 font-semibold text-navy">
                  {DAYS[h.day]}
                </span>
                <label className="flex items-center gap-2 text-xs text-muted">
                  <input
                    type="checkbox"
                    checked={!h.closed}
                    onChange={(e) =>
                      setDay(h.day, { closed: !e.target.checked })
                    }
                    className="h-4 w-4 accent-accent"
                  />
                  Open
                </label>
                {h.closed ? (
                  <span className="text-xs text-muted">Closed</span>
                ) : (
                  <span className="flex items-center gap-2">
                    <input
                      type="time"
                      required
                      value={h.open}
                      onChange={(e) => setDay(h.day, { open: e.target.value })}
                      aria-label={`${DAYS[h.day]} opens`}
                      className="h-9 rounded-lg border border-slate-200 px-2 text-sm"
                    />
                    <span className="text-muted">to</span>
                    <input
                      type="time"
                      required
                      min={h.open || undefined}
                      value={h.close}
                      onChange={(e) => setDay(h.day, { close: e.target.value })}
                      aria-label={`${DAYS[h.day]} closes`}
                      className="h-9 rounded-lg border border-slate-200 px-2 text-sm"
                    />
                  </span>
                )}
                {h.day === 1 && !h.closed && (
                  <button
                    type="button"
                    onClick={() =>
                      setHours((list) =>
                        list.map((d) =>
                          d.closed ? d : { ...d, open: h.open, close: h.close },
                        ),
                      )
                    }
                    className="text-xs font-semibold text-accent hover:underline"
                  >
                    Copy to all open days
                  </button>
                )}
              </li>
            ))}
          </ul>
        </fieldset>

        <div className="flex justify-end gap-3 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>
            {branch ? "Save changes" : "Add location"}
          </SaveButton>
        </div>
      </form>
    </div>,
    document.body,
  );
}
