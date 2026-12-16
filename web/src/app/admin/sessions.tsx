"use client";

import { useCallback, useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";

import { sendAdmin, timeAgo } from "./admin-kit";

export type AdminSessionRow = {
  id: string;
  admin_id: string;
  admin_name: string | null;
  ip: string;
  device: string;
  created_at: string;
  last_seen_at: string;
  current: boolean;
};

/** Signed-in browsers. `everyone` lists every admin's (super admins only). */
export function SessionsCard({
  getJson,
  everyone = false,
}: {
  getJson: <T>(path: string) => Promise<T | null>;
  everyone?: boolean;
}) {
  const feedback = useFeedback();
  const [rows, setRows] = useState<AdminSessionRow[] | null>(null);
  const base = everyone ? "security/sessions" : "auth/sessions";

  const load = useCallback(
    () => getJson<AdminSessionRow[]>(base).then((r) => setRows(r ?? [])),
    [base, getJson],
  );
  useEffect(() => {
    load();
  }, [load]);

  async function end(row: AdminSessionRow) {
    const who = everyone && row.admin_name ? `${row.admin_name}'s ` : "";
    const ok = await feedback.confirm({
      title: "Sign out this browser?",
      message: `${who}${row.device} (${row.ip}) will need to log in again.`,
      confirmLabel: "Sign out",
      danger: true,
    });
    if (!ok) return;
    const { error } = await sendAdmin("DELETE", `${base}/${row.id}`);
    if (error) feedback.toast(error, "error");
    else {
      feedback.toast("Signed out.");
      load();
    }
  }

  async function endOthers() {
    const ok = await feedback.confirm({
      title: "Sign out every other browser?",
      message: "Only this browser stays signed in.",
      confirmLabel: "Sign out others",
      danger: true,
    });
    if (!ok) return;
    const { data, error } = await sendAdmin<{ message: string }>(
      "POST",
      "auth/sessions/sign-out-others",
    );
    feedback.toast(
      error ?? data?.message ?? "Done.",
      error ? "error" : "success",
    );
    load();
  }

  const others = (rows ?? []).filter((r) => !r.current).length;

  return (
    <Card
      id="sessions"
      flush
      title={everyone ? "Signed-in browsers" : "Where you're signed in"}
      subtitle={
        everyone
          ? "Every admin's open sessions. Sign out any you don't recognise."
          : "Browsers signed in to your admin account."
      }
      toolbar={
        !everyone && others > 0 ? (
          <button
            type="button"
            onClick={endOthers}
            className="h-9 rounded-xl px-3 text-sm font-semibold text-rose-600 ring-1 ring-rose-200 hover:bg-rose-50"
          >
            Sign out others
          </button>
        ) : undefined
      }
    >
      <ul className="divide-y divide-slate-100">
        {rows === null && (
          <li className="px-6 py-6 text-center text-sm text-muted">Loading…</li>
        )}
        {rows?.length === 0 && (
          <li className="px-6 py-6 text-center text-sm text-muted">
            No open sessions yet. Sessions show here after the next log in.
          </li>
        )}
        {rows?.map((row) => (
          <li key={row.id} className="flex items-center gap-4 px-6 py-4">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-navy">
              <Icon name="key" className="h-5 w-5" />
            </span>
            <div className="min-w-0 flex-1 text-sm">
              <p className="font-semibold text-navy">
                {everyone && row.admin_name ? `${row.admin_name} · ` : ""}
                {row.device}
                {row.current && (
                  <span className="ml-2 rounded-full bg-teal/10 px-2 py-0.5 text-xs font-semibold text-teal">
                    This browser
                  </span>
                )}
              </p>
              <p className="text-xs text-muted">
                <span className="font-mono">{row.ip}</span> · signed in{" "}
                {timeAgo(row.created_at)} · active {timeAgo(row.last_seen_at)}
              </p>
            </div>
            {!row.current && (
              <button
                type="button"
                onClick={() => end(row)}
                className="text-sm font-semibold text-rose-600 hover:underline"
              >
                Sign out
              </button>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}
