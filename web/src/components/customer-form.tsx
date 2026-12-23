"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { SelectInput, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import type { Shop } from "@/components/shop-shell";
import type { PriceList } from "@/lib/catalog";
import {
  ageOn,
  readIdBarcode,
  showPhone,
  typePhone,
  type Customer,
  type Group,
  type IdCard,
} from "@/lib/customers";
import { US_STATE_OPTIONS } from "@/lib/us-states";

type Draft = {
  first_name: string;
  last_name: string;
  phone: string;
  email: string;
  birthday: string;
  company: string;
  address: string;
  address_line2: string;
  city: string;
  state: string;
  postal_code: string;
  note: string;
  price_list_id: string;
  tax_exempt: boolean;
  tax_exempt_id: string;
  email_marketing: boolean;
  sms_marketing: boolean;
  group_ids: string[];
};

function draftOf(c: Customer | null): Draft {
  return {
    first_name: c?.first_name ?? "",
    last_name: c?.last_name ?? "",
    phone: c?.phone ? showPhone(c.phone) : "",
    email: c?.email ?? "",
    birthday: c?.birthday ?? "",
    company: c?.company ?? "",
    address: c?.address ?? "",
    address_line2: c?.address_line2 ?? "",
    city: c?.city ?? "",
    state: c?.state ?? "",
    postal_code: c?.postal_code ?? "",
    note: c?.note ?? "",
    price_list_id: c?.price_list_id ?? "",
    tax_exempt: c?.tax_exempt ?? false,
    tax_exempt_id: c?.tax_exempt_id ?? "",
    email_marketing: c?.email_marketing ?? false,
    sms_marketing: c?.sms_marketing ?? false,
    group_ids: c?.group_ids ?? [],
  };
}

const orNull = (v: string) => v.trim() || null;

