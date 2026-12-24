"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { Icon, type IconName } from "@/components/icons";

import {
  AdminShell,
  BusinessAvatar,
  StatusPill,
  actionLabel,
  canBill,
  canManageShops,
  daysLeft,
  downloadAdmin,
  formatMoney,
  formatDate,
  formatPhone,
  openAsOwner,
  sendAdmin,
  timeAgo,
  approveBusiness,
  toggleBusiness,
  useAdmin,
  type AdminAction,
  type BusinessDetail,
  type BusinessRow,
  type Plan,
  type SubscriptionStatus,
  SUBSCRIPTION_LABELS,
  SubscriptionPill,
} from "../../admin-kit";
import { ShopAddonsCard } from "../../billing/addons";
import { ShopSavingsCard } from "../../billing/extras";
import { ShopLoginHistory } from "../../login-history";
import { ShopSetupProgress } from "../../onboarding-kit";
import { StoresCard } from "../stores";

const TIMEZONES = [
  ["America/New_York", "Eastern"],
  ["America/Chicago", "Central"],
  ["America/Denver", "Mountain"],
  ["America/Phoenix", "Arizona"],
  ["America/Los_Angeles", "Pacific"],
  ["America/Anchorage", "Alaska"],
  ["Pacific/Honolulu", "Hawaii"],
];

export default function BusinessDetailPage() {
  return (
    <Suspense>
      <BusinessDetailView />
    </Suspense>
  );
}

type TestData = { rows: number; hours: number };

