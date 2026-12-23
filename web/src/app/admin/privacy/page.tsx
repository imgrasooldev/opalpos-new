"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { allRows, TablePager, usePageSize } from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { SaveButton } from "@/components/form-bits";
import { Icon } from "@/components/icons";

import {
  AdminShell,
  canManageShops,
  formatDate,
  sendAdmin,
  timeAgo,
  useAdmin,
} from "../admin-kit";
import { stamp, type ExportColumn } from "@/lib/export";

type Kind = "access" | "delete" | "correct" | "opt_out";
type Show = "all" | "open" | "overdue" | "done" | "denied";
type Row = {
  id: string;
  business_id: string | null;
  shop_name: string | null;
  kind: Kind;
  subject: string;
  source: "shop" | "admin";
  status: "open" | "done" | "denied";
  received_at: string;
  due_at: string;
  completed_at: string | null;
  handled_by: string | null;
  note: string | null;
  overdue: boolean;
  days_left: number | null;
};
type Retention = {
  login_history_days: number;
  email_log_days: number;
  error_report_days: number;
  read_notification_days: number;
  survey_answer_days: number;
};
type RetentionRow = {
  key: string;
  label: string;
  keep: string;
  editable: boolean;
  last_run: string | null;
  last_detail: string | null;
};
type PrivacyPage = {
  items: Row[];
  total: number;
  counts: Record<Show, number>;
  retention: Retention;
  retention_rows: RetentionRow[];
  due_days: number;
};

const KINDS: Record<Kind, string> = {
  access: "See their data",
  delete: "Delete their data",
  correct: "Correct their data",
  opt_out: "Opt out of sale/sharing",
};
const TABS: [Show, string][] = [
  ["open", "Open"],
  ["overdue", "Overdue"],
  ["done", "Done"],
  ["denied", "Denied"],
  ["all", "All"],
];
const field =
  "mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/20";

