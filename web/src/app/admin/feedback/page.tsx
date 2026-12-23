"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Card } from "@/components/app-shell";
import { allRows, TablePager, usePageSize } from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { SaveButton } from "@/components/form-bits";

import { AdminShell, formatDate, sendAdmin, useAdmin } from "../admin-kit";
import { stamp, type ExportColumn } from "@/lib/export";

type Group = "all" | "promoters" | "passives" | "detractors" | "comments";
type Settings = {
  enabled: boolean;
  first_after_days: number;
  every_days: number;
  snooze_days: number;
};
type Row = {
  id: string;
  business_id: string;
  shop: string;
  person: string | null;
  score: number;
  comment: string | null;
  created_at: string;
};
type NpsPage = {
  settings: Settings;
  days: number;
  nps: number | null;
  responses: number;
  promoters: number;
  passives: number;
  detractors: number;
  dismissed: number;
  months: { month: string; nps: number | null; responses: number }[];
  items: Row[];
  total: number;
};

const GROUPS: [Group, string][] = [
  ["all", "All"],
  ["detractors", "Detractors (0-6)"],
  ["passives", "Passives (7-8)"],
  ["promoters", "Promoters (9-10)"],
  ["comments", "With a comment"],
];
const PERIODS: [number, string][] = [
  [30, "30 days"],
  [90, "90 days"],
  [365, "12 months"],
];

const tone = (score: number) =>
  score >= 9
    ? "bg-teal/10 text-teal"
    : score >= 7
      ? "bg-slate-100 text-slate-600"
      : "bg-rose-50 text-rose-600";

const monthName = (key: string) =>
  new Date(`${key}-15T00:00:00Z`).toLocaleDateString("en-US", {
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });

function SettingsCard({
  settings,
  onSaved,
}: {
  settings: Settings;
  onSaved: () => void;
}) {
  const feedback = useFeedback();
  const [value, setValue] = useState(settings);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const number = (key: keyof Omit<Settings, "enabled">, label: string) => (
    <label className="block text-xs text-muted">
      {label}
      <input
        type="number"
        min={0}
        value={value[key]}
        onChange={(e) => setValue({ ...value, [key]: Number(e.target.value) })}
        className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-navy outline-none focus:border-accent focus:ring-2 focus:ring-accent/20"
      />
    </label>
  );

  return (
    <Card
      title="Survey"
      subtitle="Asked of owners and managers inside the app."
    >
      <form
        className="space-y-4"
        onSubmit={async (event) => {
          event.preventDefault();
          setBusy(true);
          setError(null);
          const { error } = await sendAdmin("PUT", "nps/settings", value);
          setBusy(false);
          if (error) return setError(error);
          feedback.toast("Survey settings saved.");
          onSaved();
        }}
      >
        <label className="flex items-center gap-3 text-sm font-semibold text-navy">
          <input
            type="checkbox"
            checked={value.enabled}
            onChange={(e) => setValue({ ...value, enabled: e.target.checked })}
            className="h-4 w-4 accent-accent"
          />
          Survey is on
        </label>
        {number("first_after_days", "First ask, days after the shop signs up")}
        {number("every_days", "Ask again every (days)")}
        {number("snooze_days", 'After "Not now", ask again in (days)')}
        {error && <p className="text-sm text-rose-600">{error}</p>}
        <SaveButton busy={busy}>Save</SaveButton>
      </form>
    </Card>
  );
}

const COLUMNS: ExportColumn<Row>[] = [
  ["Shop", (r) => r.shop],
  ["Person", (r) => r.person],
  ["Score", (r) => r.score],
  ["Comment", (r) => r.comment],
  ["When", (r) => stamp(r.created_at)],
];

