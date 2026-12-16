"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { Icon } from "@/components/icons";

type Entry = {
  id: string;
  title: string;
  body: string;
  tag: "new" | "improved" | "fixed";
  link: string | null;
  published_at: string;
};
type WhatsNew = { items: Entry[]; unread: number };

const TAGS: Record<Entry["tag"], [string, string]> = {
  new: ["New", "bg-accent/10 text-accent"],
  improved: ["Improved", "bg-teal/10 text-teal"],
  fixed: ["Fixed", "bg-slate-100 text-slate-600"],
};

const day = (iso: string) =>
  new Date(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });

/** Header button: OpalPOS release notes, with a dot until the user opens them. */
export function WhatsNewButton() {
  const [data, setData] = useState<WhatsNew | null>(null);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    try {
      const response = await fetch("/api/shop/whats-new");
      if (response.ok) setData((await response.json()) as WhatsNew);
    } catch {
      // offline: try again later
    }
  }, []);

  useEffect(() => {
    let active = true;
    fetch("/api/shop/whats-new")
      .then((r) => (r.ok ? r.json() : null))
      .then((json) => active && json && setData(json as WhatsNew))
      .catch(() => null);
    const timer = window.setInterval(load, 15 * 60_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [load]);

  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent) => {
      if (box.current && !box.current.contains(event.target as Node))
        setOpen(false);
    };
    const onKey = (event: KeyboardEvent) =>
      event.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  function toggle() {
    const next = !open;
    setOpen(next);
    if (next && data && data.unread > 0) {
      setData({ ...data, unread: 0 });
      fetch("/api/shop/whats-new/seen", { method: "POST" }).catch(() => null);
    }
  }

  if (!data || data.items.length === 0) return null;
  return (
    <div ref={box} className="relative">
      <button
        type="button"
        onClick={toggle}
        className="relative flex h-10 w-10 items-center justify-center rounded-xl text-slate-500 hover:bg-slate-100 hover:text-navy"
        aria-label={data.unread ? "What's new (new updates)" : "What's new"}
        aria-expanded={open}
        title="What's new"
      >
        <Icon name="sparkles" className="h-5 w-5" />
        {data.unread > 0 && (
          <span className="absolute right-2 top-2 h-2.5 w-2.5 rounded-full bg-accent ring-2 ring-white" />
        )}
      </button>
      {open && (
        <div className="dialog-in absolute right-0 top-12 z-50 w-[min(92vw,400px)] overflow-hidden rounded-2xl bg-white shadow-2xl ring-1 ring-slate-200">
          <div className="border-b border-slate-100 px-5 py-4">
            <p className="text-sm font-bold text-navy">What&apos;s new</p>
            <p className="text-xs text-muted">The latest updates to OpalPOS.</p>
          </div>
          <ul className="max-h-[460px] divide-y divide-slate-100 overflow-y-auto">
            {data.items.map((entry) => (
              <li key={entry.id} className="px-5 py-4">
                <div className="flex items-center gap-2">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${TAGS[entry.tag][1]}`}
                  >
                    {TAGS[entry.tag][0]}
                  </span>
                  <span className="text-[11px] text-slate-400">
                    {day(entry.published_at)}
                  </span>
                </div>
                <p className="mt-1.5 text-sm font-semibold text-navy">
                  {entry.title}
                </p>
                <p className="mt-1 whitespace-pre-line text-sm text-muted">
                  {entry.body}
                </p>
                {entry.link &&
                  (entry.link.startsWith("/") ? (
                    <Link
                      href={entry.link}
                      onClick={() => setOpen(false)}
                      className="mt-2 inline-block text-sm font-semibold text-accent hover:underline"
                    >
                      Take a look
                    </Link>
                  ) : (
                    <a
                      href={entry.link}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-2 inline-block text-sm font-semibold text-accent hover:underline"
                    >
                      Learn more
                    </a>
                  ))}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
