"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import type { Department } from "@/lib/staff";

type Place = { id: string; name: string; is_active: boolean };
type Person = {
  id: string;
  name: string;
  is_owner: boolean;
  pin_login: boolean;
  is_active: boolean;
  branch_ids: string[];
};

const BUTTON =
  "rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ring-slate-200 hover:bg-slate-50";
const field =
  "mt-1 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";

export default function DepartmentsPage() {
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const [departments, setDepartments] = useState<Department[] | null>(null);
  const [places, setPlaces] = useState<Place[]>([]);
  const [people, setPeople] = useState<Person[]>([]);
  const [editing, setEditing] = useState<Department | "new" | null>(null);
  const canView = can(me, "users.view");
  const canEdit = can(me, "branches.edit");

  const load = useCallback(async () => {
    const { data } = await request<Department[]>("GET", "departments");
    setDepartments(data ?? []);
  }, [request]);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    Promise.all([
      request<Department[]>("GET", "departments"),
      request<Place[]>("GET", "branches"),
      request<Person[]>("GET", "team/users"),
    ]).then(([d, p, u]) => {
      if (!live) return;
      setDepartments(d.data ?? []);
      setPlaces(p.data ?? []);
      setPeople(u.data ?? []);
    });
    return () => {
      live = false;
    };
  }, [me, canView, request]);

  async function remove(department: Department) {
    const ok = await feedback.confirm({
      title: `Delete ${department.name}?`,
      message:
        "Its registers and past shifts stay, without a department. To keep it for the record, turn it off instead.",
      confirmLabel: "Delete",
      danger: true,
    });
    if (!ok) return;
    const { error } = await request("DELETE", `departments/${department.id}`);
    if (error) feedback.toast(error, "error");
    else {
      feedback.toast(`${department.name} deleted`);
      await load();
    }
  }

  async function toggle(department: Department) {
    const { error } = await request("PATCH", `departments/${department.id}`, {
      is_active: !department.is_active,
    });
    if (error) feedback.toast(error, "error");
    else await load();
  }

  const groups = places
    .map((place) => ({
      place,
      list: departments?.filter((d) => d.branch_id === place.id) ?? [],
    }))
    .filter((g) => g.place.is_active || g.list.length > 0);

  return (
    <ShopShell
      shop={shop}
      active="/users/departments"
      title="Departments"
      subtitle="Split a location into parts with their own staff and manager, e.g. Vape counter and Smoke shop. Optional: a location without departments works as before."
      breadcrumb={["Home", "User management", "Departments"]}
      actions={
        canEdit && (
          <button
            onClick={() => setEditing("new")}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="plus" className="h-4 w-4" />
            Add department
          </button>
        )
      }
    >
      {me && !canView ? (
        <NoAccess what="departments" />
      ) : (
        <div className="space-y-6">
          {departments === null && (
            <Card>
              <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
            </Card>
          )}
          {departments &&
            groups.map(({ place, list }) => (
              <Card key={place.id} title={place.name} flush>
                {list.length === 0 ? (
                  <p className="px-6 pb-6 text-sm text-muted">
                    No departments. Everyone here works for the whole location.
                  </p>
                ) : (
                  <ul className="divide-y divide-slate-100 border-t border-slate-100">
                    {list.map((d) => (
                      <li
                        key={d.id}
                        className={`flex flex-wrap items-center gap-x-4 gap-y-2 px-6 py-3 text-sm ${
                          d.is_active ? "" : "bg-slate-50/60 text-muted"
                        }`}
                      >
                        <div className="min-w-0 flex-1">
                          <p className="font-semibold text-navy">
                            {d.name}
                            {!d.is_active && (
                              <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-500">
                                Off
                              </span>
                            )}
                          </p>
                          <p className="text-xs text-muted">
                            {d.manager_name
                              ? `Manager: ${d.manager_name}`
                              : "No manager"}
                            {` · ${d.staff} ${d.staff === 1 ? "person" : "people"}`}
                            {d.registers > 0 &&
                              ` · ${d.registers} register${d.registers === 1 ? "" : "s"}`}
                          </p>
                        </div>
                        {canEdit && (
                          <div className="flex gap-2">
                            <button
                              onClick={() => setEditing(d)}
                              className={`${BUTTON} text-navy`}
                            >
                              Edit
                            </button>
                            <button
                              onClick={() => toggle(d)}
                              className={`${BUTTON} text-navy`}
                            >
                              {d.is_active ? "Turn off" : "Turn on"}
                            </button>
                            <button
                              onClick={() => remove(d)}
                              className={`${BUTTON} text-rose-600`}
                            >
                              Delete
                            </button>
                          </div>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            ))}
        </div>
      )}

      {editing && (
        <DepartmentDialog
          department={editing === "new" ? null : editing}
          places={places}
          people={people}
          onClose={() => setEditing(null)}
          save={(body) =>
            editing === "new"
              ? request<Department>("POST", "departments", body)
              : request<Department>("PATCH", `departments/${editing.id}`, body)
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

function DepartmentDialog({
  department,
  places,
  people,
  onClose,
  save,
  onSaved,
}: {
  department: Department | null;
  places: Place[];
  people: Person[];
  onClose: () => void;
  save: (
    body: Record<string, unknown>,
  ) => Promise<{ data: Department | null; error: string | null }>;
  onSaved: (saved: Department) => Promise<void>;
}) {
  const [branchId, setBranchId] = useState(
    department?.branch_id ?? places.find((p) => p.is_active)?.id ?? "",
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Managers log in with a password and work at this location.
  const managers = people.filter(
    (p) =>
      p.is_active &&
      !p.pin_login &&
      (p.is_owner ||
        p.branch_ids.length === 0 ||
        p.branch_ids.includes(branchId)),
  );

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
      manager_id: String(form.get("manager_id") ?? "") || null,
    };
    if (!department) body.branch_id = branchId;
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
        className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-2xl"
      >
        <h2 className="text-lg font-bold text-navy">
          {department ? "Edit department" : "Add department"}
        </h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <TextInput
          label="Name"
          name="name"
          defaultValue={department?.name}
          required
          maxLength={60}
          autoFocus
          placeholder="e.g. Vape counter"
        />
        <label className="block text-sm font-semibold text-navy">
          Location
          <select
            value={branchId}
            onChange={(e) => setBranchId(e.target.value)}
            disabled={Boolean(department)}
            className={`${field} disabled:bg-slate-50`}
          >
            {places
              .filter((p) => p.is_active || p.id === department?.branch_id)
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
          </select>
        </label>
        <label className="block text-sm font-semibold text-navy">
          Manager
          <select
            key={branchId}
            name="manager_id"
            defaultValue={department?.manager_id ?? ""}
            className={field}
          >
            <option value="">No manager</option>
            {managers.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          <span className="mt-1 block text-xs font-normal text-muted">
            The department&apos;s staff can switch in with their PIN on the
            manager&apos;s device.
          </span>
        </label>
        <div className="flex justify-end gap-3 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>
            {department ? "Save changes" : "Add department"}
          </SaveButton>
        </div>
      </form>
    </div>,
    document.body,
  );
}
