"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

import {
  allRows,
  SortTh,
  TablePager,
  usePageSize,
} from "@/components/data-table";
import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";

import { AdminShell, sendAdmin, timeAgo, useAdmin } from "../admin-kit";
import { SmsPanel, TemplatesPanel } from "../email-kit";
import { stamp, type ExportColumn } from "@/lib/export";

type Status = "sent" | "failed" | "not_sent";

type EmailRow = {
  id: string;
  created_at: string;
  to: string;
  subject: string;
  status: Status;
  error: string | null;
};

type EmailPage = {
  items: EmailRow[];
  total: number;
  page: number;
  pages: number;
  setup: {
    configured: boolean;
    host: string | null;
    port: number;
    sender: string;
    user_set: boolean;
  };
  counts_7d: Partial<Record<Status, number>>;
};

const STATUS: Record<Status, [string, string]> = {
  sent: ["Sent", "bg-teal/10 text-teal"],
  failed: ["Failed", "bg-rose-50 text-rose-600"],
  not_sent: ["Not sent", "bg-slate-100 text-slate-500"],
};

const selectClass =
  "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";

const COLUMNS: ExportColumn<EmailRow>[] = [
  ["When", (e) => stamp(e.created_at)],
  ["To", (e) => e.to],
  ["Subject", (e) => e.subject],
  ["Status", (e) => STATUS[e.status][0]],
  ["Error", (e) => e.error],
];