export default function FeedbackAdminPage() {
  const { admin, getJson, logout } = useAdmin();
  const [days, setDays] = useState(90);
  const [group, setGroup] = useState<Group>("all");
  const [page, setPage] = useState(1);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [pageSize, setPageSize] = usePageSize("nps", 25);
  const [data, setData] = useState<NpsPage | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    const query = new URLSearchParams({
      days: String(days),
      group,
      page: String(page),
      page_size: String(pageSize),
    });
    source.current = `nps?${query}`;
    getJson<NpsPage>(source.current).then((r) => active && setData(r));
    return () => {
      active = false;
    };
  }, [getJson, days, group, page, pageSize, version]);

  const isSuper = admin?.role === "super_admin";
  const split = data
    ? [
        ["Promoters", data.promoters, "bg-teal"],
        ["Passives", data.passives, "bg-slate-300"],
        ["Detractors", data.detractors, "bg-rose-400"],
      ]
    : [];

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/feedback"
      title="Feedback"
      subtitle='Net Promoter Score: "How likely are you to recommend OpalPOS to another shop owner?"'
      breadcrumb={["Admin", "Platform", "Feedback"]}
    >
      <div className="space-y-6">
        <div className="flex w-fit gap-1 rounded-xl bg-white p-1 shadow-sm ring-1 ring-slate-200">
          {PERIODS.map(([value, label]) => (
            <button
              key={value}
              type="button"
              onClick={() => {
                setDays(value);
                setPage(1);
              }}
              className={`rounded-lg px-4 py-1.5 text-sm font-semibold ${
                days === value
                  ? "bg-accent text-white"
                  : "text-muted hover:text-navy"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <Card title="NPS" subtitle="% promoters minus % detractors">
            {!data ? (
              <div className="h-28 animate-pulse rounded-xl bg-slate-100" />
            ) : (
              <>
                <p className="text-4xl font-bold text-navy">
                  {data.nps === null
                    ? "–"
                    : `${data.nps > 0 ? "+" : ""}${data.nps}`}
                </p>
                <p className="mt-1 text-xs text-muted">
                  {data.responses} answer{data.responses === 1 ? "" : "s"},{" "}
                  {data.dismissed} &quot;not now&quot;
                </p>
                {data.responses > 0 && (
                  <>
                    <div className="mt-4 flex h-2.5 gap-0.5 overflow-hidden rounded-full">
                      {split.map(([label, n, color]) =>
                        Number(n) > 0 ? (
                          <span
                            key={String(label)}
                            className={color as string}
                            style={{ flexGrow: Number(n) }}
                            title={`${label}: ${n}`}
                          />
                        ) : null,
                      )}
                    </div>
                    <ul className="mt-3 space-y-1 text-xs">
                      {split.map(([label, n, color]) => (
                        <li
                          key={String(label)}
                          className="flex items-center gap-2 text-muted"
                        >
                          <span
                            className={`h-2 w-2 rounded-full ${color as string}`}
                          />
                          <span className="flex-1">{label}</span>
                          <span className="font-semibold text-navy">
                            {n} (
                            {Math.round((Number(n) * 100) / data.responses)}
                            %)
                          </span>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </>
            )}
          </Card>

          <Card title="Last 6 months" subtitle="NPS by month">
            {!data ? (
              <div className="h-28 animate-pulse rounded-xl bg-slate-100" />
            ) : (
              <ul className="space-y-2 text-sm">
                {data.months.map((m) => (
                  <li
                    key={m.month}
                    className="grid grid-cols-[4.25rem_minmax(2.5rem,1fr)_2.25rem] items-center gap-2 text-xs"
                    title={`${m.responses} answer${m.responses === 1 ? "" : "s"}`}
                  >
                    <span className="text-muted">{monthName(m.month)}</span>
                    <span className="relative block h-2 rounded-full bg-slate-100">
                      <span className="absolute left-1/2 top-0 h-2 w-px bg-slate-300" />
                      {m.nps !== null && (
                        <span
                          className={`absolute top-0 h-2 rounded-full ${m.nps >= 0 ? "bg-teal" : "bg-rose-400"}`}
                          style={
                            m.nps >= 0
                              ? { left: "50%", width: `${m.nps / 2}%` }
                              : { right: "50%", width: `${-m.nps / 2}%` }
                          }
                        />
                      )}
                    </span>
                    <span className="text-right font-semibold text-navy">
                      {m.nps === null ? "–" : `${m.nps > 0 ? "+" : ""}${m.nps}`}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          {isSuper && data ? (
            <SettingsCard
              key={JSON.stringify(data.settings)}
              settings={data.settings}
              onSaved={() => setVersion((v) => v + 1)}
            />
          ) : (
            <Card title="Survey">
              {data && (
                <p className="text-sm text-muted">
                  {data.settings.enabled
                    ? `On: first asked ${data.settings.first_after_days} days after sign-up, then every ${data.settings.every_days} days.`
                    : "Off."}
                </p>
              )}
            </Card>
          )}
        </div>

        <Card flush>
          <div className="border-b border-slate-100 px-6 py-4">
            <div className="flex w-fit flex-wrap gap-1 rounded-xl bg-slate-100 p-1">
              {GROUPS.map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => {
                    setGroup(value);
                    setPage(1);
                  }}
                  className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${
                    group === value
                      ? "bg-white text-navy shadow-sm"
                      : "text-muted hover:text-navy"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          <ul className="divide-y divide-slate-100">
            {data?.items.length === 0 && (
              <li className="px-6 py-12 text-center text-sm text-muted">
                No answers here yet.
              </li>
            )}
            {data?.items.map((r) => (
              <li key={r.id} className="flex gap-4 px-6 py-4">
                <span
                  className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-base font-bold ${tone(r.score)}`}
                >
                  {r.score}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm">
                    <Link
                      href={`/admin/businesses/${r.business_id}`}
                      className="font-semibold text-navy hover:text-accent"
                    >
                      {r.shop}
                    </Link>
                    {r.person && (
                      <span className="text-muted"> · {r.person}</span>
                    )}
                    <span className="text-xs text-slate-400">
                      {" "}
                      · {formatDate(r.created_at)}
                    </span>
                  </p>
                  {r.comment ? (
                    <p className="mt-1 whitespace-pre-line break-words text-sm text-navy">
                      {r.comment}
                    </p>
                  ) : (
                    <p className="mt-1 text-xs text-muted">No comment.</p>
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
                name: "feedback",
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
