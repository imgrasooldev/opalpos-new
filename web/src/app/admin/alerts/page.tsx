"use client";

import { useCallback, useEffect, useState, useSyncExternalStore } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton } from "@/components/form-bits";
import { Icon } from "@/components/icons";

import { AdminShell, sendAdmin, timeAgo, useAdmin } from "../admin-kit";

type State = "operational" | "degraded" | "outage" | "unknown";
type AlertRow = {
  id: string;
  key: string;
  level: "warning" | "critical";
  title: string;
  detail: string | null;
  public: boolean;
  opened_at: string;
  last_seen_at: string;
  resolved_at: string | null;
};
type Settings = {
  email_to: string[];
  errors_per_15m: number;
  email_failures_per_30m: number;
  sms_to: string[];
};
type AlertsPage = {
  open: AlertRow[];
  recent: AlertRow[];
  components: { key: string; label: string; status: State; detail: string }[];
  settings: Settings;
  sends_to: string[];
  last_check_at: string | null;
};

const DOT: Record<State, string> = {
  operational: "bg-teal",
  degraded: "bg-amber-500",
  outage: "bg-rose-500",
  unknown: "bg-slate-300",
};
const STATE: Record<State, string> = {
  operational: "Working",
  degraded: "Degraded",
  outage: "Down",
  unknown: "Not checked yet",
};

