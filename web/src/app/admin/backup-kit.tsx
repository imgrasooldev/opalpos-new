"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";

import { formatDate, timeAgo } from "./admin-kit";

type ServerBackups = {
  available: boolean;
  keep_days: number;
  last_at: string | null;
  last_file: string | null;
  last_bytes: number | null;
  offsite: "ok" | "failed" | "off" | "unknown";
  offsite_target: string | null;
  offsite_at: string | null;
  stale: boolean;
  problems: string[];
  files: { name: string; bytes: number; made_at: string }[];
};

type RestoreCheck = {
  ok: boolean;
  business_id: string | null;
  name: string | null;
  slug: string | null;
  made_at: string | null;
  made_by: string | null;
  rows: number;
  tables: number;
  people: number;
  problems: string[];
  warnings: string[];
};

type RestoreResult = {
  business_id: string;
  name: string;
  rows: number;
  skipped: number;
  people: number;
};

function size(bytes: number) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

const OFFSITE: Record<ServerBackups["offsite"], [string, string]> = {
  ok: ["Copied off the server", "bg-teal/10 text-teal"],
  failed: ["Off-site copy failed", "bg-rose-50 text-rose-600"],
  off: ["No off-site copy", "bg-amber-50 text-amber-700"],
  unknown: ["Off-site copy: not reported yet", "bg-slate-100 text-muted"],
};

