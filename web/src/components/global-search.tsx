"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";

import { Icon, type IconName } from "@/components/icons";

/** A page found by its name or keywords (no server call). */
export type SearchPage = {
  label: string;
  href: string;
  words: string;
  /** Name of the page it sits on, for parts of a page and pages under another. */
  under?: string;
};

type Hit = {
  /** "page", or a kind the server sends (shop, person, item…) */
  kind: string;
  title: string;
  subtitle: string | null;
  link: string;
};

/** Group heading and icon per kind, in the order the groups show. */
export type SearchKinds = Record<string, [string, IconName]>;

/** Pages whose name or keywords hold every typed word, best first. */
function matchPages(pages: SearchPage[], q: string): Hit[] {
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  return pages
    .map((page) => {
      const name = page.label.toLowerCase();
      const text = `${name} ${page.words}`;
      if (!words.every((w) => text.includes(w))) return null;
      // Name first; then by keyword, a part of a page before the whole page.
      const score = name.startsWith(words[0])
        ? 0
        : name.includes(words[0])
          ? 1
          : page.under
            ? 2
            : 3;
      return { page, score };
    })
    .filter((m): m is { page: SearchPage; score: number } => m !== null)
    .sort((a, b) => a.score - b.score)
    .slice(0, 4)
    .map(({ page }) => ({
      kind: "page" as const,
      title: page.label,
      subtitle: page.under ?? null,
      link: page.href,
    }));
}

/** Sent while the search waits for a page part (#id) to appear; pages with tabs open its tab. */
export const SHOW_PART_EVENT = "opalpos:show-part";

/** Scrolls to a part of a page once it has loaded (pages fetch their data first). */
function scrollWhenShown(id: string) {
  let tries = 0;
  const timer = window.setInterval(() => {
    const element = document.getElementById(id);
    tries += 1;
    if (element || tries > 100) window.clearInterval(timer);
    if (element) element.scrollIntoView({ behavior: "smooth", block: "start" });
    else if (window.location.hash === `#${id}`) {
      window.dispatchEvent(new Event(SHOW_PART_EVENT));
    }
  }, 100);
}

/** Header search: pages at once, plus what `endpoint?q=` finds. Ctrl+K focuses it. */
export function GlobalSearch({
  pages,
  endpoint,
  kinds,
  placeholder,
  title,
}: {
  pages: SearchPage[];
  endpoint: string;
  kinds: SearchKinds;
  placeholder: string;
  title: string;
}) {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<Hit[] | null>(null);
  // The words those hits are for: older answers never show under newer words.
  const [hitsFor, setHitsFor] = useState("");
  const [open, setOpen] = useState(false);
  const [cursor, setCursor] = useState(0);

  useEffect(() => {
    function onKey(event: globalThis.KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        input.current?.focus();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      fetch(`${endpoint}?${new URLSearchParams({ q })}`, {
        signal: controller.signal,
      })
        .then((r) => (r.ok ? r.json() : { hits: [] }))
        .then((body: { hits: Hit[] }) => {
          setHits(body.hits);
          setHitsFor(q);
          setCursor(0);
        })
        .catch(() => {});
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, endpoint]);

  function change(value: string) {
    setQuery(value);
    setOpen(true);
    setCursor(0);
    if (value.trim().length < 2) setHits(null);
  }

  function go(hit: Hit) {
    setOpen(false);
    setQuery("");
    setHits(null);
    (document.activeElement as HTMLElement | null)?.blur();
    router.push(hit.link);
    const hash = hit.link.split("#")[1];
    if (hash) scrollWhenShown(hash);
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      setOpen(false);
      input.current?.blur();
    } else if (!found.length) {
      return;
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      setCursor((c) => (c + 1) % found.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setCursor((c) => (c - 1 + found.length) % found.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      go(found[Math.min(cursor, found.length - 1)]);
    }
  }

  const current = query.trim();
  const waiting = hitsFor !== current;
  // Pages answer at once, from the first letter; the server's hits join them.
  const found: Hit[] = [
    ...matchPages(pages, current),
    ...(current.length >= 2 && !waiting ? (hits ?? []) : []),
  ];
  const showList = open && (current.length >= 2 || found.length > 0);

  return (
    <div className="relative hidden md:block">
      <label className="flex h-11 w-80 items-center gap-2 rounded-xl bg-slate-100 px-3.5 text-sm text-slate-500 focus-within:bg-white focus-within:ring-2 focus-within:ring-accent/30">
        <Icon name="search" className="h-[18px] w-[18px] shrink-0" />
        <input
          ref={input}
          value={query}
          onChange={(e) => change(e.target.value)}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          onKeyDown={onKeyDown}
          placeholder={placeholder}
          title={title}
          aria-label="Search"
          className="min-w-0 flex-1 bg-transparent text-navy outline-none placeholder:text-slate-400"
        />
        <kbd className="rounded-md bg-white px-1.5 py-0.5 text-[10px] font-semibold text-slate-400 shadow-sm">
          Ctrl K
        </kbd>
      </label>
      {showList && (
        <div className="absolute left-0 top-12 z-50 max-h-[70vh] w-[28rem] overflow-y-auto rounded-xl bg-white p-2 shadow-[0_12px_40px_rgba(15,23,42,0.16)] ring-1 ring-slate-200">
          {found.length === 0 ? (
            <p className="px-3 py-6 text-center text-sm text-muted">
              {waiting || current.length < 2
                ? "Searching…"
                : `Nothing found for “${current}”.`}
            </p>
          ) : (
            ["page", ...Object.keys(kinds)].map((kind) => {
              const group = found.filter((h) => h.kind === kind);
              if (!group.length) return null;
              const meta: [string, IconName] | undefined =
                kind === "page" ? ["Pages", "layers"] : kinds[kind];
              if (!meta) return null;
              const [label, icon] = meta;
              return (
                <div key={kind} className="py-1">
                  <p className="px-3 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                    {label}
                  </p>
                  {group.map((hit) => {
                    const index = found.indexOf(hit);
                    return (
                      <button
                        key={`${hit.kind}-${hit.link}-${hit.title}`}
                        type="button"
                        onMouseDown={(e) => e.preventDefault()}
                        onMouseEnter={() => setCursor(index)}
                        onClick={() => go(hit)}
                        className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left ${
                          index === cursor ? "bg-accent/10" : ""
                        }`}
                      >
                        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500">
                          <Icon name={icon} className="h-4 w-4" />
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate text-sm font-semibold text-navy">
                            {hit.title}
                          </span>
                          {hit.subtitle && (
                            <span className="block truncate text-xs text-muted">
                              {hit.subtitle}
                            </span>
                          )}
                        </span>
                      </button>
                    );
                  })}
                </div>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}
