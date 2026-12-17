"use client";

import { TONE } from "@/lib/stock-docs";

export const FILTER =
  "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";
export const CELL_INPUT =
  "h-9 w-full rounded-lg border border-slate-200 px-2 text-right text-sm tabular-nums outline-none focus:border-accent focus:ring-2 focus:ring-accent/10";
export const PRIMARY =
  "inline-flex h-10 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90 disabled:opacity-50";
export const SECONDARY =
  "inline-flex h-10 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-50";
export const DANGER =
  "inline-flex h-10 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-rose-600 ring-1 ring-slate-200 hover:bg-rose-50 disabled:opacity-50";
export const TH = "px-4 py-2.5";
export const HEAD =
  "border-b border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted";

export function Badge({ status }: { status: [string, keyof typeof TONE] }) {
  const [label, tone] = status;
  return (
    <span
      className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${TONE[tone]}`}
    >
      {label}
    </span>
  );
}

export function Pager({
  total,
  pageNo,
  pageSize,
  noun,
  onPage,
}: {
  total: number;
  pageNo: number;
  pageSize: number;
  noun: string;
  onPage: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const button =
    "h-9 rounded-xl bg-white px-3 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40";
  return (
    <div className="flex items-center justify-between border-t border-slate-100 px-6 py-3 text-sm">
      <p className="text-muted">
        {total.toLocaleString("en-US")} {total === 1 ? noun : `${noun}s`}
      </p>
      {pages > 1 && (
        <div className="flex items-center gap-2">
          <span className="text-muted">
            Page {pageNo} of {pages}
          </span>
          <button
            disabled={pageNo <= 1}
            onClick={() => onPage(pageNo - 1)}
            className={button}
          >
            Previous
          </button>
          <button
            disabled={pageNo >= pages}
            onClick={() => onPage(pageNo + 1)}
            className={button}
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}

/** One label / value pair in a document's header. */
export function Fact({
  label,
  value,
}: {
  label: string;
  value: React.ReactNode;
}) {
  return (
    <div>
      <p className="text-xs font-semibold uppercase tracking-wide text-muted">
        {label}
      </p>
      <p className="mt-1 text-sm font-semibold text-navy">{value}</p>
    </div>
  );
}