function BusinessDetailView() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [business, setBusiness] = useState<BusinessDetail | null>(null);
  const [activity, setActivity] = useState<AdminAction[] | null>(null);
  const [missing, setMissing] = useState(false);
  // Rows admins added while open as the owner, not deleted yet.
  const [testData, setTestData] = useState<TestData | null>(null);
  const [backingUp, setBackingUp] = useState(false);

  const reload = useCallback(async () => {
    const [detail, actions, test] = await Promise.all([
      getJson<BusinessDetail>(`businesses/${id}`),
      getJson<AdminAction[]>(
        `businesses/${id}/activity?limit=${ACTIVITY_PAGE}`,
      ),
      getJson<TestData>(`businesses/${id}/test-data`),
    ]);
    setBusiness(detail);
    setActivity(actions ?? []);
    setTestData(test);
    setMissing(detail === null);
  }, [getJson, id]);

  useEffect(() => {
    // Data loads once per business id; reload() is also called after each change below.
    let active = true;
    Promise.all([
      getJson<BusinessDetail>(`businesses/${id}`),
      getJson<AdminAction[]>(
        `businesses/${id}/activity?limit=${ACTIVITY_PAGE}`,
      ),
      getJson<TestData>(`businesses/${id}/test-data`),
    ]).then(([detail, actions, test]) => {
      if (active) {
        setBusiness(detail);
        setActivity(actions ?? []);
        setTestData(test);
        setMissing(detail === null);
      }
    });
    return () => {
      active = false;
    };
  }, [getJson, id]);

  async function toggle() {
    if (business && (await toggleBusiness(business, feedback))) {
      await reload();
    }
  }

  async function downloadData() {
    if (!business) return;
    const error = await downloadAdmin(`businesses/${business.id}/export`);
    if (error) feedback.toast(error, "error");
  }

  async function downloadBackup() {
    if (!business) return;
    setBackingUp(true);
    const error = await downloadAdmin(`businesses/${business.id}/backup`);
    setBackingUp(false);
    feedback.toast(error ?? "Backup downloaded.", error ? "error" : "success");
  }

  async function scheduleDeletion() {
    if (!business) return;
    const ok = await feedback.confirm({
      title: `Delete ${business.name} in 30 days?`,
      message:
        "The owner gets an email with the date and can download their data until then. After that the shop, its staff, branches and tickets are deleted for good. OpalPOS invoices and payments stay for the books.",
      confirmLabel: "Delete in 30 days",
      danger: true,
    });
    if (!ok) return;
    const { error } = await sendAdmin(
      "POST",
      `businesses/${business.id}/deletion`,
      {
        days: 30,
      },
    );
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast("Deletion scheduled. The owner has been emailed.");
    await reload();
  }

  async function cancelDeletion() {
    if (!business) return;
    const { error } = await sendAdmin(
      "DELETE",
      `businesses/${business.id}/deletion`,
    );
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast("Deletion canceled");
    await reload();
  }

  async function deleteTestData() {
    if (!business || !testData?.rows) return;
    const ok = await feedback.confirm({
      title: "Delete admin test data now?",
      message: `${testData.rows} row(s) that admins added while open as the owner (items, customers, stock, drawers…) are deleted now instead of ${testData.hours} hours after they were made. The shop's own data stays.`,
      confirmLabel: "Delete test data",
      danger: true,
    });
    if (!ok) return;
    const { data, error } = await sendAdmin<TestData>(
      "DELETE",
      `businesses/${business.id}/test-data`,
    );
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`Deleted ${data?.rows ?? 0} row(s) of test data`);
    await reload();
  }

  async function signOutEveryone() {
    if (!business) return;
    const ok = await feedback.confirm({
      title: "Sign everyone out?",
      message: `All staff of ${business.name} will have to log in again on every device.`,
      confirmLabel: "Sign everyone out",
      danger: true,
    });
    if (!ok) return;
    const { data, error } = await sendAdmin<{ sessions: number }>(
      "POST",
      `businesses/${id}/sign-out`,
    );
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`Signed out ${data?.sessions ?? 0} session(s)`);
    await reload();
  }

  const canManage = canManageShops(admin);
  const title = business?.name ?? (missing ? "Business not found" : "Business");

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/businesses"
      title={title}
      subtitle={
        business
          ? `Joined ${formatDate(business.created_at)} · ${business.timezone}`
          : undefined
      }
      breadcrumb={["Admin", "Businesses", business?.name ?? "…"]}
      actions={
        business &&
        canManage && (
          <button
            onClick={() => openAsOwner(business, feedback).then(reload)}
            disabled={!business.is_active}
            title={
              business.is_active ? undefined : "Activate the business first"
            }
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 transition hover:bg-accent/90 disabled:opacity-50"
          >
            <Icon name="external" className="h-4 w-4" />
            Open as owner
          </button>
        )
      }
    >
      {missing ? (
        <Card>
          <div className="py-10 text-center">
            <p className="font-semibold text-navy">
              This business does not exist (or was deleted).
            </p>
            <Link
              href="/admin/businesses"
              className="mt-3 inline-block text-sm font-semibold text-accent"
            >
              Back to businesses
            </Link>
          </div>
        </Card>
      ) : !business ? (
        <div className="grid gap-6 lg:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              className="h-64 animate-pulse rounded-2xl bg-white ring-1 ring-slate-200/70"
            />
          ))}
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          {!business.approved_at && business.is_active && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-amber-50 px-6 py-4 ring-1 ring-amber-200 lg:col-span-3">
              <p className="min-w-0 flex-1 text-sm text-amber-900">
                <span className="font-semibold">Waiting for approval.</span> The
                shop can&apos;t be used yet and its free trial hasn&apos;t
                started. You can still set it up and fill it.
                {admin?.role !== "super_admin" &&
                  " Only a super admin can approve it."}
              </p>
              {admin?.role === "super_admin" && (
                <button
                  type="button"
                  onClick={() =>
                    approveBusiness(business, feedback).then(
                      (done) => done && reload(),
                    )
                  }
                  className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90"
                >
                  Approve business
                </button>
              )}
            </div>
          )}
          <fieldset
            disabled={!canManage}
            className="min-w-0 space-y-6 lg:col-span-2"
          >
            {!canManage && (
              <p className="rounded-xl bg-white px-4 py-3 text-sm text-muted ring-1 ring-slate-200">
                Your admin role can view this business but not change it.
              </p>
            )}
            <StoresCard
              businessId={business.id}
              getJson={getJson}
              canManage={canManage}
              onChange={reload}
              onFill={
                business.is_active
                  ? () => openAsOwner(business, feedback, true).then(reload)
                  : undefined
              }
            />
            <BusinessForm
              key={`b-${business.name}-${business.slug}-${business.email}-${business.phone}-${business.timezone}`}
              business={business}
              onSaved={reload}
            />
            <OwnerForm
              key={`o-${business.owner?.username}-${business.owner?.name}-${business.owner?.email}-${business.owner?.phone}`}
              business={business}
              onSaved={reload}
            />
            <PasswordForm business={business} onSaved={reload} />
            <UsersCard business={business} />
            {canManage && (
              <ShopLoginHistory businessId={business.id} getJson={getJson} />
            )}
          </fieldset>

          <div className="space-y-6">
            <SummaryCard business={business} />
            <SubscriptionCard
              business={business}
              canEdit={canBill(admin)}
              onSaved={reload}
            />
            <ShopSetupProgress
              businessId={business.id}
              getJson={getJson}
              canRemind={canManage}
            />
            {canBill(admin) && (
              <Card
                title="Discounts & credit"
                subtitle="Promo code and OpalPOS credit for the next invoices"
              >
                <ShopSavingsCard businessId={business.id} getJson={getJson} />
              </Card>
            )}
            {canBill(admin) && (
              <Card
                title="Add-ons"
                subtitle="Extras on top of the plan; paid ones are added to its invoices"
              >
                <ShopAddonsCard businessId={business.id} getJson={getJson} />
              </Card>
            )}
            <ActivityCard
              activity={activity}
              businessId={id}
              getJson={getJson}
            />
            {canManage && (
              <Card
                title="Danger zone"
                subtitle="Take care: these affect the whole shop"
              >
                <div className="space-y-3">
                  {business.delete_after && (
                    <div className="rounded-xl bg-rose-50 px-3 py-3 text-sm text-rose-700">
                      <p className="font-semibold">
                        Will be deleted on {formatDate(business.delete_after)}
                      </p>
                      {admin?.role === "super_admin" && (
                        <button
                          type="button"
                          onClick={cancelDeletion}
                          className="mt-1 font-semibold text-rose-700 underline"
                        >
                          Cancel deletion
                        </button>
                      )}
                    </div>
                  )}
                  <DangerButton
                    icon="external"
                    label="Download shop data"
                    hint="ZIP of CSV files: details, staff, tickets, bills"
                    onClick={downloadData}
                    tone="accent"
                  />
                  {admin?.role === "super_admin" && (
                    <DangerButton
                      icon="database"
                      label={
                        backingUp ? "Making backup…" : "Download full backup"
                      }
                      hint="Every table of this shop: items, stock, customers, staff, registers"
                      onClick={downloadBackup}
                      tone="accent"
                      disabled={backingUp}
                    />
                  )}
                  <DangerButton
                    icon="pause"
                    label={
                      business.is_active
                        ? "Suspend business"
                        : "Activate business"
                    }
                    hint={
                      business.is_active
                        ? "Nobody in this shop can log in"
                        : "Staff can log in again"
                    }
                    onClick={toggle}
                    tone={business.is_active ? "danger" : "accent"}
                  />
                  <DangerButton
                    icon="trash"
                    label="Delete test data now"
                    hint={
                      testData?.rows
                        ? `${testData.rows} row(s) left; auto in ${testData.hours} h`
                        : "None left from open as owner"
                    }
                    onClick={deleteTestData}
                    disabled={!testData?.rows}
                  />
                  <DangerButton
                    icon="logout"
                    label="Sign everyone out"
                    hint="Ends every login on every device"
                    onClick={signOutEveryone}
                  />
                  {admin?.role === "super_admin" && !business.delete_after && (
                    <DangerButton
                      icon="clock"
                      label="Delete in 30 days"
                      hint="For a closing shop: the owner can take their data first"
                      onClick={scheduleDeletion}
                    />
                  )}
                  {admin?.role === "super_admin" && (
                    <DeleteBusiness
                      business={business}
                      onDeleted={() => router.replace("/admin/businesses")}
                    />
                  )}
                </div>
              </Card>
            )}
          </div>
        </div>
      )}
    </AdminShell>
  );
}

