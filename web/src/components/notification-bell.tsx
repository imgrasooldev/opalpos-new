"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Icon } from "@/components/icons";

type Notification = {
  id: string;
  kind: string;
  level: "info" | "warning";
  title: string;
  body: string | null;
  link: string | null;
  read_at: string | null;
  created_at: string;
};

type Inbox = { items: Notification[]; unread: number };

const POLL_MS = 60_000;

function ago(iso: string) {
  const time = new Date(
    /[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`,
  ).getTime();
  const minutes = Math.round((Date.now() - time) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days} d ago`;
  return new Date(time).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
}

/** Header bell. `base` is "/api/shop" or "/api/admin"; it checks for news every minute and on focus. */
export function NotificationBell({
  base,
}: {
  base: "/api/shop" | "/api/admin";
}) {
  const router = useRouter();
  const [inbox, setInbox] = useState<Inbox | null>(null);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  const fetchInbox = useCallback(async (): Promise<Inbox | null> => {
    try {
      const response = await fetch(`${base}/notifications`);
      return response.ok ? ((await response.json()) as Inbox) : null;
    } catch {
      return null;
    }
  }, [base]);

  useEffect(() => {
    let active = true;
    const load = () =>
      fetchInbox().then((data) => {
        if (active && data) setInbox(data);
      });
    load();
    const timer = window.setInterval(load, POLL_MS);
    window.addEventListener("focus", load);
    return () => {
      active = false;
      window.clearInterval(timer);
      window.removeEventListener("focus", load);
    };
  }, [fetchInbox]);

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

  async function markAll() {
    await fetch(`${base}/notifications/read-all`, { method: "POST" });
    const data = await fetchInbox();
    if (data) setInbox(data);
  }

  async function openItem(item: Notification) {
    if (!item.read_at) {
      setInbox((current) =>
        current
          ? {
              unread: Math.max(0, current.unread - 1),
              items: current.items.map((n) =>
                n.id === item.id
                  ? { ...n, read_at: new Date().toISOString() }
                  : n,
              ),
            }
          : current,
      );
      await fetch(`${base}/notifications/${item.id}/read`, { method: "POST" });
    }
    // Only pages of this app ("/..."), never another site ("//evil.com").
    if (item.link && /^\/(?![/\\])/.test(item.link)) {
      setOpen(false);
      router.push(item.link);
    }
  }

  const unread = inbox?.unread ?? 0;

  return (
    <div ref={box} className="relative">
      <button
        onClick={() => setOpen((value) => !value)}
        className="relative flex h-10 w-10 items-center justify-center rounded-xl text-slate-500 hover:bg-slate-100 hover:text-navy"
        aria-label={
          unread ? `Notifications, ${unread} unread` : "Notifications"
        }
        aria-expanded={open}
      >
        <Icon name="bell" className="h-5 w-5" />
        {unread > 0 && (
          <span className="absolute right-1.5 top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white ring-2 ring-white">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>

      {open && (
        <div className="dialog-in absolute right-0 top-12 z-50 w-[min(92vw,380px)] overflow-hidden rounded-2xl bg-white shadow-2xl ring-1 ring-slate-200">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <p className="text-sm font-bold text-navy">Notifications</p>
            {unread > 0 && (
              <button
                onClick={markAll}
                className="text-xs font-semibold text-accent hover:underline"
              >
                Mark all as read
              </button>
            )}
          </div>
          <ul className="max-h-[420px] divide-y divide-slate-100 overflow-y-auto">
            {!inbox && (
              <li className="px-5 py-8 text-center text-sm text-muted">
                Loading…
              </li>
            )}
            {inbox?.items.length === 0 && (
              <li className="flex flex-col items-center gap-2 px-5 py-10 text-center">
                <span className="flex h-10 w-10 items-center justify-center rounded-full bg-slate-100 text-slate-400">
                  <Icon name="bell" className="h-5 w-5" />
                </span>
                <p className="text-sm font-semibold text-navy">
                  You&apos;re all caught up
                </p>
                <p className="text-xs text-muted">New messages show up here.</p>
              </li>
            )}
            {inbox?.items.map((item) => (
              <li key={item.id}>
                <button
                  onClick={() => openItem(item)}
                  className={`flex w-full gap-3 px-5 py-4 text-left transition hover:bg-slate-50 ${
                    item.read_at ? "" : "bg-accent/[0.04]"
                  }`}
                >
                  <span
                    className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
                      item.level === "warning"
                        ? "bg-rose-50 text-rose-500"
                        : "bg-accent/10 text-accent"
                    }`}
                  >
                    <Icon
                      name={item.kind === "announcement" ? "sparkles" : "bell"}
                      className="h-4 w-4"
                    />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex items-start gap-2">
                      <span
                        className={`flex-1 text-sm text-navy ${item.read_at ? "font-medium" : "font-bold"}`}
                      >
                        {item.title}
                      </span>
                      {!item.read_at && (
                        <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-accent" />
                      )}
                    </span>
                    {item.body && (
                      <span className="mt-0.5 line-clamp-2 block text-xs text-muted">
                        {item.body}
                      </span>
                    )}
                    <span className="mt-1 block text-[11px] text-slate-400">
                      {ago(item.created_at)}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
