"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { allShopRows, TablePager, usePageSize } from "@/components/data-table";
import { SaveButton, TextInput } from "@/components/form-bits";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { money } from "@/lib/catalog";
import {
  dateTime,
  differenceTone,
  EVENT_LABEL,
  type Drawer,
} from "@/lib/registers";
import { num, stamp, type ExportColumn } from "@/lib/export";

type Place = { id: string; name: string };
type Page = { items: Drawer[]; total: number };

const COLUMNS: ExportColumn<Drawer>[] = [
  ["Register", (d) => d.register_name],
  ["Location", (d) => d.branch_name],
  ["Started", (d) => stamp(d.opened_at)],
  ["Started by", (d) => d.opened_by],
  ["Ended", (d) => stamp(d.closed_at)],
  ["Ended by", (d) => (d.auto_closed ? "Ended by itself" : d.closed_by)],
  ["Starting cash", (d) => num(d.opening_cash)],
  ["Cash sales", (d) => num(d.cash_sales)],
  ["Pay in", (d) => num(d.pay_in)],
  ["Pay out", (d) => num(d.pay_out)],
  ["Safe drops", (d) => num(d.drops)],
  ["Expected", (d) => num(d.expected_cash)],
  ["Counted", (d) => num(d.counted_cash)],
  ["Difference", (d) => num(d.difference)],
  ["Note", (d) => d.note],
];
const FILTER =
  "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";

