"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Card, StatTile } from "@/components/app-shell";
import { BLUE, HBars, ROSE, TEAL } from "@/components/charts";
import { Icon } from "@/components/icons";

import {
  AdminShell,
  BusinessAvatar,
  StatusPill,
  SUBSCRIPTION_LABELS,
  formatMoney,
  formatPhone,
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

        <div className="grid gap-6 lg:grid-cols-3">
          <Card
            title="Sign-ups"
            subtitle="New businesses per day, last 14 days"
            className="lg:col-span-2"
            toolbar={
              <span className="rounded-lg bg-accent/10 px-2.5 py-1 text-xs font-semibold text-accent">
                {series.reduce((a, b) => a + b, 0)} in 14 days
              </span>
            }
          >
            <AreaChart days={days} />
          </Card>

          <Card title="Business status" subtitle="Active vs suspended">
            <Donut
              active={stats?.businesses_active ?? 0}
              suspended={stats?.businesses_suspended ?? 0}
            />
          </Card>
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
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
          <Card
            title="Trials"
            subtitle="Free trials running and ending soon"
            className="lg:col-span-2"
          >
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
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <Card
            title="Recent sign-ups"
            subtitle="Newest shops first"
            className="lg:col-span-2"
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
                  <StatusPill active={b.is_active} />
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
        </div>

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
      </div>
    </AdminShell>
  );
}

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

/** Smooth area chart with gradient fill; one point per day. */
function AreaChart({ days }: { days: { day: string; count: number }[] }) {
  if (days.length < 2) {
    return <div className="h-56 animate-pulse rounded-xl bg-slate-100" />;
  }
  const width = 640;
  const height = 220;
  const top = 16;
  const bottom = 28;
  const max = Math.max(1, ...days.map((d) => d.count));
  const x = (i: number) => (i / (days.length - 1)) * width;
  const y = (v: number) => top + (1 - v / max) * (height - top - bottom);
  const points = days.map((d, i) => [x(i), y(d.count)] as const);
  const line = points
    .map(([px, py], i) => {
      if (i === 0) {
        return `M${px},${py}`;
      }
      const [qx, qy] = points[i - 1];
      const mid = (qx + px) / 2;
      return `C${mid},${qy} ${mid},${py} ${px},${py}`;
    })
    .join(" ");
  const base = height - bottom;

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="h-auto w-full overflow-visible"
    >
      <defs>
        <linearGradient id="area-fill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#3056d3" stopOpacity="0.2" />
          <stop offset="1" stopColor="#3056d3" stopOpacity="0" />
        </linearGradient>
      </defs>
      {[0, 0.5, 1].map((f) => (
        <line
          key={f}
          x1="0"
          x2={width}
          y1={top + f * (base - top)}
          y2={top + f * (base - top)}
          stroke="#e2e8f0"
          strokeDasharray="4 6"
        />
      ))}
      <path
        d={`${line} L${width},${base} L0,${base} Z`}
        fill="url(#area-fill)"
      />
      <path
        d={line}
        fill="none"
        stroke="#3056d3"
        strokeWidth="3"
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
      {points.map(([px, py], i) => (
        <g key={days[i].day}>
          <circle
            cx={px}
            cy={py}
            r={days[i].count ? 4.5 : 0}
            fill="#fff"
            stroke="#3056d3"
            strokeWidth="2.5"
            vectorEffect="non-scaling-stroke"
          >
            <title>{`${days[i].day}: ${days[i].count}`}</title>
          </circle>
          <text
            x={px}
            y={height - 6}
            textAnchor="middle"
            className="fill-slate-400 text-[11px]"
          >
            {days[i].day.slice(8)}
          </text>
        </g>
      ))}
    </svg>
  );
}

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
