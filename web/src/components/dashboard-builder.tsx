"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";

/**
 * A dashboard people arrange themselves: drag cards (or use the arrows), pick a width, hide and add back.
 * The layout is saved per person on the server; null means the default order.
 */

export type WidgetSize = "third" | "half" | "full";
export type Slot = { id: string; size: WidgetSize; hidden: boolean };
export type Widget = {
  id: string;
  title: string;
  size: WidgetSize;
  render: () => ReactNode;
};

const SPAN: Record<WidgetSize, string> = {
  third: "lg:col-span-2",
  half: "lg:col-span-3",
  full: "lg:col-span-6",
};

const SIZE_LABEL: Record<WidgetSize, string> = {
  third: "⅓",
  half: "½",
  full: "Full",
};

function defaults(widgets: Widget[]): Slot[] {
  return widgets.map((w) => ({ id: w.id, size: w.size, hidden: false }));
}

/** Saved order first (cards that no longer exist dropped), then any new cards at the end. */
function merge(widgets: Widget[], saved: Slot[] | null): Slot[] {
  if (!saved) return defaults(widgets);
  const known = new Map(widgets.map((w) => [w.id, w]));
  const slots = saved.filter((s) => known.has(s.id));
  const seen = new Set(slots.map((s) => s.id));
  for (const w of widgets) {
    if (!seen.has(w.id)) slots.push({ id: w.id, size: w.size, hidden: false });
  }
  return slots;
}

export function useDashboardLayout(
  widgets: Widget[],
  load: () => Promise<{ widgets: Slot[] | null } | null>,
  save: (slots: Slot[] | null) => Promise<string | null>,
) {
  const feedback = useFeedback();
  const [saved, setSaved] = useState<Slot[] | null>(null);
  const [draft, setDraft] = useState<Slot[] | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    load().then((data) => {
      if (active && data?.widgets) setSaved(data.widgets);
    });
    return () => {
      active = false;
    };
  }, [load]);

  const slots = useMemo(
    () => draft ?? merge(widgets, saved),
    [draft, widgets, saved],
  );

  const persist = useCallback(
    async (next: Slot[] | null, message: string) => {
      setBusy(true);
      const error = await save(next);
      setBusy(false);
      if (error) {
        feedback.toast(error, "error");
        return;
      }
      setSaved(next);
      setDraft(null);
      feedback.toast(message);
    },
    [save, feedback],
  );

  return {
    slots,
    editing: draft !== null,
    busy,
    start: () => setDraft(merge(widgets, saved)),
    cancel: () => setDraft(null),
    done: () => persist(draft, "Dashboard saved"),
    reset: () => persist(null, "Dashboard back to default"),
    /** Change the layout being edited; pass a function to build on the latest version. */
    update: (next: Slot[] | ((current: Slot[]) => Slot[])) =>
      setDraft((current) => {
        const base = current ?? merge(widgets, saved);
        return typeof next === "function" ? next(base) : next;
      }),
  };
}

export type DashboardLayout = ReturnType<typeof useDashboardLayout>;

