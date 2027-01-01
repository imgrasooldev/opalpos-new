"use client";

import {
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";

import { Icon, type IconName } from "@/components/icons";

/** A card to pick several things from a long list: search, tick, and only the picked ones stay in view. */
export function PickCard({
  icon,
  title,
  note,
  items,
  picked,
  onChange,
  placeholder,
  empty,
}: {
  icon: IconName;
  title: string;
  note: string;
  items: [id: string, name: string][];
  picked: string[];
  onChange: (ids: string[]) => void;
  placeholder: string;
  /** Shown when there is nothing to pick from. */
  empty: ReactNode;
}) {
  const listId = useId();
  const box = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [at, setAt] = useState(0);
  const chosen = items.filter(([id]) => picked.includes(id));
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  const found = items.filter(([, name]) =>
    words.every((w) => name.toLowerCase().includes(w)),
  );

  // The whole list in view, also when the card is at the bottom of the screen.
  useEffect(() => {
    if (open)
      list.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [open]);

  function toggle(id: string) {
    onChange(
      picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id],
    );
  }

  function close() {
    setOpen(false);
    setText("");
    setAt(0);
  }

  function move(to: number) {
    const next = Math.max(0, Math.min(found.length - 1, to));
    setAt(next);
    document
      .getElementById(`${listId}-${next}`)
      ?.scrollIntoView({ block: "nearest" });
  }

  function onKey(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      if (!open) return;
      event.stopPropagation();
      close();
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (!open) setOpen(true);
      else if (found[at]) toggle(found[at][0]);
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!open) setOpen(true);
      else move(at + (event.key === "ArrowDown" ? 1 : -1));
    }
  }

  return (
    <section className="min-w-0 rounded-2xl bg-slate-50/60 p-4 ring-1 ring-slate-200">
      <h3 className="flex items-center gap-2 text-sm font-bold text-navy">
        <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-accent/10 text-accent">
          <Icon name={icon} className="h-4 w-4" />
        </span>
        {title}
        {chosen.length > 0 && (
          <span className="rounded-full bg-accent px-1.5 py-1 text-[11px] font-bold leading-none text-white">
            {chosen.length}
          </span>
        )}
      </h3>
      <p className="mt-2 text-xs text-muted">{note}</p>

      {items.length === 0 ? (
        <p className="mt-3 text-xs text-muted">{empty}</p>
      ) : (
        <>
          <div
            ref={box}
            className="relative mt-3"
            onBlur={(e) => {
              if (!box.current?.contains(e.relatedTarget)) close();
            }}
          >
            <Icon
              name="search"
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
            />
            <input
              role="combobox"
              aria-expanded={open}
              aria-controls={listId}
              aria-activedescendant={
                open && found[at] ? `${listId}-${at}` : undefined
              }
              aria-label={title}
              autoComplete="off"
              value={text}
              placeholder={placeholder}
              onClick={() => setOpen(true)}
              onChange={(e) => {
                setText(e.target.value);
                setAt(0);
                setOpen(true);
              }}
              onKeyDown={onKey}
              className="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm text-navy outline-none transition hover:border-slate-300 focus:border-accent focus:ring-4 focus:ring-accent/10"
            />
            {open && (
              <div
                ref={list}
                id={listId}
                role="listbox"
                aria-multiselectable="true"
                aria-label={title}
                // Keep the typing place while clicking or scrolling the list.
                onMouseDown={(e) => e.preventDefault()}
                className="fade-in absolute inset-x-0 top-full z-30 mt-1 max-h-60 scroll-mb-24 overflow-y-auto rounded-xl bg-white p-1.5 shadow-2xl ring-1 ring-slate-200"
              >
                {found.length === 0 && (
                  <p className="px-3 py-4 text-center text-xs text-muted">
                    Nothing matches “{text}”.
                  </p>
                )}
                {found.map(([id, name], i) => {
                  const on = picked.includes(id);
                  return (
                    <div
                      key={id}
                      id={`${listId}-${i}`}
                      role="option"
                      aria-selected={on}
                      onClick={() => toggle(id)}
                      onMouseMove={() => setAt(i)}
                      className={`flex cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-navy ${
                        i === at ? "bg-slate-100" : ""
                      } ${on ? "font-semibold" : ""}`}
                    >
                      <span
                        className={`grid h-4 w-4 shrink-0 place-items-center rounded border ${
                          on
                            ? "border-accent bg-accent text-white"
                            : "border-slate-300"
                        }`}
                      >
                        {on && <Icon name="check" className="h-3 w-3" />}
                      </span>
                      {name}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
          {chosen.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {chosen.map(([id, name]) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => toggle(id)}
                  aria-label={`Remove ${name}`}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-accent/10 px-2.5 py-1.5 text-xs font-semibold text-accent hover:bg-accent/20"
                >
                  {name}
                  <span aria-hidden="true" className="opacity-60">
                    ×
                  </span>
                </button>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  );
}
