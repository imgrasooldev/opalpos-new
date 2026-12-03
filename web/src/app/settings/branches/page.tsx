"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { ShopShell, useShop } from "@/components/shop-shell";

type Branch = { id: string; name: string; address: string | null; is_active: boolean; created_at: string };

export default function BranchesPage() {
  const shop = useShop();
  const { request, me } = shop;
  const feedback = useFeedback();
  const [branches, setBranches] = useState<Branch[] | null>(null);
  const [editing, setEditing] = useState<Branch | "new" | null>(null);
  const isOwner = me?.role === "owner";
  const canEdit = me?.role === "owner" || me?.role === "manager";

  const load = useCallback(async () => {
    const { data } = await request<Branch[]>("GET", "branches");
    setBranches(data ?? []);
  }, [request]);

  useEffect(() => {
    let active = true;
    request<Branch[]>("GET", "branches").then(({ data }) => active && setBranches(data ?? []));
    return () => {
      active = false;
    };
  }, [request]);

  async function toggle(branch: Branch) {
    const turningOff = branch.is_active;
    const ok = await feedback.confirm({
      title: turningOff ? `Close ${branch.name}?` : `Open ${branch.name} again?`,
      message: turningOff
        ? "It stays in your reports, but staff can't pick it for new sales."
        : "Staff can pick this branch again.",
      confirmLabel: turningOff ? "Close branch" : "Open branch",
      danger: turningOff,
    });
    if (!ok) return;
    const { error } = await request("PATCH", `branches/${branch.id}`, { is_active: !branch.is_active });
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(turningOff ? `${branch.name} closed` : `${branch.name} is open`);
    await load();
  }

  const activeCount = branches?.filter((b) => b.is_active).length ?? 0;

  return (
    <ShopShell
      shop={shop}
      active="/settings/branches"
      title="Branches"
      subtitle="Every location of your shop."
      breadcrumb={["Home", "Business", "Branches"]}
      actions={
        isOwner && (
          <button
            onClick={() => setEditing("new")}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="plus" className="h-4 w-4" />
            Add branch
          </button>
        )
      }
    >
      <Card
        title={branches ? `${branches.length} branch${branches.length === 1 ? "" : "es"}` : "Branches"}
        subtitle={branches ? `${activeCount} open` : undefined}
        flush
      >
        <ul className="divide-y divide-slate-100">
          {!branches &&
            [0, 1].map((i) => (
              <li key={i} className="px-6 py-4">
                <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
              </li>
            ))}
          {branches?.map((branch) => (
            <li key={branch.id} className="flex flex-wrap items-center gap-4 px-6 py-4">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
                <Icon name="store" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold text-navy">{branch.name}</p>
                <p className="truncate text-xs text-muted">{branch.address || "No address yet"}</p>
              </div>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${
                  branch.is_active ? "bg-teal/10 text-teal" : "bg-slate-100 text-muted"
                }`}
              >
                <span className={`h-1.5 w-1.5 rounded-full ${branch.is_active ? "bg-teal" : "bg-slate-400"}`} />
                {branch.is_active ? "Open" : "Closed"}
              </span>
              {canEdit && (
                <div className="flex gap-2">
                  <button
                    onClick={() => setEditing(branch)}
                    className="rounded-lg px-3 py-1.5 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                  >
                    Edit
                  </button>
                  <button
                    onClick={() => toggle(branch)}
                    disabled={branch.is_active && activeCount <= 1}
                    title={branch.is_active && activeCount <= 1 ? "You need at least one open branch" : undefined}
                    className="rounded-lg px-3 py-1.5 text-xs font-semibold text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40"
                  >
                    {branch.is_active ? "Close" : "Open"}
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </Card>

      {editing && (
        <BranchDialog
          branch={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={async (message) => {
            setEditing(null);
            feedback.toast(message);
            await load();
          }}
          save={(body) =>
            editing === "new"
              ? request<Branch>("POST", "branches", body)
              : request<Branch>("PATCH", `branches/${editing.id}`, body)
          }
        />
      )}
    </ShopShell>
  );
}

function BranchDialog({
  branch,
  onClose,
  onSaved,
  save,
}: {
  branch: Branch | null;
  onClose: () => void;
  onSaved: (message: string) => Promise<void>;
  save: (body: { name: string; address: string | null }) => Promise<{ error: string | null }>;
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
    setBusy(true);
    setError(null);
    const name = (form.get("name") as string).trim();
    const result = await save({ name, address: (form.get("address") as string).trim() || null });
    setBusy(false);
    if (result.error) {
      setError(result.error);
      return;
    }
    await onSaved(branch ? `${name} saved` : `${name} added`);
  }

  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <div className="absolute inset-0 bg-navy/40 backdrop-blur-sm" onClick={onClose} />
      <form onSubmit={submit} className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-2xl">
        <h2 className="text-lg font-bold text-navy">{branch ? "Edit branch" : "Add branch"}</h2>
        {error && <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">{error}</p>}
        <TextInput
          label="Branch name"
          name="name"
          defaultValue={branch?.name}
          required
          minLength={2}
          autoFocus
          placeholder="e.g. Downtown"
        />
        <TextInput
          label="Address"
          name="address"
          defaultValue={branch?.address ?? ""}
          placeholder="e.g. 1200 Congress Ave, Austin, TX 78701"
        />
        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>{branch ? "Save changes" : "Add branch"}</SaveButton>
        </div>
      </form>
    </div>
  );
}
