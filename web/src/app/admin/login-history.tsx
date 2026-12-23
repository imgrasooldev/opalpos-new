"use client";

import { useEffect, useRef, useState } from "react";

import { Card } from "@/components/app-shell";
import { allRows, TablePager, usePageSize } from "@/components/data-table";
import { Icon } from "@/components/icons";

import { timeAgo } from "./admin-kit";
import { stamp, type ExportColumn } from "@/lib/export";

export type LoginRow = {
  id: string;
  created_at: string;
  login: string;
  user_id: string | null;
  user_name: string | null;
  method: string;
  success: boolean;
  reason: string | null;
  reason_text: string | null;
  ip: string;
  device: string;
};

type LoginPage = {
  items: LoginRow[];
  total: number;
  page: number;
  page_size: number;
  failed_24h: number;
};

const METHOD: Record<string, string> = {
  password: "Password",
  pin: "PIN",
  code: "2-step code",
};

function moment(iso: string) {
  return new Date(iso).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

/** A list of logins (good and failed): who, when, how, from which address and device. */
export function LoginTable({ rows }: { rows: LoginRow[] | null }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="bg-slate-50 text-xs uppercase tracking-wide text-muted">
          <tr>
            <th className="px-6 py-3 font-semibold">When</th>
            <th className="px-6 py-3 font-semibold">Who</th>
            <th className="px-6 py-3 font-semibold">Result</th>
            <th className="px-6 py-3 font-semibold">Device</th>
            <th className="px-6 py-3 font-semibold">Address</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows === null && (
            <tr>
              <td colSpan={5} className="px-6 py-6 text-center text-muted">
                Loading…
              </td>
            </tr>
          )}
          {rows?.length === 0 && (
            <tr>
              <td colSpan={5} className="px-6 py-6 text-center text-muted">
                No logins yet.
              </td>
            </tr>
          )}
          {rows?.map((row) => (
            <tr key={row.id} className="align-top">
              <td className="whitespace-nowrap px-6 py-3 text-muted">
                <span title={new Date(row.created_at).toLocaleString()}>
                  {moment(row.created_at)}
                </span>
                <p className="text-xs text-slate-400">
                  {timeAgo(row.created_at)}
                </p>
              </td>
              <td className="px-6 py-3">
                <p className="font-medium text-navy">
                  {row.user_name ?? row.login}
                </p>
                <p className="text-xs text-muted">
                  {METHOD[row.method] ?? row.method}
                  {row.user_name && row.login !== "PIN" && ` · ${row.login}`}
                </p>
              </td>
              <td className="px-6 py-3">
                {row.success ? (
                  <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-teal/10 px-2.5 py-1 text-xs font-semibold text-teal">
                    <Icon name="check" className="h-3.5 w-3.5" />
                    Logged in
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2.5 py-1 text-xs font-semibold text-rose-600">
                    Failed
                  </span>
                )}
                {!row.success && row.reason_text && (
                  <p className="mt-1 text-xs text-muted">{row.reason_text}</p>
                )}
              </td>
              <td className="px-6 py-3 text-muted">{row.device}</td>
              <td className="px-6 py-3 font-mono text-xs text-muted">
                {row.ip}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const COLUMNS: ExportColumn<LoginRow>[] = [
  ["When", (r) => stamp(r.created_at)],
  ["Who", (r) => r.user_name ?? r.login],
  ["Login", (r) => r.login],
  ["Method", (r) => METHOD[r.method] ?? r.method],
  ["Result", (r) => (r.success ? "Logged in" : "Failed")],
  ["Reason", (r) => r.reason_text],
  ["Device", (r) => r.device],
  ["Address", (r) => r.ip],
];

/** Business page: every try to log in to this shop, kept 180 days. */
export function ShopLoginHistory({
  businessId,
  getJson,
}: {
  businessId: string;
  getJson: <T>(path: string) => Promise<T | null>;
}) {
  const [result, setResult] = useState<"" | "failed">("");
  const [page, setPage] = useState(1);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [pageSize, setPageSize] = usePageSize("shop-logins", 10);
  const [data, setData] = useState<LoginPage | null>(null);

  useEffect(() => {
    let active = true;
    const query = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (result) query.set("result", result);
    source.current = `businesses/${businessId}/logins?${query}`;
    getJson<LoginPage>(source.current).then((p) => active && setData(p));
    return () => {
      active = false;
    };
  }, [businessId, getJson, page, pageSize, result]);

  return (
    <Card
      flush
      title="Login history"
      subtitle="Every try to log in, with password or PIN. Kept 180 days."
    >
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-6 py-3">
        <div className="flex rounded-xl bg-slate-100 p-1">
          {(
            [
              ["", "All"],
              ["failed", "Failed only"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => {
                setResult(key);
                setPage(1);
              }}
              className={`h-8 rounded-lg px-3 text-sm font-semibold ${
                result === key ? "bg-white text-navy shadow-sm" : "text-muted"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        {data && data.failed_24h > 0 && (
          <span className="rounded-full bg-rose-50 px-3 py-1 text-xs font-semibold text-rose-600">
            {data.failed_24h} failed in the last 24 hours
          </span>
        )}
      </div>
      <LoginTable rows={data?.items ?? null} />
      {data && (
        <TablePager
          page={page}
          pageSize={pageSize}
          total={data.total}
          onPage={setPage}
          onPageSize={setPageSize}
          exportAs={{
            name: "login-history",
            columns: COLUMNS,
            rows: () => allRows<LoginRow>(getJson, source.current),
          }}
        />
      )}
    </Card>
  );
}