/** Trial end `days` after today, or after the current end if that is later. */
function trialEndAfter(current: string | null, days: number) {
  const now = Date.now();
  const from = current ? Math.max(now, new Date(current).getTime()) : now;
  return new Date(from + days * 86400000);
}

function SubscriptionCard({
  business,
  canEdit,
  onSaved,
}: {
  business: BusinessDetail;
  canEdit: boolean;
  onSaved: () => Promise<void>;
}) {
  const { getJson } = useAdmin();
  const feedback = useFeedback();
  const [plans, setPlans] = useState<Plan[] | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    getJson<Plan[]>("plans").then((list) => active && setPlans(list ?? []));
    return () => {
      active = false;
    };
  }, [getJson]);

  async function change(body: Record<string, unknown>, message: string) {
    setBusy(true);
    const { error } = await sendAdmin(
      "PATCH",
      `businesses/${business.id}/subscription`,
      body,
    );
    setBusy(false);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(message);
    await onSaved();
  }

  async function extend(days: number) {
    const ends = trialEndAfter(business.trial_ends_at, days);
    await change(
      {
        trial_ends_at: ends.toISOString(),
        ...(business.subscription_status === "trialing" ||
        business.subscription_status === "expired"
          ? {}
          : { status: "trialing" }),
      },
      `Trial now ends ${ends.toLocaleDateString("en-US", { month: "short", day: "numeric" })}`,
    );
  }

  const plan = plans?.find((p) => p.id === business.plan_id);
  const left =
    business.subscription_status === "trialing"
      ? daysLeft(business.trial_ends_at)
      : null;

  return (
    <Card title="Plan" subtitle="Plan, trial and what the shop pays">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-lg font-bold text-navy">
            {business.plan_name ?? "No plan (no limits)"}
          </p>
          {plan && (
            <p className="text-xs text-muted">
              {formatMoney(plan.price_monthly_cents)} / month
            </p>
          )}
        </div>
        <SubscriptionPill
          status={business.subscription_status}
          trialEndsAt={business.trial_ends_at}
        />
      </div>
      {business.trial_ends_at &&
        (business.subscription_status === "trialing" ||
          business.subscription_status === "expired") && (
          <p
            className={`mt-3 rounded-xl px-3 py-2 text-xs ${
              left ? "bg-accent/5 text-accent" : "bg-rose-50 text-rose-600"
            }`}
          >
            {left
              ? `Trial ends ${formatDate(business.trial_ends_at)} (${left} day${left === 1 ? "" : "s"} left)`
              : `Trial ended ${formatDate(business.trial_ends_at)}. The shop is blocked until it has a plan.`}
          </p>
        )}

      {canEdit ? (
        <fieldset disabled={busy} className="mt-5 space-y-4">
          <label className="block">
            <span className="text-xs font-semibold text-muted">Plan</span>
            <select
              value={business.plan_id ?? ""}
              onChange={(e) =>
                change(
                  { plan_id: e.target.value },
                  `Plan changed to ${plans?.find((p) => p.id === e.target.value)?.name}`,
                )
              }
              className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
            >
              {!business.plan_id && <option value="">No plan</option>}
              {plans?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} · {formatMoney(p.price_monthly_cents)}/mo
                  {p.is_active ? "" : " (closed)"}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="text-xs font-semibold text-muted">Status</span>
            <select
              value={business.subscription_status}
              onChange={(e) =>
                change(
                  { status: e.target.value },
                  `Status set to ${SUBSCRIPTION_LABELS[e.target.value as SubscriptionStatus]}`,
                )
              }
              className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
            >
              {(Object.keys(SUBSCRIPTION_LABELS) as SubscriptionStatus[]).map(
                (s) => (
                  <option key={s} value={s}>
                    {SUBSCRIPTION_LABELS[s]}
                  </option>
                ),
              )}
            </select>
            <span className="mt-1 block text-xs text-slate-400">
              &quot;Paying&quot; until online payments are live; &quot;Trial
              ended&quot; and &quot;Canceled&quot; block the shop.
            </span>
          </label>
          <div>
            <span className="text-xs font-semibold text-muted">
              Extend the trial
            </span>
            <div className="mt-1.5 flex gap-2">
              {[7, 14, 30].map((days) => (
                <button
                  key={days}
                  type="button"
                  onClick={() => extend(days)}
                  className="h-9 flex-1 rounded-lg text-xs font-semibold text-accent ring-1 ring-accent/30 hover:bg-accent/5"
                >
                  +{days} days
                </button>
              ))}
            </div>
          </div>
        </fieldset>
      ) : (
        <p className="mt-4 text-xs text-muted">
          Super and billing admins can change the plan.
        </p>
      )}
      {canEdit && (
        <Link
          href={`/admin/billing?business=${business.id}&name=${encodeURIComponent(business.name)}`}
          className="mt-5 flex items-center justify-between rounded-xl px-3 py-2.5 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
        >
          Invoices &amp; payments
          <span aria-hidden className="text-accent">
            →
          </span>
        </Link>
      )}
    </Card>
  );
}

