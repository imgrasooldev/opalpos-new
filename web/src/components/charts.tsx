"use client";

import { useCallback, useState, type ReactNode } from "react";

/** Small SVG charts for the back office. Calm colours: one accent; teal/rose only for gain/loss or status. */

export const ACCENT = "var(--accent)";
export const SOFT = "var(--soft)";
export const TEAL = "var(--ok)";
export const ROSE = "var(--bad)";

export const FAINT = "var(--faint)";

type Format = (value: number) => string;

/** The chart is drawn at its real width, so its text keeps one size on every screen. */
function useWidth(): [number, (node: HTMLDivElement | null) => void] {
  const [width, setWidth] = useState(640);
  const ref = useCallback((node: HTMLDivElement | null) => {
    if (!node) return;
    const watch = new ResizeObserver(([entry]) =>
      setWidth(Math.max(240, Math.round(entry.contentRect.width))),
    );
    watch.observe(node);
    return () => watch.disconnect();
  }, []);
  return [width, ref];
}

/** Axis numbers without needless cents: "$800", not "$800.00". */
const axis = (format: Format, value: number) =>
  format(value).replace(/\.00$/, "");

/** Room for the longest number left of the chart. */
const axisWidth = (labels: string[]) =>
  Math.max(...labels.map((l) => l.length)) * 7 + 14;

/** Keeps a label under the last bar inside the chart. */
const inside = (x: number, label: string, width: number) =>
  Math.min(x, width - label.length * 3.4);

/** Show every nth label so they never touch. */
const every = (labels: string[], room: number, wanted = 1) =>
  Math.max(
    wanted,
    Math.ceil(
      labels.length /
        Math.max(
          1,
          Math.floor(
            room / (Math.max(...labels.map((l) => l.length), 1) * 7 + 10),
          ),
        ),
    ),
  );

/** A round step for about four grid lines. */
function niceStep(max: number, min = 1) {
  const raw = Math.max(max, min) / 4;
  const power = 10 ** Math.floor(Math.log10(raw));
  // 2.5 only from 25 up, so counts never get a 2.5 or 7.5 grid line.
  const units = power >= 10 ? [1, 2, 2.5, 5, 10] : [1, 2, 5, 10];
  const unit = units.find((f) => f * power >= raw) ?? 10;
  return Math.max(unit * power, min);
}

/** Bar path with 4px rounded top, flat on the baseline. */
function barPath(x: number, base: number, w: number, h: number, down = false) {
  if (h <= 0) return "";
  const r = Math.min(4, h, w / 2);
  if (down) {
    const end = base + h;
    return `M${x},${base} V${end - r} Q${x},${end} ${x + r},${end} H${x + w - r} Q${x + w},${end} ${x + w},${end - r} V${base} Z`;
  }
  const top = base - h;
  return `M${x},${base} V${top + r} Q${x},${top} ${x + r},${top} H${x + w - r} Q${x + w},${top} ${x + w},${top + r} V${base} Z`;
}

function Tooltip({
  leftPercent,
  children,
}: {
  leftPercent: number;
  children: ReactNode;
}) {
  return (
    <div
      className="pointer-events-none absolute top-0 z-10 w-48 -translate-x-1/2 rounded-xl bg-white p-3 text-xs shadow-lg ring-1 ring-slate-200"
      style={{ left: `${Math.min(88, Math.max(12, leftPercent))}%` }}
    >
      {children}
    </div>
  );
}

export function TipRow({
  label,
  value,
  dot,
}: {
  label: string;
  value: string;
  dot?: string;
}) {
  return (
    <div className="flex items-center justify-between gap-3 text-muted">
      <span className="flex items-center gap-1.5">
        {dot && (
          <span className="h-2 w-2 rounded-full" style={{ background: dot }} />
        )}
        {label}
      </span>
      <span className="tabular-nums text-navy">{value}</span>
    </div>
  );
}

