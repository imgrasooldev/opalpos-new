"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";

import {
  AdminShell,
  canManageShops,
  sendAdmin,
  timeAgo,
  useAdmin,
} from "../admin-kit";

type Status = "ok" | "warn" | "down";

type Check = {
  key: string;
  label: string;
  status: Status;
  detail: string;
  latency_ms: number | null;
};

type Job = {
  name: string;
  label: string;
  status: Status;
  every_seconds: number;
  last_run_at: string | null;
  last_ok: boolean | null;
  detail: string | null;
  runs: number;
  failures: number;
};

type Monitoring = {
  status: Status;
  checked_at: string;
  environment: string;
  version: string;
  checks: Check[];
  traffic: {
    started_at: string;
    uptime_seconds: number;
    requests_1h: number;
    errors_1h: number;
    avg_ms: number | null;
    p95_ms: number | null;
    minutes: { minute: string; requests: number; errors: number }[];
  };
  jobs: Job[];
  shops: {
    shops_active_24h: number;
    shops_active_7d: number;
    users_active_24h: number;
    signed_in_devices: number;
    owner_sessions_30m: number;
    dormant: {
      id: string;
      name: string;
      last_seen_at: string | null;
      created_at: string;
    }[];
  };
  errors_24h: number;
  open_error_groups: number;
};

type ErrorGroup = {
  fingerprint: string;
  error_type: string;
  message: string;
  method: string;
  route: string;
  count: number;
  shops_affected: number;
  first_seen: string;
  last_seen: string;
  fixed: boolean;
};

type GetJson = <T>(path: string) => Promise<T | null>;

type ErrorDetail = {
  group: ErrorGroup;
  traceback: string;
  occurrences: {
    id: string;
    created_at: string;
    method: string;
    path: string;
    business_id: string | null;
    business_name: string | null;
  }[];
};

const REFRESH_SECONDS = 30;

const STATUS_STYLE: Record<
  Status,
  { dot: string; text: string; label: string }
> = {
  ok: { dot: "bg-teal", text: "text-teal", label: "Working" },
  warn: { dot: "bg-amber-400", text: "text-amber-600", label: "Needs a look" },
  down: { dot: "bg-rose-500", text: "text-rose-600", label: "Down" },
};

const BANNER: Record<Status, string> = {
  ok: "All systems working",
  warn: "Working, but something needs a look",
  down: "Something is down",
};