export default function DrawersPage() {
  const shop = useShop();
  const { request, me } = shop;
  const [places, setPlaces] = useState<Place[]>([]);
  const [branchId, setBranchId] = useState("");
  const [status, setStatus] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [pageNo, setPageNo] = useState(1);
  const [pageSize, setPageSize] = usePageSize("drawers", 50);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [page, setPage] = useState<Page | null>(null);
  const [open, setOpen] = useState<Drawer | null>(null);
  const allowed = can(me, "registers.view");

  useEffect(() => {
    if (!me || !allowed) return;
    let active = true;
    request<Place[]>("GET", "branches").then(
      ({ data }) => active && setPlaces(data ?? []),
    );
    return () => {
      active = false;
    };
  }, [request, me, allowed]);

  useEffect(() => {
    if (!me || !allowed) return;
    let active = true;
    const query = new URLSearchParams({
      page: String(pageNo),
      page_size: String(pageSize),
    });
    if (branchId) query.set("branch_id", branchId);
    if (status) query.set("status", status);
    if (from) query.set("date_from", from);
    if (to) query.set("date_to", to);
    source.current = `drawers?${query}`;
    request<Page>("GET", source.current).then(
      ({ data }) => active && setPage(data ?? { items: [], total: 0 }),
    );
    return () => {
      active = false;
    };
  }, [request, me, allowed, branchId, status, from, to, pageNo, pageSize]);

  async function show(drawer: Drawer) {
    const { data } = await request<Drawer>("GET", `drawers/${drawer.id}`);
    if (data) setOpen(data);
  }

  function filter(set: (value: string) => void) {
    return (value: string) => {
      set(value);
      setPageNo(1);
    };
  }

  return (
    <ShopShell
      shop={shop}
      active="/registers/drawers"
      title="Cash drawers"
      subtitle="Every drawer: who started and ended it, what was expected and what was counted."
      breadcrumb={["Home", "Registers", "Cash drawers"]}
    >
      {me && !allowed ? (
        <NoAccess what="cash drawer history" />
      ) : (
        <Card flush>
          <div className="flex flex-wrap items-center gap-3 px-6 py-4">
            <select
              value={branchId}
              onChange={(e) => filter(setBranchId)(e.target.value)}
              aria-label="Location"
              className={FILTER}
            >
              <option value="">All locations</option>
              {places.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <select
              value={status}
              onChange={(e) => filter(setStatus)(e.target.value)}
              aria-label="Status"
              className={FILTER}
            >
              <option value="">Open and ended</option>
              <option value="open">Open now</option>
              <option value="closed">Ended</option>
              <option value="uncounted">Not counted</option>
            </select>
            <label className="flex items-center gap-2 text-xs text-muted">
              From
              <input
                type="date"
                value={from}
                onChange={(e) => filter(setFrom)(e.target.value)}
                className={FILTER}
              />
            </label>
            <label className="flex items-center gap-2 text-xs text-muted">
              To
              <input
                type="date"
                value={to}
                onChange={(e) => filter(setTo)(e.target.value)}
                className={FILTER}
              />
            </label>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-left text-sm">
              <thead className="border-y border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-6 py-3">Register</th>
                  <th className="px-4 py-3">Started</th>
                  <th className="px-4 py-3">Ended</th>
                  <th className="px-4 py-3 text-right">Starting</th>
                  <th className="px-4 py-3 text-right">Expected</th>
                  <th className="px-4 py-3 text-right">Counted</th>
                  <th className="px-6 py-3 text-right">Difference</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!page &&
                  [0, 1, 2].map((i) => (
                    <tr key={i}>
                      <td colSpan={7} className="px-6 py-3">
                        <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  ))}
                {page?.items.length === 0 && (
                  <tr>
                    <td
                      colSpan={7}
                      className="px-6 py-10 text-center text-muted"
                    >
                      No cash drawers yet. A drawer is started on a register
                      (Registers → This register).
                    </td>
                  </tr>
                )}
                {page?.items.map((d) => (
                  <tr
                    key={d.id}
                    onClick={() => show(d)}
                    className="cursor-pointer hover:bg-slate-50"
                  >
                    <td className="px-6 py-3">
                      <p className="font-semibold text-navy">
                        {d.register_name}
                      </p>
                      <p className="text-xs text-muted">{d.branch_name}</p>
                    </td>
                    <td className="px-4 py-3">
                      <p>{dateTime(d.opened_at)}</p>
                      <p className="text-xs text-muted">{d.opened_by ?? "—"}</p>
                    </td>
                    <td className="px-4 py-3">
                      {d.closed_at ? (
                        <>
                          <p>{dateTime(d.closed_at)}</p>
                          <p className="text-xs text-muted">
                            {d.auto_closed
                              ? "Ended by itself"
                              : (d.closed_by ?? "—")}
                          </p>
                        </>
                      ) : (
                        <span className="rounded-full bg-teal/10 px-2.5 py-1 text-xs font-semibold text-teal">
                          Open
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">
                      {money(d.opening_cash)}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">
                      {money(d.expected_cash)}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">
                      {d.closed_at && d.counted_cash === null ? (
                        <span className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-700">
                          Not counted
                        </span>
                      ) : (
                        money(d.counted_cash)
                      )}
                    </td>
                    <td
                      className={`px-6 py-3 text-right font-semibold tabular-nums ${d.difference === null ? "text-muted" : differenceTone(d.difference)}`}
                    >
                      {money(d.difference)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {page && (
            <TablePager
              page={pageNo}
              pageSize={pageSize}
              total={page.total}
              onPage={setPageNo}
              onPageSize={setPageSize}
              exportAs={{ name: "cash-drawers", columns: COLUMNS, rows: () => allShopRows<Drawer>(request, source.current) }}
            />
          )}
        </Card>
      )}
      {open && (
        <DrawerDetail
          drawer={open}
          onClose={() => setOpen(null)}
          onCount={
            can(me, "drawer.use")
              ? async (body) => {
                  const result = await request<Drawer>(
                    "POST",
                    `drawers/${open.id}/count`,
                    body,
                  );
                  if (!result.data) return result.error ?? "Couldn't save.";
                  const saved = result.data;
                  setOpen(saved);
                  setPage(
                    (now) =>
                      now && {
                        ...now,
                        items: now.items.map((d) =>
                          d.id === saved.id ? saved : d,
                        ),
                      },
                  );
                  return null;
                }
              : undefined
          }
        />
      )}
    </ShopShell>
  );
}

function DrawerDetail({
  drawer,
  onClose,
  onCount,
}: {
  drawer: Drawer;
  onClose: () => void;
  /** Adds the count to a drawer that ended by itself; returns what went wrong. */
  onCount?: (body: {
    counted_cash: string;
    approver_pin: string | null;
  }) => Promise<string | null>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function count(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (!onCount) return;
    setBusy(true);
    setError(
      await onCount({
        counted_cash: String(form.get("counted") ?? ""),
        approver_pin: String(form.get("approver_pin") ?? "") || null,
      }),
    );
    setBusy(false);
  }

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  const lines: [string, string][] = [
    ["Starting cash", money(drawer.opening_cash)],
    ["Cash sales", money(drawer.cash_sales)],
    ["Paid in", money(drawer.pay_in)],
    ["Paid out", money(drawer.pay_out)],
    ["Safe drops", money(drawer.drops)],
    ["Expected", money(drawer.expected_cash)],
    ["Counted", money(drawer.counted_cash)],
  ];
  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <div className="dialog-in relative max-h-[90vh] w-full max-w-lg space-y-5 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl">
        <div>
          <h2 className="text-lg font-bold text-navy">
            {drawer.register_name} · {drawer.branch_name}
          </h2>
          <p className="text-xs text-muted">
            {dateTime(drawer.opened_at)} by {drawer.opened_by ?? "—"}
            {drawer.closed_at
              ? drawer.auto_closed
                ? ` → ${dateTime(drawer.closed_at)}, ended by itself${drawer.closed_by ? ` · counted by ${drawer.closed_by}` : ""}`
                : ` → ${dateTime(drawer.closed_at)} by ${drawer.closed_by ?? "—"}`
              : " · still open"}
            {drawer.close_approved_by &&
              ` · difference approved by ${drawer.close_approved_by}`}
          </p>
        </div>
        <dl className="divide-y divide-slate-100 text-sm">
          {lines.map(([label, value]) => (
            <div key={label} className="flex justify-between py-2">
              <dt className="text-muted">{label}</dt>
              <dd className="font-semibold tabular-nums text-navy">{value}</dd>
            </div>
          ))}
          {drawer.difference !== null && (
            <div className="flex justify-between py-2">
              <dt className="font-semibold text-navy">Difference</dt>
              <dd
                className={`font-bold tabular-nums ${differenceTone(drawer.difference)}`}
              >
                {money(drawer.difference)}
              </dd>
            </div>
          )}
        </dl>
        {onCount && drawer.closed_at && drawer.counted_cash === null && (
          <form
            onSubmit={count}
            className="space-y-3 rounded-xl bg-amber-50 p-4"
          >
            <p className="text-sm font-semibold text-amber-800">
              This drawer wasn&apos;t counted.
            </p>
            {error && <p className="text-sm text-rose-600">{error}</p>}
            <TextInput
              label="Cash counted ($)"
              name="counted"
              type="number"
              min={0}
              max={1000000}
              step="0.01"
              required
              inputMode="decimal"
            />
            {error?.includes("approval") && (
              <TextInput
                label="Manager PIN"
                name="approver_pin"
                type="password"
                inputMode="numeric"
                pattern="[0-9]{4}"
                maxLength={4}
                required
                autoComplete="off"
              />
            )}
            <SaveButton busy={busy}>Save count</SaveButton>
          </form>
        )}
        {drawer.note && (
          <p className="rounded-xl bg-slate-50 px-4 py-3 text-sm text-navy">
            {drawer.note}
          </p>
        )}
        <div>
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">
            Pay in / out
          </h3>
          {drawer.events.length === 0 ? (
            <p className="text-sm text-muted">None.</p>
          ) : (
            <ul className="divide-y divide-slate-100 text-sm">
              {drawer.events.map((e) => (
                <li
                  key={e.id}
                  className="flex items-start justify-between gap-4 py-2"
                >
                  <div className="min-w-0">
                    <p className="text-navy">
                      {e.kind === "count"
                        ? `Counted ${money(e.amount)}, expected ${money(e.expected)}`
                        : e.note}
                    </p>
                    {e.kind === "count" && e.note && (
                      <p className="text-xs text-muted">{e.note}</p>
                    )}
                    <p className="text-xs text-muted">
                      {EVENT_LABEL[e.kind]} · {dateTime(e.created_at)} ·{" "}
                      {e.user_name ?? "—"}
                      {e.approved_by && ` · approved by ${e.approved_by}`}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 font-semibold tabular-nums ${e.kind === "count" ? differenceTone(String(Number(e.amount) - Number(e.expected ?? 0))) : "text-navy"}`}
                  >
                    {e.kind === "count"
                      ? money(Number(e.amount) - Number(e.expected ?? 0))
                      : e.kind === "open"
                        ? ""
                        : money(e.amount)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
        <button
          onClick={onClose}
          className="h-10 w-full rounded-xl text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
        >
          Close
        </button>
      </div>
    </div>,
    document.body,
  );
}
