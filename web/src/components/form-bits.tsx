"use client";

import type {
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";

const FIELD =
  "mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none transition hover:border-slate-300 focus:border-accent focus:ring-4 focus:ring-accent/10 disabled:bg-slate-50 disabled:text-muted";

export function SelectInput({
  label,
  hint,
  className = "",
  options,
  ...props
}: {
  label: string;
  hint?: string;
  className?: string;
  options: [string, string][];
} & SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <label className={`block ${className}`}>
      <span className="text-xs font-semibold text-muted">{label}</span>
      <select {...props} className={`h-11 ${FIELD}`}>
        {options.map(([value, text]) => (
          <option key={value} value={value}>
            {text}
          </option>
        ))}
      </select>
      {hint && (
        <span className="mt-1 block text-xs text-slate-400">{hint}</span>
      )}
    </label>
  );
}

export function TextArea({
  label,
  hint,
  className = "",
  ...props
}: {
  label: string;
  hint?: string;
  className?: string;
} & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <label className={`block ${className}`}>
      <span className="text-xs font-semibold text-muted">{label}</span>
      <textarea {...props} className={`min-h-20 py-2.5 ${FIELD}`} />
      {hint && (
        <span className="mt-1 block text-xs text-slate-400">{hint}</span>
      )}
    </label>
  );
}

/** On / off switch with a label and a short explanation, for settings lists. */
export function Toggle({
  label,
  description,
  checked,
  onChange,
  disabled,
}: {
  label: string;
  description?: string;
  checked: boolean;
  onChange: (value: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <div className="flex items-start justify-between gap-6 py-3">
      <div>
        <p className="text-sm font-semibold text-navy">{label}</p>
        {description && (
          <p className="mt-0.5 text-xs text-muted">{description}</p>
        )}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative mt-0.5 h-6 w-11 shrink-0 rounded-full transition disabled:opacity-50 ${
          checked ? "bg-accent" : "bg-slate-300"
        }`}
      >
        <span
          className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${
            checked ? "left-[22px]" : "left-0.5"
          }`}
        />
      </button>
    </div>
  );
}

/** Small form pieces shared by back-office pages. */
export function TextInput({
  label,
  hint,
  className = "",
  ...props
}: {
  label: string;
  hint?: string;
  className?: string;
} & InputHTMLAttributes<HTMLInputElement>) {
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

export const US_TIMEZONES: [string, string][] = [
  ["America/New_York", "Eastern"],
  ["America/Chicago", "Central"],
  ["America/Denver", "Mountain"],
  ["America/Phoenix", "Arizona"],
  ["America/Los_Angeles", "Pacific"],
  ["America/Anchorage", "Alaska"],
  ["Pacific/Honolulu", "Hawaii"],
];

export function TimezoneSelect({
  value,
  name = "timezone",
  disabled,
}: {
  value: string;
  name?: string;
  disabled?: boolean;
}) {
  return (
    <label className="block">
      <span className="text-xs font-semibold text-muted">Time zone</span>
      <select
        name={name}
        defaultValue={value}
        disabled={disabled}
        className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10 disabled:bg-slate-50 disabled:text-muted"
      >
        {!US_TIMEZONES.some(([zone]) => zone === value) && (
          <option value={value}>{value}</option>
        )}
        {US_TIMEZONES.map(([zone, label]) => (
          <option key={zone} value={zone}>
            {label} ({zone})
          </option>
        ))}
      </select>
    </label>
  );
}

export function SaveButton({
  busy,
  children = "Save changes",
}: {
  busy: boolean;
  children?: ReactNode;
}) {
  return (
    <button
      type="submit"
      disabled={busy}
      className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
    >
      {busy ? "Saving…" : children}
    </button>
  );
}