/** Add or edit a customer. "Scan ID" fills the form from the barcode on a driver's license. */
export function CustomerDialog({
  shop,
  customer,
  groups,
  priceLists,
  onClose,
  onSaved,
}: {
  shop: Shop;
  customer: Customer | null;
  groups: Group[];
  priceLists: PriceList[];
  onClose: () => void;
  onSaved: (customer: Customer) => Promise<void> | void;
}) {
  const { request } = shop;
  const [draft, setDraft] = useState<Draft>(() => draftOf(customer));
  const [scanning, setScanning] = useState(false);
  const [card, setCard] = useState<IdCard | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) =>
      event.key === "Escape" && !scanning && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose, scanning]);

  function patch(change: Partial<Draft>) {
    setDraft((d) => ({ ...d, ...change }));
  }

  function fillFromCard(id: IdCard) {
    setCard(id);
    setScanning(false);
    patch({
      first_name: id.first_name ?? draft.first_name,
      last_name: id.last_name ?? draft.last_name,
      birthday: id.birthday ?? draft.birthday,
      address: id.address ?? draft.address,
      address_line2: id.address_line2 ?? draft.address_line2,
      city: id.city ?? draft.city,
      state: id.state ?? draft.state,
      postal_code: id.postal_code ?? draft.postal_code,
    });
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const body = {
      first_name: orNull(draft.first_name),
      last_name: orNull(draft.last_name),
      phone: orNull(draft.phone),
      email: orNull(draft.email),
      birthday: orNull(draft.birthday),
      company: orNull(draft.company),
      address: orNull(draft.address),
      address_line2: orNull(draft.address_line2),
      city: orNull(draft.city),
      state: orNull(draft.state),
      postal_code: orNull(draft.postal_code),
      note: orNull(draft.note),
      price_list_id: orNull(draft.price_list_id),
      tax_exempt: draft.tax_exempt,
      tax_exempt_id: draft.tax_exempt ? orNull(draft.tax_exempt_id) : null,
      email_marketing: draft.email_marketing && Boolean(draft.email.trim()),
      sms_marketing: draft.sms_marketing && Boolean(draft.phone.trim()),
      group_ids: draft.group_ids,
      id_checked: card !== null,
      source: card ? "id_scan" : "manual",
    };
    const { data, error: problem } = customer
      ? await request<Customer>("PUT", `customers/${customer.id}`, body)
      : await request<Customer>("POST", "customers", body);
    setBusy(false);
    if (problem || !data) {
      setError(problem ?? "Couldn't save the customer.");
      return;
    }
    await onSaved(data);
  }

  const age = draft.birthday ? ageOn(draft.birthday) : null;
  const expired = card?.expires
    ? card.expires < new Date().toISOString().slice(0, 10)
    : false;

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
        className="dialog-in relative max-h-[92vh] w-full max-w-2xl space-y-5 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-bold text-navy">
              {customer ? "Edit customer" : "Add customer"}
            </h2>
            <p className="text-xs text-muted">
              A phone number is enough. Scan their ID to fill in the rest.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setScanning(true)}
            className="inline-flex h-10 shrink-0 items-center gap-2 rounded-xl bg-active px-4 text-sm font-semibold text-on-active hover:bg-active/80"
          >
            <Icon name="shield" className="h-4 w-4" />
            Scan ID
          </button>
        </div>

        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        {card && (
          <div
            className={`rounded-xl px-4 py-3 text-sm ${
              (age !== null && age < 21) || expired
                ? "bg-rose-50 text-rose-700"
                : "bg-teal/10 text-teal"
            }`}
          >
            <p className="font-semibold">
              {age !== null && age < 21
                ? `Under 21 (age ${age}). Don't sell tobacco or vape products.`
                : expired
                  ? "This ID has expired. Ask for a valid ID."
                  : `ID checked · age ${age ?? "?"}`}
            </p>
            <p className="text-xs opacity-80">
              Name, birthday and address were filled in from the ID. The ID
              number isn&apos;t saved.
            </p>
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-6">
          <TextInput
            label="First name"
            value={draft.first_name}
            name="first_name"
            onChange={(e) => patch({ first_name: e.target.value })}
            maxLength={80}
            autoFocus
            className="sm:col-span-3"
          />
          <TextInput
            label="Last name"
            value={draft.last_name}
            name="last_name"
            onChange={(e) => patch({ last_name: e.target.value })}
            maxLength={80}
            className="sm:col-span-3"
          />
          <TextInput
            label="Phone"
            type="tel"
            inputMode="tel"
            value={draft.phone}
            name="phone"
            maxLength={30}
            onChange={(e) => patch({ phone: typePhone(e.target.value) })}
            placeholder="(212) 555-0123"
            className="sm:col-span-3"
          />
          <TextInput
            label="Email"
            type="email"
            value={draft.email}
            name="email"
            maxLength={254}
            onChange={(e) => patch({ email: e.target.value })}
            className="sm:col-span-3"
          />
          <TextInput
            label="Birthday"
            type="date"
            value={draft.birthday}
            name="birthday"
            min="1900-01-01"
            onChange={(e) => patch({ birthday: e.target.value })}
            max={new Date().toISOString().slice(0, 10)}
            hint={
              age !== null
                ? `Age ${age}`
                : "For birthday offers and 21+ checks."
            }
            className="sm:col-span-2"
          />
          <TextInput
            label="Company (optional)"
            value={draft.company}
            name="company"
            onChange={(e) => patch({ company: e.target.value })}
            maxLength={150}
            className="sm:col-span-4"
          />
        </div>

        <fieldset className="rounded-xl border border-slate-200 p-4">
          <legend className="px-1 text-xs font-semibold text-muted">
            Messages (only with the customer&apos;s OK)
          </legend>
          <div className="space-y-3">
            <Toggle
              checked={draft.sms_marketing}
              disabled={!draft.phone.trim()}
              onChange={(v) => patch({ sms_marketing: v })}
              label="Text messages (SMS)"
              help="Deals and news by text. The customer must agree; they can reply STOP any time."
            />
            <Toggle
              checked={draft.email_marketing}
              disabled={!draft.email.trim()}
              onChange={(v) => patch({ email_marketing: v })}
              label="Email"
              help="Deals and news by email, with an unsubscribe link."
            />
          </div>
        </fieldset>

        {groups.length > 0 && (
          <div>
            <span className="text-xs font-semibold text-muted">Groups</span>
            <div className="mt-1.5 flex flex-wrap gap-2">
              {groups.map((g) => {
                const on = draft.group_ids.includes(g.id);
                return (
                  <button
                    key={g.id}
                    type="button"
                    aria-pressed={on}
                    onClick={() =>
                      patch({
                        group_ids: on
                          ? draft.group_ids.filter((x) => x !== g.id)
                          : [...draft.group_ids, g.id],
                      })
                    }
                    className={`rounded-full px-3 py-1.5 text-xs font-semibold ring-1 ${
                      on
                        ? "bg-accent text-white ring-accent"
                        : "bg-white text-navy ring-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    {g.name}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <details
          className="rounded-xl border border-slate-200 p-4"
          open={Boolean(
            draft.address ||
            draft.city ||
            draft.state ||
            draft.postal_code ||
            draft.price_list_id ||
            draft.tax_exempt ||
            draft.note,
          )}
        >
          <summary className="cursor-pointer text-sm font-semibold text-navy">
            Address, prices and notes
          </summary>
          <div className="mt-4 grid gap-4 sm:grid-cols-6">
            <TextInput
              label="Street address"
              value={draft.address}
              name="address"
              onChange={(e) => patch({ address: e.target.value })}
              maxLength={200}
              className="sm:col-span-6"
            />
            <TextInput
              label="Apt, suite, unit"
              value={draft.address_line2}
              onChange={(e) => patch({ address_line2: e.target.value })}
              maxLength={200}
              className="sm:col-span-6"
            />
            <TextInput
              label="City"
              value={draft.city}
              name="city"
              onChange={(e) => patch({ city: e.target.value })}
              maxLength={100}
              className="sm:col-span-3"
            />
            <SelectInput
              label="State"
              value={draft.state}
              name="state"
              onChange={(e) => patch({ state: e.target.value })}
              options={[["", "Select…"], ...US_STATE_OPTIONS]}
              className="sm:col-span-2"
            />
            <TextInput
              label="ZIP"
              value={draft.postal_code}
              name="postal_code"
              pattern="\d{5}(-\d{4})?"
              maxLength={10}
              title="5-digit ZIP, or ZIP+4 like 78701-1234"
              onChange={(e) => patch({ postal_code: e.target.value })}
              inputMode="numeric"
              className="sm:col-span-1"
            />
            {priceLists.length > 0 && (
              <SelectInput
                label="Prices for this customer"
                value={draft.price_list_id}
                name="price_list_id"
                onChange={(e) => patch({ price_list_id: e.target.value })}
                options={[
                  ["", "Normal prices"],
                  ...priceLists
                    .filter((p) => p.is_active || p.id === draft.price_list_id)
                    .map((p): [string, string] => [p.id, p.name]),
                ]}
                hint="E.g. Wholesale. Used at checkout before the location's prices."
                className="sm:col-span-6"
              />
            )}
            <div className="sm:col-span-6">
              <Toggle
                checked={draft.tax_exempt}
                onChange={(v) => patch({ tax_exempt: v })}
                label="Tax exempt"
                help="Resale certificate on file (e.g. a store buying wholesale)."
              />
              {draft.tax_exempt && (
                <TextInput
                  label="Certificate / permit number"
                  value={draft.tax_exempt_id}
                  name="tax_exempt_id"
                  onChange={(e) => patch({ tax_exempt_id: e.target.value })}
                  maxLength={50}
                  className="mt-3"
                />
              )}
            </div>
            <label className="block sm:col-span-6">
              <span className="text-xs font-semibold text-muted">Note</span>
              <textarea
                value={draft.note}
                name="note"
                onChange={(e) => patch({ note: e.target.value })}
                maxLength={2000}
                rows={3}
                placeholder="e.g. Likes mango flavors; asks for 50 mg"
                className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
              />
            </label>
          </div>
        </details>

        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy}
            className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90 disabled:opacity-60"
          >
            {busy ? "Saving…" : customer ? "Save" : "Add customer"}
          </button>
        </div>
      </form>

      {scanning && (
        <ScanId onCard={fillFromCard} onClose={() => setScanning(false)} />
      )}
    </div>,
    document.body,
  );
}

function Toggle({
  checked,
  onChange,
  label,
  help,
  disabled = false,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  label: string;
  help: string;
  disabled?: boolean;
}) {
  return (
    <label
      className={`flex items-start gap-3 ${disabled ? "opacity-50" : "cursor-pointer"}`}
    >
      <input
        type="checkbox"
        checked={checked && !disabled}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 h-4 w-4 accent-accent"
      />
      <span>
        <span className="block text-sm font-semibold text-navy">{label}</span>
        <span className="block text-xs text-muted">
          {disabled ? "Add the contact detail first." : help}
        </span>
      </span>
    </label>
  );
}

/**
 * A 2D barcode scanner types the license's PDF417 barcode like a keyboard.
 * The box catches it; when the typing stops the card is read.
 */
function ScanId({
  onCard,
  onClose,
}: {
  onCard: (card: IdCard) => void;
  onClose: () => void;
}) {
  const box = useRef<HTMLTextAreaElement>(null);
  const [text, setText] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    box.current?.focus();
  }, []);

  useEffect(() => {
    if (!text) return;
    const timer = setTimeout(() => {
      const card = readIdBarcode(text);
      if (card) onCard(card);
      else {
        setProblem(
          "That didn't look like a driver's license or ID barcode. Scan the big barcode on the back.",
        );
        setText("");
      }
    }, 400);
    return () => clearTimeout(timer);
  }, [text, onCard]);

  return (
    <div className="absolute inset-0 z-10 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-overlay" onClick={onClose} />
      <div className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 text-center shadow-2xl">
        <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-accent/10 text-accent">
          <Icon name="shield" className="h-7 w-7" />
        </span>
        <div>
          <h3 className="text-lg font-bold text-navy">Scan the ID</h3>
          <p className="text-sm text-muted">
            Scan the barcode on the back of the driver&apos;s license or state
            ID with your 2D scanner.
          </p>
        </div>
        {problem && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {problem}
          </p>
        )}
        <textarea
          ref={box}
          value={text}
          onChange={(e) => {
            setProblem(null);
            setText(e.target.value);
          }}
          onBlur={() => box.current?.focus()}
          aria-label="Scanner input"
          rows={2}
          className="w-full resize-none rounded-xl border border-dashed border-slate-300 bg-slate-50 px-3 py-2 text-center text-xs text-muted outline-none"
          placeholder="Waiting for the scanner…"
        />
        <button
          type="button"
          onClick={onClose}
          className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
        >
          Cancel
        </button>
      </div>
    </div>
  );
}

export function Initials({ name }: { name: string }) {
  const letters = name.startsWith("(")
    ? "#"
    : name
        .split(/\s+/)
        .slice(0, 2)
        .map((w) => w[0]?.toUpperCase() ?? "")
        .join("");
  return (
    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-accent/10 text-xs font-bold text-accent">
      {letters || "?"}
    </span>
  );
}
