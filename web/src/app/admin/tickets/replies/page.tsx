"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { TextInput } from "@/components/form-bits";

import {
  AdminShell,
  canManageShops,
  sendAdmin,
  timeAgo,
  useAdmin,
} from "../../admin-kit";

type Reply = {
  id: string;
  title: string;
  body: string;
  updated_by: string | null;
  updated_at: string;
};

export default function ReadyRepliesPage() {
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [replies, setReplies] = useState<Reply[] | null>(null);
  const [editing, setEditing] = useState<Reply | "new" | null>(null);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const canEdit = canManageShops(admin);

  useEffect(() => {
    let active = true;
    getJson<Reply[]>("tickets/replies").then((list) => {
      if (active) setReplies(list ?? []);
    });
    return () => {
      active = false;
    };
  }, [getJson, version]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = {
      title: String(form.get("title")),
      body: String(form.get("body")),
    };
    setBusy(true);
    const { error } =
      editing === "new"
        ? await sendAdmin("POST", "tickets/replies", body)
        : await sendAdmin("PATCH", `tickets/replies/${editing?.id}`, body);
    setBusy(false);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast("Ready reply saved");
    setEditing(null);
    setVersion((v) => v + 1);
  }

  async function remove(reply: Reply) {
    const ok = await feedback.confirm({
      title: `Delete “${reply.title}”?`,
      message: "It is removed from the reply box for the whole team.",
      confirmLabel: "Delete",
      danger: true,
    });
    if (!ok) return;
    const { error } = await sendAdmin("DELETE", `tickets/replies/${reply.id}`);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast("Deleted");
    setVersion((v) => v + 1);
  }

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/tickets"
      title="Ready replies"
      subtitle="Answers the team uses often. Pick one in the reply box of any ticket."
      breadcrumb={["Admin", "Support tickets", "Ready replies"]}
      actions={
        canEdit && (
          <button
            type="button"
            onClick={() => setEditing("new")}
            className="inline-flex h-10 items-center rounded-xl bg-accent px-4 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            New ready reply
          </button>
        )
      }
    >
      <div className="grid gap-6 lg:grid-cols-3">
        <Card flush className="lg:col-span-2">
          <ul className="divide-y divide-slate-100">
            {!replies &&
              [0, 1, 2].map((i) => (
                <li key={i} className="px-6 py-4">
                  <div className="h-12 animate-pulse rounded-lg bg-slate-100" />
                </li>
              ))}
            {replies?.length === 0 && (
              <li className="px-6 py-12 text-center text-sm text-muted">
                No ready replies yet.
              </li>
            )}
            {replies?.map((reply) => (
              <li key={reply.id} className="flex gap-4 px-6 py-4">
                <div className="min-w-0 flex-1">
                  <p className="font-semibold text-navy">{reply.title}</p>
                  <p className="mt-1 line-clamp-3 whitespace-pre-line text-sm text-muted">
                    {reply.body}
                  </p>
                  <p className="mt-1.5 text-xs text-slate-400">
                    {reply.updated_by ?? "—"} · {timeAgo(reply.updated_at)}
                  </p>
                </div>
                {canEdit && (
                  <div className="flex shrink-0 items-start gap-3 text-sm font-semibold">
                    <button
                      type="button"
                      onClick={() => setEditing(reply)}
                      className="text-accent hover:underline"
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => remove(reply)}
                      className="text-rose-600 hover:underline"
                    >
                      Delete
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </Card>

        <div className="space-y-6">
          {editing && (
            <Card title={editing === "new" ? "New ready reply" : "Edit ready reply"}>
              <form
                key={editing === "new" ? "new" : editing.id}
                onSubmit={save}
                className="space-y-4"
              >
                <TextInput
                  label="Name"
                  name="title"
                  required
                  minLength={2}
                  maxLength={80}
                  defaultValue={editing === "new" ? "" : editing.title}
                  placeholder="e.g. Printer prints blank"
                />
                <label className="block">
                  <span className="text-xs font-semibold text-muted">Text</span>
                  <textarea
                    name="body"
                    required
                    minLength={2}
                    maxLength={5000}
                    rows={8}
                    defaultValue={editing === "new" ? "" : editing.body}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
                  />
                </label>
                <div className="flex justify-end gap-3">
                  <button
                    type="button"
                    onClick={() => setEditing(null)}
                    className="h-10 rounded-xl px-4 text-sm font-semibold text-muted hover:text-navy"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={busy}
                    className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
                  >
                    {busy ? "Saving…" : "Save"}
                  </button>
                </div>
              </form>
            </Card>
          )}
          <Card title="Fill-ins" subtitle="Replaced when you insert the reply">
            <dl className="space-y-2 text-sm">
              {[
                ["{name}", "First name of the person who opened the ticket"],
                ["{shop}", "Shop name"],
                ["{me}", "Your first name"],
              ].map(([code, text]) => (
                <div key={code} className="flex gap-3">
                  <dt className="w-16 shrink-0 font-mono text-xs text-accent">{code}</dt>
                  <dd className="text-muted">{text}</dd>
                </div>
              ))}
            </dl>
            <p className="mt-4 text-xs text-muted">
              Reply targets: urgent 2 h, high 8 h, normal 24 h, low 48 h.{" "}
              <Link href="/admin/tickets?status=overdue" className="font-semibold text-accent">
                See late tickets
              </Link>
            </p>
          </Card>
        </div>
      </div>
    </AdminShell>
  );
}
