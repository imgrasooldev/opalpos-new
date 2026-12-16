"use client";

import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton } from "@/components/form-bits";

import { AdminShell, sendAdmin, useAdmin } from "../admin-kit";
import { LoginTable, type LoginRow } from "../login-history";
import { SessionsCard } from "../sessions";

type Allowed = { addresses: string[]; your_address: string | null };

export default function AdminSecurityPage() {
  const { admin, logout, getJson } = useAdmin();
  const [logins, setLogins] = useState<LoginRow[] | null>(null);

  useEffect(() => {
    getJson<LoginRow[]>("security/logins").then((r) => setLogins(r ?? []));
  }, [getJson]);

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/security"
      title="Security"
      subtitle="Who is signed in to the admin panel, from where, and from which addresses it can be used."
      breadcrumb={["Admin", "System", "Security"]}
    >
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="min-w-0 space-y-6 lg:col-span-2">
          <SessionsCard getJson={getJson} everyone />
          <Card
            flush
            title="Admin logins"
            subtitle="The last 50 tries to log in to the admin panel, good and failed."
          >
            <LoginTable rows={logins} />
          </Card>
        </div>
        <AllowedAddresses getJson={getJson} />
      </div>
    </AdminShell>
  );
}

function AllowedAddresses({
  getJson,
}: {
  getJson: <T>(path: string) => Promise<T | null>;
}) {
  const feedback = useFeedback();
  const [data, setData] = useState<Allowed | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getJson<Allowed>("security/allowed-ips").then((r) => {
      setData(r);
      setText((r?.addresses ?? []).join("\n"));
    });
  }, [getJson]);

  async function save(addresses: string[]) {
    setBusy(true);
    setError(null);
    const { data: saved, error } = await sendAdmin<Allowed>(
      "PUT",
      "security/allowed-ips",
      { addresses },
    );
    setBusy(false);
    if (error || !saved) {
      setError(error);
      return;
    }
    setData(saved);
    setText(saved.addresses.join("\n"));
    feedback.toast(
      saved.addresses.length
        ? "Saved. The admin panel now works only from these addresses."
        : "Saved. The admin panel works from any address.",
    );
  }

  const list = text
    .split(/[\n,]/)
    .map((line) => line.trim())
    .filter(Boolean);

  return (
    <Card
      title="Allowed addresses"
      subtitle="Leave empty to allow any address. Otherwise the admin panel (and its login) works only from these IP addresses or ranges, like your office. Shops are not affected."
    >
      {data === null ? (
        <div className="h-32 animate-pulse rounded-xl bg-slate-100" />
      ) : (
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            save(list);
          }}
        >
          <textarea
            value={text}
            onChange={(event) => setText(event.target.value)}
            rows={5}
            placeholder={"203.0.113.7\n198.51.100.0/24"}
            className="w-full rounded-xl border border-slate-200 px-3 py-2 font-mono text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/20"
          />
          <p className="text-xs text-muted">
            One per line. Your address now:{" "}
            <span className="font-mono font-semibold text-navy">
              {data.your_address}
            </span>
            {data.your_address && !list.includes(data.your_address) && (
              <button
                type="button"
                onClick={() =>
                  setText((t) => `${t.trim()}\n${data.your_address}`.trim())
                }
                className="ml-2 font-semibold text-accent hover:underline"
              >
                Add it
              </button>
            )}
          </p>
          <p
            className={`rounded-xl px-3 py-2 text-xs font-semibold ${
              data.addresses.length
                ? "bg-amber-50 text-amber-700"
                : "bg-slate-50 text-muted"
            }`}
          >
            {data.addresses.length
              ? `On: only ${data.addresses.length} address${data.addresses.length === 1 ? "" : "es"} can use the admin panel.`
              : "Off: any address can use the admin panel."}
          </p>
          {error && <p className="text-sm text-rose-600">{error}</p>}
          <div className="flex items-center gap-3">
            <SaveButton busy={busy}>Save</SaveButton>
            {data.addresses.length > 0 && (
              <button
                type="button"
                disabled={busy}
                onClick={() => save([])}
                className="text-sm font-semibold text-muted hover:text-navy"
              >
                Turn off
              </button>
            )}
          </div>
        </form>
      )}
    </Card>
  );
}
