"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput, US_TIMEZONES } from "@/components/form-bits";
import {
  allRows,
  SortTh,
  TablePager,
  usePageSize,
} from "@/components/data-table";
import {
  ALL_TIME,
  DateRangePicker,
  type DateRange,
} from "@/components/date-range-picker";
import { Icon } from "@/components/icons";
import { PlanPicker, fits, suggestPlan } from "@/components/plan-picker";
import { StoreAddressPreview } from "@/components/store-address-preview";
import { SLUG_PATTERN, suggestSlug } from "@/lib/store-address";

import {
  AdminShell,
  BusinessAvatar,
  canManageShops,
  StatusPill,
  SubscriptionPill,
  formatDate,
  formatPhone,
  sendAdmin,
  timeAgo,
  approveBusiness,
  toggleBusiness,
  useAdmin,
  type BusinessPage,
  type BusinessRow,
  type Plan,
  type Stats,
} from "../admin-kit";
import { StoreFields, emptyStore, storeBody, type StoreDraft } from "./stores";
import { stamp, type ExportColumn } from "@/lib/export";

type Status = "" | "active" | "pending" | "suspended" | "trialing" | "expired";

const STATUSES: Status[] = [
  "active",
  "pending",
  "suspended",
  "trialing",
  "expired",
];

const COLUMNS: ExportColumn<BusinessRow>[] = [
  ["Business", (b) => b.name],
  ["Owner", (b) => b.owner_name],
  ["Username", (b) => b.owner_username],
  ["Email", (b) => b.email],
  ["Phone", (b) => b.phone],
  ["Users", (b) => b.users_count],
  ["Branches", (b) => b.branches_count],
  ["Plan", (b) => b.plan_name],
  ["Subscription", (b) => b.subscription_status],
  ["Trial ends", (b) => stamp(b.trial_ends_at)],
  ["Joined", (b) => stamp(b.created_at)],
  [
    "Status",
    (b) =>
      !b.is_active
        ? "Suspended"
        : b.approved_at
          ? "Active"
          : "Waiting for approval",
  ],
];

export default function BusinessesPage() {
  return (
    <Suspense>
      <BusinessesView />
    </Suspense>
  );
}