function SummaryCard({ business }: { business: BusinessDetail }) {
  return (
    <Card>
      <div className="flex items-center gap-4">
        <BusinessAvatar name={business.name} size="lg" />
        <div className="min-w-0">
          <p className="truncate text-lg font-bold text-navy">
            {business.name}
          </p>
          <div className="mt-1.5">
            <StatusPill
              active={business.is_active}
              pending={!business.approved_at}
            />
          </div>
        </div>
      </div>
      <div className="mt-5 grid grid-cols-2 gap-3">
        <div className="rounded-xl bg-slate-50 px-4 py-3">
          <p className="text-xs text-muted">Users</p>
          <p className="mt-1 text-2xl font-bold text-navy">
            {business.users_count}
          </p>
        </div>
        <div className="rounded-xl bg-slate-50 px-4 py-3">
          <p className="text-xs text-muted">Branches</p>
          <p className="mt-1 text-2xl font-bold text-navy">
            {business.branches_count}
          </p>
        </div>
      </div>
      <ul className="mt-4 space-y-1.5 text-sm">
        {business.branches.map((branch) => (
          <li key={branch.id} className="flex items-center gap-2 text-navy">
            <Icon name="store" className="h-4 w-4 text-slate-400" />
            {branch.name}
          </li>
        ))}
      </ul>
      <p className="mt-5 text-xs text-muted">Business ID</p>
      <p className="mt-1 break-all font-mono text-xs text-navy">
        {business.id}
      </p>
    </Card>
  );
}

