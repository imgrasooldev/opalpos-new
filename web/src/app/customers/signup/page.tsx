"use client";

import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";

export default function SignupFormPage() {
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [business, setBusiness] = useState<{
    name: string;
    slug: string;
  } | null>(null);
  const [origin, setOrigin] = useState("");
  const canView = can(me, "customers.view");
  const canEdit = can(me, "customers.edit");

  useEffect(() => {
    if (!me || !canView) return;
    request<{ enabled: boolean }>("GET", "customers/signup-form").then(
      ({ data }) => setEnabled(data?.enabled ?? false),
    );
    request<{ name: string; slug: string }>("GET", "business").then(
      ({ data }) => {
        setBusiness(data);
        setOrigin(window.location.origin);
      },
    );
  }, [me, canView, request]);

  async function toggle(value: boolean) {
    const { data, error } = await request<{ enabled: boolean }>(
      "PUT",
      "customers/signup-form",
      { enabled: value },
    );
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    setEnabled(data?.enabled ?? value);
    feedback.toast(value ? "Sign-up form is on" : "Sign-up form is off");
  }

  const link = business && origin ? `${origin}/join/${business.slug}` : "";
  const qr = link
    ? `/api/shop/customers/qr?url=${encodeURIComponent(link)}`
    : "";

  return (
    <ShopShell
      shop={shop}
      active="/customers/signup"
      title="Sign-up form"
      subtitle="Customers join your list from their own phone: scan the QR code at the counter."
      breadcrumb={["Customers", "Sign-up form"]}
      actions={
        enabled &&
        qr && (
          <button
            onClick={() => window.print()}
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="receipt" className="h-4 w-4" />
            Print counter sign
          </button>
        )
      }
    >
      <style>{`
        @page { size: letter; margin: 0.6in; }
        @media print {
          body * { visibility: hidden !important; }
          #signup-sign, #signup-sign * { visibility: visible !important; }
          #signup-sign { position: absolute; left: 0; top: 0; width: 100%; box-shadow: none !important; border: 0 !important; }
        }
      `}</style>
      {me && !canView ? (
        <NoAccess what="customers" />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[1fr_380px]">
          <div className="space-y-6">
            <Card>
              <label className="flex items-start justify-between gap-4">
                <span>
                  <span className="block font-semibold text-navy">
                    Take sign-ups online
                  </span>
                  <span className="block text-sm text-muted">
                    When on, anyone with the link or QR code can join. Only
                    people 21 or older are accepted.
                  </span>
                </span>
                <input
                  type="checkbox"
                  role="switch"
                  aria-label="Take sign-ups online"
                  checked={Boolean(enabled)}
                  disabled={!canEdit || enabled === null}
                  onChange={(e) => toggle(e.target.checked)}
                  className="mt-1 h-5 w-5 accent-accent"
                />
              </label>
              {link && (
                <div className="mt-5 flex flex-wrap items-center gap-2 rounded-xl bg-slate-50 px-4 py-3">
                  <code className="min-w-0 flex-1 truncate text-sm text-navy">
                    {link}
                  </code>
                  <button
                    onClick={async () => {
                      await navigator.clipboard.writeText(link);
                      feedback.toast("Link copied");
                    }}
                    className="h-9 rounded-lg bg-white px-3 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                  >
                    Copy link
                  </button>
                  <a
                    href={link}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex h-9 items-center rounded-lg bg-white px-3 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                  >
                    Open
                  </a>
                </div>
              )}
            </Card>

            <Card title="Ways to get customer details">
              <ul className="space-y-3 text-sm text-muted">
                <li>
                  <span className="font-semibold text-navy">
                    Phone number at checkout.
                  </span>{" "}
                  Ask &quot;What&apos;s your phone number?&quot; when you ring
                  them up. It&apos;s the fastest way, and the sale is linked to
                  them.
                </li>
                <li>
                  <span className="font-semibold text-navy">
                    Scan their ID.
                  </span>{" "}
                  You check IDs for 21+ anyway. In Add customer, press Scan ID
                  and scan the back of the license: name, birthday and address
                  fill in by themselves.
                </li>
                <li>
                  <span className="font-semibold text-navy">
                    QR code at the counter.
                  </span>{" "}
                  Customers fill in the form on their own phone while they wait,
                  and choose whether they want texts or emails.
                </li>
                <li>
                  <span className="font-semibold text-navy">
                    Bring your old list.
                  </span>{" "}
                  Import a CSV from Square, Clover or a spreadsheet in Customer
                  list → Import.
                </li>
              </ul>
            </Card>
          </div>

          <div
            id="signup-sign"
            className="rounded-2xl bg-white p-8 text-center shadow-sm ring-1 ring-slate-100"
          >
            <p className="text-xs font-semibold uppercase tracking-widest text-muted">
              {business?.name ?? ""}
            </p>
            <p className="mt-2 text-3xl font-extrabold text-navy">
              Join our list
            </p>
            <p className="mt-1 text-sm text-muted">
              Deals, new arrivals and a birthday treat.
            </p>
            {enabled && qr ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={qr}
                alt="QR code for the sign-up form"
                className="theme-light mx-auto mt-6 h-56 w-56 rounded-2xl bg-white p-2"
              />
            ) : (
              <div className="mx-auto mt-6 flex h-56 w-56 items-center justify-center rounded-2xl bg-slate-50 px-6 text-sm text-muted">
                Turn on online sign-ups to get your QR code.
              </div>
            )}
            <p className="mt-4 text-sm font-semibold text-navy">
              Scan with your phone camera
            </p>
            <p className="mt-6 text-xs text-muted">
              21+ only. Message and data rates may apply. Reply STOP to opt out.
            </p>
          </div>
        </div>
      )}
    </ShopShell>
  );
}