/** The nightly whole-database backup on the server, and its off-site copy. */
export function ServerBackupsCard({
  getJson,
}: {
  getJson: <T>(path: string) => Promise<T | null>;
}) {
  const [data, setData] = useState<ServerBackups | null>(null);
  useEffect(() => {
    getJson<ServerBackups>("backups/server").then(setData);
  }, [getJson]);

  return (
    <Card
      title="Automatic server backup"
      subtitle="The whole database, every night at 3:30 AM UTC. Used to restore the server."
    >
      {!data ? (
        <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
      ) : !data.available ? (
        <p className="text-sm text-muted">
          The backup folder isn&apos;t visible here (local preview).
        </p>
      ) : (
        <div className="space-y-4 text-sm">
          <div>
            <p className="text-xs text-muted">Last backup</p>
            <p
              className={`mt-0.5 font-semibold ${data.stale ? "text-rose-600" : "text-navy"}`}
            >
              {data.last_at ? timeAgo(data.last_at) : "None yet"}
              {data.last_bytes !== null && (
                <span className="font-normal text-muted">
                  {" "}
                  · {size(data.last_bytes)}
                </span>
              )}
            </p>
          </div>
          <div>
            <span
              className={`inline-block rounded-full px-2.5 py-1 text-xs font-semibold ${OFFSITE[data.offsite][1]}`}
            >
              {OFFSITE[data.offsite][0]}
            </span>
            {data.offsite_target && (
              <p className="mt-1 font-mono text-xs text-muted">
                {data.offsite_target}
              </p>
            )}
          </div>
          {data.problems.length > 0 && (
            <ul className="space-y-1 rounded-xl bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-700">
              {data.problems.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          )}
          <p className="text-xs text-muted">
            {data.files.length} kept on the server (last {data.keep_days} days).
            {data.offsite === "off" &&
              " Add an rclone remote named “backup” on the server (OVH Object Storage) to copy each one off the server."}
          </p>
        </div>
      )}
    </Card>
  );
}

async function upload<T>(
  file: File,
  query: string,
): Promise<{ data: T | null; error: string | null }> {
  try {
    const response = await fetch(`/api/backup-restore?${query}`, {
      method: "POST",
      headers: { "Content-Type": "application/zip" },
      body: file,
    });
    if (response.status === 401) {
      window.location.assign(new URL("/admin/login", window.location.origin));
      return { data: null, error: "Please log in." };
    }
    const json = await response.json().catch(() => null);
    if (response.ok) return { data: json as T, error: null };
    return {
      data: null,
      error: json?.error?.message ?? "Could not read the file.",
    };
  } catch {
    return { data: null, error: "Cannot reach the server." };
  }
}

/** Bring back a deleted shop from its one-shop backup ZIP. */
export function RestoreCard() {
  const feedback = useFeedback();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [report, setReport] = useState<RestoreCheck | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState<"" | "check" | "restore">("");
  const [done, setDone] = useState<RestoreResult | null>(null);

  function reset() {
    setFile(null);
    setReport(null);
    setError(null);
    setConfirm("");
    if (input.current) input.current.value = "";
  }

  async function check(chosen: File) {
    setFile(chosen);
    setReport(null);
    setDone(null);
    setError(null);
    setBusy("check");
    const { data, error } = await upload<RestoreCheck>(chosen, "step=check");
    setBusy("");
    setReport(data);
    setError(error);
  }

  async function restore() {
    if (!file || !report?.slug) return;
    const ok = await feedback.confirm({
      title: `Restore ${report.name}?`,
      message: `${report.rows.toLocaleString()} rows come back as they were on ${report.made_at ? formatDate(report.made_at) : "the backup date"}. People sign in again with “Forgot password”.`,
      confirmLabel: "Restore shop",
    });
    if (!ok) return;
    setBusy("restore");
    const { data, error } = await upload<RestoreResult>(
      file,
      new URLSearchParams({ step: "restore", confirm }).toString(),
    );
    setBusy("");
    if (error || !data) {
      setError(error);
      return;
    }
    setDone(data);
    reset();
    feedback.toast(`${data.name} is back.`);
  }

  return (
    <Card>
      <div className="flex items-start gap-4">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-amber-50 text-amber-600">
          <Icon name="history" className="h-5 w-5" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-base font-bold text-navy">Restore a shop</h2>
          <p className="mt-1 text-sm text-muted">
            Bring back a deleted shop from its one-shop backup ZIP. A shop that
            still exists is never overwritten. The file is checked first;
            nothing changes until you restore.
          </p>

          <label className="mt-4 inline-flex h-11 cursor-pointer items-center gap-2 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50">
            <Icon name="database" className="h-4 w-4" />
            {busy === "check" ? "Checking…" : "Choose backup ZIP"}
            <input
              ref={input}
              type="file"
              accept=".zip,application/zip"
              className="sr-only"
              disabled={busy !== ""}
              onChange={(event) => {
                const chosen = event.target.files?.[0];
                if (chosen) check(chosen);
              }}
            />
          </label>
          {file && <span className="ml-3 text-xs text-muted">{file.name}</span>}

          {error && (
            <p className="mt-3 rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-600">
              {error}
            </p>
          )}

          {report && (
            <div className="mt-4 space-y-3 rounded-xl bg-slate-50 p-4 text-sm">
              <dl className="grid gap-x-6 gap-y-2 break-words sm:grid-cols-2">
                <div>
                  <dt className="text-xs text-muted">Shop</dt>
                  <dd className="font-semibold text-navy">
                    {report.name}{" "}
                    <span className="font-mono text-xs font-normal text-muted">
                      {report.slug}
                    </span>
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-muted">Backup made</dt>
                  <dd className="text-navy">
                    {report.made_at ? formatDate(report.made_at) : "—"}
                    {report.made_by && (
                      <span className="text-muted"> by {report.made_by}</span>
                    )}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-muted">In the file</dt>
                  <dd className="text-navy">
                    {report.rows.toLocaleString()} rows in {report.tables}{" "}
                    tables, {report.people}{" "}
                    {report.people === 1 ? "person" : "people"}
                  </dd>
                </div>
              </dl>
              {report.problems.map((p) => (
                <p
                  key={p}
                  className="rounded-lg bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-600"
                >
                  {p}
                </p>
              ))}
              {report.warnings.map((w) => (
                <p
                  key={w}
                  className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-700"
                >
                  {w}
                </p>
              ))}
              {report.ok && (
                <div className="flex flex-wrap items-end gap-3 pt-1">
                  <label className="min-w-56 flex-1 text-xs text-muted">
                    Type the web address{" "}
                    <span className="font-mono font-semibold text-navy">
                      {report.slug}
                    </span>{" "}
                    to confirm
                    <input
                      value={confirm}
                      onChange={(event) => setConfirm(event.target.value)}
                      className="mt-1 h-10 w-full rounded-xl border border-slate-200 bg-white px-3 font-mono text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/20"
                    />
                  </label>
                  <button
                    type="button"
                    disabled={
                      busy !== "" ||
                      confirm.trim().toLowerCase() !==
                        (report.slug ?? "").toLowerCase()
                    }
                    onClick={restore}
                    className="h-10 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {busy === "restore" ? "Restoring…" : "Restore shop"}
                  </button>
                </div>
              )}
            </div>
          )}

          {done && (
            <p className="mt-4 rounded-xl bg-teal/10 px-3 py-2 text-sm text-teal">
              {done.name} is back with {done.rows.toLocaleString()} rows
              {done.skipped > 0 && ` (${done.skipped} were already here)`}.{" "}
              <Link
                href={`/admin/businesses/${done.business_id}`}
                className="font-semibold underline"
              >
                Open the shop
              </Link>
            </p>
          )}
        </div>
      </div>
    </Card>
  );
}
