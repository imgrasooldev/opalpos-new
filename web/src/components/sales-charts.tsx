"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { Card } from "@/components/app-shell";
import { ACCENT, BarChart, FAINT, HBars, Legend } from "@/components/charts";
import { Icon } from "@/components/icons";
import { Change, PeriodBars } from "@/components/trend-bits";
import { money, qty } from "@/lib/catalog";
import { hourLabel, type ReportRow, type SalesReport } from "@/lib/reports";

/** The sales cards of the shop dashboard. All of them read one sales report. */

const dollars = (value: number) => money(value);
const n = (value: string | null | undefined) => Number(value ?? 0);
const WEEKDAYS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

function ReportsLink() {
  return (
    <Link
      href="/reports"
      className="flex items-center gap-1 whitespace-nowrap text-sm font-semibold text-accent hover:underline"
    >
      Reports
      <Icon name="arrowRight" className="h-4 w-4" />
    </Link>
  );
}

/** Loading, nothing sold, or the chart. */
function Body({
  data,
  empty,
  children,
}: {
  data: SalesReport | null;
  empty?: boolean;
  children: (data: SalesReport) => ReactNode;
}) {
  if (!data)
    return <div className="h-56 animate-pulse rounded-xl bg-slate-100" />;
  if (empty ?? data.current.sales_count === 0)
    return (
      <p className="flex h-40 items-center justify-center text-sm text-muted">
        Nothing sold in these days.
      </p>
    );
  return children(data);
}

/** Net sales over the period, against the period just before it. */
export function SalesCard({
  data,
  words,
}: {
  data: SalesReport | null;
  words: string;
}) {
  const c = data?.current;
  // Nothing sold in the period before: no line to compare with.
  const before = !!data?.points.some((p) => n(p.before) !== 0);
  const figures: [string, string | undefined, string?][] = [
    ["Net sales", c && money(c.net)],
    ["Sales", c && c.sales_count.toLocaleString("en-US")],
    ["Average sale", c && money(c.average_sale)],
  ];
  if (data?.show_cost)
    figures.push([
      "Gross profit",
      money(data.current.profit),
      n(data.current.without_cost) > 0
        ? "Too high: some items have no cost"
        : data.current.margin
          ? `${data.current.margin}% margin`
          : undefined,
    ]);
  return (
    <Card
      title="Sales"
      subtitle="Net sales: after discounts and returns, before tax and tips"
      toolbar={
        <div className="flex items-center gap-3">
          {data && (
            <Change
              now={n(data.current.net)}
              before={n(data.previous.net)}
              words={words}
              format={dollars}
            />
          )}
          <ReportsLink />
        </div>
      }
    >
      <div className="mb-5 grid grid-cols-2 gap-3 xl:grid-cols-4">
        {figures.map(([label, value, note]) => (
          <div key={label} className="rounded-xl bg-slate-50 px-4 py-3">
            <p className="text-xs font-medium text-muted">{label}</p>
            {value === undefined ? (
              <span className="mt-1 block h-7 w-20 animate-pulse rounded bg-slate-200" />
            ) : (
              <p className="mt-1 text-xl font-bold text-navy tabular-nums">
                {value}
                {note && (
                  <span className="block text-xs font-medium text-muted">
                    {note}
                  </span>
                )}
              </p>
            )}
          </div>
        ))}
      </div>
      <PeriodBars
        data={data}
        name="Net sales"
        format={dollars}
        pick={(p) => n(p.net)}
        compare={
          before ? { name: "Before", pick: (p) => n(p.before) } : undefined
        }
      />
      {before && (
        <Legend
          items={[
            ["This period", ACCENT],
            [words.charAt(0).toUpperCase() + words.slice(1), FAINT],
          ]}
        />
      )}
    </Card>
  );
}

export function BestSellersCard({ data }: { data: SalesReport | null }) {
  return (
    <Card
      title="Best sellers"
      subtitle="Items that brought in the most"
      toolbar={<ReportsLink />}
    >
      <Body data={data} empty={data?.items.length === 0}>
        {({ items }) => (
          <HBars
            format={dollars}
            rows={items
              .filter((i) => n(i.net) > 0)
              .slice(0, 7)
              .map((i) => ({
                label: i.name,
                value: n(i.net),
                note: `${qty(i.sold)} sold`,
              }))}
          />
        )}
      </Body>
    </Card>
  );
}

/** The biggest groups as bars with their share; the rest together in "Other". */
function shares(rows: ReportRow[], keep = 6) {
  const sold = rows.filter((r) => n(r.net) > 0);
  const top = sold.length > keep + 1 ? sold.slice(0, keep) : sold;
  const rest = sold.slice(top.length);
  return [
    ...top.map((r) => ({ label: r.name, value: n(r.net) })),
    ...(rest.length
      ? [
          {
            label: `Other (${rest.length})`,
            value: rest.reduce((sum, r) => sum + n(r.net), 0),
            color: FAINT,
          },
        ]
      : []),
  ];
}

