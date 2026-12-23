"use client";

import { useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import {
  exportOf,
  SearchBox,
  SortSelect,
  TablePager,
  useServerList,
} from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";

import {
  AdminShell,
  canManageShops,
  sendAdmin,
  timeAgo,
  useAdmin,
} from "../admin-kit";
import { stamp, type ExportColumn } from "@/lib/export";

type Announcement = {
  id: string;
  title: string;
  body: string;
  level: "info" | "warning";
  audience: "owners" | "everyone";
  link: string | null;
  emailed: boolean;
  recipients: number;
  admin_name: string;
  created_at: string;
};

const LINKS: [string, string][] = [
  ["", "No link"],
  ["/dashboard", "Dashboard"],
  ["/settings/plan", "Plan & billing"],
  ["/settings/business", "Business settings"],
  ["/settings/branches", "Branches"],
];

const COLUMNS: ExportColumn<Announcement>[] = [
  ["Title", (a) => a.title],
  ["Message", (a) => a.body],
  ["Level", (a) => a.level],
  ["Audience", (a) => a.audience],
  ["Emailed", (a) => a.emailed],
  ["Recipients", (a) => a.recipients],
  ["Sent by", (a) => a.admin_name],
  ["Sent", (a) => stamp(a.created_at)],
];

export default function AnnouncementsPage() {
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [version, setVersion] = useState(0);
  const list = useServerList<Announcement>(getJson, "announcements", {
    defaultSort: "-sent",
    pageSize: 10,
    version,
  });
  const history = list.rows;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [formKey, setFormKey] = useState(0);
  const canSend = canManageShops(admin);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = {
      title: String(form.get("title")).trim(),
      body: String(form.get("body")).trim(),
      level: form.get("level"),
      audience: form.get("audience"),
      link: String(form.get("link")) || null,
      email: form.get("email") === "on",
    };
    const ok = await feedback.confirm({
      title: "Send this announcement?",
      message: `It goes to ${body.audience === "owners" ? "the owner of every active shop" : "everyone in every active shop"}${
        body.email ? ", in the app and by email" : " in the app"
      }. It can't be taken back.`,
      confirmLabel: "Send",
    });
    if (!ok) return;
    setBusy(true);
    setError(null);
    const { data, error: failed } = await sendAdmin<Announcement>(
      "POST",
      "announcements",
      body,
    );
    setBusy(false);
    if (failed || !data) {
      setError(failed);
      return;
    }
    feedback.toast(
      `Sent to ${data.recipients} ${data.recipients === 1 ? "person" : "people"}`,
    );
    setVersion((v) => v + 1);
    setFormKey((key) => key + 1);
  }

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/announcements"
      title="Announcements"
      subtitle="Tell shops about new features, planned downtime or anything else. It shows in their bell."
      breadcrumb={["Admin", "Platform", "Announcements"]}
    >
      <div className="grid gap-6 lg:grid-cols-5">
        <Card title="New announcement" className="lg:col-span-2">
          {!canSend && admin ? (
            <p className="py-6 text-center text-sm text-muted">
              Support and super admins can send announcements.
            </p>
          ) : (
            <form key={formKey} onSubmit={submit} className="space-y-4">
              {error && (
                <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
                  {error}
                </p>
              )}
              <TextInput
                label="Title"
                name="title"
                required
                minLength={3}
                maxLength={150}
                placeholder="e.g. New: shelf labels"
              />
              <label className="block">
                <span className="text-xs font-semibold text-muted">
                  Message
                </span>
                <textarea
                  name="body"
                  required
                  minLength={3}
                  maxLength={1000}
                  rows={5}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
                />
              </label>
              <div className="grid gap-4 sm:grid-cols-2">
                <Select
                  label="Send to"
                  name="audience"
                  options={[
                    ["owners", "Shop owners"],
                    ["everyone", "Everyone in each shop"],
                  ]}
                />
                <Select
                  label="Type"
                  name="level"
                  options={[
                    ["info", "News"],
                    ["warning", "Important"],
                  ]}
                />
              </div>
              <Select label="Opens when clicked" name="link" options={LINKS} />
              <label className="flex items-center gap-3 text-sm text-navy">
                <input type="checkbox" name="email" className="accent-accent" />
                Also send by email
              </label>
              <div className="flex justify-end">
                <SaveButton busy={busy}>Send announcement</SaveButton>
              </div>
            </form>
          )}
        </Card>

        <Card
          title="Sent"
          subtitle={list.data ? `${list.data.total} announcements` : undefined}
          toolbar={
            <div className="flex flex-wrap gap-2">
              <SearchBox
                value={list.search}
                onChange={list.setSearch}
                placeholder="Search title, text or admin"
                className="w-full sm:w-60"
              />
              <SortSelect
                value={list.sort}
                onChange={list.setSort}
                options={[
                  ["-sent", "Newest"],
                  ["sent", "Oldest"],
                  ["title", "Title A–Z"],
                  ["-recipients", "Most people"],
                  ["-level", "Important first"],
                ]}
              />
            </div>
          }
          flush
          className="lg:col-span-3"
        >
          <ul className="divide-y divide-slate-100">
            {!history && (
              <li className="px-6 py-4">
                <div className="h-16 animate-pulse rounded-lg bg-slate-100" />
              </li>
            )}
            {history?.length === 0 && (
              <li className="flex flex-col items-center gap-2 px-6 py-12 text-center">
                <span className="flex h-10 w-10 items-center justify-center rounded-full bg-slate-100 text-slate-400">
                  <Icon name="bell" className="h-5 w-5" />
                </span>
                <p className="text-sm font-semibold text-navy">
                  {list.search
                    ? "Nothing matches your search"
                    : "Nothing sent yet"}
                </p>
              </li>
            )}
            {history?.map((a) => (
              <li key={a.id} className="px-6 py-4">
                <div className="flex items-start justify-between gap-3">
                  <p className="text-sm font-semibold text-navy">{a.title}</p>
                  {a.level === "warning" && (
                    <span className="shrink-0 rounded-full bg-rose-50 px-2 py-0.5 text-[11px] font-semibold text-rose-600">
                      Important
                    </span>
                  )}
                </div>
                <p className="mt-1 whitespace-pre-line text-sm text-muted">
                  {a.body}
                </p>
                <p className="mt-2 text-xs text-slate-400">
                  {timeAgo(a.created_at)} by {a.admin_name} · {a.recipients}{" "}
                  {a.audience === "owners" ? "owners" : "people"}
                  {a.emailed && " · emailed"}
                </p>
              </li>
            ))}
          </ul>
          {list.data && (
            <TablePager
              page={list.page}
              pageSize={list.pageSize}
              onPageSize={list.setPageSize}
              total={list.data.total}
              onPage={list.setPage}
              exportAs={exportOf("announcements", COLUMNS, list.all)}
            />
          )}
        </Card>
      </div>
    </AdminShell>
  );
}

function Select({
  label,
  name,
  options,
}: {
  label: string;
  name: string;
  options: [string, string][];
}) {
  return (
    <label className="block">
      <span className="text-xs font-semibold text-muted">{label}</span>
      <select
        name={name}
        defaultValue={options[0][0]}
        className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
      >
        {options.map(([value, text]) => (
          <option key={value} value={value}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}
