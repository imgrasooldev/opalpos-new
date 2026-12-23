"use client";

import { useEffect, useState } from "react";

import { Card, StatTile } from "@/components/app-shell";
import {
  BarChart,
  ACCENT,
  GainLossChart,
  Legend,
  RateLine,
  ROSE,
  SOFT,
  TEAL,
  TipRow,
} from "@/components/charts";
import {
  DateRangePicker,
  type DateRange,
} from "@/components/date-range-picker";
import { Icon } from "@/components/icons";
import { dollarsOf } from "@/lib/export";

import { AdminShell, canBill, formatMoney, useAdmin } from "../admin-kit";
import { exportOf, TablePager, useLocalPages } from "@/components/data-table";

type Month = {
  month: string;
  mrr_start_cents: number;
  mrr_end_cents: number;
  new_cents: number;
  expansion_cents: number;
  contraction_cents: number;
  churned_cents: number;
  reactivation_cents: number;
  signups: number;
  conversions: number;
  trials_ended: number;
  churned_shops: number;
  paying_start: number;
  paying_end: number;
  churn_rate: number | null;
  conversion_rate: number | null;
};

type Report = {
  generated_at: string;
  summary: {
    mrr_cents: number;
    arr_cents: number;
    paying_shops: number;
    trialing_shops: number;
    arpa_cents: number;
    last_month: string | null;
    churn_rate_last_month: number | null;
    conversion_rate_last_month: number | null;
  };
  months: Month[];
  plans: {
    plan_id: string;
    name: string;
    price_monthly_cents: number;
    paying_shops: number;
    mrr_cents: number;
  }[];
};

/** Reports are by calendar month: a range shows every month it touches. */
const LAST_12_MONTHS: DateRange = { preset: "12m", from: "", to: "" };
const MONTH_PRESETS = ["this-month", "last-month", "90d", "12m", "this-year"];

function monthName(month: string, withYear = false) {
  const [year, m] = month.split("-").map(Number);
  return new Date(Date.UTC(year, m - 1, 1)).toLocaleDateString("en-US", {
    month: "short",
    year: withYear ? "numeric" : undefined,
    timeZone: "UTC",
  });
}

function percent(rate: number | null) {
  return rate === null
    ? "–"
    : `${(rate * 100).toFixed(rate < 0.1 && rate > 0 ? 1 : 0)}%`;
}