function lasted(row: AlertRow) {
  const end = row.resolved_at ? new Date(row.resolved_at) : new Date();
  const minutes = Math.max(
    1,
    Math.round((end.getTime() - new Date(row.opened_at).getTime()) / 60000),
  );
  return minutes < 120
    ? `${minutes} min`
    : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

export default function AlertsAdminPage() {
  const { admin, getJson, logout } = useAdmin();
  const [data, setData] = useState<AlertsPage | null>(null);
  const superAdmin = admin?.role === "super_admin";
  const origin = useSyncExternalStore(
    () => () => {},
    () => window.location.origin,
    () => "",
  );

  const load = useCallback(
    () => getJson<AlertsPage>("monitoring/alerts").then(setData),
    [getJson],
  );
  useEffect(() => {
    load();
  }, [load]);

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/alerts"
      title="Alerts"
      subtitle="Checked every 5 minutes. Problems reach super admins in the app and by email, and again when fixed."
      breadcrumb={["Admin", "System", "Alerts"]}
    >
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="min-w-0 space-y-6 lg:col-span-2">
          <Card
            title="Right now"
            subtitle={
              data?.last_check_at
                ? `Last check ${timeAgo(data.last_check_at)}`
                : "The worker hasn't run the checks yet."
            }
          >
            {!data ? (
              <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
            ) : (
              <ul className="grid gap-3 sm:grid-cols-2">
                {data.components.map((c) => (
                  <li
                    key={c.key}
                    className="flex items-start gap-3 rounded-xl bg-slate-50 px-4 py-3"
                  >
                    <span
                      className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${DOT[c.status]}`}
                    />
                    <span className="min-w-0 text-sm">
                      <span className="font-semibold text-navy">{c.label}</span>
                      <span className="block text-xs text-muted">
                        {STATE[c.status]}
                        {c.detail && c.status !== "unknown" && ` · ${c.detail}`}
                      </span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card flush title="Open alerts">
            {data?.open.length === 0 && (
              <p className="flex items-center gap-2 px-6 py-5 text-sm text-teal">
                <Icon name="check" className="h-4 w-4" />
                Nothing wrong right now.
              </p>
            )}
            <AlertList rows={data?.open ?? []} />
          </Card>

          <Card flush title="Resolved" subtitle="The last 50.">
            {data?.recent.length === 0 && (
              <p className="px-6 py-5 text-sm text-muted">No alerts yet.</p>
            )}
            <AlertList rows={data?.recent ?? []} />
          </Card>
        </div>

        <div className="space-y-6">
          {data && (
            <AlertSettingsCard
              data={data}
              canEdit={superAdmin}
              onSaved={load}
            />
          )}
          <Card title="Status page">
            <p className="text-sm text-muted">
              Shops can see if OpalPOS is working, and past incidents (plain
              titles, no details).
            </p>
            <a
              href="/status"
              target="_blank"
              rel="noreferrer"
              className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-accent hover:underline"
            >
              Open the status page
              <Icon name="external" className="h-3.5 w-3.5" />
            </a>
            <p className="mt-4 text-xs text-muted">
              When the whole server is down nothing here can send an alert. Add
              an outside uptime monitor (UptimeRobot, Better Stack) on this
              address; it answers 503 during an outage:
            </p>
            <p className="mt-1 break-all rounded-lg bg-slate-50 px-2 py-1 font-mono text-xs text-navy">
              {origin}/api/status
            </p>
          </Card>
        </div>
      </div>
    </AdminShell>
  );
}

function AlertList({ rows }: { rows: AlertRow[] }) {
  return (
    <ul className="divide-y divide-slate-100">
      {rows.map((row) => (
        <li key={row.id} className="flex gap-3 px-6 py-4">
          <span
            className={`mt-0.5 h-fit shrink-0 rounded-full px-2 py-0.5 text-[11px] font-bold uppercase ${
              row.resolved_at
                ? "bg-slate-100 text-muted"
                : row.level === "critical"
                  ? "bg-rose-50 text-rose-600"
                  : "bg-amber-50 text-amber-700"
            }`}
          >
            {row.level}
          </span>
          <div className="min-w-0 flex-1 text-sm">
            <p className="font-semibold text-navy">{row.title}</p>
            {row.detail && (
              <p className="mt-0.5 break-words text-xs text-muted">
                {row.detail}
              </p>
            )}
            <p className="mt-1 text-xs text-muted">
              Started {timeAgo(row.opened_at)} · lasted {lasted(row)}
              {row.public && " · on the status page"}
            </p>
          </div>
        </li>
      ))}
    </ul>
  );
}

function AlertSettingsCard({
  data,
  canEdit,
  onSaved,
}: {
  data: AlertsPage;
  canEdit: boolean;
  onSaved: () => void;
}) {
  const feedback = useFeedback();
  const [emails, setEmails] = useState(data.settings.email_to.join("\n"));
  const [errors, setErrors] = useState(String(data.settings.errors_per_15m));
  const [failures, setFailures] = useState(
    String(data.settings.email_failures_per_30m),
  );
  const [phones, setPhones] = useState((data.settings.sms_to ?? []).join("\n"));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setBusy(true);
    setError(null);
    const { error } = await sendAdmin("PUT", "monitoring/alerts/settings", {
      email_to: emails
        .split(/[\n,]/)
        .map((e) => e.trim())
        .filter(Boolean),
      errors_per_15m: Number(errors),
      email_failures_per_30m: Number(failures),
      sms_to: phones
        .split(/[\n,]/)
        .map((p) => p.trim())
        .filter(Boolean),
    });
    setBusy(false);
    if (error) {
      setError(error);
      return;
    }
    feedback.toast("Alert settings saved.");
    onSaved();
  }

  async function test() {
    const { data: to, error } = await sendAdmin<string[]>(
      "POST",
      "monitoring/alerts/test",
    );
    feedback.toast(
      error ?? `Test alert sent to ${to?.join(", ")}.`,
      error ? "error" : "success",
    );
  }

  const input =
    "mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/20 disabled:bg-slate-50";

  return (
    <Card title="Who gets alerts" subtitle="Emails go to:">
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          save();
        }}
      >
        <fieldset disabled={!canEdit} className="space-y-4">
          <p className="text-sm font-semibold text-navy">
            {data.sends_to.join(", ") || "Nobody yet"}
          </p>
          <label className="block text-xs text-muted">
            Other addresses (one per line). Empty: every super admin.
            <textarea
              rows={3}
              value={emails}
              onChange={(event) => setEmails(event.target.value)}
              placeholder="oncall@yourcompany.com"
              className={input}
            />
          </label>
          <label className="block text-xs text-muted">
            SMS for critical alerts (site, server, worker or email down), one
            number per line. Needs Twilio set up (Emails → SMS).
            <textarea
              rows={2}
              value={phones}
              onChange={(event) => setPhones(event.target.value)}
              placeholder="(202) 555-0101"
              className={input}
            />
          </label>
          <label className="block text-xs text-muted">
            Server errors in 15 minutes before an alert
            <input
              type="number"
              min={1}
              value={errors}
              onChange={(event) => setErrors(event.target.value)}
              className={input}
            />
          </label>
          <label className="block text-xs text-muted">
            Failed emails in 30 minutes before an alert
            <input
              type="number"
              min={1}
              value={failures}
              onChange={(event) => setFailures(event.target.value)}
              className={input}
            />
          </label>
        </fieldset>
        {error && <p className="text-sm text-rose-600">{error}</p>}
        {canEdit && (
          <div className="flex flex-wrap items-center gap-3">
            <SaveButton busy={busy}>Save</SaveButton>
            <button
              type="button"
              onClick={test}
              className="text-sm font-semibold text-accent hover:underline"
            >
              Send a test alert
            </button>
          </div>
        )}
      </form>
    </Card>
  );
}
