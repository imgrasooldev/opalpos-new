"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";

import {
  AdminShell,
  canManageShops,
  formatDate,
  sendAdmin,
  useAdmin,
} from "../admin-kit";

type Tag = "new" | "improved" | "fixed";
type Entry = {
  id: string;
  title: string;
  body: string;
  tag: Tag;
  link: string | null;
  published_at: string | null;
  created_at: string;
  created_by: string;
};

const TAGS: Record<Tag, [string, string]> = {
  new: ["New", "bg-accent/10 text-accent"],
  improved: ["Improved", "bg-teal/10 text-teal"],
  fixed: ["Fixed", "bg-slate-100 text-slate-600"],
};
const field =
  "mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/20";
const EMPTY = { title: "", body: "", tag: "new" as Tag, link: "" };

export default function WhatsNewAdminPage() {
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [entries, setEntries] = useState<Entry[] | null>(null);
  const [version, setVersion] = useState(0);
  const [editing, setEditing] = useState<string | null>(null);
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const canEdit = canManageShops(admin);

  useEffect(() => {
    let active = true;
    getJson<Entry[]>("changelog").then((r) => active && setEntries(r));
    return () => {
      active = false;
    };
  }, [getJson, version]);

  function edit(entry: Entry) {
    setEditing(entry.id);
    setForm({
      title: entry.title,
      body: entry.body,
      tag: entry.tag,
      link: entry.link ?? "",
    });
    setError(null);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function reset() {
    setEditing(null);
    setForm(EMPTY);
    setError(null);
  }

  async function save(published: boolean) {
    setBusy(true);
    setError(null);
    const body = { ...form, link: form.link.trim() || null, published };
    const { error } = editing
      ? await sendAdmin("PUT", `changelog/${editing}`, body)
      : await sendAdmin("POST", "changelog", body);
    setBusy(false);
    if (error) return setError(error);
    feedback.toast(
      published ? "Published. Shops see it now." : "Saved as a draft.",
    );
    reset();
    setVersion((v) => v + 1);
  }

  async function remove(entry: Entry) {
    const ok = await feedback.confirm({
      title: `Delete "${entry.title}"?`,
      message: "Shops won't see this note any more.",
      confirmLabel: "Delete",
      danger: true,
    });
    if (!ok) return;
    const { error } = await sendAdmin("DELETE", `changelog/${entry.id}`);
    if (error) feedback.toast(error, "error");
    else {
      if (editing === entry.id) reset();
      setVersion((v) => v + 1);
    }
  }

  async function unpublish(entry: Entry) {
    const { error } = await sendAdmin("PUT", `changelog/${entry.id}`, {
      title: entry.title,
      body: entry.body,
      tag: entry.tag,
      link: entry.link,
      published: false,
    });
    if (error) feedback.toast(error, "error");
    else setVersion((v) => v + 1);
  }

  const editingLive = entries?.find((e) => e.id === editing)?.published_at;

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/whats-new"
      title="What's new"
      subtitle="Release notes shops see from the ✦ button in the app. A dot shows until they open it."
      breadcrumb={["Admin", "Platform", "What's new"]}
    >
      <div className="grid gap-6 lg:grid-cols-5">
        {canEdit && (
          <Card
            title={editing ? "Edit note" : "New note"}
            className="lg:col-span-2"
          >
            <form
              className="space-y-4"
              onSubmit={(event: FormEvent) => {
                event.preventDefault();
                save(true);
              }}
            >
              <label className="block text-xs font-semibold text-muted">
                Title
                <input
                  required
                  maxLength={120}
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  placeholder="Gift cards are here"
                  className={field}
                />
              </label>
              <label className="block text-xs font-semibold text-muted">
                What changed
                <textarea
                  required
                  rows={5}
                  maxLength={5000}
                  value={form.body}
                  onChange={(e) => setForm({ ...form, body: e.target.value })}
                  placeholder="Sell gift cards at the register and let customers pay with them."
                  className={field}
                />
              </label>
              <div className="grid grid-cols-2 gap-3">
                <label className="block text-xs font-semibold text-muted">
                  Kind
                  <select
                    value={form.tag}
                    onChange={(e) =>
                      setForm({ ...form, tag: e.target.value as Tag })
                    }
                    className={field}
                  >
                    <option value="new">New</option>
                    <option value="improved">Improved</option>
                    <option value="fixed">Fixed</option>
                  </select>
                </label>
                <label className="block text-xs font-semibold text-muted">
                  Link (optional)
                  <input
                    value={form.link}
                    onChange={(e) => setForm({ ...form, link: e.target.value })}
                    placeholder="/items or https://…"
                    className={field}
                  />
                </label>
              </div>
              {error && <p className="text-sm text-rose-600">{error}</p>}
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="submit"
                  disabled={busy}
                  className="h-10 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
                >
                  {editingLive ? "Save" : "Publish"}
                </button>
                {!editingLive && (
                  <button
                    type="button"
                    disabled={busy || !form.title || !form.body}
                    onClick={() => save(false)}
                    className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-50"
                  >
                    Save draft
                  </button>
                )}
                {editing && (
                  <button
                    type="button"
                    onClick={reset}
                    className="text-sm font-semibold text-muted hover:text-navy"
                  >
                    Cancel
                  </button>
                )}
              </div>
            </form>
          </Card>
        )}

        <Card
          flush
          title="Notes"
          subtitle="Drafts first, then published, newest first."
          className={canEdit ? "lg:col-span-3" : "lg:col-span-5"}
        >
          <ul className="divide-y divide-slate-100">
            {entries === null && (
              <li className="px-6 py-6">
                <div className="h-16 animate-pulse rounded-xl bg-slate-100" />
              </li>
            )}
            {entries?.length === 0 && (
              <li className="px-6 py-12 text-center text-sm text-muted">
                No notes yet. Write the first one when you ship something shops
                will notice.
              </li>
            )}
            {entries?.map((e) => (
              <li key={e.id} className="px-6 py-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${TAGS[e.tag][1]}`}
                  >
                    {TAGS[e.tag][0]}
                  </span>
                  {e.published_at ? (
                    <span className="text-xs text-muted">
                      Published {formatDate(e.published_at)}
                    </span>
                  ) : (
                    <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-700">
                      Draft
                    </span>
                  )}
                  <span className="text-xs text-slate-400">
                    by {e.created_by}
                  </span>
                </div>
                <p className="mt-1.5 font-semibold text-navy">{e.title}</p>
                <p className="mt-0.5 line-clamp-3 whitespace-pre-line text-sm text-muted">
                  {e.body}
                </p>
                {canEdit && (
                  <div className="mt-2 flex gap-4 text-sm font-semibold">
                    <button
                      type="button"
                      onClick={() => edit(e)}
                      className="text-accent hover:underline"
                    >
                      Edit
                    </button>
                    {e.published_at && (
                      <button
                        type="button"
                        onClick={() => unpublish(e)}
                        className="text-muted hover:text-navy"
                      >
                        Unpublish
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => remove(e)}
                      className="text-muted hover:text-rose-600"
                    >
                      Delete
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </AdminShell>
  );
}