export default function ReportsPage() {
  const { admin, getJson, logout } = useAdmin();
  const [range, setRange] = useState<DateRange>(LAST_12_MONTHS);
  const rangeQuery =
    range.from && range.to ? `from=${range.from}&to=${range.to}` : "months=12";
  const [report, setReport] = useState<Report | null>(null);

  useEffect(() => {
    let active = true;
    getJson<Report>(`reports?${rangeQuery}`).then(
      (data) => active && setReport(data),
    );
    return () => {
      active = false;
    };
  }, [getJson, rangeQuery]);

  const months = report ? [...report.months].reverse() : null;
  const list = useLocalPages("report-months", months);
  const s = report?.summary;
  const lastMonth = s?.last_month ? monthName(s.last_month) : "last month";

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/reports"
      title="Reports"
      subtitle="Monthly revenue, churn and trial conversion. Months are in UTC."
      breadcrumb={["Admin", "Platform", "Reports"]}
      actions={
        <div className="flex flex-wrap gap-2">
          <a
            download
            href={`/api/admin/reports/export?kind=months&${rangeQuery}`}
            className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            <Icon name="receipt" className="h-4 w-4" />
            Monthly CSV
          </a>
          <a
            download
            href="/api/admin/reports/export?kind=shops"
            className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            <Icon name="store" className="h-4 w-4" />
            Shops CSV
          </a>
        </div>
      }
    >
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <DateRangePicker
          value={range}
          onChange={setRange}
          presets={MONTH_PRESETS}
          maxDays={36 * 31}
        />
        <p className="text-xs text-muted">
          Shows every calendar month (UTC) the dates touch; the CSV follows it.
        </p>
      </div>
      {admin && !canBill(admin) ? (
        <Card>
          <p className="py-10 text-center text-sm text-muted">
            Reports are for super and billing admins.
          </p>
        </Card>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <StatTile
              label="Monthly recurring revenue"
              value={s ? formatMoney(s.mrr_cents) : undefined}
              icon="card"
              hint={s ? `${formatMoney(s.arr_cents)} a year` : undefined}
            />
            <StatTile
              label="Paying shops"
              value={s?.paying_shops}
              icon="store"
              hint={
                s
                  ? `${formatMoney(s.arpa_cents)} average each · ${s.trialing_shops} on trial`
                  : undefined
              }
            />
            <StatTile
              label={`Trial conversion, ${lastMonth}`}
              value={s ? percent(s.conversion_rate_last_month) : undefined}
              icon="sparkles"
              hint="Trials that started paying"
            />
            <StatTile
              label={`Churn, ${lastMonth}`}
              value={s ? percent(s.churn_rate_last_month) : undefined}
              icon="users"
              hint="Paying shops that stopped"
            />
          </div>

          <Card
            title="MRR by month"
            subtitle="Revenue at the end of each month; this month so far"
          >
            {report ? (
              <MrrBars months={report.months} />
            ) : (
              <div className="h-64 animate-pulse rounded-xl bg-slate-100" />
            )}
          </Card>

          {report && (
            <>
              <div className="grid gap-6 xl:grid-cols-2">
                <Card
                  title="MRR gained and lost"
                  subtitle="New, upgrades and win-backs above the line; downgrades and churn below"
                >
                  <GainLossChart
                    labels={report.months.map((m) => monthName(m.month))}
                    gains={report.months.map(
                      (m) =>
                        m.new_cents + m.expansion_cents + m.reactivation_cents,
                    )}
                    losses={report.months.map(
                      (m) => m.contraction_cents + m.churned_cents,
                    )}
                    format={formatMoney}
                    details={(i) => {
                      const m = report.months[i];
                      const net =
                        m.new_cents +
                        m.expansion_cents +
                        m.reactivation_cents -
                        m.contraction_cents -
                        m.churned_cents;
                      return (
                        <>
                          <p className="mb-1 font-semibold text-navy">
                            {monthName(m.month, true)}
                          </p>
                          <TipRow
                            label="New"
                            value={`+${formatMoney(m.new_cents)}`}
                            dot={TEAL}
                          />
                          <TipRow
                            label="Upgrades"
                            value={`+${formatMoney(m.expansion_cents)}`}
                            dot={TEAL}
                          />
                          <TipRow
                            label="Win-backs"
                            value={`+${formatMoney(m.reactivation_cents)}`}
                            dot={TEAL}
                          />
                          <TipRow
                            label="Downgrades"
                            value={`−${formatMoney(m.contraction_cents)}`}
                            dot={ROSE}
                          />
                          <TipRow
                            label="Churned"
                            value={`−${formatMoney(m.churned_cents)}`}
                            dot={ROSE}
                          />
                          <div className="mt-1 border-t border-slate-100 pt-1">
                            <TipRow
                              label="Net"
                              value={`${net < 0 ? "−" : "+"}${formatMoney(Math.abs(net))}`}
                            />
                          </div>
                        </>
                      );
                    }}
                  />
                  <Legend
                    items={[
                      ["Gained", TEAL],
                      ["Lost", ROSE],
                    ]}
                  />
                </Card>

                <Card
                  title="Sign-ups and new paying shops"
                  subtitle="Shops that signed up, and trials that started paying"
                >
                  <BarChart
                    labels={report.months.map((m) => monthName(m.month))}
                    tooltipTitle={(i) =>
                      monthName(report.months[i].month, true)
                    }
                    series={[
                      {
                        name: "Sign-ups",
                        color: SOFT,
                        values: report.months.map((m) => m.signups),
                      },
                      {
                        name: "Started paying",
                        color: ACCENT,
                        values: report.months.map((m) => m.conversions),
                      },
                    ]}
                    format={(v) => v.toLocaleString("en-US")}
                  />
                  <Legend
                    items={[
                      ["Sign-ups", SOFT],
                      ["Started paying", ACCENT],
                    ]}
                  />
                </Card>
              </div>

              <div className="grid gap-6 xl:grid-cols-2">
                <Card
                  title="Trial conversion"
                  subtitle="Of trials that finished each month, the share that started paying"
                >
                  <RateLine
                    name="Conversion"
                    labels={report.months.map((m) => monthName(m.month))}
                    values={report.months.map((m) => m.conversion_rate)}
                  />
                </Card>
                <Card
                  title="Churn"
                  subtitle="Paying shops at the start of the month that stopped paying"
                >
                  <RateLine
                    name="Churn"
                    color={ROSE}
                    labels={report.months.map((m) => monthName(m.month))}
                    values={report.months.map((m) => m.churn_rate)}
                  />
                </Card>
              </div>
            </>
          )}

          <div className="grid gap-6 2xl:grid-cols-3">
            <Card
              title="Where MRR came from"
              subtitle="Newest month first"
              className="2xl:col-span-2"
              flush
            >
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] whitespace-nowrap text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 text-left text-xs font-semibold text-muted">
                      <th className="px-6 py-3">Month</th>
                      <th className="px-3 py-3 text-right">Start</th>
                      <th className="px-3 py-3 text-right">New</th>
                      <th className="px-3 py-3 text-right">Upgrades</th>
                      <th className="px-3 py-3 text-right">Downgrades</th>
                      <th className="px-3 py-3 text-right">Churned</th>
                      <th className="px-3 py-3 text-right">End</th>
                      <th className="px-3 py-3 text-right">Sign-ups</th>
                      <th className="px-3 py-3 text-right">Conversion</th>
                      <th className="px-6 py-3 text-right">Churn</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {list.rows?.map((m) => (
                      <tr key={m.month} className="text-navy">
                        <td className="px-6 py-3 font-semibold">
                          {monthName(m.month, true)}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums">
                          {formatMoney(m.mrr_start_cents)}
                        </td>
                        <Delta cents={m.new_cents + m.reactivation_cents} />
                        <Delta cents={m.expansion_cents} />
                        <Delta cents={-m.contraction_cents} />
                        <Delta cents={-m.churned_cents} />
                        <td className="px-3 py-3 text-right font-semibold tabular-nums">
                          {formatMoney(m.mrr_end_cents)}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums">
                          {m.signups}
                        </td>
                        <td
                          className="px-3 py-3 text-right tabular-nums"
                          title={`${m.conversions} paid, ${m.trials_ended} ended`}
                        >
                          {percent(m.conversion_rate)}
                        </td>
                        <td
                          className="px-6 py-3 text-right tabular-nums"
                          title={`${m.churned_shops} of ${m.paying_start} paying shops`}
                        >
                          {percent(m.churn_rate)}
                        </td>
                      </tr>
                    ))}
                    {!report &&
                      [0, 1, 2].map((i) => (
                        <tr key={i}>
                          <td colSpan={10} className="px-6 py-3">
                            <div className="h-6 animate-pulse rounded bg-slate-100" />
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
              <TablePager
                {...list.pager}
                exportAs={exportOf<Month>(
                  "monthly-report",
                  [
                    ["Month", (m) => m.month],
                    ["Start", (m) => dollarsOf(m.mrr_start_cents)],
                    [
                      "New",
                      (m) => dollarsOf(m.new_cents + m.reactivation_cents),
                    ],
                    ["Upgrades", (m) => dollarsOf(m.expansion_cents)],
                    ["Downgrades", (m) => dollarsOf(-m.contraction_cents)],
                    ["Churned", (m) => dollarsOf(-m.churned_cents)],
                    ["End", (m) => dollarsOf(m.mrr_end_cents)],
                    ["Sign-ups", (m) => m.signups],
                    ["Conversion", (m) => percent(m.conversion_rate)],
                    ["Churn", (m) => percent(m.churn_rate)],
                  ],
                  () => months,
                )}
              />
            </Card>

            <Card title="MRR by plan" subtitle="Paying shops only">
              <ul className="space-y-4">
                {report?.plans.map((p) => {
                  const share =
                    s && s.mrr_cents ? p.mrr_cents / s.mrr_cents : 0;
                  return (
                    <li key={p.plan_id}>
                      <div className="flex items-baseline justify-between gap-3 text-sm">
                        <span className="font-semibold text-navy">
                          {p.name}
                        </span>
                        <span className="tabular-nums text-navy">
                          {formatMoney(p.mrr_cents)}
                        </span>
                      </div>
                      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-accent"
                          style={{ width: `${share * 100}%` }}
                        />
                      </div>
                      <p className="mt-1 text-xs text-muted">
                        {p.paying_shops} shop{p.paying_shops === 1 ? "" : "s"} ×{" "}
                        {formatMoney(p.price_monthly_cents)}
                      </p>
                    </li>
                  );
                })}
                {report && report.plans.length === 0 && (
                  <li className="text-sm text-muted">No plans yet.</li>
                )}
              </ul>
            </Card>
          </div>
        </div>
      )}
    </AdminShell>
  );
}

function Delta({ cents }: { cents: number }) {
  return (
    <td
      className={`px-3 py-3 text-right tabular-nums ${
        cents > 0 ? "text-teal" : cents < 0 ? "text-rose-600" : "text-slate-300"
      }`}
    >
      {cents === 0
        ? "–"
        : `${cents > 0 ? "+" : "−"}${formatMoney(Math.abs(cents))}`}
    </td>
  );
}

/** One bar per month (end-of-month MRR), hover for the month's details. */
function MrrBars({ months }: { months: Month[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const width = 720;
  const height = 240;
  const top = 12;
  const bottom = 26;
  const left = 56;
  const max = Math.max(...months.map((m) => m.mrr_end_cents), 1);
  const step = niceStep(max);
  const ceiling = Math.ceil(max / step) * step;
  const plot = height - top - bottom;
  const slot = (width - left) / months.length;
  const bar = Math.min(36, slot * 0.6);
  const y = (cents: number) => top + plot - (cents / ceiling) * plot;
  const ticks = Array.from(
    { length: Math.round(ceiling / step) + 1 },
    (_, i) => i * step,
  );
  const shown = hover === null ? null : months[hover];

  return (
    <div className="relative" onMouseLeave={() => setHover(null)}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="h-auto w-full"
        role="img"
        aria-label="MRR by month"
      >
        {ticks.map((t) => (
          <g key={t}>
            <line
              x1={left}
              x2={width}
              y1={y(t)}
              y2={y(t)}
              stroke="var(--line)"
              strokeDasharray={t ? "4 6" : undefined}
            />
            <text
              x={left - 8}
              y={y(t) + 4}
              textAnchor="end"
              className="fill-slate-400 text-[11px]"
            >
              {formatMoney(t)}
            </text>
          </g>
        ))}
        {months.map((m, i) => {
          const x = left + i * slot + (slot - bar) / 2;
          const h = Math.max(0, y(0) - y(m.mrr_end_cents));
          const r = Math.min(4, h);
          return (
            <g key={m.month} onMouseEnter={() => setHover(i)}>
              <rect
                x={left + i * slot}
                y={top}
                width={slot}
                height={plot}
                fill="transparent"
              />
              {h > 0 && (
                <path
                  d={`M${x},${y(0)} V${y(0) - h + r} Q${x},${y(0) - h} ${x + r},${y(0) - h} H${x + bar - r} Q${x + bar},${y(0) - h} ${x + bar},${y(0) - h + r} V${y(0)} Z`}
                  fill="var(--accent)"
                  opacity={hover === null || hover === i ? 1 : 0.45}
                />
              )}
              <text
                x={x + bar / 2}
                y={height - 8}
                textAnchor="middle"
                className="fill-slate-400 text-[11px]"
              >
                {monthName(m.month)}
              </text>
            </g>
          );
        })}
      </svg>
      {shown && hover !== null && (
        <div
          className="pointer-events-none absolute top-0 z-10 w-52 -translate-x-1/2 rounded-xl bg-white p-3 text-xs shadow-lg ring-1 ring-slate-200"
          style={{ left: `${((left + (hover + 0.5) * slot) / width) * 100}%` }}
        >
          <p className="font-semibold text-navy">
            {monthName(shown.month, true)}
          </p>
          <p className="mt-1 text-base font-bold tabular-nums text-navy">
            {formatMoney(shown.mrr_end_cents)}
          </p>
          <dl className="mt-2 space-y-0.5 text-muted">
            <Line
              label="New"
              value={`+${formatMoney(shown.new_cents + shown.reactivation_cents)}`}
            />
            <Line
              label="Upgrades"
              value={`+${formatMoney(shown.expansion_cents)}`}
            />
            <Line
              label="Downgrades"
              value={`−${formatMoney(shown.contraction_cents)}`}
            />
            <Line
              label="Churned"
              value={`−${formatMoney(shown.churned_cents)}`}
            />
            <Line label="Paying shops" value={String(shown.paying_end)} />
          </dl>
        </div>
      )}
    </div>
  );
}

function Line({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-3">
      <dt>{label}</dt>
      <dd className="tabular-nums text-navy">{value}</dd>
    </div>
  );
}

/** A round step (in cents) for about four grid lines. */
function niceStep(maxCents: number) {
  const raw = maxCents / 4;
  const power = 10 ** Math.floor(Math.log10(raw));
  const unit = [1, 2, 2.5, 5, 10].find((f) => f * power >= raw) ?? 10;
  return Math.max(unit * power, 100);
}