function Dot({ status }: { status: Status }) {
  return (
    <span className="relative flex h-2.5 w-2.5">
      {status !== "ok" && (
        <span
          className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-60 ${STATUS_STYLE[status].dot}`}
        />
      )}
      <span
        className={`relative inline-flex h-2.5 w-2.5 rounded-full ${STATUS_STYLE[status].dot}`}
      />
    </span>
  );
}

function formatUptime(seconds: number) {
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (days) return `${days} d ${hours} h`;
  if (hours) return `${hours} h ${minutes} min`;
  return `${minutes} min`;
}

function formatEvery(seconds: number) {
  if (seconds % 86400 === 0)
    return seconds === 86400 ? "daily" : `every ${seconds / 86400} days`;
  if (seconds % 3600 === 0) return `every ${seconds / 3600} h`;
  return `every ${Math.round(seconds / 60)} min`;
}

export default function MonitoringPage() {
  const { admin, getJson, logout } = useAdmin();
  const [data, setData] = useState<Monitoring | null>(null);
  const [errors, setErrors] = useState<ErrorGroup[] | null>(null);
  const [showFixed, setShowFixed] = useState(false);
  const [auto, setAuto] = useState(true);
  const [loading, setLoading] = useState(false);
  const [now, setNow] = useState<number | null>(null);
  const canSeeErrors = canManageShops(admin);

  const load = useCallback(async () => {
    setLoading(true);
    const [overview, groups] = await Promise.all([
      getJson<Monitoring>("monitoring"),
      canSeeErrors
        ? getJson<ErrorGroup[]>(
            `monitoring/errors?days=7&include_fixed=${showFixed}`,
          )
        : null,
    ]);
    setLoading(false);
    if (overview) setData(overview);
    setErrors(groups);
    setNow(Date.now());
  }, [getJson, canSeeErrors, showFixed]);

  useEffect(() => {
    let active = true;
    const run = () => {
      Promise.all([
        getJson<Monitoring>("monitoring"),
        canSeeErrors
          ? getJson<ErrorGroup[]>(
              `monitoring/errors?days=7&include_fixed=${showFixed}`,
            )
          : null,
      ]).then(([overview, groups]) => {
        if (!active) return;
        if (overview) setData(overview);
        setErrors(groups);
        setNow(Date.now());
      });
    };
    run();
    const timer = auto
      ? window.setInterval(run, REFRESH_SECONDS * 1000)
      : undefined;
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [getJson, canSeeErrors, showFixed, auto]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 5000);
    return () => window.clearInterval(timer);
  }, []);

  const updatedAgo =
    data && now !== null
      ? Math.max(
          0,
          Math.round((now - new Date(data.checked_at).getTime()) / 1000),
        )
      : null;

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/monitoring"
      title="Monitoring"
      subtitle="Is everything running? Server health, traffic, background jobs and errors."
      breadcrumb={["Admin", "System", "Monitoring"]}
      actions={
        <div className="flex items-center gap-2">
          <label className="flex cursor-pointer items-center gap-2 rounded-xl bg-white px-3 py-2.5 text-sm font-semibold text-navy ring-1 ring-slate-200">
            <input
              type="checkbox"
              checked={auto}
              onChange={(e) => setAuto(e.target.checked)}
              className="accent-accent"
            />
            Auto refresh
          </label>
          <button
            onClick={load}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90 disabled:opacity-60"
          >
            <Icon
              name="history"
              className={`h-4 w-4 ${loading ? "animate-spin" : ""}`}
            />
            Refresh
          </button>
        </div>
      }
    >
      <div className="space-y-6">
        <StatusBanner data={data} updatedAgo={updatedAgo} auto={auto} />

        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data
            ? data.checks.map((check) => (
                <CheckCard key={check.key} check={check} />
              ))
            : [0, 1, 2, 3, 4, 5].map((i) => (
                <div
                  key={i}
                  className="h-24 animate-pulse rounded-2xl bg-white ring-1 ring-slate-200/70"
                />
              ))}
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <TrafficCard data={data} />
          <JobsCard jobs={data?.jobs} />
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <ErrorsCard
            getJson={getJson}
            canSee={canSeeErrors}
            errors={errors}
            count24h={data?.errors_24h}
            showFixed={showFixed}
            onShowFixed={setShowFixed}
            onChanged={load}
          />
          <ShopsCard shops={data?.shops} />
        </div>
      </div>
    </AdminShell>
  );
}

function StatusBanner({
  data,
  updatedAgo,
  auto,
}: {
  data: Monitoring | null;
  updatedAgo: number | null;
  auto: boolean;
}) {
  if (!data) {
    return <div className="h-20 animate-pulse rounded-2xl bg-white ring-1 ring-slate-200/70" />;
  }
  const problems =
    data.checks.filter((c) => c.status !== "ok").length +
    data.jobs.filter((j) => j.status !== "ok").length;
  return (
    <section className="flex flex-col gap-4 rounded-2xl bg-white px-6 py-5 shadow-[0_8px_30px_rgba(15,23,42,0.06)] ring-1 ring-slate-200/70 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-center gap-4">
        <span
          className={`flex h-12 w-12 items-center justify-center rounded-2xl ${
            data.status === "ok"
              ? "bg-teal/10 text-teal"
              : data.status === "warn"
                ? "bg-amber-50 text-amber-600"
                : "bg-rose-50 text-rose-600"
          }`}
        >
          <Icon
            name={data.status === "ok" ? "check" : "pulse"}
            className="h-6 w-6"
          />
        </span>
        <div>
          <p className="text-lg font-bold text-navy">{BANNER[data.status]}</p>
          <p className="text-sm text-muted">
            {problems
              ? `${problems} item${problems > 1 ? "s" : ""} below need a look`
              : "Every check passed"}
            {data.open_error_groups > 0 &&
              ` · ${data.errors_24h} server error${data.errors_24h > 1 ? "s" : ""} in the last 24 h`}
          </p>
        </div>
      </div>
      <div className="text-left text-xs text-muted sm:text-right">
        <p>
          Checked{" "}
          {updatedAgo !== null && updatedAgo < 5
            ? "just now"
            : `${updatedAgo}s ago`}
          {auto
            ? ` · refreshes every ${REFRESH_SECONDS}s`
            : " · auto refresh off"}
        </p>
        <p className="mt-0.5">
          {data.environment} · version {data.version}
        </p>
      </div>
    </section>
  );
}

function CheckCard({ check }: { check: Check }) {
  const style = STATUS_STYLE[check.status];
  return (
    <div className="min-w-0 rounded-2xl bg-white p-5 shadow-[0_8px_30px_rgba(15,23,42,0.06)] ring-1 ring-slate-200/70">
      <div className="flex items-center justify-between gap-3">
        <p className="truncate text-sm font-semibold text-navy">
          {check.label}
        </p>
        <span
          className={`inline-flex shrink-0 items-center gap-2 text-xs font-semibold ${style.text}`}
        >
          <Dot status={check.status} />
          {style.label}
        </span>
      </div>
      <p className="mt-2 text-xs text-muted">
        {check.detail}
        {check.latency_ms !== null && (
          <span className="text-slate-400"> · {check.latency_ms} ms</span>
        )}
      </p>
    </div>
  );
}

function TrafficCard({ data }: { data: Monitoring | null }) {
  const traffic = data?.traffic;
  const max = Math.max(1, ...(traffic?.minutes.map((m) => m.requests) ?? [1]));
  const errorRate =
    traffic && traffic.requests_1h
      ? (traffic.errors_1h / traffic.requests_1h) * 100
      : 0;
  const numbers = traffic
    ? [
        {
          label: "Requests",
          value: traffic.requests_1h.toLocaleString("en-US"),
        },
        {
          label: "Error rate",
          value: `${errorRate.toFixed(errorRate && errorRate < 1 ? 2 : 0)}%`,
          bad: traffic.errors_1h > 0,
        },
        {
          label: "Average",
          value: traffic.avg_ms !== null ? `${traffic.avg_ms} ms` : "—",
        },
        {
          label: "Slowest 5%",
          value: traffic.p95_ms !== null ? `${traffic.p95_ms} ms` : "—",
        },
        { label: "Up for", value: formatUptime(traffic.uptime_seconds) },
      ]
    : [];
  return (
    <Card
      title="API traffic"
      subtitle="Last 60 minutes on this API server"
      className="lg:col-span-2"
    >
      {!traffic ? (
        <div className="h-48 animate-pulse rounded-xl bg-slate-100" />
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-5">
            {numbers.map((n) => (
              <div key={n.label}>
                <dt className="text-xs text-muted">{n.label}</dt>
                <dd
                  className={`mt-1 text-lg font-bold ${n.bad ? "text-rose-600" : "text-navy"}`}
                >
                  {n.value}
                </dd>
              </div>
            ))}
          </dl>
          <div
            className="mt-6 flex h-32 items-end gap-[3px]"
            role="img"
            aria-label="Requests per minute, last hour"
          >
            {traffic.minutes.map((m) => (
              <div
                key={m.minute}
                title={`${new Date(m.minute).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}: ${m.requests} requests${m.errors ? `, ${m.errors} errors` : ""}`}
                className="flex min-w-0 flex-1 flex-col justify-end"
                style={{ height: "100%" }}
              >
                {m.errors > 0 && (
                  <div
                    className="rounded-t-sm bg-rose-500"
                    style={{
                      height: `${(m.errors / max) * 100}%`,
                      minHeight: 3,
                    }}
                  />
                )}
                <div
                  className={`${m.errors ? "" : "rounded-t-sm"} ${m.requests ? "bg-accent/70 hover:bg-accent" : "bg-slate-100"}`}
                  style={{
                    height: m.requests
                      ? `${((m.requests - m.errors) / max) * 100}%`
                      : 3,
                    minHeight: m.requests ? 3 : undefined,
                  }}
                />
              </div>
            ))}
          </div>
          <div className="mt-2 flex justify-between text-[11px] text-slate-400">
            <span>60 min ago</span>
            <span>now</span>
          </div>
        </>
      )}
    </Card>
  );
}

function JobsCard({ jobs }: { jobs: Job[] | undefined }) {
  return (
    <Card title="Background jobs" subtitle="Run by the worker on a timer" flush>
      <ul className="divide-y divide-slate-100">
        {!jobs &&
          [0, 1, 2].map((i) => (
            <li key={i} className="px-6 py-4">
              <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
            </li>
          ))}
        {jobs?.map((job) => (
          <li key={job.name} className="px-6 py-4">
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm font-semibold text-navy">{job.label}</p>
              <Dot status={job.status} />
            </div>
            <p className="mt-1 text-xs text-muted">
              {job.last_run_at
                ? `Last ran ${timeAgo(job.last_run_at)}`
                : "Never ran"}{" "}
              · {formatEvery(job.every_seconds)}
            </p>
            {job.detail && (
              <p
                className={`mt-1 truncate text-xs ${job.last_ok === false ? "text-rose-600" : "text-slate-400"}`}
                title={job.detail}
              >
                {job.detail}
              </p>
            )}
            {job.failures > 0 && (
              <p className="mt-1 text-xs text-slate-400">
                {job.failures} of {job.runs} runs failed
              </p>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function ErrorsCard({
  getJson,
  canSee,
  errors,
  count24h,
  showFixed,
  onShowFixed,
  onChanged,
}: {
  getJson: GetJson;
  canSee: boolean;
  errors: ErrorGroup[] | null;
  count24h: number | undefined;
  showFixed: boolean;
  onShowFixed: (value: boolean) => void;
  onChanged: () => Promise<void>;
}) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <Card
      title="Server errors"
      subtitle="Last 7 days, grouped by cause. Kept for 30 days."
      flush
      className="lg:col-span-2"
      toolbar={
        canSee ? (
          <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold text-muted">
            <input
              type="checkbox"
              checked={showFixed}
              onChange={(e) => onShowFixed(e.target.checked)}
              className="accent-accent"
            />
            Show fixed
          </label>
        ) : undefined
      }
    >
      {!canSee ? (
        <p className="px-6 py-8 text-center text-sm text-muted">
          {count24h ?? 0} server error{count24h === 1 ? "" : "s"} in the last 24
          h. Support and super admins can see the details.
        </p>
      ) : !errors ? (
        <div className="px-6 py-4">
          <div className="h-16 animate-pulse rounded-lg bg-slate-100" />
        </div>
      ) : errors.length === 0 ? (
        <div className="flex flex-col items-center gap-2 px-6 py-10 text-center">
          <span className="flex h-10 w-10 items-center justify-center rounded-full bg-teal/10 text-teal">
            <Icon name="check" className="h-5 w-5" />
          </span>
          <p className="text-sm font-semibold text-navy">No server errors</p>
          <p className="text-xs text-muted">
            Nothing went wrong on our side in the last 7 days.
          </p>
        </div>
      ) : (
        <ul className="divide-y divide-slate-100">
          {errors.map((group) => (
            <li key={group.fingerprint}>
              <button
                onClick={() =>
                  setOpen(open === group.fingerprint ? null : group.fingerprint)
                }
                className="flex w-full items-start gap-4 px-6 py-4 text-left hover:bg-slate-50"
                aria-expanded={open === group.fingerprint}
              >
                <span
                  className={`mt-0.5 flex h-8 min-w-8 shrink-0 items-center justify-center rounded-lg px-2 text-xs font-bold ${
                    group.fixed
                      ? "bg-slate-100 text-muted"
                      : "bg-rose-50 text-rose-600"
                  }`}
                >
                  {group.count}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-semibold text-navy">
                    {group.error_type}: {group.message}
                  </span>
                  <span className="mt-0.5 block truncate font-mono text-xs text-muted">
                    {group.method} {group.route}
                  </span>
                  <span className="mt-0.5 block text-xs text-slate-400">
                    Last {timeAgo(group.last_seen)} · first{" "}
                    {timeAgo(group.first_seen)} · {group.shops_affected} shop
                    {group.shops_affected === 1 ? "" : "s"}
                    {group.fixed && " · marked fixed"}
                  </span>
                </span>
              </button>
              {open === group.fingerprint && (
                <ErrorDetailPanel
                  getJson={getJson}
                  group={group}
                  onChanged={onChanged}
                />
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function ErrorDetailPanel({
  getJson,
  group,
  onChanged,
}: {
  getJson: GetJson;
  group: ErrorGroup;
  onChanged: () => Promise<void>;
}) {
  const feedback = useFeedback();
  const [detail, setDetail] = useState<ErrorDetail | null>(null);

  useEffect(() => {
    let active = true;
    getJson<ErrorDetail>(`monitoring/errors/${group.fingerprint}`).then(
      (d) => active && setDetail(d),
    );
    return () => {
      active = false;
    };
  }, [getJson, group.fingerprint]);

  async function markFixed() {
    const { error } = await sendAdmin(
      "POST",
      `monitoring/errors/${group.fingerprint}/fixed`,
    );
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast("Marked fixed. It comes back if it happens again.");
    await onChanged();
  }

  return (
    <div className="space-y-4 border-t border-slate-100 bg-slate-50/60 px-6 py-5">
      {!detail ? (
        <div className="h-24 animate-pulse rounded-lg bg-slate-100" />
      ) : (
        <>
          <div>
            <p className="text-xs font-semibold text-muted">
              Where it broke (latest)
            </p>
            <pre className="mt-2 max-h-72 overflow-auto theme-dark rounded-xl bg-card p-4 text-[11px] leading-relaxed">
              {detail.traceback}
            </pre>
          </div>
          <div>
            <p className="text-xs font-semibold text-muted">Recent times</p>
            <ul className="mt-2 space-y-1.5 text-xs">
              {detail.occurrences.slice(0, 8).map((o) => (
                <li
                  key={o.id}
                  className="flex flex-wrap gap-x-3 text-slate-500"
                >
                  <span className="text-navy">{timeAgo(o.created_at)}</span>
                  <span className="font-mono">
                    {o.method} {o.path}
                  </span>
                  {o.business_id && o.business_name && (
                    <Link
                      href={`/admin/businesses/${o.business_id}`}
                      className="font-semibold text-accent hover:underline"
                    >
                      {o.business_name}
                    </Link>
                  )}
                </li>
              ))}
            </ul>
          </div>
          {!group.fixed && (
            <button
              onClick={markFixed}
              className="rounded-lg px-3 py-1.5 text-xs font-semibold text-accent ring-1 ring-accent/30 hover:bg-accent/5"
            >
              Mark as fixed
            </button>
          )}
        </>
      )}
    </div>
  );
}

function ShopsCard({ shops }: { shops: Monitoring["shops"] | undefined }) {
  const numbers = shops
    ? [
        { label: "Shops active today", value: shops.shops_active_24h },
        { label: "Shops active this week", value: shops.shops_active_7d },
        { label: "Staff active today", value: shops.users_active_24h },
        { label: "Signed-in devices", value: shops.signed_in_devices },
      ]
    : [];
  return (
    <Card title="Shop activity" subtitle="From sign-ins in the shop app">
      {!shops ? (
        <div className="h-40 animate-pulse rounded-xl bg-slate-100" />
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-4">
            {numbers.map((n) => (
              <div key={n.label}>
                <dt className="text-xs text-muted">{n.label}</dt>
                <dd className="mt-1 text-lg font-bold text-navy">
                  {n.value.toLocaleString("en-US")}
                </dd>
              </div>
            ))}
          </dl>
          {shops.owner_sessions_30m > 0 && (
            <p className="mt-4 rounded-xl bg-accent/5 px-3 py-2 text-xs text-accent">
              {shops.owner_sessions_30m} admin &quot;open as owner&quot; session
              {shops.owner_sessions_30m > 1 ? "s" : ""} in the last 30 min
            </p>
          )}
          <div className="mt-5 border-t border-slate-100 pt-4">
            <p className="text-xs font-semibold text-muted">
              Quiet for 14+ days
            </p>
            {shops.dormant.length === 0 ? (
              <p className="mt-2 text-xs text-slate-400">
                Every shop was used in the last 14 days.
              </p>
            ) : (
              <ul className="mt-2 space-y-2">
                {shops.dormant.map((shop) => (
                  <li
                    key={shop.id}
                    className="flex items-center justify-between gap-3 text-sm"
                  >
                    <Link
                      href={`/admin/businesses/${shop.id}`}
                      className="truncate font-semibold text-navy hover:text-accent"
                    >
                      {shop.name}
                    </Link>
                    <span className="shrink-0 text-xs text-slate-400">
                      {shop.last_seen_at
                        ? timeAgo(shop.last_seen_at)
                        : "never used"}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </Card>
  );
}