function BusinessForm({
  business,
  onSaved,
}: {
  business: BusinessDetail;
  onSaved: () => Promise<void>;
}) {
  const feedback = useFeedback();
  const [busy, setBusy] = useState(false);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => (form.get(name) as string).trim();
    setBusy(true);
    const { error } = await sendAdmin<BusinessRow>(
      "PATCH",
      `businesses/${business.id}`,
      {
        name: text("name"),
        ...(text("slug").toLowerCase() !== business.slug
          ? { slug: text("slug").toLowerCase() }
          : {}),
        email: text("email") || null,
        phone: text("phone") || null,
        timezone: text("timezone"),
      },
    );
    setBusy(false);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast("Business details saved");
    await onSaved();
  }

  return (
    <Card
      title="Business details"
      subtitle="Name and contact shown to the shop"
    >
      <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        <Input
          label="Business name"
          name="name"
          minLength={2}
          maxLength={150}
          defaultValue={business.name}
          required
          className="sm:col-span-2"
        />
        <div className="sm:col-span-2">
          <Input
            label="Store address"
            name="slug"
            title="3–40 letters, numbers or dashes, not at the start or end"
            defaultValue={business.slug}
            required
            minLength={3}
            maxLength={40}
            pattern="[a-zA-Z0-9][a-zA-Z0-9-]*[a-zA-Z0-9]"
            hint="Small letters, numbers and dashes. Changing it breaks the old link."
          />
          {business.store_url && (
            <a
              href={business.store_url}
              target="_blank"
              rel="noreferrer"
              className="mt-1 inline-block text-xs font-semibold text-accent hover:underline"
            >
              {business.store_url.replace(/^https?:\/\//, "")}
            </a>
          )}
        </div>
        <Input
          label="Email"
          name="email"
          type="email"
          defaultValue={business.email ?? ""}
        />
        <Input
          label="Phone"
          name="phone"
          minLength={7}
          maxLength={30}
          type="tel"
          defaultValue={business.phone ?? ""}
        />
        <label className="block">
          <span className="text-xs font-semibold text-muted">Time zone</span>
          <select
            name="timezone"
            defaultValue={business.timezone}
            className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
          >
            {!TIMEZONES.some(([zone]) => zone === business.timezone) && (
              <option value={business.timezone}>{business.timezone}</option>
            )}
            {TIMEZONES.map(([zone, label]) => (
              <option key={zone} value={zone}>
                {label} ({zone})
              </option>
            ))}
          </select>
        </label>
        <Input
          label="Currency"
          name="currency"
          defaultValue={business.currency}
          disabled
        />
        <FormFooter busy={busy} />
      </form>
    </Card>
  );
}

function OwnerForm({
  business,
  onSaved,
}: {
  business: BusinessDetail;
  onSaved: () => Promise<void>;
}) {
  const feedback = useFeedback();
  const [busy, setBusy] = useState(false);
  const owner = business.owner;

  if (!owner) {
    return (
      <Card title="Owner">
        <p className="text-sm text-muted">
          This business has no owner account.
        </p>
      </Card>
    );
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => (form.get(name) as string).trim();
    setBusy(true);
    const { error } = await sendAdmin<BusinessDetail>(
      "PATCH",
      `businesses/${business.id}/owner`,
      {
        name: text("name"),
        username: text("username").toLowerCase(),
        email: text("email") || null,
        phone: text("phone") || null,
      },
    );
    setBusy(false);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast("Owner details saved");
    await onSaved();
  }

  return (
    <Card
      title="Owner"
      subtitle={
        owner.last_login_at
          ? `Last login ${timeAgo(owner.last_login_at)}`
          : "Has not logged in yet"
      }
    >
      <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        <Input
          label="Full name"
          name="name"
          minLength={2}
          maxLength={150}
          defaultValue={owner.name}
          required
        />
        <Input
          label="Username"
          name="username"
          pattern="[A-Za-z0-9._]{3,30}"
          minLength={3}
          maxLength={30}
          title="3–30 letters, numbers, dot or underscore"
          defaultValue={owner.username}
          required
          hint="Used to log in"
        />
        <Input
          label="Email"
          name="email"
          type="email"
          defaultValue={owner.email ?? ""}
        />
        <Input
          label="Phone"
          name="phone"
          minLength={7}
          maxLength={30}
          type="tel"
          defaultValue={owner.phone ?? ""}
        />
        <FormFooter busy={busy} />
      </form>
    </Card>
  );
}

function PasswordForm({
  business,
  onSaved,
}: {
  business: BusinessDetail;
  onSaved: () => Promise<void>;
}) {
  const feedback = useFeedback();
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);

  if (!business.owner) {
    return null;
  }

  function generate() {
    const chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789";
    const values = crypto.getRandomValues(new Uint32Array(12));
    setPassword(Array.from(values, (v) => chars[v % chars.length]).join(""));
    setShow(true);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const ok = await feedback.confirm({
      title: "Set a new owner password?",
      message:
        "The owner will be signed out on every device and must use the new password.",
      confirmLabel: "Set password",
    });
    if (!ok) return;
    setBusy(true);
    const { error } = await sendAdmin(
      "POST",
      `businesses/${business.id}/owner/password`,
      { password },
    );
    setBusy(false);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast("Password changed. Share it with the owner privately.");
    setPassword("");
    setShow(false);
    await onSaved();
  }

  return (
    <Card
      title="Reset owner password"
      subtitle={`For @${business.owner.username}`}
    >
      <form
        onSubmit={save}
        className="flex flex-col gap-3 sm:flex-row sm:items-end"
      >
        <label className="block flex-1">
          <span className="text-xs font-semibold text-muted">New password</span>
          <span className="relative mt-1.5 block">
            <input
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              type={show ? "text" : "password"}
              minLength={8}
              required
              autoComplete="new-password"
              placeholder="At least 8 characters"
              maxLength={128}
              className="h-11 w-full rounded-xl border border-slate-200 bg-white pl-3 pr-11 font-mono text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
            />
            <button
              type="button"
              onClick={() => setShow((v) => !v)}
              className="absolute right-1.5 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-100 hover:text-navy"
              aria-label={show ? "Hide password" : "Show password"}
            >
              <Icon name={show ? "eyeOff" : "eye"} className="h-4 w-4" />
            </button>
          </span>
        </label>
        <button
          type="button"
          onClick={generate}
          className="h-11 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
        >
          Generate
        </button>
        <button
          type="submit"
          disabled={busy || password.length < 8}
          className="inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
        >
          <Icon name="key" className="h-4 w-4" />
          {busy ? "Saving…" : "Set password"}
        </button>
      </form>
    </Card>
  );
}