function BusinessesView() {
  const params = useSearchParams();
  const router = useRouter();
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [stats, setStats] = useState<Stats | null>(null);
  const [page, setPage] = useState<BusinessPage | null>(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<Status>(() => {
    const value = params.get("status");
    return STATUSES.includes(value as Status) ? (value as Status) : "";
  });
  const [pageNumber, setPageNumber] = useState(1);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [pageSize, setPageSize] = usePageSize("businesses", 20);
  const [sort, setSort] = useState("-created");
  const [joined, setJoined] = useState<DateRange>(ALL_TIME);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    getJson<Stats>("stats").then(setStats);
  }, [getJson]);

  useEffect(() => {
    const query = new URLSearchParams({
      page: String(pageNumber),
      page_size: String(pageSize),
      sort,
    });
    if (search.trim()) {
      query.set("search", search.trim());
    }
    if (joined.from && joined.to) {
      query.set("from", joined.from);
      query.set("to", joined.to);
    }
    if (status === "trialing" || status === "expired") {
      query.set("plan_status", status);
    } else if (status) {
      query.set("status", status);
    }
    source.current = `businesses?${query}`;
    const timer = setTimeout(() => {
      getJson<BusinessPage>(source.current).then(setPage);
    }, 250);
    return () => clearTimeout(timer);
  }, [getJson, search, status, pageNumber, pageSize, sort, joined]);

  async function change(
    business: BusinessRow,
    act: typeof toggleBusiness = toggleBusiness,
  ) {
    setSavingId(business.id);
    const updated = await act(business, feedback);
    setSavingId(null);
    if (!updated) {
      return;
    }
    setPage((current) =>
      current
        ? {
            ...current,
            items: current.items.map((b) =>
              b.id === updated.id ? updated : b,
            ),
          }
        : current,
    );
    getJson<Stats>("stats").then(setStats);
  }

  function sortBy(next: string) {
    setSort(next);
    setPageNumber(1);
  }
  const tabs: { key: Status; label: string; count?: number }[] = [
    { key: "", label: "All", count: stats?.businesses_total },
    { key: "active", label: "Active", count: stats?.businesses_active },
    { key: "pending", label: "Pending", count: stats?.businesses_pending },
    {
      key: "suspended",
      label: "Suspended",
      count: stats?.businesses_suspended,
    },
    { key: "trialing", label: "On trial", count: stats?.businesses_trialing },
    { key: "expired", label: "Trial ended", count: stats?.businesses_expired },
  ];

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/businesses"
      title="Businesses"
      subtitle="Search shops, open one to edit, reset passwords or open it as the owner."
      breadcrumb={["Admin", "Platform", "Businesses"]}
      actions={
        canManageShops(admin) && (
          <button
            onClick={() => setAdding(true)}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="plus" className="h-4 w-4" />
            Set up business
          </button>
        )
      }
    >
      <Card flush>
        <div className="flex flex-col-reverse gap-4 border-b border-slate-100 px-6 pt-5">
          <div className="flex gap-6 overflow-x-auto">
            {tabs.map((tab) => (
              <button
                key={tab.label}
                onClick={() => {
                  setStatus(tab.key);
                  setPageNumber(1);
                }}
                className={`-mb-px flex shrink-0 items-center gap-2 border-b-2 pb-4 text-sm font-semibold transition ${
                  status === tab.key
                    ? "border-accent text-accent"
                    : "border-transparent text-muted hover:text-navy"
                }`}
              >
                {tab.label}
                <span
                  className={`rounded-full px-2 py-0.5 text-xs ${
                    status === tab.key
                      ? "bg-accent/10 text-accent"
                      : "bg-slate-100 text-muted"
                  }`}
                >
                  {tab.count ?? "–"}
                </span>
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <DateRangePicker
              value={joined}
              onChange={(range) => {
                setJoined(range);
                setPageNumber(1);
              }}
              allowAll
              label="Joined"
            />
            <div className="relative w-full sm:w-72">
              <Icon
                name="search"
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              />
              <input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPageNumber(1);
                }}
                placeholder="Search name, email, phone, owner"
                className="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
              />
            </div>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm sm:whitespace-nowrap">
            <thead className="text-[11px] font-semibold uppercase tracking-wider text-muted">
              <tr className="border-b border-slate-100">
                <SortTh
                  label="Business"
                  field="name"
                  sort={sort}
                  onSort={sortBy}
                  className="py-3 pl-4 pr-2 sm:px-6"
                />
                <th className="hidden px-6 py-3 sm:table-cell">Owner</th>
                <th className="hidden px-6 py-3 xl:table-cell">Contact</th>
                <th className="hidden px-6 py-3 text-center md:table-cell">
                  Users
                </th>
                <th className="hidden px-6 py-3 text-center xl:table-cell">
                  Branches
                </th>
                <SortTh
                  label="Plan"
                  field="plan"
                  sort={sort}
                  onSort={sortBy}
                  className="hidden px-6 py-3 md:table-cell"
                />
                <SortTh
                  label="Joined"
                  field="created"
                  sort={sort}
                  onSort={sortBy}
                  firstDescending
                  className="hidden px-6 py-3 2xl:table-cell"
                />
                <SortTh
                  label="Status"
                  field="status"
                  sort={sort}
                  onSort={sortBy}
                  firstDescending
                  className="py-3 pr-4 sm:px-6"
                />
                <th className="hidden px-6 py-3 text-right sm:table-cell">
                  Action
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {page?.items.map((b) => (
                <tr
                  key={b.id}
                  onClick={() => router.push(`/admin/businesses/${b.id}`)}
                  className="cursor-pointer transition hover:bg-accent/[0.03]"
                >
                  <td className="py-4 pl-4 pr-2 sm:px-6">
                    <div className="flex items-center gap-3">
                      <BusinessAvatar name={b.name} />
                      <div className="min-w-0">
                        <p className="max-w-36 truncate sm:max-w-48 font-semibold text-navy">
                          {b.name}
                        </p>
                        <p className="text-xs text-muted">
                          {timeAgo(b.created_at)}
                        </p>
                      </div>
                    </div>
                  </td>
                  <td className="hidden px-6 py-4 sm:table-cell">
                    <span className="font-medium text-navy">
                      {b.owner_name}
                    </span>
                    {b.owner_username && (
                      <div className="text-xs text-muted">
                        @{b.owner_username}
                      </div>
                    )}
                  </td>
                  <td className="hidden px-6 py-4 text-navy xl:table-cell">
                    {b.email ?? "–"}
                    {b.phone && (
                      <div className="text-xs text-muted">
                        {formatPhone(b.phone)}
                      </div>
                    )}
                  </td>
                  <td className="hidden px-6 py-4 text-center font-semibold text-navy md:table-cell">
                    {b.users_count}
                  </td>
                  <td className="hidden px-6 py-4 text-center font-semibold text-navy xl:table-cell">
                    {b.branches_count}
                  </td>
                  <td className="hidden px-6 py-4 md:table-cell">
                    <p className="mb-1 text-xs font-semibold text-navy">
                      {b.plan_name ?? "No plan"}
                    </p>
                    <SubscriptionPill
                      status={b.subscription_status}
                      trialEndsAt={b.trial_ends_at}
                    />
                  </td>
                  <td className="hidden px-6 py-4 text-muted 2xl:table-cell">
                    {formatDate(b.created_at)}
                  </td>
                  <td className="whitespace-nowrap py-4 pr-4 sm:px-6">
                    <StatusPill active={b.is_active} pending={!b.approved_at} />
                  </td>
                  <td className="hidden px-6 py-4 text-right sm:table-cell">
                    {!b.approved_at &&
                    b.is_active &&
                    admin?.role === "super_admin" ? (
                      <button
                        onClick={(event) => {
                          event.stopPropagation();
                          change(b, approveBusiness);
                        }}
                        disabled={savingId === b.id}
                        className="rounded-lg bg-accent px-3 py-1.5 text-xs font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
                      >
                        Approve
                      </button>
                    ) : canManageShops(admin) ? (
                      <button
                        onClick={(event) => {
                          event.stopPropagation();
                          change(b);
                        }}
                        disabled={savingId === b.id}
                        className={`rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 transition disabled:opacity-50 ${
                          b.is_active
                            ? "text-slate-600 ring-slate-200 hover:bg-slate-50"
                            : "text-accent ring-accent/30 hover:bg-accent/5"
                        }`}
                      >
                        {b.is_active ? "Suspend" : "Activate"}
                      </button>
                    ) : (
                      <span className="text-xs text-muted">View</span>
                    )}
                  </td>
                </tr>
              ))}
              {!page &&
                [0, 1, 2, 3].map((i) => (
                  <tr key={i}>
                    <td colSpan={8} className="px-6 py-3">
                      <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                    </td>
                  </tr>
                ))}
              {page && page.items.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-6 py-16 text-center">
                    <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
                      <Icon name="store" />
                    </span>
                    <p className="mt-3 text-sm font-semibold text-navy">
                      No businesses found
                    </p>
                    <p className="mt-1 text-xs text-muted">
                      Try another search or tab.
                    </p>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {page && (
          <TablePager
            page={pageNumber}
            pageSize={pageSize}
            total={page.total}
            onPage={setPageNumber}
            onPageSize={setPageSize}
            exportAs={{
              name: "businesses",
              columns: COLUMNS,
              rows: () => allRows<BusinessRow>(getJson, source.current),
            }}
          />
        )}
      </Card>

      {adding && (
        <AddBusinessDialog
          getJson={getJson}
          onClose={() => setAdding(false)}
          onAdded={(business, invited) => {
            setAdding(false);
            feedback.toast(
              invited
                ? `${business.name} added. The owner got an email with a link to set their password.`
                : `${business.name} added. The owner got a welcome email; share the password privately.`,
            );
            router.push(`/admin/businesses/${business.id}`);
          }}
        />
      )}
    </AdminShell>
  );
}

