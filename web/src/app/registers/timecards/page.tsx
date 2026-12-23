"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { exportOf, TablePager, useLocalPages } from "@/components/data-table";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { money } from "@/lib/catalog";
import { dateTime, localInput, type TimeEntry } from "@/lib/registers";
import { num, stamp, type ExportColumn } from "@/lib/export";

type Option = { id: string; name: string };
type Page = {
  items: TimeEntry[];
  total_hours: string;
  /** Null for people without pay.view. */
  total_pay: string | null;
};

const FILTER =
  "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";

export default function TimecardsPage() {
  const shop = useShop();
  const { request, me } = shop;
  const feedback = useFeedback();
  const [people, setPeople] = useState<Option[]>([]);
  const [places, setPlaces] = useState<Option[]>([]);
  const [userId, setUserId] = useState("");
  const [branchId, setBranchId] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState<Page | null>(null);
  const [editing, setEditing] = useState<TimeEntry | null>(null);
  const [version, setVersion] = useState(0);
  const allowed = can(me, "timecards.view");
  const canFix = can(me, "timecards.edit");
  const showPay = page?.total_pay !== null && page?.total_pay !== undefined;

  useEffect(() => {
    if (!me || !allowed) return;
    let active = true;
    Promise.all([
      request<Option[]>("GET", "branches"),
      can(me, "users.view")
        ? request<Option[]>("GET", "team/users")
        : Promise.resolve({ data: [] as Option[] }),
    ]).then(([placeList, userList]) => {
      if (!active) return;
      setPlaces(placeList.data ?? []);
      setPeople(userList.data ?? []);
    });
    return () => {
      active = false;
    };
  }, [request, me, allowed]);

  useEffect(() => {
    if (!me || !allowed) return;
    let active = true;
    const query = new URLSearchParams();
    if (userId) query.set("user_id", userId);
    if (branchId) query.set("branch_id", branchId);
    if (from) query.set("date_from", from);
    if (to) query.set("date_to", to);
    request<Page>("GET", `timecards?${query}`).then(
      ({ data }) =>
        active &&
        setPage(data ?? { items: [], total_hours: "0", total_pay: null }),
    );
    return () => {
      active = false;
    };
  }, [request, me, allowed, userId, branchId, from, to, version]);

  const list = useLocalPages(
    "timecards",
    page?.items,
    [userId, branchId, from, to].join("|"),
    50,
  );

  const reload = useCallback(() => setVersion((v) => v + 1), []);

  async function remove(entry: TimeEntry) {
    const ok = await feedback.confirm({
      title: "Delete this shift?",
      message: `${entry.user_name}, ${dateTime(entry.clock_in)}. This can't be undone.`,
      confirmLabel: "Delete",
      danger: true,
    });
    if (!ok) return;
    const { error } = await request("DELETE", `timecards/${entry.id}`);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast("Shift deleted");
    reload();
  }

  return (
    <ShopShell
      shop={shop}
      active="/registers/timecards"
      title="Timecards"
      subtitle="Clock in and clock out times of your staff, per location."
      breadcrumb={["Home", "Registers", "Timecards"]}
    >
      {me && !allowed ? (
        <NoAccess what="timecards" />
      ) : (
        <Card
          flush
          title={
            page
              ? `${Number(page.total_hours).toFixed(2)} hours${
                  page.total_pay !== null ? ` · ${money(page.total_pay)}` : ""
                }`
              : "Timecards"
          }
          subtitle={
            page
              ? `${page.items.length} shift${page.items.length === 1 ? "" : "s"}; open shifts aren't counted`
              : undefined
          }
        >
          <div className="flex flex-wrap items-center gap-3 px-6 py-4">
            {people.length > 0 && (
              <select
                value={userId}
                onChange={(e) => setUserId(e.target.value)}
                aria-label="Person"
                className={FILTER}
              >
                <option value="">Everyone</option>
                {people.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            )}
            <select
              value={branchId}
              onChange={(e) => setBranchId(e.target.value)}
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
            <label className="flex items-center gap-2 text-xs text-muted">
              From
              <input
                type="date"
                value={from}
                onChange={(e) => setFrom(e.target.value)}
                className={FILTER}
              />
            </label>
            <label className="flex items-center gap-2 text-xs text-muted">
              To
              <input
                type="date"
                value={to}
                onChange={(e) => setTo(e.target.value)}
                className={FILTER}
              />
            </label>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="border-y border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-6 py-3">Person</th>
                  <th className="px-4 py-3">Location</th>
                  <th className="px-4 py-3">Clock in</th>
                  <th className="px-4 py-3">Clock out</th>
                  <th className="px-4 py-3">Job</th>
                  <th className="px-4 py-3 text-right">Hours</th>
                  {showPay && <th className="px-4 py-3 text-right">Pay</th>}
                  <th className="px-6 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!page &&
                  [0, 1, 2].map((i) => (
                    <tr key={i}>
                      <td colSpan={showPay ? 8 : 7} className="px-6 py-3">
                        <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  ))}
                {page?.items.length === 0 && (
                  <tr>
                    <td
                      colSpan={showPay ? 8 : 7}
                      className="px-6 py-10 text-center text-muted"
                    >
                      No shifts. Staff clock in on a register (Registers → This
                      register).
                    </td>
                  </tr>
                )}
                {list.rows?.map((e) => (
                  <tr key={e.id}>
                    <td className="px-6 py-3 font-semibold text-navy">
                      {e.user_name}
                      {e.edited && (
                        <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-semibold text-muted">
                          Edited
                        </span>
                      )}
                      {e.note && (
                        <p className="text-xs font-normal text-muted">
                          {e.note}
                        </p>
                      )}
                    </td>
                    <td className="px-4 py-3">{e.branch_name}</td>
                    <td className="px-4 py-3">{dateTime(e.clock_in)}</td>
                    <td className="px-4 py-3">
                      {e.clock_out ? (
                        dateTime(e.clock_out)
                      ) : (
                        <span className="rounded-full bg-teal/10 px-2.5 py-1 text-xs font-semibold text-teal">
                          Clocked in
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {e.job_name ?? <span className="text-slate-300">—</span>}
                      {e.hourly_rate && (
                        <span className="block text-muted">
                          {money(e.hourly_rate)}/hr
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">
                      {e.hours ? Number(e.hours).toFixed(2) : "—"}
                    </td>
                    {showPay && (
                      <td className="px-4 py-3 text-right font-semibold tabular-nums text-navy">
                        {e.pay ? money(e.pay) : "—"}
                      </td>
                    )}
                    <td className="px-6 py-3">
                      {canFix && (
                        <div className="flex justify-end gap-2">
                          <button
                            onClick={() => setEditing(e)}
                            className="rounded-lg px-3 py-1.5 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                          >
                            Edit
                          </button>
                          <button
                            onClick={() => remove(e)}
                            className="rounded-lg px-3 py-1.5 text-xs font-semibold text-rose-600 ring-1 ring-slate-200 hover:bg-slate-50"
                          >
                            Delete
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <TablePager
            {...list.pager}
            exportAs={exportOf(
              "timecards",
              [
                ["Person", (e: TimeEntry) => e.user_name],
                ["Location", (e) => e.branch_name],
                ["Clock in", (e) => stamp(e.clock_in)],
                ["Clock out", (e) => stamp(e.clock_out)],
                ["Job", (e) => e.job_name],
                ["Hours", (e) => num(e.hours)],
                ...(showPay
                  ? ([
                      ["Hourly rate", (e) => num(e.hourly_rate)],
                      ["Pay", (e) => num(e.pay)],
                    ] as ExportColumn<TimeEntry>[])
                  : []),
                ["Note", (e) => e.note],
              ],
              () => page?.items ?? null,
            )}
          />
        </Card>
      )}
      {editing && (
        <EntryDialog
          entry={editing}
          onClose={() => setEditing(null)}
          save={(body) => request("PUT", `timecards/${editing.id}`, body)}
          onSaved={() => {
            setEditing(null);
            feedback.toast("Shift saved");
            reload();
          }}
        />
      )}
    </ShopShell>
  );
}

function EntryDialog({
  entry,
  onClose,
  save,
  onSaved,
}: {
  entry: TimeEntry;
  onClose: () => void;
  save: (body: unknown) => Promise<{ error: string | null }>;
  onSaved: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const clockIn = String(form.get("clock_in") ?? "");
    const clockOut = String(form.get("clock_out") ?? "");
    setBusy(true);
    setError(null);
    const { error: failed } = await save({
      clock_in: new Date(clockIn).toISOString(),
      clock_out: clockOut ? new Date(clockOut).toISOString() : null,
      note: String(form.get("note") ?? "").trim() || null,
    });
    setBusy(false);
    if (failed) {
      setError(failed);
      return;
    }
    onSaved();
  }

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
      <form
        onSubmit={submit}
        className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-2xl"
      >
        <div>
          <h2 className="text-lg font-bold text-navy">Edit shift</h2>
          <p className="text-xs text-muted">
            {entry.user_name} · {entry.branch_name}
          </p>
        </div>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <TextInput
          label="Clock in"
          name="clock_in"
          type="datetime-local"
          defaultValue={localInput(entry.clock_in)}
          required
        />
        <TextInput
          label="Clock out"
          name="clock_out"
          type="datetime-local"
          defaultValue={localInput(entry.clock_out)}
          required={entry.clock_out !== null}
          hint={
            entry.clock_out
              ? undefined
              : "Still clocked in. Fill this in if they forgot to clock out."
          }
        />
        <TextInput
          label="Note (optional)"
          name="note"
          defaultValue={entry.note ?? ""}
          maxLength={200}
          placeholder="e.g. Forgot to clock out"
        />
        <div className="flex justify-end gap-3 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>Save shift</SaveButton>
        </div>
      </form>
    </div>,
    document.body,
  );
}