export function CategoriesCard({ data }: { data: SalesReport | null }) {
  return (
    <Card
      title="Sales by category"
      subtitle="Net sales and share of the total"
      toolbar={<ReportsLink />}
    >
      <Body data={data} empty={data?.categories.length === 0}>
        {({ categories }) => (
          <HBars format={dollars} rows={shares(categories)} />
        )}
      </Body>
    </Card>
  );
}

export function LocationsCard({ data }: { data: SalesReport | null }) {
  return (
    <Card
      title="Sales by location"
      subtitle="Net sales and share of the total"
      toolbar={<ReportsLink />}
    >
      <Body data={data} empty={data?.locations.length === 0}>
        {({ locations }) => <HBars format={dollars} rows={shares(locations)} />}
      </Body>
    </Card>
  );
}

export function StaffCard({ data }: { data: SalesReport | null }) {
  return (
    <Card
      title="Sales by staff"
      subtitle="Net sales each person rang up"
      toolbar={<ReportsLink />}
    >
      <Body data={data} empty={data?.staff.length === 0}>
        {({ staff }) => (
          <HBars
            format={dollars}
            rows={staff
              .filter((s) => n(s.net) > 0)
              .slice(0, 7)
              .map((s) => ({
                label: s.name,
                value: n(s.net),
                note: `${s.sales_count} ${s.sales_count === 1 ? "sale" : "sales"}`,
              }))}
          />
        )}
      </Body>
    </Card>
  );
}

export function PaymentsCard({ data }: { data: SalesReport | null }) {
  return (
    <Card
      title="How customers paid"
      subtitle="Money taken less refunds, tax and tips included"
      toolbar={<ReportsLink />}
    >
      <Body data={data} empty={data?.payments.length === 0}>
        {({ payments }) => (
          <HBars
            format={dollars}
            rows={payments
              .filter((p) => n(p.net) > 0)
              .map((p) => ({ label: p.name, value: n(p.net) }))}
          />
        )}
      </Body>
    </Card>
  );
}

/** When the shop is busy: by hour of the day, or by day of the week. */
export function BusyTimesCard({ data }: { data: SalesReport | null }) {
  const [picked, setPicked] = useState<"hours" | "days">("hours");
  const week = data?.weekdays?.length === 7;
  const view = week ? picked : "hours";

  let bars: { label: string; full: string; value: number; sales: number }[] =
    [];
  if (data && view === "days") {
    bars = data.weekdays.map((d) => ({
      label: WEEKDAYS[d.weekday].slice(0, 3),
      full: WEEKDAYS[d.weekday],
      value: n(d.net) / d.days,
      sales: d.sales_count,
    }));
  } else if (data?.hours.length) {
    // From the first to the last hour with sales; quiet hours between them show as gaps.
    const first = data.hours[0].hour;
    const last = data.hours[data.hours.length - 1].hour;
    bars = Array.from({ length: last - first + 1 }, (_, i) => {
      const row = data.hours.find((h) => h.hour === first + i);
      return {
        label: hourLabel(first + i),
        full: `${hourLabel(first + i)} to ${hourLabel((first + i + 1) % 24)}`,
        value: n(row?.net),
        sales: row?.sales_count ?? 0,
      };
    });
  }
  const best = bars.reduce<(typeof bars)[number] | null>(
    (top, bar) => (bar.value > (top?.value ?? 0) ? bar : top),
    null,
  );
  return (
    <Card
      title="Busy times"
      subtitle={
        best
          ? `Busiest: ${best.full}${view === "days" ? `, ${money(best.value)} on average` : ""}`
          : "When your customers buy"
      }
      toolbar={
        week && (
          <div
            role="group"
            aria-label="Show by"
            className="flex rounded-xl bg-slate-50 p-1 text-xs font-semibold"
          >
            {(
              [
                ["hours", "Hours"],
                ["days", "Days"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                aria-pressed={view === key}
                onClick={() => setPicked(key)}
                className={`rounded-lg px-3 py-1.5 ${view === key ? "bg-active text-on-active" : "text-muted hover:text-navy"}`}
              >
                {label}
              </button>
            ))}
          </div>
        )
      }
    >
      <Body data={data}>
        {() => (
          <BarChart
            labels={bars.map((b) => b.label)}
            series={[
              {
                name: view === "days" ? "Average a day" : "Net sales",
                color: ACCENT,
                values: bars.map((b) => Math.max(0, b.value)),
              },
            ]}
            format={dollars}
            tooltipTitle={(i) =>
              `${bars[i].full} · ${bars[i].sales} ${bars[i].sales === 1 ? "sale" : "sales"}`
            }
          />
        )}
      </Body>
    </Card>
  );
}