function StatusPill({ r }: { r: Row }) {
  const [label, tone] =
    r.status === "done"
      ? ["Done", "bg-teal/10 text-teal"]
      : r.status === "denied"
        ? ["Denied", "bg-slate-100 text-slate-600"]
        : r.overdue
          ? ["Overdue", "bg-rose-50 text-rose-600"]
          : [
              `Due in ${r.days_left} day${r.days_left === 1 ? "" : "s"}`,
              "bg-amber-50 text-amber-700",
            ];
  return (
    <span
      className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${tone}`}
    >
      {label}
    </span>
  );
}

function LogRequestCard({ onDone }: { onDone: () => void }) {
  const feedback = useFeedback();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const text = (name: string) => String(form.get(name) ?? "").trim() || null;
    setBusy(true);
    setError(null);
    const { error } = await sendAdmin("POST", "privacy/requests", {
      kind: form.get("kind"),
      subject: text("subject"),
      shop: text("shop"),
      received_on: text("received_on"),
      note: text("note"),
    });
    setBusy(false);
    if (error) return setError(error);
    formEl.reset();
    feedback.toast("Request logged. It is due in 45 days.");
    onDone();
  }

  return (
    <Card
      title="Log a request"
      subtitle="For a request that came to OpalPOS by email or phone."
    >
      <form onSubmit={submit} className="space-y-3">
        <label className="block text-xs font-semibold text-muted">
          They asked to
          <select name="kind" className={field} defaultValue="delete">
            {Object.entries(KINDS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-xs font-semibold text-muted">
          Who asked
          <input
            name="subject"
            required
            minLength={2}
            maxLength={200}
            placeholder="Email or initials (an email is masked)"
            className={field}
          />
        </label>
        <label className="block text-xs font-semibold text-muted">
          Shop (optional)
          <input
            name="shop"
            maxLength={150}
            placeholder="Web address or exact name"
            className={field}
          />
        </label>
        <label className="block text-xs font-semibold text-muted">
          Received on
          <input name="received_on" type="date" className={field} />
        </label>
        <label className="block text-xs font-semibold text-muted">
          Note (optional)
          <input name="note" maxLength={500} className={field} />
        </label>
        {error && <p className="text-sm text-rose-600">{error}</p>}
        <SaveButton busy={busy}>Log request</SaveButton>
      </form>
    </Card>
  );
}

function RetentionCard({
  data,
  canEdit,
  onSaved,
}: {
  data: PrivacyPage;
  canEdit: boolean;
  onSaved: () => void;
}) {
  const feedback = useFeedback();
  const [value, setValue] = useState<Retention>(data.retention);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setBusy(true);
    setError(null);
    const { error } = await sendAdmin("PUT", "privacy/retention", value);
    setBusy(false);
    if (error) return setError(error);
    feedback.toast("Retention saved. The nightly cleanup uses it.");
    setEditing(false);
    onSaved();
  }

  return (
    <Card
      flush
      title="Data retention"
      subtitle="How long OpalPOS keeps each kind of data. Cleanup runs every night."
      toolbar={
        canEdit && !editing ? (
          <button
            type="button"
            onClick={() => setEditing(true)}
            className="text-sm font-semibold text-accent hover:underline"
          >
            Change
          </button>
        ) : undefined
      }
    >
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase tracking-wide text-muted">
            <tr>
              <th className="px-6 py-3 font-semibold">Data</th>
              <th className="px-6 py-3 font-semibold">Kept for</th>
              <th className="px-6 py-3 font-semibold">Last cleanup</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.retention_rows.map((row) => (
              <tr key={row.key} className="align-top">
                <td className="min-w-48 px-6 py-3 text-navy">{row.label}</td>
                <td className="px-6 py-3">
                  {editing && row.editable ? (
                    <span className="flex items-center gap-2">
                      <input
                        type="number"
                        value={value[row.key as keyof Retention]}
                        onChange={(e) =>
                          setValue({
                            ...value,
                            [row.key]: Number(e.target.value),
                          })
                        }
                        className="h-9 w-24 rounded-lg border border-slate-200 px-2 text-sm text-navy outline-none focus:border-accent"
                      />
                      <span className="text-muted">days</span>
                    </span>
                  ) : (
                    <span className="text-navy">{row.keep}</span>
                  )}
                </td>
                <td className="px-6 py-3 text-xs text-muted">
                  {row.last_run ? (
                    <span title={row.last_detail ?? undefined}>
                      {timeAgo(row.last_run)}
                    </span>
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editing && (
        <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 px-6 py-4">
          {error && <p className="w-full text-sm text-rose-600">{error}</p>}
          <button
            type="button"
            onClick={save}
            disabled={busy}
            className="h-10 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
          >
            Save
          </button>
          <button
            type="button"
            onClick={() => {
              setValue(data.retention);
              setEditing(false);
              setError(null);
            }}
            className="text-sm font-semibold text-muted hover:text-navy"
          >
            Cancel
          </button>
        </div>
      )}
    </Card>
  );
}

const COLUMNS: ExportColumn<Row>[] = [
  ["Request", (r) => KINDS[r.kind]],
  ["Who", (r) => r.subject],
  ["Shop", (r) => r.shop_name],
  ["Status", (r) => (r.overdue ? "overdue" : r.status)],
  ["Received", (r) => stamp(r.received_at)],
  ["Due", (r) => stamp(r.due_at)],
  ["Completed", (r) => stamp(r.completed_at)],
  ["Handled by", (r) => r.handled_by],
  ["Note", (r) => r.note],
];

export default function PrivacyAdminPage() {
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [show, setShow] = useState<Show>("open");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [pageSize, setPageSize] = usePageSize("privacy", 25);
  const [data, setData] = useState<PrivacyPage | null>(null);
  const [version, setVersion] = useState(0);
  const canHandle = canManageShops(admin);
  const isSuper = admin?.role === "super_admin";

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
      show,
    });
    if (q.trim()) query.set("q", q.trim());
    source.current = `privacy?${query}`;
    getJson<PrivacyPage>(source.current).then((r) => active && setData(r));
    return () => {
      active = false;
    };
  }, [getJson, page, pageSize, show, q, version]);

  async function close(row: Row, action: "done" | "deny") {
    let note: string | null = null;
    if (action === "deny") {
      note = window.prompt(
        "Why was it denied? (for example: could not verify the person)",
      );
      if (!note?.trim()) return;
    } else {
      const ok = await feedback.confirm({
        title: "Mark this request as done?",
        message: `${KINDS[row.kind]}: ${row.subject}. Only mark it done once the person has been answered.`,
        confirmLabel: "Mark done",
      });
      if (!ok) return;
    }
    const { error } = await sendAdmin("POST", `privacy/requests/${row.id}`, {
      action,
      note,
    });
    if (error) feedback.toast(error, "error");
    else setVersion((v) => v + 1);
  }

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/privacy"
      title="Privacy"
      subtitle="Privacy requests (CCPA) from shops' customers and to OpalPOS, answered within 45 days, and how long data is kept."
      breadcrumb={["Admin", "System", "Privacy"]}
    >
      <div className="space-y-6">
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="min-w-0 space-y-6 lg:col-span-2">
            <Card flush>
              <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-6 py-4">
                <div className="flex flex-wrap gap-1 rounded-xl bg-slate-100 p-1">
                  {TABS.map(([value, label]) => (
                    <button
                      key={value}
                      type="button"
                      onClick={() => {
                        setShow(value);
                        setPage(1);
                      }}
                      className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${
                        show === value
                          ? "bg-white text-navy shadow-sm"
                          : "text-muted hover:text-navy"
                      } ${value === "overdue" && data?.counts.overdue ? "text-rose-600" : ""}`}
                    >
                      {label}
                      {data && (
                        <span className="ml-1.5 text-xs font-medium text-muted">
                          {data.counts[value]}
                        </span>
                      )}
                    </button>
                  ))}
                </div>
                <div className="relative min-w-48 flex-1">
                  <Icon
                    name="search"
                    className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                  />
                  <input
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="Search shop or person"
                    className="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
                  />
                </div>
              </div>
              <ul className="divide-y divide-slate-100">
                {data?.items.length === 0 && (
                  <li className="px-6 py-12 text-center text-sm text-muted">
                    {show === "open" || show === "overdue"
                      ? "Nothing waiting. All requests are answered."
                      : "No requests here."}
                  </li>
                )}
                {data?.items.map((r) => (
                  <li
                    key={r.id}
                    className="flex flex-wrap items-start gap-x-4 gap-y-2 px-6 py-4 text-sm"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="font-semibold text-navy">
                        {KINDS[r.kind]}
                        <span className="font-normal text-muted">
                          {" "}
                          · {r.subject}
                        </span>
                      </p>
                      <p className="mt-0.5 text-xs text-muted">
                        {r.business_id ? (
                          <Link
                            href={`/admin/businesses/${r.business_id}`}
                            className="font-semibold text-navy hover:text-accent"
                          >
                            {r.shop_name}
                          </Link>
                        ) : (
                          (r.shop_name ?? "OpalPOS")
                        )}
                        {" · "}
                        {r.source === "shop"
                          ? "Done in the shop"
                          : "Logged by"}{" "}
                        {r.source === "admin" && r.handled_by}
                        {" · received "}
                        {formatDate(r.received_at)}
                        {r.completed_at &&
                          ` · closed ${formatDate(r.completed_at)}`}
                      </p>
                      {r.note && (
                        <p className="mt-1 text-xs text-navy">{r.note}</p>
                      )}
                    </div>
                    <div className="flex items-center gap-3">
                      <StatusPill r={r} />
                      {canHandle && r.status === "open" && (
                        <>
                          <button
                            type="button"
                            onClick={() => close(r, "done")}
                            className="text-sm font-semibold text-accent hover:underline"
                          >
                            Done
                          </button>
                          <button
                            type="button"
                            onClick={() => close(r, "deny")}
                            className="text-sm font-semibold text-muted hover:text-rose-600"
                          >
                            Deny
                          </button>
                        </>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
              {data && (
                <TablePager
                  page={page}
                  pageSize={pageSize}
                  total={data.total}
                  onPage={setPage}
                  onPageSize={setPageSize}
                  exportAs={{
                    name: "privacy-requests",
                    columns: COLUMNS,
                    rows: () => allRows<Row>(getJson, source.current),
                  }}
                />
              )}
            </Card>
          </div>
          {canHandle && (
            <LogRequestCard onDone={() => setVersion((v) => v + 1)} />
          )}
        </div>

        {data && (
          <RetentionCard
            key={JSON.stringify(data.retention)}
            data={data}
            canEdit={isSuper}
            onSaved={() => setVersion((v) => v + 1)}
          />
        )}
      </div>
    </AdminShell>
  );
}
