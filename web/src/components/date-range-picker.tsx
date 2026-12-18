"use client";

import { useEffect, useRef, useState } from "react";

import { DayPicker, type DateRange as DayRange } from "react-day-picker";
import "react-day-picker/style.css";

import { Icon } from "@/components/icons";

/**
 * A date range picker like daterangepicker.com: one button with the dates, ready-made ranges
 * on the left, and two months side by side from react-day-picker (daypicker.dev), then Cancel / Apply.
 * Dates are plain YYYY-MM-DD strings in the shop's calendar; the server works out time zones.
 */

export type DateRange = { preset: string; from: string; to: string };

/** The first range on a page: the last 30 days, worked out by the server (no clock read while rendering). */
export const DEFAULT_RANGE: DateRange = { preset: "30d", from: "", to: "" };

type Preset = {
  key: string;
  label: string;
  range: (today: Date) => [Date, Date];
};

function addDays(day: Date, days: number) {
  const next = new Date(day);
  next.setDate(day.getDate() + days);
  return next;
}

const PRESETS: Preset[] = [
  { key: "today", label: "Today", range: (t) => [t, t] },
  {
    key: "yesterday",
    label: "Yesterday",
    range: (t) => [addDays(t, -1), addDays(t, -1)],
  },
  { key: "7d", label: "Last 7 Days", range: (t) => [addDays(t, -6), t] },
  { key: "30d", label: "Last 30 Days", range: (t) => [addDays(t, -29), t] },
  {
    key: "this-month",
    label: "This Month",
    range: (t) => [new Date(t.getFullYear(), t.getMonth(), 1), t],
  },
  {
    key: "last-month",
    label: "Last Month",
    range: (t) => [
      new Date(t.getFullYear(), t.getMonth() - 1, 1),
      new Date(t.getFullYear(), t.getMonth(), 0),
    ],
  },
  { key: "90d", label: "Last 90 Days", range: (t) => [addDays(t, -89), t] },
  { key: "12m", label: "Last 12 Months", range: (t) => [addDays(t, -364), t] },
  {
    key: "this-year",
    label: "This Year",
    range: (t) => [new Date(t.getFullYear(), 0, 1), t],
  },
];

export function iso(day: Date) {
  const y = day.getFullYear();
  const m = String(day.getMonth() + 1).padStart(2, "0");
  const d = String(day.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function parse(value: string) {
  const [y, m, d] = value.split("-").map(Number);
  return new Date(y, m - 1, d);
}

/** Today's date on this computer, or in a time zone (e.g. the shop's, when the owner is abroad). */
export function startOfToday(timeZone?: string) {
  const now = new Date();
  if (timeZone) {
    try {
      const [y, m, d] = new Intl.DateTimeFormat("en-CA", { timeZone })
        .format(now)
        .split("-")
        .map(Number);
      return new Date(y, m - 1, d);
    } catch {
      // Unknown zone: fall back to this computer's day.
    }
  }
  return new Date(now.getFullYear(), now.getMonth(), now.getDate());
}

/** No date filter: lists start here; the picker shows it when `allowAll` is set. */
export const ALL_TIME: DateRange = { preset: "all", from: "", to: "" };

/** The range for a preset; call it from an event handler or effect (it reads today's date). */
export function presetRange(preset: string, today = startOfToday()): DateRange {
  if (preset === "all") return ALL_TIME;
  const found = PRESETS.find((p) => p.key === preset) ?? PRESETS[3];
  const [from, to] = found.range(today);
  return { preset: found.key, from: iso(from), to: iso(to) };
}

/** "the 30 days before" style words for comparisons. */
export function rangeWords(range: DateRange) {
  switch (range.preset) {
    case "today":
    case "yesterday":
      return "the day before";
    case "this-month":
    case "last-month":
      return "the month before";
    case "this-year":
      return "the same days last year";
    default: {
      const preset = PRESETS.find((p) => p.key === range.preset);
      return preset
        ? `the ${preset.label.replace("Last ", "").toLowerCase()} before`
        : "the same length of time before";
    }
  }
}

export function rangeQuery(range: DateRange) {
  if (!range.from || !range.to) return "";
  return new URLSearchParams({ from: range.from, to: range.to }).toString();
}

const SHORT = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
});
const US = new Intl.DateTimeFormat("en-US", {
  month: "2-digit",
  day: "2-digit",
  year: "numeric",
});

