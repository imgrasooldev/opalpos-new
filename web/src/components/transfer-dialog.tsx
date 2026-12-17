"use client";

import { useEffect, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { SaveButton } from "@/components/form-bits";
import { useShop } from "@/components/shop-shell";
import { todayIso, type Department, type Move } from "@/lib/staff";

type Place = { id: string; name: string; is_active: boolean };

const field =
  "mt-1 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";

/** Move a person to another location and/or department, now or from a later date. */
export function TransferDialog({
  person,
  places,
  departments,
  onClose,
  onDone,
}: {
  person: {
    id: string;
    name: string;
    home_branch_id: string | null;
    department_id: string | null;
  };
  places: Place[];
  departments: Department[];
  onClose: () => void;
  onDone: (move: Move) => Promise<void>;
}) {
  const { request } = useShop();
  const open = places.filter((p) => p.is_active);
  const [branchId, setBranchId] = useState(
    person.home_branch_id ?? open[0]?.id ?? "",
  );
  const [when, setWhen] = useState(todayIso());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Set when they are clocked in: transferring now ends that shift (they clock in again there).
  const [clockedIn, setClockedIn] = useState<string | null>(null);
  const choices = departments.filter(
    (d) => d.branch_id === branchId && d.is_active,
  );
  const later = when > todayIso();

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    const {
      data,
      error: failed,
      code,
    } = await request<Move>("POST", `team/users/${person.id}/transfer`, {
      branch_id: branchId,
      department_id: String(form.get("department_id") ?? "") || null,
      // Today means now, in the shop's own time zone (the browser's day may differ).
      effective_on: later ? when : null,
      keep_access: form.get("keep_access") === "on",
      reason: String(form.get("reason") ?? "").trim() || null,
      end_shift: Boolean(clockedIn),
    });
    setBusy(false);
    if (code === "clocked_in") {
      setClockedIn(failed);
      setError(null);
      return;
    }
    if (failed || !data) {
      setError(failed ?? "Couldn't transfer");
      return;
    }
    await onDone(data);
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
    >
      <div
        className="absolute inset-0 bg-navy/40 backdrop-blur-sm"
        onClick={onClose}
      />
      <form
        onSubmit={submit}
        className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-2xl"
      >
        <div>
          <h2 className="text-lg font-bold text-navy">
            Transfer {person.name}
          </h2>
          <p className="mt-1 text-sm text-muted">
            Their past shifts and sales stay where they happened.
          </p>
        </div>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <label className="block text-sm font-semibold text-navy">
          New location
          <select
            value={branchId}
            onChange={(e) => setBranchId(e.target.value)}
            className={field}
          >
            {open.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-sm font-semibold text-navy">
          Department
          <select
            key={branchId}
            name="department_id"
            defaultValue={
              choices.some((d) => d.id === person.department_id)
                ? (person.department_id ?? "")
                : ""
            }
            className={field}
          >
            <option value="">No department</option>
            {choices.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-sm font-semibold text-navy">
          From
          <input
            type="date"
            value={when}
            min={todayIso()}
            onChange={(e) => setWhen(e.target.value || todayIso())}
            className={field}
          />
          <span className="mt-1 block text-xs font-normal text-muted">
            {later
              ? "It happens by itself on that day (if they are clocked in, as soon as they clock out)."
              : "Today: it happens right away."}
          </span>
        </label>
        <label className="flex items-start gap-2 text-sm text-navy">
          <input
            type="checkbox"
            name="keep_access"
            className="mt-0.5 h-4 w-4 accent-[#3056d3]"
          />
          <span>
            Keep access to their current locations
            <span className="block text-xs text-muted">
              So they can still cover shifts there.
            </span>
          </span>
        </label>
        <label className="block text-sm font-semibold text-navy">
          Reason (optional)
          <input
            name="reason"
            maxLength={200}
            placeholder="e.g. Short staffed at Uptown"
            className={field}
          />
        </label>
        {clockedIn && !later && (
          <p className="rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-900 ring-1 ring-amber-200">
            {clockedIn} The cash drawer they used stays open for the others on
            that register.
          </p>
        )}
        <div className="flex justify-end gap-3 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>
            {later
              ? "Schedule transfer"
              : clockedIn
                ? "End shift and transfer"
                : "Transfer now"}
          </SaveButton>
        </div>
      </form>
    </div>,
    document.body,
  );
}
