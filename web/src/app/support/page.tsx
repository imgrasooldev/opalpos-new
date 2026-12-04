"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { ShopShell, useShop } from "@/components/shop-shell";
import {
  CATEGORY_LABELS,
  StatusBadge,
  when,
  type TicketCategory,
  type TicketDetail,
  type TicketRow,
} from "@/components/ticket-thread";

export default function SupportPage() {
  const shop = useShop();
  const { request } = shop;
  const router = useRouter();
  const [tickets, setTickets] = useState<TicketRow[] | null>(null);
  const [writing, setWriting] = useState(false);

  useEffect(() => {
    let active = true;
    request<TicketRow[]>("GET", "support/tickets").then(
      ({ data }) => active && setTickets(data ?? []),
    );
    return () => {
      active = false;
    };
  }, [request]);

  return (
    <ShopShell
      shop={shop}
      active="/support"
      title="Help & support"
      subtitle="Ask the OpalPOS team anything. We answer here and in your bell."
      breadcrumb={["Business", "Help & support"]}
      actions={
        <button
          onClick={() => setWriting(true)}
          className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
        >
          <Icon name="plus" className="h-4 w-4" />
          New ticket
        </button>
      }
    >
      <Card
        title="Your tickets"
        subtitle={tickets ? `${tickets.length} in total` : undefined}
        flush
      >
        <ul className="divide-y divide-slate-100">
          {!tickets &&
            [0, 1].map((i) => (
              <li key={i} className="px-6 py-4">
                <div className="h-12 animate-pulse rounded-lg bg-slate-100" />
              </li>
            ))}
          {tickets?.length === 0 && (
            <li className="flex flex-col items-center gap-3 px-6 py-14 text-center">
              <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-accent/10 text-accent">
                <Icon name="mail" className="h-6 w-6" />
              </span>
              <p className="font-semibold text-navy">No tickets yet</p>
              <p className="max-w-sm text-sm text-muted">
                Stuck on something, or have an idea? Open a ticket and the
                OpalPOS team will reply.
              </p>
              <button
                onClick={() => setWriting(true)}
                className="mt-1 rounded-xl px-4 py-2 text-sm font-semibold text-accent ring-1 ring-accent/30 hover:bg-accent/5"
              >
                Open a ticket
              </button>
            </li>
          )}
          {tickets?.map((t) => (
            <li key={t.id}>
              <Link
                href={`/support/${t.id}`}
                className="flex flex-wrap items-center gap-4 px-6 py-4 hover:bg-slate-50"
              >
                <span className="w-14 shrink-0 font-mono text-xs text-muted">
                  #{t.number}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-semibold text-navy">
                    {t.subject}
                  </span>
                  <span className="mt-0.5 block text-xs text-muted">
                    {CATEGORY_LABELS[t.category]} · {t.messages} message
                    {t.messages === 1 ? "" : "s"} · last{" "}
                    {when(t.last_message_at)}
                  </span>
                </span>
                <StatusBadge status={t.status} side="shop" />
              </Link>
            </li>
          ))}
        </ul>
      </Card>

      {writing && (
        <NewTicketDialog
          onClose={() => setWriting(false)}
          onSend={async (body) => {
            const { data, error } = await request<TicketDetail>(
              "POST",
              "support/tickets",
              body,
            );
            if (data) router.push(`/support/${data.id}`);
            return error;
          }}
        />
      )}
    </ShopShell>
  );
}

function NewTicketDialog({
  onClose,
  onSend,
}: {
  onClose: () => void;
  onSend: (body: Record<string, string>) => Promise<string | null>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    const failed = await onSend({
      subject: String(form.get("subject")).trim(),
      category: String(form.get("category")),
      body: String(form.get("body")).trim(),
    });
    setBusy(false);
    if (failed) setError(failed);
  }

  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
    >
      <div
        className="absolute inset-0 bg-navy/40 backdrop-blur-sm"
        onClick={onClose}
      />
      <form
        onSubmit={submit}
        className="dialog-in relative w-full max-w-lg space-y-4 rounded-2xl bg-white p-6 shadow-2xl"
      >
        <h2 className="text-lg font-bold text-navy">New ticket</h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <label className="block">
          <span className="text-xs font-semibold text-muted">
            What is it about?
          </span>
          <select
            name="category"
            defaultValue="question"
            className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
          >
            {(Object.keys(CATEGORY_LABELS) as TicketCategory[]).map((c) => (
              <option key={c} value={c}>
                {CATEGORY_LABELS[c]}
              </option>
            ))}
          </select>
        </label>
        <TextInput
          label="Subject"
          name="subject"
          required
          minLength={3}
          maxLength={150}
          autoFocus
          placeholder="e.g. Barcode scanner not reading"
        />
        <label className="block">
          <span className="text-xs font-semibold text-muted">Tell us more</span>
          <textarea
            name="body"
            required
            minLength={3}
            maxLength={5000}
            rows={6}
            placeholder="What happened, and what did you expect? Steps help us fix it faster."
            className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
          />
        </label>
        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>Send ticket</SaveButton>
        </div>
      </form>
    </div>
  );
}
