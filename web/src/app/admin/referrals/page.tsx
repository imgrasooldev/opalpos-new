"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Card } from "@/components/app-shell";
import { allRows, TablePager, usePageSize } from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { SaveButton } from "@/components/form-bits";

import {
  AdminShell,
  canBill,
  formatDate,
  formatMoney,
  sendAdmin,
  useAdmin,
} from "../admin-kit";
import { dollarsOf, stamp, type ExportColumn } from "@/lib/export";

type Status = "signed_up" | "rewarded" | "rejected";
type Show = "all" | Status;
type Settings = { enabled: boolean; reward_cents: number };
type Row = {
  id: string;
  referrer_id: string;
  referrer: string;
  referred_id: string;
  referred: string;
  code: string;
  status: Status;
  created_at: string;
  reward_cents: number;
  rewarded_at: string | null;
  note: string | null;
};
type ReferralsPage = {
  settings: Settings;
  items: Row[];
  total: number;
  counts: Record<Show, number>;
  credit_given_cents: number;
  top: { shop: string; referrals: number }[];
};

const TABS: [Show, string][] = [
  ["all", "All"],
  ["signed_up", "Waiting"],
  ["rewarded", "Rewarded"],
  ["rejected", "Rejected"],
];
const STATUS: Record<Status, [string, string]> = {
  signed_up: ["Waiting for payment", "bg-slate-100 text-slate-600"],
  rewarded: ["Rewarded", "bg-teal/10 text-teal"],
  rejected: ["Rejected", "bg-rose-50 text-rose-600"],
};

function SettingsCard({
  settings,
  canEdit,
  onSaved,
}: {
  settings: Settings;
  canEdit: boolean;
  onSaved: () => void;
}) {
  const feedback = useFeedback();
  const [enabled, setEnabled] = useState(settings.enabled);
  const [reward, setReward] = useState(String(settings.reward_cents / 100));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setBusy(true);
    setError(null);
    const { error } = await sendAdmin("PUT", "referrals/settings", {
      enabled,
      reward_cents: Math.round(Number(reward) * 100),
    });
    setBusy(false);
    if (error) return setError(error);
    feedback.toast("Referral settings saved.");
    onSaved();
  }

  return (
    <Card
      title="Program"
      subtitle="Shops share a link from Settings → Plan. Both shops get credit when the new shop pays its first bill."
    >
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          save();
        }}
      >
        <fieldset disabled={!canEdit} className="space-y-4">
          <label className="flex items-center gap-3 text-sm font-semibold text-navy">
            <input
              type="checkbox"
              checked={enabled}
              onChange={(event) => setEnabled(event.target.checked)}
              className="h-4 w-4 accent-accent"
            />
            Referral program is on
          </label>
          <label className="block text-xs text-muted">
            Credit for each shop (USD)
            <input
              type="number"
              min={0}
              max={1000}
              step="0.01"
              value={reward}
              onChange={(event) => setReward(event.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/20 disabled:bg-slate-50"
            />
          </label>
        </fieldset>
        {error && <p className="text-sm text-rose-600">{error}</p>}
        {canEdit && <SaveButton busy={busy}>Save</SaveButton>}
      </form>
    </Card>
  );
}

const COLUMNS: ExportColumn<Row>[] = [
  ["New shop", (r) => r.referred],
  ["Referred by", (r) => r.referrer],
  ["Code", (r) => r.code],
  ["Joined", (r) => stamp(r.created_at)],
  ["Status", (r) => STATUS[r.status][0]],
  ["Reward", (r) => dollarsOf(r.reward_cents)],
  ["Rewarded", (r) => stamp(r.rewarded_at)],
  ["Note", (r) => r.note],
];

