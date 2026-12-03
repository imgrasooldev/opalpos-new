"use client";

import type { InputHTMLAttributes, ReactNode } from "react";

/** Small form pieces shared by back-office pages. */
export function TextInput({
  label,
  hint,
  className = "",
  ...props
}: { label: string; hint?: string; className?: string } & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className={`block ${className}`}>
      <span className="text-xs font-semibold text-muted">{label}</span>
      <input
        {...props}
        className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none transition hover:border-slate-300 focus:border-accent focus:ring-4 focus:ring-accent/10 disabled:bg-slate-50 disabled:text-muted"
      />
      {hint && <span className="mt-1 block text-xs text-slate-400">{hint}</span>}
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
        {!US_TIMEZONES.some(([zone]) => zone === value) && <option value={value}>{value}</option>}
        {US_TIMEZONES.map(([zone, label]) => (
          <option key={zone} value={zone}>
            {label} ({zone})
          </option>
        ))}
      </select>
    </label>
  );
}

export function SaveButton({ busy, children = "Save changes" }: { busy: boolean; children?: ReactNode }) {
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