export default function EmailsPage() {
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [status, setStatus] = useState<"" | Status>("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = usePageSize("emails", 50);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [sort, setSort] = useState("-when");
  const [data, setData] = useState<EmailPage | null>(null);
  const [version, setVersion] = useState(0);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<"log" | "templates" | "sms">("log");

  useEffect(() => {
    const timer = setTimeout(() => {
      setQ(search);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    let active = true;
    const query = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
      sort,
    });
    if (status) query.set("status", status);
    if (q.trim()) query.set("q", q.trim());
    source.current = `emails?${query}`;
    getJson<EmailPage>(source.current).then((result) => {
      if (active) setData(result);
    });
    return () => {
      active = false;
    };
  }, [status, q, page, pageSize, sort, version, getJson]);

  function sortBy(next: string) {
    setSort(next);
    setPage(1);
  }

  async function sendTest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const to = String(new FormData(event.currentTarget).get("to"));
    setBusy(true);
    const { data: row, error } = await sendAdmin<EmailRow>(
      "POST",
      "emails/test",
      { to },
    );
    setBusy(false);
    setVersion((v) => v + 1);
    if (!row) {
      feedback.toast(error ?? "Could not send.", "error");
    } else if (row.status === "sent") {
      feedback.toast(`Test email sent to ${to}`);
    } else if (row.status === "not_sent") {
      feedback.toast(
        "Not sent: email settings are empty on the server.",
        "error",
      );
    } else {
      feedback.toast(`Failed: ${row.error ?? "mail server error"}`, "error");
    }
  }

  const setup = data?.setup;
  const isSuper = admin?.role === "super_admin";

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/emails"
      title="Emails"
      subtitle="What OpalPOS sent, the wording of each email, and SMS."
      breadcrumb={["Admin", "System", "Emails"]}
    >
      <div className="mb-6 flex w-fit gap-1 rounded-xl bg-white p-1 shadow-sm ring-1 ring-slate-200">
        {(
          [
            ["log", "Sent emails"],
            ["templates", "Templates"],
            ["sms", "SMS"],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            onClick={() => setTab(value)}
            className={`rounded-lg px-4 py-1.5 text-sm font-semibold ${
              tab === value
                ? "bg-accent text-white"
                : "text-muted hover:text-navy"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === "templates" ? (
        <TemplatesPanel getJson={getJson} canEdit={isSuper} />
      ) : tab === "sms" ? (
        <SmsPanel getJson={getJson} canEdit={isSuper} />
      ) : (
        <>
          <div className="grid gap-6 lg:grid-cols-3">
            <Card
              title="Mail server"
              subtitle="Set in the server's .env file (SMTP_*)"
            >
              {!setup ? (
                <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
              ) : (
                <div className="space-y-2 text-sm">
                  <p className="flex items-center gap-2 font-semibold text-navy">
                    <span
                      className={`h-2 w-2 rounded-full ${setup.configured ? "bg-teal" : "bg-rose-500"}`}
                    />
                    {setup.configured
                      ? "Set up"
                      : "Not set up: no email goes out"}
                  </p>
                  {setup.configured && (
                    <p className="text-muted">
                      {setup.host}:{setup.port}
                      {setup.user_set ? " · with login" : " · no login"}
                    </p>
                  )}
                  <p className="text-muted">From: {setup.sender}</p>
                </div>
              )}
            </Card>

            <Card
              title="Last 7 days"
              subtitle="“Sent” means the mail server accepted it"
            >
              <div className="grid grid-cols-3 gap-3 text-center">
                {(Object.keys(STATUS) as Status[]).map((key) => (
                  <div key={key} className="rounded-xl bg-slate-50 px-2 py-3">
                    <p className="text-xl font-bold text-navy">
                      {data ? (data.counts_7d[key] ?? 0) : "–"}
                    </p>
                    <p className="text-xs text-muted">{STATUS[key][0]}</p>
                  </div>
                ))}
              </div>
            </Card>

            <Card
              title="Send a test email"
              subtitle="Checks the mail server settings"
            >
              {isSuper ? (
                <form onSubmit={sendTest} className="flex gap-2">
                  <input
                    name="to"
                    type="email"
                    required
                    defaultValue={admin?.email}
                    aria-label="Send to"
                    className="h-10 min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
                  />
                  <button
                    type="submit"
                    disabled={busy}
                    className="h-10 shrink-0 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
                  >
                    {busy ? "Sending…" : "Send"}
                  </button>
                </form>
              ) : (
                <p className="text-sm text-muted">
                  Only super admins can send a test.
                </p>
              )}
            </Card>
          </div>

          <Card flush className="mt-6">
            <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-6 py-4">
              <div className="relative min-w-56 flex-1">
                <Icon
                  name="search"
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                />
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search email address or subject"
                  className="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
                />
              </div>
              <select
                aria-label="Status"
                value={status}
                onChange={(event) => {
                  setStatus(event.target.value as "" | Status);
                  setPage(1);
                }}
                className={selectClass}
              >
                <option value="">All</option>
                <option value="sent">Sent</option>
                <option value="failed">Failed</option>
                <option value="not_sent">Not sent</option>
              </select>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase tracking-wide text-muted">
                  <tr>
                    <SortTh
                      label="When"
                      field="when"
                      firstDescending
                      sort={sort}
                      onSort={sortBy}
                      className="px-6 py-3 font-semibold"
                    />
                    <SortTh
                      label="To"
                      field="to"
                      sort={sort}
                      onSort={sortBy}
                      className="px-6 py-3 font-semibold"
                    />
                    <SortTh
                      label="Subject"
                      field="subject"
                      sort={sort}
                      onSort={sortBy}
                      className="px-6 py-3 font-semibold"
                    />
                    <SortTh
                      label="Status"
                      field="status"
                      sort={sort}
                      onSort={sortBy}
                      className="px-6 py-3 font-semibold"
                    />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {!data &&
                    Array.from({ length: 6 }, (_, i) => (
                      <tr key={i}>
                        <td colSpan={4} className="px-6 py-3">
                          <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
                        </td>
                      </tr>
                    ))}
                  {data?.items.length === 0 && (
                    <tr>
                      <td
                        colSpan={4}
                        className="px-6 py-12 text-center text-muted"
                      >
                        No emails yet.
                      </td>
                    </tr>
                  )}
                  {data?.items.map((row) => (
                    <tr key={row.id} className="align-top">
                      <td
                        className="whitespace-nowrap px-6 py-3 text-muted"
                        title={new Date(row.created_at).toLocaleString("en-US")}
                      >
                        {timeAgo(row.created_at)}
                      </td>
                      <td className="px-6 py-3 font-medium text-navy">
                        {row.to}
                      </td>
                      <td className="px-6 py-3">
                        <p className="text-navy">{row.subject}</p>
                        {row.error && (
                          <p className="mt-0.5 text-xs text-rose-600">
                            {row.error}
                          </p>
                        )}
                      </td>
                      <td className="px-6 py-3">
                        <span
                          className={`rounded-full px-2.5 py-1 text-xs font-semibold ${STATUS[row.status][1]}`}
                        >
                          {STATUS[row.status][0]}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {data && (
              <TablePager
                page={page}
                pageSize={pageSize}
                total={data.total}
                onPage={setPage}
                onPageSize={setPageSize}
                exportAs={{
                  name: "emails",
                  columns: COLUMNS,
                  rows: () => allRows<EmailRow>(getJson, source.current),
                }}
              />
            )}
          </Card>
        </>
      )}
    </AdminShell>
  );
}
