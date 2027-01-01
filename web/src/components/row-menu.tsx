"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { Icon, type IconName } from "@/components/icons";

export type RowAction = {
  label: string;
  icon: IconName;
  /** A page to open, or something to do here. */
  href?: string;
  onPick?: () => void;
  danger?: boolean;
  /** A line above it. */
  apart?: boolean;
};

/** "Actions" of one table row. The list is drawn on top of the page, so the table can't cut it off. */
export function RowMenu({
  label,
  actions,
}: {
  label: string;
  actions: RowAction[];
}) {
  const button = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<{ top: number; left: number } | null>(null);
  const open = at !== null;

  useEffect(() => {
    if (!open) return;
    list.current?.querySelector<HTMLElement>("[role=menuitem]")?.focus();
    const close = () => setAt(null);
    const onDown = (event: PointerEvent) => {
      const target = event.target as Node;
      if (!list.current?.contains(target) && !button.current?.contains(target))
        close();
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        close();
        button.current?.focus();
        return;
      }
      if (event.key === "Tab") return close();
      if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
      event.preventDefault();
      const items = [
        ...(list.current?.querySelectorAll<HTMLElement>("[role=menuitem]") ??
          []),
      ];
      const now = items.indexOf(document.activeElement as HTMLElement);
      const step = event.key === "ArrowDown" ? 1 : -1;
      items[(now + step + items.length) % items.length]?.focus();
    };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    window.addEventListener("scroll", close, true);
    window.addEventListener("resize", close);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("scroll", close, true);
      window.removeEventListener("resize", close);
    };
  }, [open]);

  function toggle() {
    if (open || !button.current) return setAt(null);
    const box = button.current.getBoundingClientRect();
    // Above the button when there is no room under it.
    const height = actions.length * 36 + 24;
    const below = box.bottom + 4;
    setAt({
      top:
        below + height > window.innerHeight
          ? Math.max(8, box.top - height - 4)
          : below,
      // Under the button's left edge, moved in where the screen ends (it is w-52).
      left: Math.max(
        8,
        Math.min(box.left, document.documentElement.clientWidth - 208 - 8),
      ),
    });
  }

  const item = (action: RowAction) =>
    `flex h-9 w-full items-center gap-2.5 rounded-lg px-3 text-left text-sm font-medium outline-none hover:bg-slate-100 focus:bg-slate-100 ${
      action.danger ? "text-rose-600" : "text-navy"
    }`;

  return (
    <>
      <button
        ref={button}
        type="button"
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={toggle}
        className={`inline-flex h-8 items-center gap-1 rounded-lg px-2.5 text-xs font-semibold ring-1 ${
          open
            ? "bg-active/60 text-on-active ring-accent"
            : "bg-white text-navy ring-slate-200 hover:bg-slate-50"
        }`}
      >
        Actions
        <Icon name="chevronDown" className="h-3.5 w-3.5" />
      </button>
      {at &&
        createPortal(
          <div
            ref={list}
            role="menu"
            aria-label={label}
            style={at}
            className="fade-in fixed z-[60] w-52 rounded-xl bg-white p-1.5 shadow-2xl ring-1 ring-slate-200"
          >
            {actions.map((action) => (
              <div
                key={action.label}
                className={
                  action.apart ? "mt-1 border-t border-slate-100 pt-1" : ""
                }
              >
                {action.href ? (
                  <Link
                    role="menuitem"
                    href={action.href}
                    // The list may still be here when they come back.
                    onClick={() => setAt(null)}
                    className={item(action)}
                  >
                    <Icon name={action.icon} className="h-4 w-4 opacity-70" />
                    {action.label}
                  </Link>
                ) : (
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setAt(null);
                      action.onPick?.();
                    }}
                    className={item(action)}
                  >
                    <Icon name={action.icon} className="h-4 w-4 opacity-70" />
                    {action.label}
                  </button>
                )}
              </div>
            ))}
          </div>,
          document.body,
        )}
    </>
  );
}