export function Legend({ items }: { items: [string, string][] }) {
  return (
    <div className="mt-3 flex flex-wrap gap-4 text-xs text-muted">
      {items.map(([label, color]) => (
        <span key={label} className="flex items-center gap-1.5">
          <span
            className="h-2.5 w-2.5 rounded-sm"
            style={{ background: color }}
          />
          {label}
        </span>
      ))}
    </div>
  );
}

export type Series = { name: string; color: string; values: number[] };

/** Vertical bars: one series, or two side by side (e.g. billed vs collected). */
export function BarChart({
  labels,
  series,
  format,
  tooltipTitle,
  height = 240,
  labelEvery = 1,
  compare,
}: {
  labels: string[];
  series: Series[];
  format: Format;
  tooltipTitle?: (index: number) => string;
  height?: number;
  /** Show every nth label on the bottom axis (all bars still get a tooltip). */
  labelEvery?: number;
  /** A dashed line to compare with, e.g. the period before. */
  compare?: { name: string; values: number[] };
}) {
  const [hover, setHover] = useState<number | null>(null);
  const [width, ref] = useWidth();
  const top = 10;
  const bottom = 26;
  const max = Math.max(
    1,
    ...series.flatMap((s) => s.values),
    ...(compare?.values ?? []),
  );
  const step = niceStep(max);
  const ceiling = Math.ceil(max / step) * step;
  const ticks = Array.from(
    { length: Math.round(ceiling / step) + 1 },
    (_, i) => i * step,
  );
  const left = axisWidth(ticks.map((t) => axis(format, t)));
  const plot = height - top - bottom;
  const slot = (width - left - 8) / Math.max(1, labels.length);
  const nth = every(labels, width - left, labelEvery);
  const gap = 2;
  const group = Math.min(series.length * 28, slot * 0.64);
  const bar = (group - gap * (series.length - 1)) / series.length;
  const y = (v: number) => top + plot - (v / ceiling) * plot;

  return (
    <div ref={ref} className="relative" onMouseLeave={() => setHover(null)}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        width="100%"
        height={height}
        className="block"
        role="img"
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
              {axis(format, t)}
            </text>
          </g>
        ))}
        {labels.map((label, i) => {
          const start = left + i * slot + (slot - group) / 2;
          return (
            <g key={label} onMouseEnter={() => setHover(i)}>
              <rect
                x={left + i * slot}
                y={top}
                width={slot}
                height={plot}
                fill="transparent"
              />
              {series.map((s, k) => (
                <path
                  key={s.name}
                  d={barPath(
                    start + k * (bar + gap),
                    y(0),
                    bar,
                    y(0) - y(s.values[i] ?? 0),
                  )}
                  fill={s.color}
                  opacity={hover === null || hover === i ? 1 : 0.45}
                />
              ))}
              {(labels.length - 1 - i) % nth === 0 && (
                <text
                  x={inside(left + i * slot + slot / 2, label, width)}
                  y={height - 8}
                  textAnchor="middle"
                  className="fill-slate-400 text-[11px]"
                >
                  {label}
                </text>
              )}
            </g>
          );
        })}
        {compare && labels.length > 1 && (
          <path
            d={compare.values
              .map(
                (v, i) =>
                  `${i ? "L" : "M"}${left + (i + 0.5) * slot},${y(Math.max(0, v))}`,
              )
              .join(" ")}
            fill="none"
            stroke={FAINT}
            strokeWidth="2"
            strokeDasharray="5 4"
            strokeLinejoin="round"
            pointerEvents="none"
          />
        )}
      </svg>
      {hover !== null && (
        <Tooltip leftPercent={((left + (hover + 0.5) * slot) / width) * 100}>
          <p className="mb-1 font-semibold text-navy">
            {tooltipTitle ? tooltipTitle(hover) : labels[hover]}
          </p>
          {series.map((s) => (
            <TipRow
              key={s.name}
              label={s.name}
              value={format(s.values[hover] ?? 0)}
              dot={series.length > 1 || compare ? s.color : undefined}
            />
          ))}
          {compare && (
            <TipRow
              label={compare.name}
              value={format(compare.values[hover] ?? 0)}
              dot={FAINT}
            />
          )}
        </Tooltip>
      )}
    </div>
  );
}

