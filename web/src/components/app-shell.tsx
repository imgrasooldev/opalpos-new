"use client";

import Link from "next/link";
import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";

import { ThemeSwitch } from "@/components/theme-switch";
import { Icon, type IconName } from "@/components/icons";
import { Logo, LogoMark } from "@/components/logo";

export type NavItem = {
  label: string;
  icon: IconName;
  href?: string;
  soon?: boolean;
  /** A menu with a sub-menu: the parent only opens and closes it. */
  children?: NavItem[];
};
export type NavSection = { title?: string; items: NavItem[] };

/** "Mini" sidebar (icons only) on large screens, remembered in this browser. */
const MINI_KEY = "opalpos.sidebar.mini";
/** Sidebar scroll position per app, kept between pages so the menu doesn't jump to the top on every click. */
const navScroll: Record<string, number> = {};
const MINI_EVENT = "opalpos-sidebar";

function subscribeMini(callback: () => void) {
  window.addEventListener("storage", callback);
  window.addEventListener(MINI_EVENT, callback);
  return () => {
    window.removeEventListener("storage", callback);
    window.removeEventListener(MINI_EVENT, callback);
  };
}

function toggleMini() {
  localStorage.setItem(MINI_KEY, localStorage.getItem(MINI_KEY) === "1" ? "0" : "1");
  window.dispatchEvent(new Event(MINI_EVENT));
}

function initialsOf(name?: string) {
  return (name ?? "?")
    .split(" ")
    .map((part) => part[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
}

/** A menu entry with a sub-menu. Open while one of its pages is shown; in the mini sidebar the sub-items show as icons. */
function NavGroup({
  item,
  active,
  mini,
  renderItem,
}: {
  item: NavItem;
  active: string;
  mini: boolean;
  renderItem: (child: NavItem) => ReactNode;
}) {
  const children = item.children ?? [];
  const holdsActive = children.some((child) => child.href === active);
  const [open, setOpen] = useState(holdsActive);
  const shown = open || holdsActive;
  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen(!shown)}
        aria-expanded={shown}
        className={`group relative flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm font-medium transition hover:bg-slate-50 hover:text-navy ${
          holdsActive ? "text-navy" : ""
        } ${mini ? "lg:hidden" : ""}`}
      >
        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-50 transition group-hover:bg-slate-100">
          <Icon name={item.icon} className="h-[18px] w-[18px]" />
        </span>
        <span>{item.label}</span>
        <svg
          viewBox="0 0 24 24"
          className={`ml-auto h-4 w-4 transition-transform ${shown ? "rotate-90" : ""}`}
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          aria-hidden="true"
        >
          <path d="m9 6 6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      <div className={`${shown ? "" : "hidden"} ${mini ? "lg:block" : ""} ml-4 border-l border-slate-200 pl-2 ${mini ? "lg:ml-0 lg:border-0 lg:pl-0" : ""}`}>
        {children.map((child) => renderItem(child))}
      </div>
    </div>
  );
}

