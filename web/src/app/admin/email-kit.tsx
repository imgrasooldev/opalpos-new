"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";

import { sendAdmin, timeAgo } from "./admin-kit";

type Template = {
  key: string;
  label: string;
  when: string;
  audience: string;
  subject: string;
  body: string;
  default_subject: string;
  default_body: string;
  customized: boolean;
  placeholders: Record<string, string>;
  required: string[];
  updated_at: string | null;
  updated_by: string | null;
};
type Preview = { subject: string; body: string; html: string };

const field =
  "mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/20 disabled:bg-slate-50";

/** Reword the emails OpalPOS sends. Placeholders in {braces} are filled in for each email. */
export function TemplatesPanel({
  getJson,
  canEdit,
}: {
  getJson: <T>(path: string) => Promise<T | null>;
  canEdit: boolean;
}) {
  const feedback = useFeedback();
  const [list, setList] = useState<Template[] | null>(null);
  const [key, setKey] = useState("welcome");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const current = useMemo(
    () => list?.find((t) => t.key === key) ?? null,
    [list, key],
  );

  function pick(t: Template) {
    setKey(t.key);
    setSubject(t.subject);
    setBody(t.body);
    setPreview(null);
    setError(null);
  }

  useEffect(() => {
    getJson<Template[]>("emails/templates").then((rows) => {
      setList(rows ?? []);
      const first = rows?.[0];
      if (first) {
        setKey(first.key);
        setSubject(first.subject);
        setBody(first.body);
      }
    });
  }, [getJson]);

  const changed =
    current !== null && (subject !== current.subject || body !== current.body);

  async function call<T>(
    method: "POST" | "PUT" | "DELETE",
    path: string,
    payload?: unknown,
  ) {
    setBusy(true);
    setError(null);
    const result = await sendAdmin<T>(method, path, payload);
    setBusy(false);
    if (result.error) setError(result.error);
    return result.data;
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    const saved = await call<Template>("PUT", `emails/templates/${key}`, {
      subject,
      body,
    });
    if (saved) {
      setList((l) => l?.map((t) => (t.key === key ? saved : t)) ?? l);
      feedback.toast(`${saved.label} saved. New emails use it now.`);
    }
  }

  async function showPreview() {
    setPreview(
      await call<Preview>("POST", `emails/templates/${key}/preview`, {
        subject,
        body,
      }),
    );
  }

  async function sendTest() {
    const row = await call<{
      to: string;
      status: string;
      error: string | null;
    }>("POST", `emails/templates/${key}/test`, { subject, body });
    if (row)
      feedback.toast(
        row.status === "sent"
          ? `Test sent to ${row.to}.`
          : row.status === "not_sent"
            ? "Not sent: email settings are empty on the server."
            : `Failed: ${row.error ?? "mail server error"}`,
        row.status === "sent" ? "success" : "error",
      );
  }

  async function resetDefault() {
    const ok = await feedback.confirm({
      title: `Go back to the built-in ${current?.label} email?`,
      message: "Your wording for this email is removed.",
      confirmLabel: "Use built-in",
      danger: true,
    });
    if (!ok) return;
    const fresh = await call<Template>("DELETE", `emails/templates/${key}`);
    if (fresh) {
      setList((l) => l?.map((t) => (t.key === key ? fresh : t)) ?? l);
      pick(fresh);
      feedback.toast("Back to the built-in wording.");
    }
  }

  function insert(name: string) {
    setBody((b) => `${b}{${name}}`);
  }

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <Card flush title="Emails" subtitle="Choose one to reword.">
        <ul className="divide-y divide-slate-100">
          {list === null && (
            <li className="px-6 py-5 text-sm text-muted">Loading…</li>
          )}
          {list?.map((t) => (
            <li key={t.key}>
              <button
                type="button"
                onClick={() => pick(t)}
                className={`w-full px-6 py-3 text-left text-sm ${
                  t.key === key ? "bg-accent/5" : "hover:bg-slate-50"
                }`}
              >
                <span className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-navy">{t.label}</span>
                  {t.customized && (
                    <span className="rounded-full bg-accent/10 px-2 py-0.5 text-[11px] font-semibold text-accent">
                      Edited
                    </span>
                  )}
                </span>
                <span className="mt-0.5 block text-xs text-muted">
                  {t.when}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </Card>

      <div className="min-w-0 space-y-6 lg:col-span-2">
        {current && (
          <Card
            title={current.label}
            subtitle={`To: ${current.audience}. ${current.customized && current.updated_by ? `Edited by ${current.updated_by}${current.updated_at ? ` ${timeAgo(current.updated_at)}` : ""}.` : "Built-in wording."}`}
          >
            <form onSubmit={save} className="space-y-4">
              <fieldset disabled={!canEdit || busy} className="space-y-4">
                <label className="block text-xs font-semibold text-muted">
                  Subject
                  <input
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                    className={field}
                  />
                </label>
                <label className="block text-xs font-semibold text-muted">
                  Body
                  <textarea
                    value={body}
                    onChange={(e) => setBody(e.target.value)}
                    rows={16}
                    className={`${field} font-mono text-[13px] leading-relaxed`}
                  />
                </label>
              </fieldset>
              <div>
                <p className="text-xs font-semibold text-muted">
                  Placeholders{canEdit && " (click to add)"}
                </p>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {Object.entries(current.placeholders).map(([name, what]) => (
                    <li key={name}>
                      <button
                        type="button"
                        disabled={!canEdit}
                        onClick={() => insert(name)}
                        title={what}
                        className="rounded-lg bg-slate-100 px-2 py-1 font-mono text-xs text-navy hover:bg-slate-200 disabled:cursor-default"
                      >
                        {`{${name}}`}
                        {current.required.includes(name) && (
                          <span className="text-rose-500"> *</span>
                        )}
                      </button>
                    </li>
                  ))}
                </ul>
                <p className="mt-2 text-xs text-muted">
                  <span className="text-rose-500">*</span> required. A link on
                  its own line, indented by two spaces, shows as a button.
                  &quot;- Label: value&quot; lines show as a details card.
                </p>
              </div>
              {error && <p className="text-sm text-rose-600">{error}</p>}
              <div className="flex flex-wrap items-center gap-3">
                {canEdit && (
                  <button
                    type="submit"
                    disabled={busy || !changed}
                    className="h-10 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
                  >
                    Save
                  </button>
                )}
                <button
                  type="button"
                  onClick={showPreview}
                  disabled={busy}
                  className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                >
                  Preview
                </button>
                {canEdit && (
                  <button
                    type="button"
                    onClick={sendTest}
                    disabled={busy}
                    className="text-sm font-semibold text-accent hover:underline"
                  >
                    Send me a test
                  </button>
                )}
                {canEdit && current.customized && (
                  <button
                    type="button"
                    onClick={resetDefault}
                    disabled={busy}
                    className="ml-auto text-sm font-semibold text-muted hover:text-rose-600"
                  >
                    Use built-in wording
                  </button>
                )}
              </div>
            </form>
          </Card>
        )}

        {preview && (
          <Card flush title="Preview" subtitle={`Subject: ${preview.subject}`}>
            <iframe
              title="Email preview"
              srcDoc={preview.html}
              sandbox=""
              className="h-[640px] w-full rounded-b-2xl border-0 bg-slate-50"
            />
          </Card>
        )}
      </div>
    </div>
  );
}

type SmsRow = {
  id: string;
  created_at: string;
  to: string;
  body: string;
  status: "sent" | "failed" | "not_sent";
  error: string | null;
};
type SmsPage = {
  setup: { configured: boolean; sender: string | null; account_set: boolean };
  items: SmsRow[];
};

const SMS_STATUS: Record<SmsRow["status"], [string, string]> = {
  sent: ["Sent", "bg-teal/10 text-teal"],
  failed: ["Failed", "bg-rose-50 text-rose-600"],
  not_sent: ["Not sent", "bg-slate-100 text-slate-500"],
};

/** SMS setup (Twilio), a test SMS, and the last 100 SMS. */
export function SmsPanel({
  getJson,
  canEdit,
}: {
  getJson: <T>(path: string) => Promise<T | null>;
  canEdit: boolean;
}) {
  const feedback = useFeedback();
  const [data, setData] = useState<SmsPage | null>(null);
  const [version, setVersion] = useState(0);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getJson<SmsPage>("emails/sms").then(setData);
  }, [getJson, version]);

  async function test(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const to = String(new FormData(event.currentTarget).get("to"));
    setBusy(true);
    const { data: row, error } = await sendAdmin<SmsRow>(
      "POST",
      "emails/sms/test",
      { to },
    );
    setBusy(false);
    setVersion((v) => v + 1);
    if (!row) feedback.toast(error ?? "Could not send.", "error");
    else if (row.status === "sent")
      feedback.toast(`Test SMS sent to ${row.to}`);
    else if (row.status === "not_sent")
      feedback.toast(
        "Not sent: SMS settings are empty on the server.",
        "error",
      );
    else feedback.toast(`Failed: ${row.error ?? "Twilio error"}`, "error");
  }

  const setup = data?.setup;
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="space-y-6">
        <Card
          title="SMS (Twilio)"
          subtitle="Set in the server's .env file: TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, SMS_FROM"
        >
          {!setup ? (
            <div className="h-20 animate-pulse rounded-xl bg-slate-100" />
          ) : (
            <div className="space-y-2 text-sm">
              <p className="flex items-center gap-2 font-semibold text-navy">
                <span
                  className={`h-2 w-2 rounded-full ${setup.configured ? "bg-teal" : "bg-rose-500"}`}
                />
                {setup.configured ? "Set up" : "Not set up: no SMS goes out"}
              </p>
              {setup.sender && (
                <p className="text-muted">From {setup.sender}</p>
              )}
              <p className="text-xs text-muted">
                Used for critical alerts (Admin → Alerts → phones). US numbers
                need a registered (A2P 10DLC) or toll-free verified sender.
              </p>
            </div>
          )}
        </Card>
        {canEdit && (
          <Card title="Send a test SMS">
            <form onSubmit={test} className="flex gap-2">
              <input
                name="to"
                required
                placeholder="(202) 555-0101"
                className={`${field} mt-0`}
              />
              <button
                type="submit"
                disabled={busy}
                className="h-10 shrink-0 rounded-xl bg-accent px-4 text-sm font-semibold text-white disabled:opacity-50"
              >
                {busy ? "Sending…" : "Send"}
              </button>
            </form>
          </Card>
        )}
      </div>
      <Card
        flush
        title="Sent SMS"
        subtitle="The last 100."
        className="lg:col-span-2"
      >
        <ul className="divide-y divide-slate-100">
          {data?.items.length === 0 && (
            <li className="px-6 py-5 text-sm text-muted">No SMS yet.</li>
          )}
          {data?.items.map((row) => (
            <li
              key={row.id}
              className="flex items-start gap-4 px-6 py-3 text-sm"
            >
              <div className="min-w-0 flex-1">
                <p className="font-mono text-xs text-navy">{row.to}</p>
                <p className="mt-0.5 text-navy">{row.body}</p>
                {row.error && (
                  <p className="mt-0.5 text-xs text-rose-600">{row.error}</p>
                )}
              </div>
              <div className="shrink-0 text-right">
                <span
                  className={`rounded-full px-2.5 py-1 text-xs font-semibold ${SMS_STATUS[row.status][1]}`}
                >
                  {SMS_STATUS[row.status][0]}
                </span>
                <p className="mt-1 text-xs text-muted">
                  {timeAgo(row.created_at)}
                </p>
              </div>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