export default function ReferralsAdminPage() {
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [show, setShow] = useState<Show>("all");
  const [page, setPage] = useState(1);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [pageSize, setPageSize] = usePageSize("referrals", 25);
  const [data, setData] = useState<ReferralsPage | null>(null);
  const [version, setVersion] = useState(0);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const query = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
      show,
    });
    source.current = `referrals?${query}`;
    getJson<ReferralsPage>(source.current).then((r) => active && setData(r));
    return () => {
      active = false;
    };
  }, [getJson, page, pageSize, show, version]);

  const canEdit = canBill(admin);

  async function decide(row: Row, action: "reward" | "reject") {
    const reward = data ? formatMoney(data.settings.reward_cents) : "";
    const ok = await feedback.confirm(
      action === "reward"
        ? {
            title: `Give the reward for ${row.referred} now?`,
            message: `${row.referrer} and ${row.referred} each get ${reward} credit, without waiting for the first payment.`,
            confirmLabel: "Give reward",
          }
        : {
            title: `Reject the referral of ${row.referred}?`,
            message:
              "No credit is given, now or after a payment. Use this for the same owner signing up twice, or a test shop.",
            confirmLabel: "Reject",
            danger: true,
          },
    );
    if (!ok) return;
    setBusy(row.id);
    const { error } = await sendAdmin("POST", `referrals/${row.id}`, {
      action,
    });
    setBusy(null);
    if (error) feedback.toast(error, "error");
    else {
      feedback.toast(action === "reward" ? "Reward given." : "Rejected.");
      setVersion((v) => v + 1);
    }
  }

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/referrals"
      title="Referrals"
      subtitle="Shops that brought other shops, and the credit given."
      breadcrumb={["Admin", "Platform", "Referrals"]}
    >
      <div className="space-y-6">
        <div className="grid gap-6 lg:grid-cols-3">
          {data ? (
            <SettingsCard
              key={JSON.stringify(data.settings)}
              settings={data.settings}
              canEdit={canEdit}
              onSaved={() => setVersion((v) => v + 1)}
            />
          ) : (
            <Card title="Program">
              <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
            </Card>
          )}
          <Card title="Results">
            {!data ? (
              <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
            ) : (
              <dl className="grid grid-cols-2 gap-4 text-sm">
                {[
                  ["Shops referred", data.counts.all - data.counts.rejected],
                  ["Rewarded", data.counts.rewarded],
                  ["Waiting", data.counts.signed_up],
                  ["Credit given", formatMoney(data.credit_given_cents)],
                ].map(([label, value]) => (
                  <div key={label}>
                    <dt className="text-xs text-muted">{label}</dt>
                    <dd className="text-2xl font-bold text-navy">{value}</dd>
                  </div>
                ))}
              </dl>
            )}
          </Card>
          <Card title="Top referrers">
            {!data ? (
              <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
            ) : data.top.length === 0 ? (
              <p className="text-sm text-muted">No referrals yet.</p>
            ) : (
              <ol className="space-y-2 text-sm">
                {data.top.map((t, i) => (
                  <li key={t.shop} className="flex justify-between gap-3">
                    <span className="truncate text-navy">
                      {i + 1}. {t.shop}
                    </span>
                    <span className="shrink-0 text-muted">{t.referrals}</span>
                  </li>
                ))}
              </ol>
            )}
          </Card>
        </div>

        <Card flush>
          <div className="border-b border-slate-100 px-6 py-4">
            <div className="flex w-fit flex-wrap gap-1 rounded-xl bg-slate-100 p-1">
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
                  }`}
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
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-6 py-3 font-semibold">New shop</th>
                  <th className="px-6 py-3 font-semibold">Referred by</th>
                  <th className="px-6 py-3 font-semibold">Joined</th>
                  <th className="px-6 py-3 font-semibold">Status</th>
                  {canEdit && <th className="px-6 py-3" />}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data?.items.length === 0 && (
                  <tr>
                    <td
                      colSpan={5}
                      className="px-6 py-12 text-center text-muted"
                    >
                      No referrals here yet.
                    </td>
                  </tr>
                )}
                {data?.items.map((r) => (
                  <tr key={r.id} className="align-top">
                    <td className="px-6 py-3">
                      <Link
                        href={`/admin/businesses/${r.referred_id}`}
                        className="font-semibold text-navy hover:text-accent"
                      >
                        {r.referred}
                      </Link>
                    </td>
                    <td className="px-6 py-3">
                      <Link
                        href={`/admin/businesses/${r.referrer_id}`}
                        className="text-navy hover:text-accent"
                      >
                        {r.referrer}
                      </Link>
                      <p className="font-mono text-xs text-muted">{r.code}</p>
                    </td>
                    <td className="whitespace-nowrap px-6 py-3 text-muted">
                      {formatDate(r.created_at)}
                    </td>
                    <td className="px-6 py-3">
                      <span
                        className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${STATUS[r.status][1]}`}
                      >
                        {STATUS[r.status][0]}
                      </span>
                      {r.status === "rewarded" && (
                        <p className="mt-1 text-xs text-muted">
                          {formatMoney(r.reward_cents)} each
                          {r.rewarded_at && `, ${formatDate(r.rewarded_at)}`}
                        </p>
                      )}
                      {r.note && (
                        <p className="mt-1 text-xs text-muted">{r.note}</p>
                      )}
                    </td>
                    {canEdit && (
                      <td className="whitespace-nowrap px-6 py-3 text-right">
                        {r.status === "signed_up" && (
                          <>
                            <button
                              type="button"
                              disabled={busy === r.id}
                              onClick={() => decide(r, "reward")}
                              className="text-sm font-semibold text-accent hover:underline"
                            >
                              Reward now
                            </button>
                            <button
                              type="button"
                              disabled={busy === r.id}
                              onClick={() => decide(r, "reject")}
                              className="ml-4 text-sm font-semibold text-muted hover:text-rose-600"
                            >
                              Reject
                            </button>
                          </>
                        )}
                      </td>
                    )}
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
                name: "referrals",
                columns: COLUMNS,
                rows: () => allRows<Row>(getJson, source.current),
              }}
            />
          )}
        </Card>
      </div>
    </AdminShell>
  );
}