/** Admin layout: sidebar, header, title band with title, content cards overlapping it. */
export function AppShell({
  badge,
  nav,
  active,
  user,
  onLogout,
  lock,
  title,
  subtitle,
  breadcrumb,
  actions,
  notice,
  headerTools,
  search,
  navLoading = false,
  compact = false,
  slim = false,
  children,
}: {
  badge?: string;
  nav: NavSection[];
  active: string;
  user: { name: string; detail?: string; accountHref?: string } | null;
  onLogout: () => void;
  /** A register opened with a PIN: nobody logs out there, it locks and waits for the next PIN. */
  lock?: boolean;
  title: string;
  subtitle?: string;
  breadcrumb: string[];
  actions?: ReactNode;
  /** Full-width strip above the header, e.g. "a SaaS admin is viewing this shop". */
  notice?: ReactNode;
  /** Buttons left of the user menu, e.g. the notification bell. */
  headerTools?: ReactNode;
  /** Replaces the "Search… (Soon)" placeholder. */
  search?: ReactNode;
  /** Who is signed in isn't known yet: show placeholders instead of a menu that then changes. */
  navLoading?: boolean;
  /** A working screen (Sell): a slim title bar, no footer, and on large screens the page fills the
   * window and only its own parts scroll. */
  compact?: boolean;
  /** A low title, for a page with a long form. */
  slim?: boolean;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const initials = initialsOf(user?.name);
  const mini = useSyncExternalStore(
    subscribeMini,
    () => localStorage.getItem(MINI_KEY) === "1",
    () => false,
  );
  const hideMini = mini ? "lg:hidden" : "";
  const navRef = useRef<HTMLElement>(null);
  // Bumped when a menu link is clicked: closes the menus opened by hand (see the nav below).
  const [navRound, setNavRound] = useState(0);
  const scrollKey = badge ?? "shop";

  useLayoutEffect(() => {
    if (navRef.current && !navLoading) navRef.current.scrollTop = navScroll[scrollKey] ?? 0;
  }, [scrollKey, navLoading]);

  function renderItem(item: NavItem, nested: boolean) {
    const isActive = item.href === active;
    const classes = `group relative flex items-center gap-3 rounded-xl px-3 ${nested ? "py-2" : "py-2.5"} text-sm font-medium transition ${
      isActive
        ? "bg-active text-on-active"
        : item.soon
          ? "cursor-default text-slate-400"
          : "hover:bg-slate-50 hover:text-navy"
    } ${mini ? "lg:justify-center lg:px-0" : ""}`;
    const inner = (
      <>
        {isActive && !nested && <span className="absolute -left-4 top-2 bottom-2 w-1 rounded-r-full bg-accent" />}
        <span
          className={`flex h-8 w-8 items-center justify-center rounded-lg transition ${
            isActive ? "bg-accent text-white" : "bg-slate-50 group-hover:bg-slate-100"
          }`}
        >
          <Icon name={item.icon} className="h-[18px] w-[18px]" />
        </span>
        <span className={hideMini}>{item.label}</span>
        {item.soon && (
          <span className={`${hideMini} ml-auto rounded-md bg-slate-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase`}>
            Soon
          </span>
        )}
      </>
    );
    return item.href && !item.soon ? (
      <Link
        key={item.label}
        href={item.href}
        className={classes}
        title={mini ? item.label : undefined}
        onClick={() => setOpen(false)}
      >
        {inner}
      </Link>
    ) : (
      <div key={item.label} className={classes} title={mini ? `${item.label} (soon)` : undefined}>
        {inner}
      </div>
    );
  }

  return (
    <div
      className={`flex min-h-screen bg-page ${
        compact ? "lg:h-dvh lg:min-h-0 lg:overflow-hidden print:!h-auto print:!overflow-visible" : ""
      }`}
    >
      {open && <div className="fixed inset-0 z-30 bg-overlay backdrop-blur-sm lg:hidden" onClick={() => setOpen(false)} />}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-[270px] flex-col border-r border-slate-100 bg-sidebar text-slate-600 transition-[transform,width] lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        } ${mini ? "lg:w-[84px]" : ""}`}
      >
        <div className={`relative flex h-[72px] items-center justify-between px-6 ${mini ? "lg:justify-center lg:px-0" : ""}`}>
          <span className={hideMini}>
            <Logo />
          </span>
          {mini && (
            <span className="hidden lg:block">
              <LogoMark />
            </span>
          )}
          {badge && (
            <span className={`${hideMini} rounded-md bg-active px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-on-active`}>
              {badge}
            </span>
          )}
        </div>

        <nav
          ref={navRef}
          // Leaving for another page closes the menus opened by hand here: the app keeps this page alive
          // in the background, and on coming back the menu should show where you are.
          onClick={(e) => {
            if ((e.target as HTMLElement).closest("a")) setNavRound((n) => n + 1);
          }}
          onScroll={(e) => {
            navScroll[scrollKey] = e.currentTarget.scrollTop;
          }}
          className="sidebar-scroll relative flex-1 overflow-y-auto py-4 pl-4 pr-2.5"
        >
          {navLoading && (
            <div className="space-y-2" aria-hidden="true">
              {Array.from({ length: 9 }, (_, i) => (
                <div key={i} className="h-[52px] animate-pulse rounded-xl bg-slate-50" />
              ))}
            </div>
          )}
          {!navLoading && nav.map((section, index) => (
            <div key={section.title ?? index} className="mb-5">
              {section.title && (
                <p className={`px-3 pb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-400 ${hideMini}`}>
                  {section.title}
                </p>
              )}
              {section.items.map((item) =>
                item.children ? (
                  <NavGroup
                    key={`${item.label}-${navRound}`}
                    item={item}
                    active={active}
                    mini={mini}
                    renderItem={(child) => renderItem(child, true)}
                  />
                ) : (
                  renderItem(item, false)
                ),
              )}
            </div>
          ))}
        </nav>

        <div
          className={`relative m-4 flex items-center gap-3 rounded-2xl bg-slate-50 p-3 ${
            mini ? "lg:justify-center lg:bg-transparent lg:p-0" : ""
          }`}
        >
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent text-sm font-bold text-white">
            {initials}
          </span>
          <div className={`min-w-0 flex-1 ${hideMini}`}>
            <p className="truncate text-sm font-semibold text-navy">{user?.name ?? "…"}</p>
            {user?.detail && <p className="truncate text-xs text-slate-500">{user.detail}</p>}
          </div>
          <button
            onClick={onLogout}
            className={`rounded-lg p-2 text-slate-400 hover:bg-slate-100 hover:text-rose-600 ${hideMini}`}
            aria-label={lock ? "Lock" : "Log out"}
            title={lock ? "Lock" : "Log out"}
          >
            <Icon
              name={lock ? "lock" : "logout"}
              className="h-[18px] w-[18px]"
            />
          </button>
        </div>
      </aside>

      <div className={`flex min-w-0 flex-1 flex-col transition-[padding] ${mini ? "lg:pl-[84px]" : "lg:pl-[270px]"}`}>
        {notice}
        <header className="sticky top-0 z-20 flex h-[72px] items-center gap-3 border-b border-slate-200/70 bg-white px-4 sm:px-8">
          <button
            onClick={() => setOpen(true)}
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"
            aria-label="Open menu"
          >
            <Icon name="menu" />
          </button>
          <button
            onClick={toggleMini}
            className="hidden rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-navy lg:block"
            aria-label={mini ? "Expand sidebar" : "Collapse sidebar"}
            title={mini ? "Expand sidebar" : "Collapse sidebar"}
          >
            <Icon name="menu" />
          </button>
          {search ?? (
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
          )}
          <div className="ml-auto flex items-center gap-2">
            {headerTools}
            <UserMenu
              user={user}
              initials={initials}
              onLogout={onLogout}
              lock={lock}
            />
          </div>
        </header>

        {compact ? (
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-slate-100 bg-sidebar px-4 py-2.5 sm:px-6">
            <div className="flex min-w-0 items-baseline gap-3">
              <h1 className="text-lg font-bold text-navy">{title}</h1>
              {subtitle && <p className="truncate text-sm text-muted">{subtitle}</p>}
            </div>
            {actions}
          </div>
        ) : (
          <div className={`relative border-b border-slate-100 bg-sidebar px-4 sm:px-8 ${slim ? "pb-24 pt-3" : "pb-28 pt-8"}`}>
            <div className="relative flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <p className="text-xs font-medium text-muted">{breadcrumb.join("  /  ")}</p>
                <h1 className={`font-bold text-navy ${slim ? "text-xl" : "mt-2 text-2xl sm:text-3xl"}`}>{title}</h1>
                {subtitle && <p className="mt-1.5 text-sm text-muted">{subtitle}</p>}
              </div>
              {actions}
            </div>
          </div>
        )}

        <main
          className={
            compact
              ? "relative flex-1 p-4 sm:px-6 lg:min-h-0 lg:overflow-y-auto print:!overflow-visible"
              : "relative -mt-20 flex-1 px-4 pb-8 sm:px-8"
          }
        >
          {children}
        </main>

        {!compact && (
          <footer className="flex items-center justify-between px-8 py-5 text-xs text-slate-400">
            <span>OpalPOS</span>
            <span>Point of sale for smoke &amp; vape shops</span>
          </footer>
        )}
      </div>
    </div>
  );
}

function UserMenu({
  user,
  initials,
  onLogout,
  lock,
}: {
  user: { name: string; detail?: string; accountHref?: string } | null;
  initials: string;
  onLogout: () => void;
  /** A register opened with a PIN: nobody logs out there, it locks and waits for the next PIN. */
  lock?: boolean;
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
        <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent text-sm font-bold text-white">
          {initials}
        </span>
        <span className="hidden text-left sm:block">
          <span className="block text-sm font-semibold text-slate-800">{user?.name ?? "…"}</span>
          {user?.detail && <span className="block text-xs text-slate-500">{user.detail}</span>}
        </span>
        <Icon name="chevronDown" className="h-4 w-4 text-slate-400" />
      </button>
      {open && (
        <div className="absolute right-0 mt-2 w-64 rounded-2xl bg-popup p-2 shadow-2xl shadow-slate-900/15 ring-1 ring-slate-200">
          <div className="flex items-center gap-3 rounded-xl p-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-accent text-sm font-bold text-white">
              {initials}
            </span>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-slate-900">{user?.name}</p>
              {user?.detail && <p className="truncate text-xs text-slate-500">{user.detail}</p>}
            </div>
          </div>
          <div className="my-1 h-px bg-slate-100" />
          <ThemeSwitch />
          <div className="my-1 h-px bg-slate-100" />
          {user?.accountHref && (
            <Link
              href={user.accountHref}
              className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-slate-600 hover:bg-slate-50 hover:text-navy"
            >
              <Icon name="shield" className="h-[18px] w-[18px]" />
              Your account
            </Link>
          )}
          <button
            onClick={onLogout}
            className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-slate-600 hover:bg-rose-50 hover:text-rose-600"
          >
            <Icon
              name={lock ? "lock" : "logout"}
              className="h-[18px] w-[18px]"
            />
            {lock ? "Lock" : "Log out"}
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
      className={`min-w-0 scroll-mt-24 rounded-2xl bg-white shadow-[0_8px_30px_rgba(15,23,42,0.06)] ring-1 ring-slate-200/70 ${className}`}
    >
      {(title || toolbar) && (
        <div className="flex flex-col gap-3 border-b border-slate-100 px-6 py-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            {title && <h2 className="text-base font-bold text-navy">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>}
          </div>
          {toolbar}
        </div>
      )}
      <div className={flush ? "" : "p-6"}>{children}</div>
    </section>
  );
}

/** Blue for normal figures; green and red only where they mean good / bad. */
const tones = {
  blue: { tile: "bg-accent/10 text-accent", line: "var(--accent)" },
  green: { tile: "bg-teal/10 text-teal", line: "var(--ok)" },
  red: { tile: "bg-rose-50 text-rose-500", line: "var(--bad)" },
  amber: { tile: "bg-accent/10 text-accent", line: "var(--accent)" },
  violet: { tile: "bg-accent/10 text-accent", line: "var(--accent)" },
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
        <span className={`flex h-11 w-11 items-center justify-center rounded-xl ${t.tile}`}>
          <Icon name={icon} />
        </span>
        {series && series.length > 1 && <MiniLine series={series} color={t.line} />}
      </div>
      <p className="mt-5 text-3xl font-extrabold tracking-tight text-navy">{value ?? "–"}</p>
      <p className="mt-1 text-sm font-medium text-muted">{label}</p>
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