/** The cards, in a 6-column grid on wide screens. In edit mode each card can be dragged, resized or hidden. */
export function DashboardGrid({
  widgets,
  layout,
}: {
  widgets: Widget[];
  layout: DashboardLayout;
}) {
  const [dragging, setDragging] = useState<string | null>(null);
  const byId = useMemo(() => new Map(widgets.map((w) => [w.id, w])), [widgets]);
  const { slots, editing, update } = layout;
  const visible = slots.filter((s) => !s.hidden);

  function move(id: string, toId: string) {
    if (id === toId) return;
    update((current) => {
      const next = [...current];
      const from = next.findIndex((s) => s.id === id);
      const to = next.findIndex((s) => s.id === toId);
      if (from < 0 || to < 0) return current;
      const [slot] = next.splice(from, 1);
      next.splice(to, 0, slot);
      return next;
    });
  }

  function step(id: string, by: -1 | 1) {
    const index = visible.findIndex((s) => s.id === id);
    const target = visible[index + by];
    if (target) move(id, target.id);
  }

  function change(id: string, patch: Partial<Slot>) {
    update((current) =>
      current.map((s) => (s.id === id ? { ...s, ...patch } : s)),
    );
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-flow-row-dense lg:grid-cols-6">
      {visible.map((slot, index) => {
        const widget = byId.get(slot.id);
        if (!widget) return null;
        if (!editing) {
          return (
            <div key={slot.id} className={`min-w-0 ${SPAN[slot.size]}`}>
              {widget.render()}
            </div>
          );
        }
        return (
          <div
            key={slot.id}
            draggable
            onDragStart={(event) => {
              event.dataTransfer.effectAllowed = "move";
              event.dataTransfer.setData("text/plain", slot.id);
              setDragging(slot.id);
            }}
            onDragOver={(event) => {
              event.preventDefault();
              if (dragging && dragging !== slot.id) move(dragging, slot.id);
            }}
            onDrop={(event) => event.preventDefault()}
            onDragEnd={() => setDragging(null)}
            className={`relative min-w-0 cursor-grab rounded-2xl outline-2 outline-offset-4 outline-dashed active:cursor-grabbing ${
              dragging === slot.id
                ? "opacity-40 outline-accent"
                : "outline-accent/40"
            } ${SPAN[slot.size]}`}
          >
            <div className="absolute inset-x-0 -top-3 z-20 flex justify-center">
              <div className="flex items-center gap-1 rounded-xl bg-navy px-2 py-1 text-xs font-semibold text-white shadow-lg">
                <Icon name="grip" className="h-4 w-4 text-white/60" />
                <span className="max-w-32 truncate pr-1">{widget.title}</span>
                <ToolButton
                  label={`Move ${widget.title} earlier`}
                  disabled={index === 0}
                  onClick={() => step(slot.id, -1)}
                >
                  <Icon name="chevronLeft" className="h-3.5 w-3.5" />
                </ToolButton>
                <ToolButton
                  label={`Move ${widget.title} later`}
                  disabled={index === visible.length - 1}
                  onClick={() => step(slot.id, 1)}
                >
                  <Icon name="chevronRight" className="h-3.5 w-3.5" />
                </ToolButton>
                <span className="mx-0.5 h-4 w-px bg-white/20" />
                {(Object.keys(SIZE_LABEL) as WidgetSize[]).map((size) => (
                  <ToolButton
                    key={size}
                    label={`Make ${widget.title} ${size === "full" ? "full width" : `${size} width`}`}
                    pressed={slot.size === size}
                    onClick={() => change(slot.id, { size })}
                  >
                    {SIZE_LABEL[size]}
                  </ToolButton>
                ))}
                <span className="mx-0.5 h-4 w-px bg-white/20" />
                <ToolButton
                  label={`Hide ${widget.title}`}
                  onClick={() => change(slot.id, { hidden: true })}
                >
                  <Icon name="eyeOff" className="h-3.5 w-3.5" />
                </ToolButton>
              </div>
            </div>
            <div className="pointer-events-none select-none" aria-hidden>
              {widget.render()}
            </div>
          </div>
        );
      })}
      {editing && visible.length === 0 && (
        <p className="rounded-2xl border-2 border-dashed border-slate-200 py-16 text-center text-sm text-muted lg:col-span-6">
          Every card is hidden. Add one back with “Add card”.
        </p>
      )}
    </div>
  );
}

function ToolButton({
  label,
  onClick,
  disabled,
  pressed,
  children,
}: {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  pressed?: boolean;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      aria-pressed={pressed}
      disabled={disabled}
      onClick={onClick}
      className={`flex h-6 min-w-6 items-center justify-center rounded-md px-1 transition disabled:opacity-30 ${
        pressed ? "bg-white text-navy" : "hover:bg-white/15"
      }`}
    >
      {children}
    </button>
  );
}

