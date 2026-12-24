"use client";

import { BarChart, ACCENT } from "@/components/charts";

export type Unit = "day" | "week" | "month";
export type Bucket = { start: string; label: string };

const count = (value: number) => value.toLocaleString("en-US");

/** Bars per day, week or month of the chosen range: one measure, or several side by side. */
export function PeriodBars<P extends Bucket>({
  data,
  name,
  pick,
  series,
  format = count,
  compare,
}: {
  data: { unit: Unit; points: P[] } | null;
  name?: string;
  pick?: (point: P) => number;
  series?: [string, string, (point: P) => number][];
  format?: (value: number) => string;
  /** The period before, as a dashed line. */
  compare?: { name: string; pick: (point: P) => number };
}) {
  if (!data) {
    return <div className="h-56 animate-pulse rounded-xl bg-slate-100" />;
  }
  const lines = series ?? [[name ?? "", ACCENT, pick ?? (() => 0)]];
  const { points, unit } = data;
  return (
    <BarChart
      labels={points.map((p) => p.label)}
      series={lines.map(([label, color, get]) => ({
        name: label,
        color,
        values: points.map(get),
      }))}
      format={format}
      compare={
        compare && { name: compare.name, values: points.map(compare.pick) }
      }
      tooltipTitle={(i) => {
        const start = new Date(`${points[i].start}T00:00:00`);
        if (unit === "month") {
          return start.toLocaleDateString("en-US", {
            month: "long",
            year: "numeric",
          });
        }
        const day = start.toLocaleDateString("en-US", {
          weekday: unit === "day" ? "short" : undefined,
          month: "short",
          day: "numeric",
        });
        return unit === "week" ? `Week of ${day}` : day;
      }}
    />
  );
}

/** The period total, and ▲/▼ % against the same length of time before it. */
export function Change({
  now,
  before,
  words,
  format = count,
  lowerIsBetter = false,
}: {
  now: number;
  before: number;
  words: string;
  format?: (value: number) => string;
  lowerIsBetter?: boolean;
}) {
  const total = format(now);
  if (!before) {
    return (
      <span
        className="rounded-lg bg-accent/10 px-2.5 py-1 text-xs font-semibold text-accent"
        title={`Nothing in ${words}`}
      >
        {total}
      </span>
    );
  }
  const change = Math.round(((now - before) / Math.abs(before)) * 100);
  const good = lowerIsBetter ? change <= 0 : change >= 0;
  return (
    <span
      className="inline-flex items-center gap-2 text-xs font-semibold"
      title={`${format(before)} in ${words}`}
    >
      <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-navy">
        {total}
      </span>
      <span
        className={`rounded-lg px-2 py-1 ${good ? "bg-teal/10 text-teal" : "bg-rose-50 text-rose-600"}`}
      >
        {change >= 0 ? "▲" : "▼"} {Math.abs(change)}%
      </span>
    </span>
  );
}
