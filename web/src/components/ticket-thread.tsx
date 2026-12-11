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
  /** Admin side only: when an open ticket should be answered, and whether that time has passed. */
  reply_due_at?: string | null;
  overdue?: boolean;
};

export type ReadyReply = { id: string; title: string; body: string };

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

function span(ms: number) {
  const minutes = Math.max(1, Math.round(Math.abs(ms) / 60000));
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.round(minutes / 60);
  return hours < 48 ? `${hours} h` : `${Math.round(hours / 24)} days`;
}

function msUntil(iso: string) {
  return parse(iso).getTime() - Date.now();
}

/** Admin: "Reply in 3 h" or "Late by 6 h" for a ticket that needs an answer. */
export function ReplyDue({ ticket }: { ticket: TicketRow }) {
  if (!ticket.reply_due_at) return null;
  const left = msUntil(ticket.reply_due_at);
  const late = ticket.overdue || left < 0;
  return (
    <span
      className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-semibold ${
        late
          ? "bg-rose-50 text-rose-600"
          : left < 2 * 3600_000
            ? "bg-amber-50 text-amber-700"
            : "bg-slate-100 text-muted"
      }`}
      title={`Answer due ${parse(ticket.reply_due_at).toLocaleString("en-US")}`}
    >
      {late ? `Late by ${span(left)}` : `Reply in ${span(left)}`}
    </span>
  );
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
  readyReplies,
  fill = (text) => text,
}: {
  onSend: (body: string, internal: boolean) => Promise<string | null>;
  placeholder: string;
  allowInternal?: boolean;
  closed?: boolean;
  /** Admin: ready answers to drop into the box. */
  readyReplies?: ReadyReply[];
  /** Fills {name}, {shop} and {me} in a ready answer. */
  fill?: (text: string) => string;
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
      {readyReplies && readyReplies.length > 0 && (
        <select
          value=""
          onChange={(e) => {
            const picked = readyReplies.find((r) => r.id === e.target.value);
            if (!picked) return;
            const text = fill(picked.body);
            setBody((current) =>
              current.trim() ? `${current.trimEnd()}\n\n${text}` : text,
            );
          }}
          aria-label="Ready reply"
          className="h-9 rounded-lg border border-slate-200 bg-white px-2.5 text-sm text-navy outline-none focus:border-accent"
        >
          <option value="">Insert a ready reply…</option>
          {readyReplies.map((r) => (
            <option key={r.id} value={r.id}>
              {r.title}
            </option>
          ))}
        </select>
      )}
      <textarea
        value={body}
        onChange={(e) => setBody(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.ctrlKey || e.metaKey))
            e.currentTarget.form?.requestSubmit();
        }}
        rows={4}
        required
        aria-label="Reply"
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
