"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { Card, StatTile } from "@/components/app-shell";
import { BLUE, HBars, Legend, ROSE, TEAL } from "@/components/charts";
import {
  CustomizeButtons,
  DashboardGrid,
  DateRangePicker,
  DEFAULT_RANGE,
  rangeQuery,
  rangeWords,
  useDashboardLayout,
  type DateRange,
  type Slot,
  type Widget,
} from "@/components/dashboard-builder";
import { Icon } from "@/components/icons";
import { Change, PeriodBars, type Unit } from "@/components/trend-bits";

import {
  AdminShell,
  BusinessAvatar,
  StatusPill,
  SUBSCRIPTION_LABELS,
  formatMoney,
  formatPhone,
  sendAdmin,
  HEALTH_LEVELS,
  HealthScore,
  timeAgo,
  useAdmin,
  type BusinessPage,
  type HealthPage,
  type Stats,
  type SubscriptionStatus,
} from "./admin-kit";

export default function AdminDashboardPage() {
  const { admin, getJson, logout } = useAdmin();
  const [stats, setStats] = useState<Stats | null>(null);
  const [recent, setRecent] = useState<BusinessPage | null>(null);
  const [suspended, setSuspended] = useState<BusinessPage | null>(null);
  const [health, setHealth] = useState<HealthPage | null>(null);
  const [range, setRange] = useState<DateRange>(DEFAULT_RANGE);
  const [trends, setTrends] = useState<Trends | null>(null);

  useEffect(() => {
    let active = true;
    getJson<Trends>(`trends?${rangeQuery(range)}`).then((data) => {
      if (active) setTrends(data);
    });
    return () => {
      active = false;
    };
  }, [getJson, range]);

  useEffect(() => {
    getJson<Stats>("stats").then(setStats);
    getJson<BusinessPage>("businesses?page=1&page_size=6").then(setRecent);
    getJson<BusinessPage>(
      "businesses?page=1&page_size=4&status=suspended",
    ).then(setSuspended);
    getJson<HealthPage>("shop-health").then(setHealth);
  }, [getJson]);

  const atRisk = health?.items.filter((h) => h.level !== "healthy").slice(0, 6);

  const days = stats?.signups_last_14_days ?? [];
  const series = days.map((d) => d.count);
  const activeShare = stats?.businesses_total
    ? Math.round((stats.businesses_active / stats.businesses_total) * 100)
    : 0;

  const widgets: Widget[] = [
    {
      id: "key-numbers",
      title: "Key numbers",
      size: "full",
      render: () => (
        <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
          <StatTile
            label="Businesses"
            value={stats?.businesses_total}
            icon="store"
            series={series}
            hint={stats ? `+${stats.new_businesses_7d} this week` : undefined}
          />
          <StatTile
            label="Active"
            value={stats?.businesses_active}
            icon="check"
            tone="green"
            hint={stats ? `${activeShare}% of all shops` : undefined}
          />
          <StatTile
            label="Suspended"
            value={stats?.businesses_suspended}
            icon="pause"
            tone="red"
            hint={
              stats
                ? stats.businesses_suspended
                  ? "Can't log in"
                  : "None right now"
                : undefined
            }
          />
          <StatTile
            label="Users"
            value={stats?.users_total}
            icon="users"
            hint={
              stats && stats.businesses_total
                ? `${(stats.users_total / stats.businesses_total).toFixed(1)} per shop`
                : undefined
            }
          />
        </div>
      ),
    },
    {
      id: "signups",
      title: "Sign-ups",
      size: "half",
      render: () => (
        <Card
          title="Sign-ups"
          subtitle="New businesses in this period"

          toolbar={
            trends && (
              <Change
                now={trends.current.signups}
                before={trends.previous.signups}
                words={words}
              />
            )
          }
        >
          <PeriodBars data={trends} name="Sign-ups" pick={(p) => p.signups} />
        </Card>
      ),
    },
    {
      id: "business-status",
      title: "Business status",
      size: "third",
      render: () => (
        <Card title="Business status" subtitle="Active vs suspended">
          <Donut
            active={stats?.businesses_active ?? 0}
            suspended={stats?.businesses_suspended ?? 0}
          />
        </Card>
      ),
    },
    {
      id: "shops-in-use",
      title: "Shops in use",
      size: "third",
      render: () => (
        <Card
          title="Shops in use"
          subtitle={`Shops where someone logged in, per ${trends?.unit ?? "day"}`}
          toolbar={
            trends && (
              <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-navy">
                Latest: {trends.points.at(-1)?.active_shops ?? 0}
              </span>
            )
          }
        >
          <PeriodBars
            data={trends}
            name="Shops in use"
            pick={(p) => p.active_shops}
          />
        </Card>
      ),
    },
    {
      id: "money-collected",
      title: "Money collected",
      size: "half",
      render: () => (
        <Card
          title="Money collected"
          subtitle="Payments received in this period"
          toolbar={
            trends && (
              <Change
                now={trends.current.collected_cents}
                before={trends.previous.collected_cents}
                words={words}
                format={money}
              />
            )
          }
        >
          <PeriodBars
            data={trends}
            name="Collected"
            pick={(p) => p.collected_cents}
            format={money}
          />
        </Card>
      ),
    },
    {
      id: "support-load",
      title: "Support load",
      size: "half",
      render: () => (
        <Card
          title="Support load"
          subtitle="Tickets opened and closed"
          toolbar={
            trends && (
              <Legend
                items={[
                  [`Opened · ${trends.current.tickets_opened}`, BLUE],
                  [`Closed · ${trends.current.tickets_closed}`, TEAL],
                ]}
              />
            )
          }
        >
          <PeriodBars
            data={trends}
            series={[
              ["Opened", BLUE, (p) => p.tickets_opened],
              ["Closed", TEAL, (p) => p.tickets_closed],
            ]}
          />
        </Card>
      ),
    },
    {
      id: "revenue-by-plan",
      title: "Monthly revenue by plan",
      size: "half",
      render: () => (
        <Card
          title="Monthly revenue by plan"
          subtitle="Paying shops on each plan; trials shown beside"
          toolbar={
            stats && (
              <span className="rounded-lg bg-accent/10 px-2.5 py-1 text-xs font-semibold text-accent">
                {money(stats.mrr_cents)} / month
              </span>
            )
          }
        >
          {!trends ? (
            <div className="h-48 animate-pulse rounded-xl bg-slate-100" />
          ) : trends.plans.length === 0 ? (
            <p className="py-12 text-center text-sm text-muted">
              No shop is on a plan yet.
            </p>
          ) : (
            <HBars
              format={money}
              rows={trends.plans.map((plan) => ({
                label: plan.plan,
                value: plan.mrr_cents,
                note: `${plan.paying} paying · ${plan.trialing} on trial`,
              }))}
            />
          )}
        </Card>
      ),
    },
    {
      id: "plan-status",
      title: "Shops by plan status",
      size: "third",
      render: () => (
        <Card
          title="Shops by plan status"
          subtitle="Where every shop stands today"
        >
          {!stats ? (
            <div className="h-48 animate-pulse rounded-xl bg-slate-100" />
          ) : (
            <HBars
              rows={STATUS_ROWS.map(([status, color]) => ({
                label: SUBSCRIPTION_LABELS[status],
                value: stats.status_counts?.[status] ?? 0,
                color,
                href:
                  status === "trialing" || status === "expired"
                    ? `/admin/businesses?status=${status}`
                    : undefined,
              }))}
            />
          )}
        </Card>
      ),
    },
    {
      id: "trials",
      title: "Trials",
      size: "third",
      render: () => (
        <Card title="Trials" subtitle="Free trials running and ending soon">
          {!stats ? (
            <div className="h-48 animate-pulse rounded-xl bg-slate-100" />
          ) : (
            <div className="grid gap-4 sm:grid-cols-3">
              <TrialFact
                label="On trial now"
                value={stats.businesses_trialing}
              />
              <TrialFact
                label="Ending in 3 days"
                value={stats.trials_ending_3d}
                tone={stats.trials_ending_3d ? "warn" : undefined}
              />
              <TrialFact
                label="Ended without paying"
                value={stats.businesses_expired}
                tone={stats.businesses_expired ? "bad" : undefined}
              />
              <p className="text-xs text-muted sm:col-span-3">
                Trial conversion and churn by month are under{" "}
                <Link
                  href="/admin/reports"
                  className="font-semibold text-accent hover:underline"
                >
                  Reports
                </Link>
                .
              </p>
            </div>
          )}
        </Card>
      ),
    },
    {
      id: "needs-attention",
      title: "Needs attention",
      size: "third",
      render: () => (
        <Card title="Needs attention" subtitle="Suspended shops">
          {suspended && suspended.items.length === 0 ? (
            <div className="flex flex-col items-center py-6 text-center">
              <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-teal/10 text-teal">
                <Icon name="check" />
              </span>
              <p className="mt-3 text-sm font-semibold text-navy">
                All shops are active
              </p>
              <p className="mt-1 text-xs text-muted">
                Nothing to look at right now.
              </p>
            </div>
          ) : (
            <ul className="space-y-3">
              {suspended?.items.map((b) => (
                <li
                  key={b.id}
                  className="flex items-center gap-3 rounded-xl bg-slate-50 p-3"
                >
                  <BusinessAvatar name={b.name} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-navy">
                      {b.name}
                    </p>
                    <p className="truncate text-xs text-muted">
                      {b.email ?? formatPhone(b.phone) ?? "No contact"}
                    </p>
                  </div>
                </li>
              ))}
              {suspended && suspended.total > suspended.items.length && (
                <Link
                  href="/admin/businesses?status=suspended"
                  className="block text-center text-sm font-semibold text-accent hover:underline"
                >
                  See all {suspended.total}
                </Link>
              )}
            </ul>
          )}
        </Card>
      ),
    },
    {
      id: "recent-signups",
      title: "Recent sign-ups",
      size: "third",
      render: () => (
        <Card
          title="Recent sign-ups"
          subtitle="Newest shops first"

          flush
          toolbar={
            <Link
              href="/admin/businesses"
              className="flex items-center gap-1 text-sm font-semibold text-accent hover:underline"
            >
              View all
              <Icon name="arrowRight" className="h-4 w-4" />
            </Link>
          }
        >
          <ul className="divide-y divide-slate-100">
            {recent?.items.map((b) => (
              <li key={b.id} className="flex items-center gap-4 px-6 py-3.5">
                <BusinessAvatar name={b.name} />
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold text-navy">{b.name}</p>
                  <p className="truncate text-xs text-muted">
                    {b.owner_name}
                    {b.owner_username && ` · @${b.owner_username}`}
                  </p>
                </div>
                <span className="hidden text-xs text-muted sm:block">
                  {timeAgo(b.created_at)}
                </span>
                <StatusPill active={b.is_active} pending={!b.approved_at} />
              </li>
            ))}
            {recent && recent.items.length === 0 && (
              <li className="px-6 py-12 text-center text-sm text-muted">
                No shops have signed up yet.
              </li>
            )}
            {!recent &&
              [0, 1, 2].map((i) => (
                <li key={i} className="px-6 py-3.5">
                  <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                </li>
              ))}
          </ul>
        </Card>
      ),
    },
    {
      id: "shops-at-risk",
      title: "Shops at risk",
      size: "full",
      render: () => (
        <Card
          title="Shops at risk"
          subtitle="Little or no use lately: worth a call before they leave"
          flush
          toolbar={
            <Link
              href="/admin/shop-health"
              className="flex items-center gap-1 text-sm font-semibold text-accent hover:underline"
            >
              {health
                ? `${health.counts.high} at risk · ${health.counts.medium} to watch`
                : "View all"}
              <Icon name="arrowRight" className="h-4 w-4" />
            </Link>
          }
        >
          <ul className="divide-y divide-slate-100">
            {!health &&
              [0, 1, 2].map((i) => (
                <li key={i} className="px-6 py-3.5">
                  <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                </li>
              ))}
            {atRisk?.length === 0 && (
              <li className="px-6 py-10 text-center text-sm text-muted">
                Every trialing and paying shop is in regular use.
              </li>
            )}
            {atRisk?.map((h) => (
              <li key={h.id}>
                <Link
                  href={`/admin/businesses/${h.id}`}
                  className="flex items-center gap-4 px-6 py-3.5 hover:bg-slate-50"
                >
                  <BusinessAvatar name={h.name} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold text-navy">{h.name}</p>
                    <p className="truncate text-xs text-muted">
                      {h.reasons.join(" · ") || "Lower use than usual"}
                    </p>
                  </div>
                  <span
                    className={`hidden rounded-full px-2.5 py-1 text-xs font-semibold sm:inline ${HEALTH_LEVELS[h.level].pill}`}
                  >
                    {HEALTH_LEVELS[h.level].label}
                  </span>
                  <HealthScore health={h} />
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      ),
    },
  ];

  widgets.sort((a, b) => ORDER.indexOf(a.id) - ORDER.indexOf(b.id));

  const loadLayout = useCallback(
    () => getJson<{ widgets: Slot[] | null }>("dashboard-layout"),
    [getJson],
  );
  const saveLayout = useCallback(async (slots: Slot[] | null) => {
    const { error } = await sendAdmin("PUT", "dashboard-layout", {
      widgets: slots,
    });
    return error;
  }, []);
  const layout = useDashboardLayout(widgets, loadLayout, saveLayout);
  const words = rangeWords(range);

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin"
      title={
        admin ? `Welcome back, ${admin.name.split(" ")[0]}` : "SaaS Dashboard"
      }
      subtitle="Every shop on OpalPOS, at a glance."
      breadcrumb={["Admin", "Dashboard"]}
      actions={
        <div className="flex gap-3">
          <HeroStat label="New this week" value={stats?.new_businesses_7d} />
          <HeroStat label="On trial" value={stats?.businesses_trialing} />
          <HeroStat
            label="Monthly revenue"
            value={stats ? formatMoney(stats.mrr_cents) : undefined}
          />
        </div>
      }
    >
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <DateRangePicker value={range} onChange={setRange} />
          <CustomizeButtons widgets={widgets} layout={layout} />
        </div>
        {layout.editing && (
          <p className="rounded-xl bg-accent/5 px-4 py-3 text-sm text-navy ring-1 ring-accent/20">
            Drag a card to move it, or use the arrows. Pick a width or hide a
            card, then press Save layout.
          </p>
        )}
        <DashboardGrid widgets={widgets} layout={layout} />
      </div>
    </AdminShell>
  );
}

/** The default order: rows of 6 columns (⅓ = 2, ½ = 3, full = 6). */
const ORDER = [
  "key-numbers",
  "signups",
  "money-collected",
  "shops-in-use",
  "business-status",
  "plan-status",
  "support-load",
  "revenue-by-plan",
  "trials",
  "needs-attention",
  "recent-signups",
  "shops-at-risk",
];

const STATUS_ROWS: [SubscriptionStatus, string][] = [
  ["trialing", BLUE],
  ["active", TEAL],
  ["past_due", ROSE],
  ["unpaid", "#9f1239"],
  ["expired", "#94a3b8"],
  ["canceled", "#cbd5e1"],
];

function TrialFact({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone?: "warn" | "bad";
}) {
  return (
    <div className="rounded-xl bg-slate-50 px-4 py-4">
      <p className="text-xs font-medium text-muted">{label}</p>
      <p
        className={`mt-1 text-2xl font-bold ${tone === "bad" ? "text-rose-600" : tone === "warn" ? "text-accent" : "text-navy"}`}
      >
        {value}
      </p>
    </div>
  );
}

function HeroStat({
  label,
  value,
}: {
  label: string;
  value: number | string | undefined;
}) {
  return (
    <div className="rounded-xl bg-white/5 px-4 py-2.5 ring-1 ring-white/10 backdrop-blur">
      <p className="text-[11px] text-[#a5acc9]">{label}</p>
      <p className="text-lg font-bold text-white">{value ?? "–"}</p>
    </div>
  );
}

type TrendPoint = {
  start: string;
  label: string;
  signups: number;
  active_shops: number;
  collected_cents: number;
  tickets_opened: number;
  tickets_closed: number;
};

type Totals = {
  signups: number;
  collected_cents: number;
  tickets_opened: number;
  tickets_closed: number;
};

type Trends = {
  start: string;
  end: string;
  unit: Unit;
  points: TrendPoint[];
  current: Totals;
  previous: Totals;
  plans: {
    plan: string;
    paying: number;
    trialing: number;
    mrr_cents: number;
  }[];
};

const money = (cents: number) => formatMoney(cents);

/** Ring chart of active vs suspended businesses. */
function Donut({ active, suspended }: { active: number; suspended: number }) {
  const total = active + suspended;
  const r = 52;
  const c = 2 * Math.PI * r;
  const activeShare = total ? active / total : 0;
  return (
    <div className="flex flex-col items-center">
      <div className="relative">
        <svg viewBox="0 0 140 140" className="h-44 w-44 -rotate-90">
          <circle
            cx="70"
            cy="70"
            r={r}
            fill="none"
            stroke="#eef1f8"
            strokeWidth="16"
          />
          <circle
            cx="70"
            cy="70"
            r={r}
            fill="none"
            stroke="#13c296"
            strokeWidth="16"
            strokeLinecap="round"
            strokeDasharray={`${activeShare * c} ${c}`}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-3xl font-extrabold text-navy">
            {total ? Math.round(activeShare * 100) : 0}%
          </span>
          <span className="text-xs text-slate-400">active</span>
        </div>
      </div>
      <div className="mt-5 grid w-full grid-cols-2 gap-3">
        <div className="rounded-xl bg-slate-50 px-4 py-3">
          <p className="flex items-center gap-1.5 text-xs font-medium text-muted">
            <span className="h-2 w-2 rounded-full bg-teal" /> Active
          </p>
          <p className="mt-1 text-xl font-bold text-navy">{active}</p>
        </div>
        <div className="rounded-xl bg-slate-50 px-4 py-3">
          <p className="flex items-center gap-1.5 text-xs font-medium text-muted">
            <span className="h-2 w-2 rounded-full bg-slate-300" /> Suspended
          </p>
          <p className="mt-1 text-xl font-bold text-navy">{suspended}</p>
        </div>
      </div>
    </div>
  );
}
