"use client";

import { useState, type FormEvent } from "react";

/** Shared by the shop's Help & support pages and the admin tickets inbox. */

export type TicketStatus = "open" | "waiting" | "closed";
export type TicketCategory = "question" | "problem" | "billing" | "feature";
export type TicketPriority = "low" | "normal" | "high" | "urgent";

export type TicketMessage = {
  id: string;
  author_type: "shop" | "admin";
  author_name: string;
  body: string;
  internal: boolean;
  created_at: string;
};

export type TicketRow = {
  id: string;
  number: number;
  subject: string;
  category: TicketCategory;
  priority: TicketPriority;
  status: TicketStatus;
  created_at: string;
  last_message_at: string;
  closed_at: string | null;
  messages: number;
  business_id: string | null;
  business_name: string | null;
  assigned_admin_id: string | null;
  assigned_admin_name: string | null;
  created_by_name: string | null;
};

export type TicketDetail = TicketRow & { thread: TicketMessage[] };

export const CATEGORY_LABELS: Record<TicketCategory, string> = {
  question: "Question",
  problem: "Something's not working",
  billing: "Billing & plan",
  feature: "Feature idea",
};

export const PRIORITY_LABELS: Record<TicketPriority, string> = {
  low: "Low",
  normal: "Normal",
  high: "High",
  urgent: "Urgent",
};

function parse(iso: string) {
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
}

export function when(iso: string) {
  const date = parse(iso);
  const minutes = Math.round((Date.now() - date.getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return date.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

/** For the shop: "open" means the OpalPOS team owes an answer; for admins it means "needs reply". */
export function StatusBadge({
  status,
  side,
}: {
  status: TicketStatus;
  side: "shop" | "admin";
}) {
  const label =
    status === "closed"
      ? "Closed"
      : status === "open"
        ? side === "shop"
          ? "Waiting for OpalPOS"
          : "Needs reply"
        : side === "shop"
          ? "Answered"
          : "Waiting for shop";
  const tone =
    status === "closed"
      ? "bg-slate-100 text-muted"
      : (status === "open") === (side === "admin")
        ? "bg-accent/10 text-accent"
        : "bg-teal/10 text-teal";
  return (
    <span
      className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${tone}`}
    >
      {label}
    </span>
  );
}

export function Thread({
  messages,
  side,
}: {
  messages: TicketMessage[];
  side: "shop" | "admin";
}) {
  return (
    <ol className="space-y-4">
      {messages.map((message) => {
        const mine = message.author_type === side;
        return (
          <li
            key={message.id}
            className={`flex ${mine ? "justify-end" : "justify-start"}`}
          >
            <div
              className={`max-w-[85%] sm:max-w-[75%] ${mine ? "items-end" : ""}`}
            >
              <p
                className={`mb-1 text-xs text-muted ${mine ? "text-right" : ""}`}
              >
                <span className="font-semibold text-navy">
                  {message.author_type === "admin" && side === "shop"
                    ? `${message.author_name} · OpalPOS`
                    : message.author_name}
                </span>{" "}
                · {when(message.created_at)}
                {message.internal && (
                  <span className="ml-1 font-semibold text-amber-600">
                    · Internal note
                  </span>
                )}
              </p>
              <div
                className={`whitespace-pre-line rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                  message.internal
                    ? "bg-amber-50 text-navy ring-1 ring-amber-200"
                    : mine
                      ? "rounded-tr-sm bg-accent text-white"
                      : "rounded-tl-sm bg-slate-100 text-navy"
                }`}
              >
                {message.body}
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/** Reply box. Returns an error message from onSend to keep the text. */
export function ReplyBox({
  onSend,
  placeholder,
  allowInternal = false,
  closed = false,
}: {
  onSend: (body: string, internal: boolean) => Promise<string | null>;
  placeholder: string;
  allowInternal?: boolean;
  closed?: boolean;
}) {
  const [body, setBody] = useState("");
  const [internal, setInternal] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!body.trim()) return;
    setBusy(true);
    setError(null);
    const failed = await onSend(body.trim(), internal);
    setBusy(false);
    if (failed) {
      setError(failed);
      return;
    }
    setBody("");
    setInternal(false);
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      {error && (
        <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
          {error}
        </p>
      )}
      {closed && (
        <p className="text-xs text-muted">
          This ticket is closed. Writing here opens it again.
        </p>
      )}
      <textarea
        value={body}
        onChange={(e) => setBody(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.ctrlKey || e.metaKey))
            e.currentTarget.form?.requestSubmit();
        }}
        rows={4}
        maxLength={5000}
        placeholder={placeholder}
        className={`w-full rounded-xl border px-3 py-2.5 text-sm text-navy outline-none focus:ring-4 ${
          internal
            ? "border-amber-300 bg-amber-50/50 focus:border-amber-400 focus:ring-amber-100"
            : "border-slate-200 focus:border-accent focus:ring-accent/10"
        }`}
      />
      <div className="flex flex-wrap items-center justify-between gap-3">
        {allowInternal ? (
          <label className="flex items-center gap-2 text-sm text-navy">
            <input
              type="checkbox"
              checked={internal}
              onChange={(e) => setInternal(e.target.checked)}
              className="accent-accent"
            />
            Internal note (the shop doesn&apos;t see it)
          </label>
        ) : (
          <span className="text-xs text-slate-400">Ctrl + Enter to send</span>
        )}
        <button
          type="submit"
          disabled={busy || !body.trim()}
          className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
        >
          {busy ? "Sending…" : internal ? "Add note" : "Send"}
        </button>
      </div>
    </form>
  );
}
