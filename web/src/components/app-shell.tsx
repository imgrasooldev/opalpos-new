"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { Icon, type IconName } from "@/components/icons";

export type NavItem = { label: string; icon: IconName; href?: string; soon?: boolean };
export type NavSection = { title?: string; items: NavItem[] };

/** Admin layout: dark sidebar, white header, page toolbar with title and breadcrumb. */
export function AppShell({
  badge,
  nav,
  active,
  user,
  onLogout,
  title,
  breadcrumb,
  actions,
  children,
}: {
  badge?: string;
  nav: NavSection[];
  active: string;
  user: { name: string; detail?: string } | null;
  onLogout: () => void;
  title: string;
  breadcrumb: string[];
  actions?: ReactNode;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const initials = (user?.name ?? "?")
    .split(" ")
    .map((part) => part[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();

  return (
    <div className="flex min-h-screen bg-page">
      {open && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setOpen(false)} />}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-sidebar text-slate-400 transition-transform lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center gap-2 border-b border-white/5 px-6">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent font-bold text-white">O</span>
          <span className="text-lg font-bold text-white">OpalPOS</span>
          {badge && (
            <span className="ml-auto rounded bg-accent/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-accent">
              {badge}
            </span>
          )}
        </div>
        <nav className="flex-1 overflow-y-auto px-3 py-4">
          {nav.map((section, index) => (
            <div key={section.title ?? index} className="mb-4">
              {section.title && (
                <p className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  {section.title}
                </p>
              )}
              {section.items.map((item) => {
                const isActive = item.href === active;
                const classes = `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium ${
                  isActive ? "bg-sidebar-active text-white" : "hover:bg-white/5 hover:text-white"
                } ${item.soon ? "cursor-default opacity-60 hover:bg-transparent hover:text-slate-400" : ""}`;
                const inner = (
                  <>
                    <Icon name={item.icon} className={`h-5 w-5 ${isActive ? "text-accent" : ""}`} />
                    <span>{item.label}</span>
                    {item.soon && (
                      <span className="ml-auto rounded bg-white/5 px-1.5 py-0.5 text-[10px] uppercase">Soon</span>
                    )}
                  </>
                );
                return item.href && !item.soon ? (
                  <Link key={item.label} href={item.href} className={classes} onClick={() => setOpen(false)}>
                    {inner}
                  </Link>
                ) : (
                  <div key={item.label} className={classes}>
                    {inner}
                  </div>
                );
              })}
            </div>
          ))}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 bg-white px-4 sm:px-6">
          <button
            onClick={() => setOpen(true)}
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"
            aria-label="Open menu"
          >
            <Icon name="menu" />
          </button>
          <div className="ml-auto flex items-center gap-3">
            <div className="hidden text-right sm:block">
              <p className="text-sm font-semibold text-slate-800">{user?.name ?? "…"}</p>
              {user?.detail && <p className="text-xs text-slate-500">{user.detail}</p>}
            </div>
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent/10 text-sm font-bold text-accent">
              {initials}
            </span>
            <button
              onClick={onLogout}
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-red-600"
              aria-label="Log out"
              title="Log out"
            >
              <Icon name="logout" />
            </button>
          </div>
        </header>

        <div className="flex flex-col gap-3 px-4 pt-6 sm:flex-row sm:items-end sm:justify-between sm:px-6">
          <div>
            <h1 className="text-xl font-bold text-slate-900">{title}</h1>
            <p className="mt-1 text-xs text-slate-400">{breadcrumb.join("  ·  ")}</p>
          </div>
          {actions}
        </div>

        <main className="flex-1 px-4 py-6 sm:px-6">{children}</main>

        <footer className="px-6 py-4 text-xs text-slate-400">OpalPOS</footer>
      </div>
    </div>
  );
}

/** White card with a header row, the building block of every page. */
export function Card({
  id,
  title,
  subtitle,
  toolbar,
  children,
  className = "",
  flush = false,
}: {
  id?: string;
  title?: string;
  subtitle?: string;
  toolbar?: ReactNode;
  children: ReactNode;
  className?: string;
  flush?: boolean;
}) {
  return (
    <section id={id} className={`scroll-mt-20 rounded-xl bg-white shadow-[0_0_20px_rgba(76,87,125,0.04)] ring-1 ring-slate-200/70 ${className}`}>
      {(title || toolbar) && (
        <div className="flex flex-col gap-3 border-b border-dashed border-slate-200 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            {title && <h2 className="font-semibold text-slate-900">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>}
          </div>
          {toolbar}
        </div>
      )}
      <div className={flush ? "" : "p-5"}>{children}</div>
    </section>
  );
}

const tones = {
  blue: "bg-accent/10 text-accent",
  green: "bg-emerald-50 text-emerald-600",
  red: "bg-rose-50 text-rose-600",
  amber: "bg-amber-50 text-amber-600",
  violet: "bg-violet-50 text-violet-600",
} as const;

/** KPI widget: icon tile, big number, label. */
export function StatTile({
  label,
  value,
  icon,
  tone = "blue",
  hint,
}: {
  label: string;
  value: number | string | undefined;
  icon: IconName;
  tone?: keyof typeof tones;
  hint?: string;
}) {
  return (
    <div className="rounded-xl bg-white p-5 shadow-[0_0_20px_rgba(76,87,125,0.04)] ring-1 ring-slate-200/70">
      <span className={`flex h-10 w-10 items-center justify-center rounded-lg ${tones[tone]}`}>
        <Icon name={icon} />
      </span>
      <p className="mt-4 text-2xl font-bold text-slate-900">{value ?? "–"}</p>
      <p className="mt-0.5 text-sm text-slate-500">{label}</p>
      {hint && <p className="mt-2 text-xs text-slate-400">{hint}</p>}
    </div>
  );
}
