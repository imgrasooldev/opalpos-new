"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { Icon, type IconName } from "@/components/icons";
import { Logo } from "@/components/logo";

export type NavItem = { label: string; icon: IconName; href?: string; soon?: boolean };
export type NavSection = { title?: string; items: NavItem[] };

function initialsOf(name?: string) {
  return (name ?? "?")
    .split(" ")
    .map((part) => part[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
}

/** Admin layout: dark sidebar, white header, dark hero band with title, content cards overlapping it. */
export function AppShell({
  badge,
  nav,
  active,
  user,
  onLogout,
  title,
  subtitle,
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
  subtitle?: string;
  breadcrumb: string[];
  actions?: ReactNode;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const initials = initialsOf(user?.name);

  return (
    <div className="flex min-h-screen bg-page">
      {open && <div className="fixed inset-0 z-30 bg-black/50 backdrop-blur-sm lg:hidden" onClick={() => setOpen(false)} />}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-[270px] flex-col bg-sidebar text-slate-400 transition-transform lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="pointer-events-none absolute inset-x-0 top-0 h-48 bg-[radial-gradient(ellipse_at_top_left,rgba(99,102,241,0.25),transparent_70%)]" />
        <div className="relative flex h-[72px] items-center justify-between px-6">
          <Logo />
          {badge && (
            <span className="rounded-md bg-gradient-to-r from-sky-500/20 to-pink-500/20 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-pink-200 ring-1 ring-white/10">
              {badge}
            </span>
          )}
        </div>

        <nav className="relative flex-1 overflow-y-auto px-4 py-4">
          {nav.map((section, index) => (
            <div key={section.title ?? index} className="mb-5">
              {section.title && (
                <p className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500">
                  {section.title}
                </p>
              )}
              {section.items.map((item) => {
                const isActive = item.href === active;
                const classes = `group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? "bg-gradient-to-r from-accent/25 to-transparent text-white"
                    : item.soon
                      ? "cursor-default text-slate-500"
                      : "hover:bg-white/5 hover:text-white"
                }`;
                const inner = (
                  <>
                    {isActive && <span className="absolute -left-4 top-2 bottom-2 w-1 rounded-r-full bg-accent" />}
                    <span
                      className={`flex h-8 w-8 items-center justify-center rounded-lg transition ${
                        isActive ? "bg-accent text-white shadow-lg shadow-accent/40" : "bg-white/5 group-hover:bg-white/10"
                      }`}
                    >
                      <Icon name={item.icon} className="h-[18px] w-[18px]" />
                    </span>
                    <span>{item.label}</span>
                    {item.soon && (
                      <span className="ml-auto rounded-md bg-white/5 px-1.5 py-0.5 text-[10px] font-semibold uppercase">
                        Soon
                      </span>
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

        <div className="relative m-4 flex items-center gap-3 rounded-2xl bg-white/5 p-3 ring-1 ring-white/10">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-sky-500 to-pink-500 text-sm font-bold text-white">
            {initials}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold text-white">{user?.name ?? "…"}</p>
            {user?.detail && <p className="truncate text-xs text-slate-500">{user.detail}</p>}
          </div>
          <button
            onClick={onLogout}
            className="rounded-lg p-2 text-slate-400 hover:bg-white/10 hover:text-rose-400"
            aria-label="Log out"
            title="Log out"
          >
            <Icon name="logout" className="h-[18px] w-[18px]" />
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col lg:pl-[270px]">
        <header className="sticky top-0 z-20 flex h-[72px] items-center gap-3 border-b border-slate-200/70 bg-white/80 px-4 backdrop-blur-xl sm:px-8">
          <button
            onClick={() => setOpen(true)}
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"
            aria-label="Open menu"
          >
            <Icon name="menu" />
          </button>
          <div
            className="hidden h-11 w-80 items-center gap-2 rounded-xl bg-slate-100 px-3.5 text-sm text-slate-400 md:flex"
            title="Search is coming soon"
          >
            <Icon name="search" className="h-[18px] w-[18px]" />
            <span>Search…</span>
            <span className="ml-auto rounded-md bg-white px-1.5 py-0.5 text-[10px] font-semibold uppercase text-slate-400 shadow-sm">
              Soon
            </span>
          </div>
          <div className="ml-auto">
            <UserMenu user={user} initials={initials} onLogout={onLogout} />
          </div>
        </header>

        <div className="relative overflow-hidden bg-sidebar px-4 pb-28 pt-8 sm:px-8">
          <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_85%_0%,rgba(236,72,153,0.25),transparent_50%),radial-gradient(ellipse_at_10%_100%,rgba(59,130,246,0.3),transparent_55%)]" />
          <div
            className="pointer-events-none absolute inset-0 opacity-[0.06]"
            style={{ backgroundImage: "radial-gradient(circle, white 1px, transparent 1px)", backgroundSize: "20px 20px" }}
          />
          <div className="relative flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <p className="text-xs font-medium text-slate-400">{breadcrumb.join("  /  ")}</p>
              <h1 className="mt-2 text-2xl font-bold text-white sm:text-3xl">{title}</h1>
              {subtitle && <p className="mt-1.5 text-sm text-slate-400">{subtitle}</p>}
            </div>
            {actions}
          </div>
        </div>

        <main className="relative -mt-20 flex-1 px-4 pb-8 sm:px-8">{children}</main>

        <footer className="flex items-center justify-between px-8 py-5 text-xs text-slate-400">
          <span>OpalPOS</span>
          <span>Point of sale for smoke &amp; vape shops</span>
        </footer>
      </div>
    </div>
  );
}

function UserMenu({
  user,
  initials,
  onLogout,
}: {
  user: { name: string; detail?: string } | null;
  initials: string;
  onLogout: () => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) {
      return;
    }
    function close(event: globalThis.MouseEvent) {
      if (!ref.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((value) => !value)}
        className="flex items-center gap-3 rounded-xl py-1.5 pl-1.5 pr-3 hover:bg-slate-100"
      >
        <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-sky-500 to-pink-500 text-sm font-bold text-white">
          {initials}
        </span>
        <span className="hidden text-left sm:block">
          <span className="block text-sm font-semibold text-slate-800">{user?.name ?? "…"}</span>
          {user?.detail && <span className="block text-xs text-slate-500">{user.detail}</span>}
        </span>
        <Icon name="chevronDown" className="h-4 w-4 text-slate-400" />
      </button>
      {open && (
        <div className="absolute right-0 mt-2 w-64 rounded-2xl bg-white p-2 shadow-2xl shadow-slate-900/15 ring-1 ring-slate-200">
          <div className="flex items-center gap-3 rounded-xl p-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-gradient-to-br from-sky-500 to-pink-500 text-sm font-bold text-white">
              {initials}
            </span>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-slate-900">{user?.name}</p>
              {user?.detail && <p className="truncate text-xs text-slate-500">{user.detail}</p>}
            </div>
          </div>
          <div className="my-1 h-px bg-slate-100" />
          <button
            onClick={onLogout}
            className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-slate-600 hover:bg-rose-50 hover:text-rose-600"
          >
            <Icon name="logout" className="h-[18px] w-[18px]" />
            Log out
          </button>
        </div>
      )}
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
    <section
      id={id}
      className={`scroll-mt-24 rounded-2xl bg-white shadow-[0_8px_30px_rgba(15,23,42,0.06)] ring-1 ring-slate-200/70 ${className}`}
    >
      {(title || toolbar) && (
        <div className="flex flex-col gap-3 border-b border-slate-100 px-6 py-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            {title && <h2 className="text-base font-bold text-slate-900">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>}
          </div>
          {toolbar}
        </div>
      )}
      <div className={flush ? "" : "p-6"}>{children}</div>
    </section>
  );
}

const tones = {
  blue: { tile: "from-sky-500 to-blue-600 shadow-blue-500/30", line: "#3b82f6" },
  green: { tile: "from-emerald-400 to-teal-600 shadow-emerald-500/30", line: "#10b981" },
  red: { tile: "from-rose-400 to-pink-600 shadow-rose-500/30", line: "#f43f5e" },
  amber: { tile: "from-amber-400 to-orange-500 shadow-orange-500/30", line: "#f59e0b" },
  violet: { tile: "from-violet-500 to-indigo-600 shadow-violet-500/30", line: "#8b5cf6" },
} as const;

/** KPI widget: gradient icon tile, big number, label, optional mini line chart. */
export function StatTile({
  label,
  value,
  icon,
  tone = "blue",
  hint,
  series,
}: {
  label: string;
  value: number | string | undefined;
  icon: IconName;
  tone?: keyof typeof tones;
  hint?: string;
  series?: number[];
}) {
  const t = tones[tone];
  return (
    <div className="group relative overflow-hidden rounded-2xl bg-white p-5 shadow-[0_8px_30px_rgba(15,23,42,0.06)] ring-1 ring-slate-200/70 transition hover:-translate-y-0.5 hover:shadow-[0_14px_40px_rgba(15,23,42,0.1)]">
      <div className="flex items-start justify-between">
        <span className={`flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br text-white shadow-lg ${t.tile}`}>
          <Icon name={icon} />
        </span>
        {series && series.length > 1 && <MiniLine series={series} color={t.line} />}
      </div>
      <p className="mt-5 text-3xl font-extrabold tracking-tight text-slate-900">{value ?? "–"}</p>
      <p className="mt-1 text-sm font-medium text-slate-500">{label}</p>
      {hint && <p className="mt-2 text-xs text-slate-400">{hint}</p>}
    </div>
  );
}

function MiniLine({ series, color }: { series: number[]; color: string }) {
  const max = Math.max(1, ...series);
  const points = series.map((v, i) => `${(i / (series.length - 1)) * 80},${30 - (v / max) * 26}`).join(" ");
  return (
    <svg viewBox="0 0 80 32" className="h-8 w-20" aria-hidden>
      <polyline points={points} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}