function UsersCard({ business }: { business: BusinessDetail }) {
  return (
    <Card title="Users" subtitle="Everyone who can log in to this shop" flush>
      <ul className="divide-y divide-slate-100">
        {business.users.map((user) => (
          <li key={user.id} className="flex items-center gap-4 px-6 py-3.5">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-bold text-navy">
              {user.name
                .split(" ")
                .map((part) => part[0])
                .slice(0, 2)
                .join("")
                .toUpperCase()}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold text-navy">
                {user.name}
              </p>
              <p className="truncate text-xs text-muted">
                @{user.username}
                {user.email && ` · ${user.email}`}
                {user.phone && ` · ${formatPhone(user.phone)}`}
              </p>
            </div>
            <span className="hidden text-xs text-muted sm:block">
              {user.last_login_at
                ? timeAgo(user.last_login_at)
                : "Never logged in"}
            </span>
            <span className="rounded-md bg-accent/10 px-2 py-0.5 text-xs font-semibold capitalize text-accent">
              {user.role}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

const ACTIVITY_PAGE = 10;

/** Calls onSeen when it scrolls into view (also inside a scrolling box). */
function LoadWhenSeen({ onSeen }: { onSeen: () => void }) {
  const spot = useRef<HTMLDivElement>(null);
  const latest = useRef(onSeen);
  useEffect(() => {
    latest.current = onSeen;
  });
  useEffect(() => {
    const node = spot.current;
    if (!node) return;
    const watch = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) latest.current();
      },
      { rootMargin: "200px" },
    );
    watch.observe(node);
    return () => watch.disconnect();
  }, []);
  return <div ref={spot} aria-hidden="true" />;
}

/** Newest first, 10 at a time, in a fixed-height box (no scrollbar): more load as it scrolls, or with Show more. */
function ActivityCard({
  activity,
  businessId,
  getJson,
}: {
  activity: AdminAction[] | null;
  businessId: string;
  getJson: <T>(path: string) => Promise<T | null>;
}) {
  const [older, setOlder] = useState<AdminAction[]>([]);
  const [loading, setLoading] = useState(false);
  const [done, setDone] = useState(false);
  const [base, setBase] = useState(activity);
  // A fresh first page (after a change on this page) starts the list again.
  if (base !== activity) {
    setBase(activity);
    setOlder([]);
    setDone(false);
  }
  const items = [...(activity ?? []), ...older];
  const more = !done && activity !== null && activity.length >= ACTIVITY_PAGE;

  async function loadMore() {
    if (loading || !more || items.length === 0) return;
    setLoading(true);
    const last = items[items.length - 1];
    const next = await getJson<AdminAction[]>(
      `businesses/${businessId}/activity?limit=${ACTIVITY_PAGE}&before=${encodeURIComponent(last.created_at)}`,
    );
    setLoading(false);
    const fresh = (next ?? []).filter((a) => !items.some((b) => b.id === a.id));
    setOlder((current) => [...current, ...fresh]);
    if (!next || next.length < ACTIVITY_PAGE) setDone(true);
  }

  return (
    <Card title="Admin activity" subtitle="What our team did here">
      {activity === null ? (
        <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
      ) : items.length === 0 ? (
        <p className="text-sm text-muted">Nothing yet.</p>
      ) : (
        <div
          className="no-scrollbar max-h-[560px] overflow-y-auto overscroll-contain"
          onScroll={(event) => {
            const box = event.currentTarget;
            if (box.scrollHeight - box.scrollTop - box.clientHeight < 120)
              loadMore();
          }}
        >
          <ol className="space-y-4">
            {items.map((item) => (
              <li key={item.id} className="flex gap-3">
                <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent/10 text-accent">
                  <Icon name="history" className="h-3.5 w-3.5" />
                </span>
                <div className="min-w-0">
                  <p className="text-sm font-medium text-navy">
                    {actionLabel(item.action)}
                  </p>
                  <p className="text-xs text-muted">
                    {item.admin_name} · {timeAgo(item.created_at)}
                  </p>
                  {item.detail && (
                    <p className="mt-0.5 text-xs text-slate-400">
                      {item.detail}
                    </p>
                  )}
                </div>
              </li>
            ))}
          </ol>
          {more && <LoadWhenSeen onSeen={loadMore} />}
          {more && (
            <button
              type="button"
              onClick={loadMore}
              disabled={loading}
              className="mt-4 h-9 w-full rounded-xl text-sm font-semibold text-accent ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-60"
            >
              {loading ? "Loading…" : "Show more"}
            </button>
          )}
          {!more && items.length > ACTIVITY_PAGE && (
            <p className="mt-4 text-center text-xs text-muted">
              That&apos;s everything.
            </p>
          )}
        </div>
      )}
    </Card>
  );
}

function DangerButton({
  icon,
  label,
  hint,
  onClick,
  tone = "danger",
  disabled = false,
}: {
  icon: IconName;
  label: string;
  hint: string;
  onClick: () => void;
  tone?: "danger" | "accent";
  disabled?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left ring-1 ring-slate-200 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-transparent"
    >
      <span
        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${
          tone === "danger"
            ? "bg-rose-50 text-rose-500"
            : "bg-accent/10 text-accent"
        }`}
      >
        <Icon name={icon} className="h-4 w-4" />
      </span>
      <span className="min-w-0">
        <span className="block text-sm font-semibold text-navy">{label}</span>
        <span className="block text-xs text-muted">{hint}</span>
      </span>
    </button>
  );
}

/** Delete needs the business name typed in, so it can't happen by a slip of the mouse. */
function DeleteBusiness({
  business,
  onDeleted,
}: {
  business: BusinessDetail;
  onDeleted: () => void;
}) {
  const feedback = useFeedback();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) =>
      event.key === "Escape" && setOpen(false);
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  async function remove() {
    setBusy(true);
    const { error } = await sendAdmin("DELETE", `businesses/${business.id}`);
    setBusy(false);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${business.name} deleted`);
    onDeleted();
  }

  return (
    <>
      <DangerButton
        icon="trash"
        label="Delete business"
        hint="Removes the shop, its users and branches for good"
        onClick={() => {
          setTyped("");
          setOpen(true);
        }}
      />
      {open && (
        <div
          className="fixed inset-0 z-[70] flex items-center justify-center p-4"
          role="alertdialog"
          aria-modal="true"
        >
          <div
            className="absolute inset-0 bg-overlay backdrop-blur-sm"
            onClick={() => setOpen(false)}
          />
          <div className="dialog-in relative w-full max-w-sm rounded-2xl bg-white p-6 shadow-2xl">
            <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-rose-50 text-rose-500">
              <Icon name="trash" />
            </span>
            <h2 className="mt-4 text-lg font-bold text-navy">
              Delete {business.name}?
            </h2>
            <p className="mt-1.5 text-sm text-muted">
              This can&apos;t be undone. Type{" "}
              <span className="font-semibold text-navy">{business.name}</span>{" "}
              to confirm.
            </p>
            <input
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              autoFocus
              className="mt-4 h-11 w-full rounded-xl border border-slate-200 px-3 text-sm text-navy outline-none focus:border-rose-400 focus:ring-4 focus:ring-rose-100"
            />
            <div className="mt-5 flex gap-3">
              <button
                onClick={() => setOpen(false)}
                className="h-11 flex-1 rounded-xl text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                onClick={remove}
                disabled={busy || typed.trim() !== business.name}
                className="h-11 flex-1 rounded-xl bg-rose-500 text-sm font-semibold text-white hover:bg-rose-600 disabled:opacity-40"
              >
                {busy ? "Deleting…" : "Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

function Input({
  label,
  hint,
  className = "",
  ...props
}: {
  label: string;
  hint?: string;
  className?: string;
} & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className={`block ${className}`}>
      <span className="text-xs font-semibold text-muted">{label}</span>
      <input
        {...props}
        className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none transition hover:border-slate-300 focus:border-accent focus:ring-4 focus:ring-accent/10 disabled:bg-slate-50 disabled:text-muted"
      />
      {hint && (
        <span className="mt-1 block text-xs text-slate-400">{hint}</span>
      )}
    </label>
  );
}

function FormFooter({
  busy,
  children,
}: {
  busy: boolean;
  children?: ReactNode;
}) {
  return (
    <div className="flex items-center justify-end gap-3 sm:col-span-2">
      {children}
      <button
        type="submit"
        disabled={busy}
        className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
      >
        {busy ? "Saving…" : "Save changes"}
      </button>
    </div>
  );
}