function randomPassword() {
  const chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789";
  const values = crypto.getRandomValues(new Uint32Array(14));
  return Array.from(values, (v) => chars[v % chars.length]).join("");
}

function AddBusinessDialog({
  getJson,
  onClose,
  onAdded,
}: {
  getJson: <T>(path: string) => Promise<T | null>;
  onClose: () => void;
  onAdded: (business: BusinessRow, invited: boolean) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [businessName, setBusinessName] = useState("");
  const [slug, setSlug] = useState("");
  const [stores, setStores] = useState<StoreDraft[]>([emptyStore(1)]);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [trial, setTrial] = useState<{
    trial_days: number;
    trial_plan_code: string;
  } | null>(null);
  const [picked, setPicked] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      getJson<Plan[]>("plans"),
      getJson<{ trial_days: number; trial_plan_code: string }>("settings"),
    ]).then(([all, settings]) => {
      if (!active) return;
      setPlans((all ?? []).filter((plan) => plan.is_active));
      setTrial(settings);
    });
    return () => {
      active = false;
    };
  }, [getJson]);

  // What the admin picked, as long as the stores still fit in it.
  const pickedPlan = plans.find((plan) => plan.id === picked);
  const planId =
    pickedPlan && fits(pickedPlan, stores.length)
      ? pickedPlan.id
      : suggestPlan(
          plans,
          plans.find((plan) => plan.code === trial?.trial_plan_code)?.id ??
            null,
          stores.length,
        );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => ((form.get(name) as string) ?? "").trim();
    setBusy(true);
    setError(null);
    const { data, error: failed } = await sendAdmin<BusinessRow>(
      "POST",
      "businesses",
      {
        business_name: text("business_name"),
        owner_name: text("owner_name"),
        username: text("username").toLowerCase(),
        email: text("email") || null,
        phone: text("phone") || null,
        timezone: text("timezone"),
        slug: text("slug").toLowerCase() || null,
        password: password || null,
        plan_id: planId,
        stores: stores.map(storeBody),
      },
    );
    setBusy(false);
    if (failed || !data) {
      setError(failed ?? "Could not add the business.");
      return;
    }
    onAdded(data, !password);
  }

  return (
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
        <div>
          <h2 className="text-lg font-bold text-navy">Set up business</h2>
          <p className="mt-1 text-sm text-muted">
            The shop starts on the free trial, with its owner, stores and
            registers. Next you print the activation codes for its devices.
          </p>
        </div>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <TextInput
          label="Business name"
          name="business_name"
          maxLength={150}
          required
          minLength={2}
          autoFocus
          placeholder="e.g. Puff Palace"
          onChange={(event) => setBusinessName(event.target.value)}
        />
        <div>
          <TextInput
            label="Store web address (optional)"
            name="slug"
            title="3–40 letters, numbers or dashes, not at the start or end"
            minLength={3}
            maxLength={40}
            pattern={SLUG_PATTERN}
            placeholder={suggestSlug(businessName) || "Made from the name"}
            onChange={(event) => setSlug(event.target.value)}
            hint="A short name for long business names. Letters, numbers and dashes."
          />
          <StoreAddressPreview
            slug={slug.trim().toLowerCase() || suggestSlug(businessName)}
          />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextInput
            label="Owner name"
            name="owner_name"
            maxLength={150}
            required
            minLength={2}
          />
          <TextInput
            label="Owner username"
            name="username"
            pattern="[A-Za-z0-9._]{3,30}"
            title="3–30 letters, numbers, dot or underscore"
            required
            minLength={3}
            maxLength={30}
            autoComplete="off"
            hint="Small letters, numbers, dot or underscore"
          />
          <TextInput label="Owner email" name="email" type="email" />
          <TextInput
            label="Owner phone"
            name="phone"
            type="tel"
            minLength={7}
            maxLength={30}
          />
        </div>
        <div className="space-y-3">
          <h3 className="text-sm font-bold text-navy">Stores</h3>
          {stores.map((store, i) => (
            <div key={i} className="space-y-2 rounded-xl bg-slate-50 p-4">
              <StoreFields
                store={store}
                onChange={(next) =>
                  setStores((all) => all.map((s, at) => (at === i ? next : s)))
                }
              />
              {stores.length > 1 && (
                <button
                  type="button"
                  onClick={() =>
                    setStores((all) => all.filter((_, at) => at !== i))
                  }
                  className="text-xs font-semibold text-rose-600 hover:underline"
                >
                  Remove store
                </button>
              )}
            </div>
          ))}
          {stores.length < 20 && (
            <button
              type="button"
              onClick={() =>
                setStores((all) => [
                  ...all,
                  {
                    ...emptyStore(all.length + 1),
                    registers: all[all.length - 1].registers,
                  },
                ])
              }
              className="text-sm font-semibold text-accent hover:underline"
            >
              + Add another store
            </button>
          )}
        </div>
        {plans.length > 0 && (
          <div className="space-y-3">
            <div>
              <h3 className="text-sm font-bold text-navy">Plan</h3>
              <p className="mt-0.5 text-xs text-muted">
                {trial ? `Free for ${trial.trial_days} days` : "Free trial"},
                starting when the shop is approved.
              </p>
            </div>
            <PlanPicker
              plans={plans}
              value={planId}
              onChange={setPicked}
              stores={stores.length}
            />
          </div>
        )}
        <label className="block">
          <span className="text-xs font-semibold text-muted">Time zone</span>
          <select
            name="timezone"
            defaultValue="America/New_York"
            className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
          >
            {US_TIMEZONES.map(([zone, label]) => (
              <option key={zone} value={zone}>
                {label} ({zone})
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="text-xs font-semibold text-muted">
            Owner&apos;s first password (optional)
          </span>
          <div className="mt-1.5 flex gap-2">
            <input
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              minLength={8}
              autoComplete="new-password"
              placeholder="Leave empty to email a link"
              maxLength={128}
              className="h-11 min-w-0 flex-1 rounded-xl border border-slate-200 px-3 font-mono text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
            />
            <button
              type="button"
              onClick={() => setPassword(randomPassword())}
              className="h-11 rounded-xl px-3 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
            >
              Generate
            </button>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Leave it empty and the owner gets an email with a link to set their
            own password (needs the owner&apos;s email). The password is never
            emailed.
          </p>
        </label>
        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>Set up business</SaveButton>
        </div>
      </form>
    </div>
  );
}
