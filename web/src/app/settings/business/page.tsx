"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { DownloadDataCard } from "@/components/download-data";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput, TimezoneSelect } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { can, ShopShell, useShop } from "@/components/shop-shell";

type Business = {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  currency: string;
  timezone: string;
  created_at: string;
  slug: string;
  store_url: string | null;
};

export default function BusinessSettingsPage() {
  const shop = useShop();
  const { request, me } = shop;
  const feedback = useFeedback();
  const [business, setBusiness] = useState<Business | null>(null);
  const [busy, setBusy] = useState(false);
  const canEdit = can(me, "settings.edit");
  const isOwner = me?.role === "owner";

  useEffect(() => {
    request<Business>("GET", "business").then(({ data }) => setBusiness(data));
  }, [request]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => (form.get(name) as string).trim();
    setBusy(true);
    const { data, error } = await request<Business>("PATCH", "business", {
      name: text("name"),
      email: text("email") || null,
      phone: text("phone") || null,
      timezone: text("timezone"),
    });
    setBusy(false);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    setBusiness(data);
    feedback.toast("Business details saved");
  }

  return (
    <ShopShell
      shop={shop}
      active="/settings/business"
      title="Business settings"
      subtitle="Your shop's name, contact details and time zone."
      breadcrumb={["Home", "Settings", "Business"]}
    >
      <div className="grid gap-6 lg:grid-cols-3">
        <Card
          title="Business details"
          subtitle="Shown on receipts and reports"
          className="lg:col-span-2"
        >
          {!business ? (
            <div className="h-56 animate-pulse rounded-xl bg-slate-100" />
          ) : (
            <form
              key={`${business.name}-${business.email}-${business.phone}-${business.timezone}`}
              onSubmit={save}
              className="grid gap-4 sm:grid-cols-2"
            >
              <TextInput
                label="Business name"
                name="name"
                defaultValue={business.name}
                required
                minLength={2}
                disabled={!canEdit}
                className="sm:col-span-2"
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
                type="tel"
                defaultValue={business.phone ?? ""}
                disabled={!canEdit}
              />
              <TimezoneSelect value={business.timezone} disabled={!canEdit} />
              <TextInput
                label="Currency"
                name="currency"
                defaultValue={business.currency}
                disabled
                hint="US dollars"
              />
              <div className="flex items-center justify-end gap-3 sm:col-span-2">
                {canEdit ? (
                  <SaveButton busy={busy} />
                ) : (
                  <p className="text-xs text-muted">
                    Only the owner can change these details.
                  </p>
                )}
              </div>
            </form>
          )}
        </Card>

        <div className="space-y-6">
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
          <Card title="Coming next" subtitle="More settings arrive with sales">
            <ul className="space-y-3 text-sm">
              {[
                "Sales tax",
                "Receipt header and footer",
                "Printers",
                "Payment types",
              ].map((item) => (
                <li key={item} className="flex items-center gap-3 text-muted">
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-100 text-slate-400">
                    <Icon name="clock" className="h-4 w-4" />
                  </span>
                  {item}
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </ShopShell>
  );
}
