"use client";

import { useSyncExternalStore } from "react";

import { readTheme, setTheme, subscribeTheme, type Theme } from "@/lib/theme";

const CHOICES: [Theme, string][] = [
  ["light", "Light"],
  ["dark", "Dark"],
  ["auto", "Auto"],
];

/** Light / Dark / Auto, for this browser only. */
export function ThemeSwitch() {
  const theme = useSyncExternalStore(
    subscribeTheme,
    readTheme,
    () => "light" as Theme,
  );
  return (
    <div className="px-3 py-2">
      <p className="text-xs font-medium text-muted">Appearance</p>
      <div
        role="group"
        aria-label="Appearance"
        className="mt-1.5 grid grid-cols-3 rounded-xl bg-slate-50 p-1 text-xs font-semibold"
      >
        {CHOICES.map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={theme === value}
            title={
              value === "auto" ? "Follows this computer's setting" : undefined
            }
            onClick={() => setTheme(value)}
            className={`rounded-lg py-1.5 ${theme === value ? "bg-active text-on-active" : "text-muted hover:text-navy"}`}
          >
            {label}
          </button>
        ))}
      </div>
    </div>
  );
}
