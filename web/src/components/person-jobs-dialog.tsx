"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { SaveButton } from "@/components/form-bits";
import { can, useShop } from "@/components/shop-shell";
import { money } from "@/lib/catalog";
import type { Job, PersonJob } from "@/lib/staff";

/** Pick the jobs a person does, each at the job's rate or their own. */
export function PersonJobsDialog({
  person,
  jobs,
  onClose,
  onSaved,
}: {
  person: { id: string; name: string; jobs: PersonJob[] };
  jobs: Job[];
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const { me, request } = useShop();
  const setPay = can(me, "pay.edit");
  const [picked, setPicked] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      (person.jobs ?? []).map((j) => [j.job_id, j.hourly_rate ?? ""]),
    ),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const shown = jobs.filter((j) => j.is_active || j.id in picked);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function save() {
    setBusy(true);
    setError(null);
    const { error: failed } = await request(
      "PUT",
      `team/users/${person.id}/jobs`,
      Object.entries(picked).map(([job_id, rate]) => ({
        job_id,
        hourly_rate: rate || null,
      })),
    );
    setBusy(false);
    if (failed) {
      setError(failed);
      return;
    }
    await onSaved();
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
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
        className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-2xl"
      >
        <div>
          <h2 className="text-lg font-bold text-navy">
            {person.name}&apos;s jobs
          </h2>
          <p className="mt-1 text-sm text-muted">
            With more than one job they pick one when they clock in.
          </p>
        </div>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        {shown.length === 0 ? (
          <p className="text-sm text-muted">
            No jobs yet. Add them in User management → Jobs.
          </p>
        ) : (
          <ul className="divide-y divide-slate-100 rounded-xl ring-1 ring-slate-200">
            {shown.map((job) => {
              const on = job.id in picked;
              return (
                <li key={job.id} className="flex items-center gap-3 px-4 py-3">
                  <label className="flex min-w-0 flex-1 items-center gap-3 text-sm text-navy">
                    <input
                      type="checkbox"
                      checked={on}
                      onChange={() => {
                        const next = { ...picked };
                        if (on) delete next[job.id];
                        else next[job.id] = "";
                        setPicked(next);
                      }}
                      className="h-4 w-4 accent-[#3056d3]"
                    />
                    <span className="min-w-0">
                      <span className="font-semibold">{job.name}</span>
                      {job.hourly_rate && (
                        <span className="block text-xs text-muted">
                          Usual pay {money(job.hourly_rate)}/hr
                        </span>
                      )}
                    </span>
                  </label>
                  {on && setPay && (
                    <input
                      type="number"
                      min={0}
                      max={1000}
                      step="0.01"
                      value={picked[job.id]}
                      onChange={(e) =>
                        setPicked({ ...picked, [job.id]: e.target.value })
                      }
                      placeholder="Own rate"
                      aria-label={`${person.name}'s own rate for ${job.name}`}
                      className="h-9 w-28 rounded-lg border border-slate-200 px-2 text-sm text-navy outline-none focus:border-accent"
                    />
                  )}
                </li>
              );
            })}
          </ul>
        )}
        <div className="flex justify-end gap-3 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>Save jobs</SaveButton>
        </div>
      </form>
    </div>,
    document.body,
  );
}
