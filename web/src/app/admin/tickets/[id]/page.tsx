"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import {
  CATEGORY_LABELS,
  PRIORITY_LABELS,
  ReplyBox,
  ReplyDue,
  StatusBadge,
  Thread,
  when,
  type ReadyReply,
  type TicketDetail,
  type TicketPriority,
} from "@/components/ticket-thread";

import { AdminShell, sendAdmin, useAdmin } from "../../admin-kit";

type Assignee = { id: string; name: string; role: string };

export default function AdminTicketPage() {
  return (
    <Suspense>
      <AdminTicketView />
    </Suspense>
  );
}

function AdminTicketView() {
  const { id } = useParams<{ id: string }>();
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [ticket, setTicket] = useState<TicketDetail | null>(null);
  const [missing, setMissing] = useState(false);
  const [people, setPeople] = useState<Assignee[]>([]);
  const [readyReplies, setReadyReplies] = useState<ReadyReply[]>([]);

  useEffect(() => {
    let active = true;
    const load = () =>
      getJson<TicketDetail>(`tickets/${id}`).then((data) => {
        if (!active) return;
        setTicket(data);
        setMissing(data === null);
      });
    load();
    getJson<Assignee[]>("tickets/assignees").then(
      (list) => active && setPeople(list ?? []),
    );
    getJson<{ items: ReadyReply[] }>("tickets/replies?page_size=100").then(
      (list) => active && setReadyReplies(list?.items ?? []),
    );
    const timer = window.setInterval(load, 30_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [getJson, id]);

  async function update(body: Record<string, unknown>, message: string) {
    const { data, error } = await sendAdmin<TicketDetail>(
      "PATCH",
      `tickets/${id}`,
      body,
    );
    if (error || !data) {
      feedback.toast(error ?? "Could not save.", "error");
      return;
    }
    setTicket(data);
    feedback.toast(message);
  }

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/tickets"
      title={ticket ? ticket.subject : missing ? "Ticket not found" : "Ticket"}
      subtitle={
        ticket
          ? `#${ticket.number} · ${CATEGORY_LABELS[ticket.category]} · opened ${when(ticket.created_at)}`
          : undefined
      }
      breadcrumb={[
        "Admin",
        "Support tickets",
        ticket ? `#${ticket.number}` : "…",
      ]}
    >
      {missing ? (
        <Card>
          <div className="py-10 text-center">
            <p className="font-semibold text-navy">
              This ticket does not exist.
            </p>
            <Link
              href="/admin/tickets"
              className="mt-3 inline-block text-sm font-semibold text-accent"
            >
              Back to tickets
            </Link>
          </div>
        </Card>
      ) : !ticket ? (
        <div className="h-72 animate-pulse rounded-2xl bg-white ring-1 ring-slate-200/70" />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card
            title="Conversation"
            toolbar={
              <span className="flex items-center gap-2">
                <ReplyDue ticket={ticket} />
                <StatusBadge status={ticket.status} side="admin" />
              </span>
            }
            className="lg:col-span-2"
          >
            <Thread messages={ticket.thread} side="admin" />
            <div className="mt-6 border-t border-slate-100 pt-5">
              <ReplyBox
                allowInternal
                closed={ticket.status === "closed"}
                readyReplies={readyReplies}
                fill={(text) =>
                  text
                    .replaceAll(
                      "{name}",
                      ticket.created_by_name?.split(" ")[0] ?? "there",
                    )
                    .replaceAll("{shop}", ticket.business_name ?? "your shop")
                    .replaceAll("{me}", admin?.name.split(" ")[0] ?? "OpalPOS")
                }
                placeholder={`Reply to ${ticket.created_by_name ?? "the shop"}…`}
                onSend={async (body, internal) => {
                  const { data, error } = await sendAdmin<TicketDetail>(
                    "POST",
                    `tickets/${id}/messages`,
                    {
                      body,
                      internal,
                    },
                  );
                  if (data) {
                    setTicket(data);
                    feedback.toast(
                      internal
                        ? "Note added"
                        : "Reply sent. The shop has been told.",
                    );
                  }
                  return error;
                }}
              />
            </div>
          </Card>

          <div className="space-y-6">
            <Card title="Ticket">
              <div className="space-y-4">
                <Field label="Status">
                  <select
                    value={ticket.status}
                    onChange={(e) =>
                      update(
                        { status: e.target.value },
                        e.target.value === "closed"
                          ? "Ticket closed"
                          : "Status changed",
                      )
                    }
                    className={SELECT}
                  >
                    <option value="open">Needs reply</option>
                    <option value="waiting">Waiting for shop</option>
                    <option value="closed">Closed</option>
                  </select>
                </Field>
                <Field label="Priority">
                  <select
                    value={ticket.priority}
                    onChange={(e) =>
                      update({ priority: e.target.value }, "Priority changed")
                    }
                    className={SELECT}
                  >
                    {(Object.keys(PRIORITY_LABELS) as TicketPriority[]).map(
                      (p) => (
                        <option key={p} value={p}>
                          {PRIORITY_LABELS[p]}
                        </option>
                      ),
                    )}
                  </select>
                </Field>
                <Field label="Assigned to">
                  <select
                    value={ticket.assigned_admin_id ?? ""}
                    onChange={(e) =>
                      update(
                        { assigned_admin_id: e.target.value || null },
                        e.target.value ? "Assigned" : "Unassigned",
                      )
                    }
                    className={SELECT}
                  >
                    <option value="">Nobody</option>
                    {people.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                        {p.id === admin?.id ? " (you)" : ""}
                      </option>
                    ))}
                  </select>
                </Field>
              </div>
            </Card>

            <Card title="Shop">
              {ticket.business_id && (
                <Link
                  href={`/admin/businesses/${ticket.business_id}`}
                  className="text-base font-bold text-navy hover:text-accent"
                >
                  {ticket.business_name}
                </Link>
              )}
              <dl className="mt-3 space-y-2 text-sm">
                <Row label="Opened by" value={ticket.created_by_name ?? "—"} />
                <Row label="Topic" value={CATEGORY_LABELS[ticket.category]} />
                <Row
                  label="Last message"
                  value={when(ticket.last_message_at)}
                />
                {ticket.closed_at && (
                  <Row label="Closed" value={when(ticket.closed_at)} />
                )}
              </dl>
            </Card>
          </div>
        </div>
      )}
    </AdminShell>
  );
}

const SELECT =
  "mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block">
      <span className="text-xs font-semibold text-muted">{label}</span>
      {children}
    </label>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-3">
      <dt className="text-muted">{label}</dt>
      <dd className="text-right font-medium text-navy">{value}</dd>
    </div>
  );
}
