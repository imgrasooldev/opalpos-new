"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { ShopShell, useShop } from "@/components/shop-shell";
import {
  CATEGORY_LABELS,
  ReplyBox,
  StatusBadge,
  Thread,
  when,
  type TicketDetail,
} from "@/components/ticket-thread";

export default function TicketPage() {
  return (
    <Suspense>
      <TicketView />
    </Suspense>
  );
}

function TicketView() {
  const { id } = useParams<{ id: string }>();
  const shop = useShop();
  const { request } = shop;
  const feedback = useFeedback();
  const [ticket, setTicket] = useState<TicketDetail | null>(null);
  const [missing, setMissing] = useState(false);

  useEffect(() => {
    let active = true;
    const load = () =>
      request<TicketDetail>("GET", `support/tickets/${id}`).then(({ data }) => {
        if (!active) return;
        setTicket(data);
        setMissing(data === null);
      });
    load();
    // Pick up answers while the page is open.
    const timer = window.setInterval(load, 30_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [request, id]);

  async function close() {
    const ok = await feedback.confirm({
      title: "Close this ticket?",
      message:
        "Do this when your problem is solved. You can write again any time to open it.",
      confirmLabel: "Close ticket",
    });
    if (!ok) return;
    const { data, error } = await request<TicketDetail>(
      "POST",
      `support/tickets/${id}/close`,
    );
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    setTicket(data);
    feedback.toast("Ticket closed");
  }

  return (
    <ShopShell
      shop={shop}
      active="/support"
      title={ticket ? ticket.subject : missing ? "Ticket not found" : "Ticket"}
      subtitle={
        ticket
          ? `#${ticket.number} · ${CATEGORY_LABELS[ticket.category]} · opened ${when(ticket.created_at)}`
          : undefined
      }
      breadcrumb={[
        "Business",
        "Help & support",
        ticket ? `#${ticket.number}` : "…",
      ]}
      actions={
        ticket &&
        ticket.status !== "closed" && (
          <button
            onClick={close}
            className="rounded-xl bg-white px-4 py-2.5 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Close ticket
          </button>
        )
      }
    >
      {missing ? (
        <Card>
          <div className="py-10 text-center">
            <p className="font-semibold text-navy">
              This ticket does not exist.
            </p>
            <Link
              href="/support"
              className="mt-3 inline-block text-sm font-semibold text-accent"
            >
              Back to Help &amp; support
            </Link>
          </div>
        </Card>
      ) : !ticket ? (
        <div className="h-72 animate-pulse rounded-2xl bg-white ring-1 ring-slate-200/70" />
      ) : (
        <Card
          title="Conversation"
          toolbar={<StatusBadge status={ticket.status} side="shop" />}
          className="mx-auto max-w-3xl"
        >
          <Thread messages={ticket.thread} side="shop" />
          <div className="mt-6 border-t border-slate-100 pt-5">
            <ReplyBox
              closed={ticket.status === "closed"}
              placeholder="Write a reply…"
              onSend={async (body) => {
                const { data, error } = await request<TicketDetail>(
                  "POST",
                  `support/tickets/${id}/messages`,
                  { body },
                );
                if (data) setTicket(data);
                return error;
              }}
            />
          </div>
        </Card>
      )}
    </ShopShell>
  );
}
