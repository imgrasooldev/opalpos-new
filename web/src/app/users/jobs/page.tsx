"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { money } from "@/lib/catalog";
import type { Job } from "@/lib/staff";

const BUTTON =
  "rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ring-slate-200 hover:bg-slate-50";

export default function JobsPage() {
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [editing, setEditing] = useState<Job | "new" | null>(null);
  const canView = can(me, "users.view");
  const canEdit = can(me, "users.edit");
  const seePay = can(me, "pay.view");
  const setPay = can(me, "pay.edit");

  const load = useCallback(async () => {
    const { data } = await request<Job[]>("GET", "jobs");
    setJobs(data ?? []);
  }, [request]);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    request<Job[]>("GET", "jobs").then(
      ({ data }) => live && setJobs(data ?? []),
    );
    return () => {
      live = false;
    };
  }, [me, canView, request]);

  async function remove(job: Job) {
    const ok = await feedback.confirm({
      title: `Delete ${job.name}?`,
      message: "People who do this job lose it. This can't be undone.",
      confirmLabel: "Delete",
      danger: true,
    });
    if (!ok) return;
    const { error } = await request("DELETE", `jobs/${job.id}`);
    if (error) feedback.toast(error, "error");
    else {
      feedback.toast(`${job.name} deleted`);
      await load();
    }
  }

  async function toggle(job: Job) {
    const { error } = await request("PATCH", `jobs/${job.id}`, {
      is_active: !job.is_active,
    });
    if (error) feedback.toast(error, "error");
    else await load();
  }

  return (
    <ShopShell
      shop={shop}
      active="/users/jobs"
      title="Jobs"
      subtitle="The kinds of work people do and their usual hourly pay, e.g. Cashier $15 and Shift lead $18. Staff pick the job when they clock in."
      breadcrumb={["Home", "User management", "Jobs"]}
      actions={
        canEdit && (
          <button
            onClick={() => setEditing("new")}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="plus" className="h-4 w-4" />
            Add job
          </button>
        )
      }
    >
      {me && !canView ? (
        <NoAccess what="jobs" />
      ) : (
        <Card flush>
          <ul className="divide-y divide-slate-100">
            {jobs === null && (
              <li className="px-6 py-6">
                <div className="h-10 animate-pulse rounded-xl bg-slate-100" />
              </li>
            )}
            {jobs?.length === 0 && (
              <li className="px-6 py-12 text-center text-sm text-muted">
                No jobs yet. Add one, then give people their jobs on the Users
                page.
              </li>
            )}
            {jobs?.map((job) => (
              <li
                key={job.id}
                className={`flex flex-wrap items-center gap-x-4 gap-y-2 px-6 py-3 text-sm ${
                  job.is_active ? "" : "bg-slate-50/60 text-muted"
                }`}
              >
                <div className="min-w-0 flex-1">
                  <p className="font-semibold text-navy">
                    {job.name}
                    {!job.is_active && (
                      <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-500">
                        Off
                      </span>
                    )}
                  </p>
                  <p className="text-xs text-muted">
                    {seePay &&
                      (job.hourly_rate
                        ? `${money(job.hourly_rate)} an hour · `
                        : "No rate · ")}
                    {job.people} {job.people === 1 ? "person" : "people"}
                  </p>
                </div>
                {canEdit && (
                  <div className="flex gap-2">
                    <button
                      onClick={() => setEditing(job)}
                      className={`${BUTTON} text-navy`}
                    >
                      Edit
                    </button>
                    <button
                      onClick={() => toggle(job)}
                      className={`${BUTTON} text-navy`}
                    >
                      {job.is_active ? "Turn off" : "Turn on"}
                    </button>
                    <button
                      onClick={() => remove(job)}
                      className={`${BUTTON} text-rose-600`}
                    >
                      Delete
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {editing && (
        <JobDialog
          job={editing === "new" ? null : editing}
          setPay={setPay}
          onClose={() => setEditing(null)}
          save={(body) =>
            editing === "new"
              ? request<Job>("POST", "jobs", body)
              : request<Job>("PATCH", `jobs/${editing.id}`, body)
          }
          onSaved={async (saved) => {
            setEditing(null);
            feedback.toast(`${saved.name} saved`);
            await load();
          }}
        />
      )}
    </ShopShell>
  );
}

function JobDialog({
  job,
  setPay,
  onClose,
  save,
  onSaved,
}: {
  job: Job | null;
  setPay: boolean;
  onClose: () => void;
  save: (
    body: Record<string, unknown>,
  ) => Promise<{ data: Job | null; error: string | null }>;
  onSaved: (saved: Job) => Promise<void>;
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
    const body: Record<string, unknown> = {
      name: String(form.get("name") ?? "").trim(),
    };
    if (setPay) body.hourly_rate = String(form.get("rate") ?? "") || null;
    setBusy(true);
    setError(null);
    const { data, error: failed } = await save(body);
    setBusy(false);
    if (failed || !data) {
      setError(failed ?? "Couldn't save");
      return;
    }
    await onSaved(data);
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
        className="dialog-in relative w-full max-w-sm space-y-4 rounded-2xl bg-white p-6 shadow-2xl"
      >
        <h2 className="text-lg font-bold text-navy">
          {job ? "Edit job" : "Add job"}
        </h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <TextInput
          label="Name"
          name="name"
          defaultValue={job?.name}
          required
          maxLength={60}
          autoFocus
          placeholder="e.g. Shift lead"
        />
        {setPay && (
          <TextInput
            label="Hourly pay ($, optional)"
            name="rate"
            type="number"
            min={0}
            max={1000}
            step="0.01"
            defaultValue={job?.hourly_rate ?? ""}
            hint="A person can have their own rate instead. Changing it doesn't change shifts already worked."
          />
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
            {job ? "Save changes" : "Add job"}
          </SaveButton>
        </div>
      </form>
    </div>,
    document.body,
  );
}