export function DateRangePicker({
  value,
  onChange,
  maxDays = 732,
  allowAll = false,
  presets,
  align = "left",
  label: prefix,
  timeZone,
}: {
  value: DateRange;
  onChange: (range: DateRange) => void;
  /** Longest range allowed (the API allows two years). */
  maxDays?: number;
  /** Offer "All Time" (no date filter) first: for lists such as businesses or the audit log. */
  allowAll?: boolean;
  /** Only these ready-made ranges (keys), in the usual order. Default: all of them. */
  presets?: string[];
  /** Open the dropdown from the button's left (default) or right edge. */
  align?: "left" | "right";
  /** A word before the dates, e.g. "Joined". */
  label?: string;
  /** Work out "today" in this time zone (default: this computer's). */
  timeZone?: string;
}) {
  const choices = presets
    ? PRESETS.filter((p) => presets.includes(p.key))
    : PRESETS;
  const isAll = value.preset === "all";
  const [today, setToday] = useState<Date | null>(null);
  const [open, setOpen] = useState(false);
  const [custom, setCustom] = useState(false);
  const [start, setStart] = useState<Date | null>(null);
  const [end, setEnd] = useState<Date | null>(null);
  const [month, setMonth] = useState<Date | null>(null);
  const box = useRef<HTMLDivElement>(null);

  // Read the clock after the first render, never while rendering.
  useEffect(() => {
    const id = setTimeout(() => setToday(startOfToday(timeZone)), 0);
    return () => clearTimeout(id);
  }, [timeZone]);

  const shown =
    value.from && value.to
      ? value
      : today && !isAll
        ? presetRange(value.preset, today)
        : null;

  useEffect(() => {
    if (!open) return;
    function away(event: MouseEvent) {
      if (box.current && !box.current.contains(event.target as Node))
        setOpen(false);
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.stopPropagation();
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", escape, true);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", escape, true);
    };
  }, [open]);

  function toggle() {
    if (open) {
      setOpen(false);
      return;
    }
    const now = today ?? startOfToday(timeZone);
    const current = shown ?? (isAll ? null : presetRange(value.preset, now));
    const from = current ? parse(current.from) : null;
    const to = current ? parse(current.to) : now;
    setStart(from);
    setEnd(current ? to : null);
    setCustom(value.preset === "custom");
    // Show the end month on the right, like daterangepicker.
    setMonth(new Date(to.getFullYear(), to.getMonth() - 1, 1));
    setOpen(true);
  }

  function choosePreset(key: string) {
    onChange(presetRange(key, today ?? startOfToday(timeZone)));
    setOpen(false);
  }

  function pick(range: DayRange | undefined) {
    setCustom(true);
    setStart(range?.from ?? null);
    setEnd(range?.to ?? null);
  }

  function apply() {
    if (!start) return;
    const to = end ?? start;
    onChange({ preset: "custom", from: iso(start), to: iso(to) });
    setOpen(false);
  }

  // Set once the clock has been read after the first render (see the effect above).
  const max = today ?? undefined;
  const tooLong =
    start && end
      ? (end.getTime() - start.getTime()) / 86_400_000 + 1 > maxDays
      : false;
  const label = shown
    ? shown.from === shown.to
      ? SHORT.format(parse(shown.from))
      : `${SHORT.format(parse(shown.from))} – ${SHORT.format(parse(shown.to))}`
    : isAll
      ? "All Time"
      : "Last 30 Days";
  const presetLabel = isAll
    ? null
    : value.preset !== "custom"
      ? PRESETS.find((p) => p.key === value.preset)?.label
      : null;

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        onClick={toggle}
        aria-haspopup="dialog"
        aria-expanded={open}
        className="inline-flex h-10 items-center gap-2.5 rounded-xl bg-white px-3.5 text-sm text-navy shadow-sm ring-1 ring-slate-200 transition hover:ring-slate-300"
      >
        <Icon name="calendar" className="h-4 w-4 text-accent" />
        {prefix && <span className="text-muted">{prefix}:</span>}
        {presetLabel && <span className="font-semibold">{presetLabel}</span>}
        <span
          className={
            presetLabel ? "hidden text-muted sm:inline" : "font-semibold"
          }
        >
          {presetLabel ? `· ${label}` : label}
        </span>
        <Icon
          name="chevronDown"
          className={`h-4 w-4 text-slate-400 transition ${open ? "rotate-180" : ""}`}
        />
      </button>

      {open && month && (
        <div
          role="dialog"
          aria-label="Choose dates"
          className={`absolute ${align === "right" ? "right-0" : "left-0"} top-12 z-40 flex max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl bg-white shadow-2xl ring-1 ring-slate-200 sm:flex-row`}
        >
          <ul className="flex shrink-0 gap-1 overflow-x-auto border-b border-slate-100 p-2 sm:w-44 sm:flex-col sm:border-b-0 sm:border-r">
            {allowAll && (
              <li>
                <button
                  type="button"
                  onClick={() => {
                    onChange(ALL_TIME);
                    setOpen(false);
                  }}
                  className={`w-full whitespace-nowrap rounded-lg px-3 py-2 text-left text-sm transition ${
                    !custom && isAll
                      ? "bg-accent font-semibold text-white"
                      : "text-navy hover:bg-slate-100"
                  }`}
                >
                  All Time
                </button>
              </li>
            )}
            {choices.map((preset) => (
              <li key={preset.key}>
                <button
                  type="button"
                  onClick={() => choosePreset(preset.key)}
                  className={`w-full whitespace-nowrap rounded-lg px-3 py-2 text-left text-sm transition ${
                    !custom && value.preset === preset.key
                      ? "bg-accent font-semibold text-white"
                      : "text-navy hover:bg-slate-100"
                  }`}
                >
                  {preset.label}
                </button>
              </li>
            ))}
            <li>
              <button
                type="button"
                onClick={() => setCustom(true)}
                className={`w-full whitespace-nowrap rounded-lg px-3 py-2 text-left text-sm transition ${
                  custom
                    ? "bg-accent font-semibold text-white"
                    : "text-navy hover:bg-slate-100"
                }`}
              >
                Custom Range
              </button>
            </li>
          </ul>

          <div className="p-4">
            <DayPicker
              mode="range"
              numberOfMonths={2}
              month={month}
              onMonthChange={setMonth}
              selected={
                start ? { from: start, to: end ?? undefined } : undefined
              }
              onSelect={pick}
              disabled={max ? { after: max } : undefined}
              endMonth={max}
              showOutsideDays
              className="opal-rdp"
            />
            <div className="mt-3 flex flex-wrap items-center justify-end gap-2 border-t border-slate-100 pt-3">
              <span
                className={`mr-auto text-xs ${tooLong ? "font-semibold text-rose-600" : "text-muted"}`}
              >
                {tooLong
                  ? "Pick two years or less"
                  : start
                    ? `${US.format(start)} – ${end ? US.format(end) : "pick an end date"}`
                    : "Pick a start date"}
              </span>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="h-9 rounded-lg px-3 text-sm font-semibold text-muted hover:text-navy"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={apply}
                disabled={!start || tooLong}
                className="h-9 rounded-lg bg-accent px-4 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90 disabled:opacity-50"
              >
                Apply
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
