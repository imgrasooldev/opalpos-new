"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { CustomerPrivacyCard } from "@/components/customer-privacy";
import { CustomerDialog, Initials } from "@/components/customer-form";
import { CustomerPointsCard } from "@/components/customer-points";
import { useFeedback } from "@/components/feedback";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import type { PriceList } from "@/lib/catalog";
import { showPhone, SOURCES, type Customer, type Group } from "@/lib/customers";

export default function CustomerPage() {
  return (
    <Suspense>
      <CustomerView />
    </Suspense>
  );
}

function day(value: string | null): string {
  if (!value) return "";
  const date =
    value.length === 10 ? new Date(`${value}T12:00:00`) : new Date(value);
  return date.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function CustomerView() {
  const { id } = useParams<{ id: string }>();
  const shop = useShop();
  const { me, request } = shop;
  const router = useRouter();
  const feedback = useFeedback();
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [missing, setMissing] = useState(false);
  const [groups, setGroups] = useState<Group[]>([]);
  const [priceLists, setPriceLists] = useState<PriceList[]>([]);
  const [editing, setEditing] = useState(false);
  const canView = can(me, "customers.view");
  const canEdit = can(me, "customers.edit");
  const canDelete = can(me, "customers.delete");

  const load = useCallback(async () => {
    const { data } = await request<Customer>("GET", `customers/${id}`);
    if (data) setCustomer(data);
    else setMissing(true);
  }, [request, id]);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    Promise.all([
      request<Customer>("GET", `customers/${id}`),
      request<Group[]>("GET", "customer-groups"),
      can(me, "products.view")
        ? request<PriceList[]>("GET", "price-lists")
        : Promise.resolve({ data: [] as PriceList[] }),
    ]).then(([c, g, p]) => {
      if (!live) return;
      if (c.data) setCustomer(c.data);
      else setMissing(true);
      setGroups(g.data ?? []);
      setPriceLists(p.data ?? []);
    });
    return () => {
      live = false;
    };
  }, [me, canView, request, id]);

  async function remove() {
    if (!customer) return;
    const ok = await feedback.confirm({
      title: `Delete ${customer.name}?`,
      message:
        "Their contact details, notes and message consent are deleted. This can't be undone.",
      confirmLabel: "Delete",
      danger: true,
    });
    if (!ok) return;
    const { error } = await request("DELETE", `customers/${customer.id}`);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${customer.name} deleted`);
    router.push("/customers");
  }

  const c = customer;
  const priceList = priceLists.find((p) => p.id === c?.price_list_id);
  const groupNames = groups
    .filter((g) => c?.group_ids.includes(g.id))
    .map((g) => g.name);
  const address = c
    ? [
        c.address,
        c.address_line2,
        [c.city, [c.state, c.postal_code].filter(Boolean).join(" ")]
          .filter(Boolean)
          .join(", "),
      ].filter(Boolean)
    : [];

  return (
    <ShopShell
      shop={shop}
      active="/customers"
      title={c?.name ?? "Customer"}
      subtitle={c ? `Customer since ${day(c.created_at)}` : undefined}
      breadcrumb={["Customers", "Customer list", c?.name ?? ""]}
      actions={
        c && (
          <div className="flex gap-2">
            {canDelete && (
              <button
                onClick={remove}
                className="h-10 rounded-xl bg-white px-4 text-sm font-semibold text-rose-600 ring-1 ring-slate-200 hover:bg-rose-50"
              >
                Delete
              </button>
            )}
            {canEdit && (
              <button
                onClick={() => setEditing(true)}
                className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
              >
                Edit
              </button>
            )}
          </div>
        )
      }
    >
      {me && !canView ? (
        <NoAccess what="customers" />
      ) : missing ? (
        <Card>
          <p className="text-sm text-muted">
            This customer doesn&apos;t exist any more.{" "}
            <Link href="/customers" className="font-semibold text-accent">
              Back to customers
            </Link>
          </p>
        </Card>
      ) : !c ? (
        <div className="h-64 animate-pulse rounded-2xl bg-white ring-1 ring-slate-200/70" />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
          <div className="space-y-6">
            <Card>
              <div className="flex items-center gap-4">
                <Initials name={c.name} />
                <div className="min-w-0">
                  <p className="text-lg font-bold text-navy">{c.name}</p>
                  {c.company && c.company !== c.name && (
                    <p className="text-sm text-muted">{c.company}</p>
                  )}
                </div>
              </div>
              <dl className="mt-6 grid gap-x-6 gap-y-4 sm:grid-cols-2">
                <Item label="Phone">
                  {c.phone ? (
                    <a href={`tel:${c.phone}`} className="text-accent">
                      {showPhone(c.phone)}
                    </a>
                  ) : null}
                </Item>
                <Item label="Email">
                  {c.email ? (
                    <a href={`mailto:${c.email}`} className="text-accent">
                      {c.email}
                    </a>
                  ) : null}
                </Item>
                <Item label="Birthday">
                  {c.birthday
                    ? `${day(c.birthday)} · age ${c.age}${c.age !== null && c.age < 21 ? " (under 21)" : ""}`
                    : null}
                </Item>
                <Item label="Address">
                  {address.length
                    ? address.map((line) => (
                        <span key={line} className="block">
                          {line}
                        </span>
                      ))
                    : null}
                </Item>
              </dl>
            </Card>

            <CustomerPointsCard
              customerId={c.id}
              request={request}
              canEdit={canEdit}
            />

            <Card title="Purchases">
              <p className="text-sm text-muted">
                Visits, total spent and every sale will show here once you sell
                from the POS.
              </p>
            </Card>

            {c.note && (
              <Card title="Note">
                <p className="whitespace-pre-wrap text-sm text-navy">
                  {c.note}
                </p>
              </Card>
            )}
          </div>

          <div className="space-y-6">
            <Card title="Messages">
              <div className="space-y-2 text-sm">
                <Consent on={c.sms_marketing} label="Text messages" />
                <Consent on={c.email_marketing} label="Email" />
              </div>
              {c.marketing_updated_at && (
                <p className="mt-3 text-xs text-muted">
                  Last changed {day(c.marketing_updated_at)}
                </p>
              )}
            </Card>
            <Card title="Details">
              <dl className="space-y-3 text-sm">
                <Item label="Groups">
                  {groupNames.length ? groupNames.join(", ") : null}
                </Item>
                <Item label="Prices">{priceList?.name ?? "Normal prices"}</Item>
                <Item label="Tax">
                  {c.tax_exempt
                    ? `Exempt${c.tax_exempt_id ? ` · ${c.tax_exempt_id}` : ""}`
                    : "Pays tax"}
                </Item>
                <Item label="ID checked">
                  {c.id_checked_at ? day(c.id_checked_at) : null}
                </Item>
                <Item label="Added">
                  {`${day(c.created_at)} · ${SOURCES[c.source] ?? c.source}`}
                </Item>
              </dl>
            </Card>
            {canDelete && <CustomerPrivacyCard id={c.id} name={c.name} />}
          </div>
        </div>
      )}

      {editing && c && (
        <CustomerDialog
          shop={shop}
          customer={c}
          groups={groups}
          priceLists={priceLists}
          onClose={() => setEditing(false)}
          onSaved={async (saved) => {
            setEditing(false);
            feedback.toast(`${saved.name} saved`);
            await load();
          }}
        />
      )}
    </ShopShell>
  );
}

function Item({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <dt className="text-xs font-semibold text-muted">{label}</dt>
      <dd className="mt-0.5 text-navy">
        {children ?? <span className="text-slate-400">—</span>}
      </dd>
    </div>
  );
}

function Consent({ on, label }: { on: boolean; label: string }) {
  return (
    <p className="flex items-center justify-between">
      <span className="text-navy">{label}</span>
      <span
        className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
          on ? "bg-teal/10 text-teal" : "bg-slate-100 text-muted"
        }`}
      >
        {on ? "Agreed" : "No"}
      </span>
    </p>
  );
}
