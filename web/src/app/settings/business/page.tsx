"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { DownloadDataCard } from "@/components/download-data";
import { useFeedback } from "@/components/feedback";
import {
  SaveButton,
  SelectInput,
  TextInput,
  TimezoneSelect,
} from "@/components/form-bits";
import { SettingsFrame } from "@/components/settings-frame";
import { can, useShop } from "@/components/shop-shell";
import { US_STATE_OPTIONS } from "@/lib/us-states";

type Business = {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  currency: string;
  timezone: string;
  legal_name: string | null;
  website: string | null;
  tax_id: string | null;
  address_line1: string | null;
  address_line2: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
  country: string;
  logo: string | null;
  date_format: string;
  time_format: string;
  fiscal_year_start: number;
  week_start: string;
  created_at: string;
  slug: string;
  store_url: string | null;
};

const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];
const MAX_LOGO_BYTES = 300 * 1024;

export default function BusinessSettingsPage() {
  const shop = useShop();
  const { request, me } = shop;
  const feedback = useFeedback();
  const [business, setBusiness] = useState<Business | null>(null);
  const [logo, setLogo] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Bumped after a save so the form shows what the server stored (e.g. the EIN as 12-3456789).
  const [version, setVersion] = useState(0);
  const fileInput = useRef<HTMLInputElement>(null);
  const canEdit = can(me, "settings.edit");
  const isOwner = me?.role === "owner";

  useEffect(() => {
    request<Business>("GET", "business").then(({ data }) => {
      setBusiness(data);
      setLogo(data?.logo ?? null);
    });
  }, [request]);

  function pickLogo(file: File | undefined) {
    if (!file) return;
    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
      feedback.toast("Use a PNG, JPG or WebP image", "error");
      return;
    }
    if (file.size > MAX_LOGO_BYTES) {
      feedback.toast("The logo must be under 300 KB", "error");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => setLogo(reader.result as string);
    reader.readAsDataURL(file);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) =>
      ((form.get(name) as string | null) ?? "").trim();
    const optional = (name: string) => text(name) || null;
    setBusy(true);
    const { data, error } = await request<Business>("PATCH", "business", {
      name: text("name"),
      legal_name: optional("legal_name"),
      email: optional("email"),
      phone: optional("phone"),
      website: optional("website"),
      tax_id: optional("tax_id"),
      address_line1: optional("address_line1"),
      address_line2: optional("address_line2"),
      city: optional("city"),
      state: optional("state"),
      postal_code: optional("postal_code"),
      logo,
      timezone: text("timezone"),
      date_format: text("date_format"),
      time_format: text("time_format"),
      fiscal_year_start: Number(text("fiscal_year_start")),
      week_start: text("week_start"),
    });
    setBusy(false);
    if (error || !data) {
      feedback.toast(error ?? "Couldn't save", "error");
      return;
    }
    setBusiness(data);
    setLogo(data.logo);
    setVersion((v) => v + 1);
    feedback.toast("Business details saved");
  }

  return (
    <SettingsFrame
      shop={shop}
      active="/settings/business"
      title="Business"
      subtitle="Your shop's profile. It is printed on receipts and invoices."
    >
      {!business ? (
        <div className="h-96 animate-pulse rounded-2xl bg-slate-100" />
      ) : (
        <form key={version} onSubmit={save} className="space-y-6">
          <Card
            title="Profile"
            subtitle="How customers and the IRS know your business"
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="flex items-center gap-4 sm:col-span-2">
                <span className="flex h-20 w-20 shrink-0 items-center justify-center overflow-hidden rounded-2xl bg-slate-50 ring-1 ring-slate-200">
                  {logo ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={logo}
                      alt="Business logo"
                      className="h-full w-full object-contain"
                    />
                  ) : (
                    <span className="text-2xl font-bold text-slate-300">
                      {business.name.slice(0, 1).toUpperCase()}
                    </span>
                  )}
                </span>
                <div>
                  <p className="text-sm font-semibold text-navy">Logo</p>
                  <p className="text-xs text-muted">
                    PNG, JPG or WebP, under 300 KB. Square works best.
                  </p>
                  {canEdit && (
                    <div className="mt-2 flex gap-2">
                      <button
                        type="button"
                        onClick={() => fileInput.current?.click()}
                        className="rounded-lg px-3 py-1.5 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                      >
                        {logo ? "Change" : "Upload"}
                      </button>
                      {logo && (
                        <button
                          type="button"
                          onClick={() => setLogo(null)}
                          className="rounded-lg px-3 py-1.5 text-xs font-semibold text-rose-600 ring-1 ring-slate-200 hover:bg-slate-50"
                        >
                          Remove
                        </button>
                      )}
                      <input
                        ref={fileInput}
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        className="hidden"
                        onChange={(e) => {
                          pickLogo(e.target.files?.[0]);
                          e.target.value = "";
                        }}
                      />
                    </div>
                  )}
                </div>
              </div>
              <TextInput
                label="Business name"
                name="name"
                maxLength={150}
                defaultValue={business.name}
                required
                minLength={2}
                disabled={!canEdit}
                hint="The name customers see"
              />
              <TextInput
                label="Legal business name"
                name="legal_name"
                maxLength={150}
                defaultValue={business.legal_name ?? ""}
                disabled={!canEdit}
                placeholder="e.g. Cloud Nine Vapes LLC"
              />
              <TextInput
                label="EIN (federal tax ID)"
                name="tax_id"
                maxLength={10}
                pattern="\d{2}-?\d{7}"
                title="9-digit EIN, e.g. 12-3456789"
                defaultValue={business.tax_id ?? ""}
                disabled={!canEdit}
                placeholder="12-3456789"
                inputMode="numeric"
              />
              <TextInput
                label="Website"
                name="website"
                title="A web address, e.g. www.yourshop.com"
                maxLength={200}
                pattern="(https?://)?[^\s.]+\.\S+"
                defaultValue={business.website ?? ""}
                disabled={!canEdit}
                placeholder="www.yourshop.com"
              />
              <TextInput
                label="Email"
                name="email"
                type="email"
                defaultValue={business.email ?? ""}
                disabled={!canEdit}
              />
              <TextInput
                label="Phone"
                name="phone"
                minLength={7}
                maxLength={30}
                type="tel"
                defaultValue={business.phone ?? ""}
                disabled={!canEdit}
              />
            </div>
          </Card>

          <Card
            title="Business address"
            subtitle="Your registered address; each location has its own too"
          >
            <div className="grid gap-4 sm:grid-cols-6">
              <TextInput
                label="Street address"
                name="address_line1"
                maxLength={200}
                defaultValue={business.address_line1 ?? ""}
                disabled={!canEdit}
                className="sm:col-span-6"
              />
              <TextInput
                label="Apt, suite, unit (optional)"
                name="address_line2"
                maxLength={200}
                defaultValue={business.address_line2 ?? ""}
                disabled={!canEdit}
                className="sm:col-span-6"
              />
              <TextInput
                label="City"
                name="city"
                maxLength={100}
                defaultValue={business.city ?? ""}
                disabled={!canEdit}
                className="sm:col-span-3"
              />
              <SelectInput
                label="State"
                name="state"
                defaultValue={business.state ?? ""}
                disabled={!canEdit}
                options={[["", "Select…"], ...US_STATE_OPTIONS]}
                className="sm:col-span-2"
              />
              <TextInput
                label="ZIP code"
                name="postal_code"
                title="5-digit ZIP, or ZIP+4 like 78701-1234"
                pattern="\d{5}(-\d{4})?"
                maxLength={10}
                defaultValue={business.postal_code ?? ""}
                disabled={!canEdit}
                inputMode="numeric"
                className="sm:col-span-1"
              />
            </div>
          </Card>

          <Card
            title="Regional settings"
            subtitle="How dates, times and reports work for your shop"
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <TimezoneSelect value={business.timezone} disabled={!canEdit} />
              <TextInput
                label="Currency"
                name="currency"
                defaultValue="US dollar ($)"
                disabled
              />
              <SelectInput
                label="Date format"
                name="date_format"
                defaultValue={business.date_format}
                disabled={!canEdit}
                options={[
                  ["MM/DD/YYYY", "MM/DD/YYYY (12/31/2026)"],
                  ["DD/MM/YYYY", "DD/MM/YYYY (31/12/2026)"],
                  ["YYYY-MM-DD", "YYYY-MM-DD (2026-12-31)"],
                ]}
              />
              <SelectInput
                label="Time format"
                name="time_format"
                defaultValue={business.time_format}
                disabled={!canEdit}
                options={[
                  ["12h", "12-hour (2:30 PM)"],
                  ["24h", "24-hour (14:30)"],
                ]}
              />
              <SelectInput
                label="Fiscal year starts in"
                name="fiscal_year_start"
                defaultValue={String(business.fiscal_year_start)}
                disabled={!canEdit}
                options={MONTHS.map((month, i) => [String(i + 1), month])}
                hint="Used for yearly reports"
              />
              <SelectInput
                label="Week starts on"
                name="week_start"
                defaultValue={business.week_start}
                disabled={!canEdit}
                options={[
                  ["sunday", "Sunday"],
                  ["monday", "Monday"],
                ]}
                hint="Used for weekly reports"
              />
            </div>
          </Card>

          <div className="flex items-center justify-end gap-3">
            {canEdit ? (
              <SaveButton busy={busy} />
            ) : (
              <p className="text-xs text-muted">
                Your role can&apos;t change these details.
              </p>
            )}
          </div>
        </form>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        {business?.store_url && (
          <Card title="Your store address" subtitle="Your staff log in here">
            <a
              href={business.store_url}
              target="_blank"
              rel="noreferrer"
              className="block break-all rounded-xl bg-accent/5 px-4 py-3 text-sm font-semibold text-accent ring-1 ring-accent/20 hover:bg-accent/10"
            >
              {business.store_url.replace(/^https?:\/\//, "")}
            </a>
            <button
              type="button"
              onClick={() =>
                navigator.clipboard.writeText(business.store_url ?? "")
              }
              className="mt-3 text-sm font-semibold text-navy hover:text-accent"
            >
              Copy link
            </button>
          </Card>
        )}
        {isOwner && <DownloadDataCard />}
      </div>
    </SettingsFrame>
  );
}