/** Customize / Add card / Reset / Cancel / Save, shown next to the date range. */
export function CustomizeButtons({
  widgets,
  layout,
}: {
  widgets: Widget[];
  layout: DashboardLayout;
}) {
  const [adding, setAdding] = useState(false);
  const feedback = useFeedback();
  if (!layout.editing) {
    return (
      <button
        type="button"
        onClick={layout.start}
        className="inline-flex h-10 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-navy shadow-sm ring-1 ring-slate-200 hover:bg-slate-50"
      >
        <Icon name="dashboard" className="h-4 w-4" />
        Customize
      </button>
    );
  }
  const hidden = layout.slots.filter((s) => s.hidden);
  const titles = new Map(widgets.map((w) => [w.id, w.title]));
  return (
    <div className="flex flex-wrap items-center gap-2">
      <div className="relative">
        <button
          type="button"
          onClick={() => setAdding((open) => !open)}
          disabled={!hidden.length}
          aria-expanded={adding}
          className="inline-flex h-10 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-navy shadow-sm ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-50"
        >
          <Icon name="plus" className="h-4 w-4" />
          Add card{hidden.length ? ` (${hidden.length})` : ""}
        </button>
        {adding && hidden.length > 0 && (
          <ul className="absolute right-0 z-30 mt-2 w-56 rounded-xl bg-white p-1.5 shadow-xl ring-1 ring-slate-200">
            {hidden.map((slot) => (
              <li key={slot.id}>
                <button
                  type="button"
                  onClick={() => {
                    layout.update((current) =>
                      current.map((s) =>
                        s.id === slot.id ? { ...s, hidden: false } : s,
                      ),
                    );
                    setAdding(false);
                  }}
                  className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm text-navy hover:bg-slate-50"
                >
                  <Icon name="eye" className="h-4 w-4 text-slate-400" />
                  {titles.get(slot.id)}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      <button
        type="button"
        onClick={async () => {
          const ok = await feedback.confirm({
            title: "Reset this dashboard?",
            message: "Every card goes back to its first place and size.",
            confirmLabel: "Reset",
          });
          if (ok) await layout.reset();
        }}
        className="h-10 rounded-xl px-3 text-sm font-semibold text-muted hover:text-navy"
      >
        Reset
      </button>
      <button
        type="button"
        onClick={layout.cancel}
        className="h-10 rounded-xl px-3 text-sm font-semibold text-muted hover:text-navy"
      >
        Cancel
      </button>
      <button
        type="button"
        onClick={layout.done}
        disabled={layout.busy}
        className="inline-flex h-10 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90 disabled:opacity-60"
      >
        <Icon name="check" className="h-4 w-4" />
        Save layout
      </button>
    </div>
  );
}

// ---------- date range ----------

export type DateRange = { preset: string; from: string; to: string };

const PRESETS: [string, string, number][] = [
  ["today", "Today", 1],
  ["7d", "7 days", 7],
  ["30d", "30 days", 30],
  ["90d", "90 days", 90],
  ["12m", "12 months", 365],
];

function iso(day: Date) {
  const y = day.getFullYear();
  const m = String(day.getMonth() + 1).padStart(2, "0");
  const d = String(day.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

/** The range for a preset button; call it from an event handler (it reads today's date). */
export function presetRange(preset: string, today = new Date()): DateRange {
  const days = PRESETS.find(([key]) => key === preset)?.[2] ?? 30;
  const from = new Date(today);
  from.setDate(today.getDate() - (days - 1));
  return { preset, from: iso(from), to: iso(today) };
}

/** "30 days before" style words for comparisons. */
export function rangeWords(range: DateRange) {
  const preset = PRESETS.find(([key]) => key === range.preset);
  if (preset)
    return preset[0] === "today" ? "the day before" : `the ${preset[1]} before`;
  return "the same length of time before";
}

/** The first range on a page: the last 30 days, worked out by the server (no clock read while rendering). */
export const DEFAULT_RANGE: DateRange = { preset: "30d", from: "", to: "" };

export function rangeQuery(range: DateRange) {
  if (!range.from || !range.to) return "";
  return new URLSearchParams({ from: range.from, to: range.to }).toString();
}

/** Today / 7 / 30 / 90 days / 12 months, or your own dates. */
export function DateRangePicker({
  value,
  onChange,
}: {
  value: DateRange;
  onChange: (range: DateRange) => void;
}) {
  const [custom, setCustom] = useState(value.preset === "custom");
  return (
    <div className="flex flex-wrap items-center gap-2">
      <div
        role="group"
        aria-label="Date range"
        className="inline-flex flex-wrap rounded-xl bg-white p-1 shadow-sm ring-1 ring-slate-200"
      >
        {PRESETS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-pressed={!custom && value.preset === key}
            onClick={() => {
              setCustom(false);
              onChange(presetRange(key));
            }}
            className={`rounded-lg px-3 py-1.5 text-sm font-semibold transition ${
              !custom && value.preset === key
                ? "bg-accent text-white shadow"
                : "text-muted hover:text-navy"
            }`}
          >
            {label}
          </button>
        ))}
        <button
          type="button"
          aria-pressed={custom}
          onClick={() => {
            setCustom(true);
            if (!value.from || !value.to) {
              onChange({ ...presetRange(value.preset), preset: "custom" });
            }
          }}
          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-semibold transition ${
            custom
              ? "bg-accent text-white shadow"
              : "text-muted hover:text-navy"
          }`}
        >
          <Icon name="calendar" className="h-4 w-4" />
          Custom
        </button>
      </div>
      {custom && (
        <div className="flex items-center gap-2 text-sm">
          <input
            type="date"
            aria-label="From"
            value={value.from}
            max={value.to}
            onChange={(e) =>
              e.target.value &&
              onChange({ preset: "custom", from: e.target.value, to: value.to })
            }
            className="h-10 rounded-xl border border-slate-200 bg-white px-3 text-navy outline-none focus:border-accent"
          />
          <span className="text-muted">to</span>
          <input
            type="date"
            aria-label="To"
            value={value.to}
            min={value.from}
            onChange={(e) =>
              e.target.value &&
              onChange({
                preset: "custom",
                from: value.from,
                to: e.target.value,
              })
            }
            className="h-10 rounded-xl border border-slate-200 bg-white px-3 text-navy outline-none focus:border-accent"
          />
        </div>
      )}
    </div>
  );
}