/** Gains up (teal), losses down (rose) from one zero line, per period. */
export function GainLossChart({
  labels,
  gains,
  losses,
  format,
  details,
  height = 240,
  labelEvery = 1,
}: {
  labels: string[];
  gains: number[];
  losses: number[];
  format: Format;
  details?: (index: number) => ReactNode;
  height?: number;
  /** Show every nth label on the bottom axis (all bars still get a tooltip). */
  labelEvery?: number;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const [width, ref] = useWidth();
  const top = 10;
  const bottom = 26;
  const max = Math.max(1, ...gains, ...losses);
  const step = niceStep(max);
  const ceiling = Math.ceil(max / step) * step;
  const plot = height - top - bottom;
  const half = plot / 2;
  const zero = top + half;
  const scale = (v: number) => (v / ceiling) * half;
  const ticks = [-ceiling, -ceiling / 2, 0, ceiling / 2, ceiling];
  const left = axisWidth(ticks.map((t) => axis(format, t))) + 4;
  const slot = (width - left - 8) / Math.max(1, labels.length);
  const nth = every(labels, width - left, labelEvery);
  const bar = Math.min(30, slot * 0.55);

  return (
    <div ref={ref} className="relative" onMouseLeave={() => setHover(null)}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        width="100%"
        height={height}
        className="block"
        role="img"
      >
        {ticks.map((t) => (
          <g key={t}>
            <line
              x1={left}
              x2={width}
              y1={zero - scale(t)}
              y2={zero - scale(t)}
              stroke={t === 0 ? "var(--faint)" : "var(--line)"}
              strokeDasharray={t === 0 ? undefined : "4 6"}
            />
            <text
              x={left - 8}
              y={zero - scale(t) + 4}
              textAnchor="end"
              className="fill-slate-400 text-[11px]"
            >
              {t < 0 ? `−${axis(format, -t)}` : axis(format, t)}
            </text>
          </g>
        ))}
        {labels.map((label, i) => {
          const x = left + i * slot + (slot - bar) / 2;
          const faded = hover !== null && hover !== i ? 0.45 : 1;
          return (
            <g key={label} onMouseEnter={() => setHover(i)}>
              <rect
                x={left + i * slot}
                y={top}
                width={slot}
                height={plot}
                fill="transparent"
              />
              <path
                d={barPath(x, zero - 1, bar, scale(gains[i] ?? 0))}
                fill={TEAL}
                opacity={faded}
              />
              <path
                d={barPath(x, zero + 1, bar, scale(losses[i] ?? 0), true)}
                fill={ROSE}
                opacity={faded}
              />
              {(labels.length - 1 - i) % nth === 0 && (
                <text
                  x={inside(left + i * slot + slot / 2, label, width)}
                  y={height - 8}
                  textAnchor="middle"
                  className="fill-slate-400 text-[11px]"
                >
                  {label}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      {hover !== null && (
        <Tooltip leftPercent={((left + (hover + 0.5) * slot) / width) * 100}>
          {details ? (
            details(hover)
          ) : (
            <>
              <p className="mb-1 font-semibold text-navy">{labels[hover]}</p>
              <TipRow
                label="Gained"
                value={`+${format(gains[hover] ?? 0)}`}
                dot={TEAL}
              />
              <TipRow
                label="Lost"
                value={`−${format(losses[hover] ?? 0)}`}
                dot={ROSE}
              />
            </>
          )}
        </Tooltip>
      )}
    </div>
  );
}

/** One line of rates (0..1) per period; empty periods (null) leave a gap. */
export function RateLine({
  labels,
  values,
  color = ACCENT,
  name,
  height = 200,
}: {
  labels: string[];
  values: (number | null)[];
  color?: string;
  name: string;
  height?: number;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const [width, ref] = useWidth();
  const top = 12;
  const bottom = 26;
  const left = 44;
  const max = Math.max(0.1, ...values.map((v) => v ?? 0));
  const ceiling = Math.min(1, Math.ceil(max * 4 * 10) / 40 || 0.1);
  const plot = height - top - bottom;
  const slot = (width - left - 8) / Math.max(1, labels.length);
  const nth = every(labels, width - left);
  const x = (i: number) => left + i * slot + slot / 2;
  const y = (v: number) => top + plot - (Math.min(v, ceiling) / ceiling) * plot;
  const ticks = [0, ceiling / 2, ceiling];
  const percent = (v: number) => `${Math.round(v * 100)}%`;

  const segments: string[] = [];
  let current = "";
  values.forEach((v, i) => {
    if (v === null) {
      if (current) segments.push(current);
      current = "";
    } else {
      current += `${current ? "L" : "M"}${x(i)},${y(v)} `;
    }
  });
  if (current) segments.push(current);

  return (
    <div ref={ref} className="relative" onMouseLeave={() => setHover(null)}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        width="100%"
        height={height}
        className="block"
        role="img"
        aria-label={name}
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
              {percent(t)}
            </text>
          </g>
        ))}
        {hover !== null && (
          <line
            x1={x(hover)}
            x2={x(hover)}
            y1={top}
            y2={top + plot}
            stroke="var(--border)"
          />
        )}
        {segments.map((d) => (
          <path
            key={d}
            d={d}
            fill="none"
            stroke={color}
            strokeWidth="2"
            strokeLinejoin="round"
            strokeLinecap="round"
          />
        ))}
        {labels.map((label, i) => (
          <g key={label} onMouseEnter={() => setHover(i)}>
            <rect
              x={left + i * slot}
              y={top}
              width={slot}
              height={plot}
              fill="transparent"
            />
            {values[i] !== null && (
              <circle
                cx={x(i)}
                cy={y(values[i] ?? 0)}
                r={hover === i ? 5 : 4}
                fill="var(--card)"
                stroke={color}
                strokeWidth="2"
              />
            )}
            {(labels.length - 1 - i) % nth === 0 && (
              <text
                x={inside(x(i), label, width)}
                y={height - 8}
                textAnchor="middle"
                className="fill-slate-400 text-[11px]"
              >
                {label}
              </text>
            )}
          </g>
        ))}
      </svg>
      {hover !== null && (
        <Tooltip leftPercent={(x(hover) / width) * 100}>
          <p className="mb-1 font-semibold text-navy">{labels[hover]}</p>
          <TipRow
            label={name}
            value={
              values[hover] === null ? "No data" : percent(values[hover] ?? 0)
            }
          />
        </Tooltip>
      )}
    </div>
  );
}

/** Horizontal bars with the value at the end; good for a handful of categories. */
export function HBars({
  rows,
  format = (v) => v.toLocaleString("en-US"),
}: {
  rows: {
    label: string;
    value: number;
    color?: string;
    note?: string;
    href?: string;
  }[];
  format?: Format;
}) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  const total = rows.reduce((sum, r) => sum + r.value, 0);
  return (
    <ul className="space-y-3.5">
      {rows.map((row) => {
        const inner = (
          <>
            <div className="flex items-baseline justify-between gap-3 text-sm">
              <span className="min-w-0 truncate text-navy" title={row.label}>
                {row.label}
              </span>
              <span className="shrink-0 tabular-nums font-semibold text-navy">
                {format(row.value)}
                {row.note && (
                  <span className="ml-1.5 text-xs font-normal text-muted">
                    {row.note}
                  </span>
                )}
                {!row.note && total > 0 && (
                  <span className="ml-1.5 text-xs font-normal text-muted">
                    {Math.round((row.value / total) * 100)}%
                  </span>
                )}
              </span>
            </div>
            <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full"
                style={{
                  width: `${row.value ? Math.max(2, (row.value / max) * 100) : 0}%`,
                  background: row.color ?? ACCENT,
                }}
              />
            </div>
          </>
        );
        return (
          <li key={row.label}>
            {row.href ? (
              <a href={row.href} className="block rounded-lg hover:bg-slate-50">
                {inner}
              </a>
            ) : (
              inner
            )}
          </li>
        );
      })}
    </ul>
  );
}
