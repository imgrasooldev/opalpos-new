"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop, type Me } from "@/components/shop-shell";
import type { Role } from "@/lib/team";

type PermissionModule = { key: string; label: string; actions: string[] };

const BUTTON =
  "rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ring-slate-200 hover:bg-slate-50";

export default function RolesPage() {
  const shop = useShop();
  const { request, me } = shop;
  const feedback = useFeedback();
  const [roles, setRoles] = useState<Role[] | null>(null);
  const [modules, setModules] = useState<PermissionModule[]>([]);
  const [editing, setEditing] = useState<Role | "new" | null>(null);

  const load = useCallback(async () => {
    const { data } = await request<Role[]>("GET", "team/roles");
    setRoles(data ?? []);
  }, [request]);

  useEffect(() => {
    if (!me || !can(me, "roles.view")) return;
    let active = true;
    Promise.all([
      request<Role[]>("GET", "team/roles"),
      request<PermissionModule[]>("GET", "team/permissions"),
    ]).then(([roleList, moduleList]) => {
      if (!active) return;
      setRoles(roleList.data ?? []);
      setModules(moduleList.data ?? []);
    });
    return () => {
      active = false;
    };
  }, [request, me]);

  async function remove(role: Role) {
    const ok = await feedback.confirm({
      title: `Delete the ${role.name} role?`,
      message: "This can't be undone.",
      confirmLabel: "Delete role",
      danger: true,
    });
    if (!ok) return;
    const { error } = await request("DELETE", `team/roles/${role.id}`);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${role.name} deleted`);
    await load();
  }

  const total = modules.reduce((sum, m) => sum + m.actions.length, 0);

  return (
    <ShopShell
      shop={shop}
      active="/users/roles"
      title="Roles"
      subtitle="Make your own roles and choose what each one can do."
      breadcrumb={["Home", "User management", "Roles"]}
      actions={
        can(me, "roles.add") && (
          <button
            onClick={() => setEditing("new")}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="plus" className="h-4 w-4" />
            Add role
          </button>
        )
      }
    >
      {me && !can(me, "roles.view") ? (
        <NoAccess what="the shop's roles" />
      ) : (
        <Card
          title={
            roles
              ? `${roles.length} role${roles.length === 1 ? "" : "s"}`
              : "Roles"
          }
          subtitle="The owner always has every permission."
          flush
        >
          <ul className="divide-y divide-slate-100">
            {!roles &&
              [0, 1].map((i) => (
                <li key={i} className="px-6 py-4">
                  <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                </li>
              ))}
            {roles?.map((role) => (
              <li
                key={role.id}
                className="flex flex-wrap items-center gap-4 px-6 py-4"
              >
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
                  <Icon name={role.pin_login ? "lock" : "key"} />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold text-navy">
                    {role.name}
                  </p>
                  <p className="truncate text-xs text-muted">
                    {role.pin_login
                      ? "Logs in with a 4-digit PIN"
                      : "Logs in with a password"}{" "}
                    · {role.permissions.length} of {total || "…"} permissions ·{" "}
                    {role.users} {role.users === 1 ? "person" : "people"}
                  </p>
                </div>
                <div className="flex gap-2">
                  {can(me, "roles.edit") && me?.role_name !== role.name && (
                    <button
                      onClick={() => setEditing(role)}
                      className={`${BUTTON} text-navy`}
                    >
                      Edit
                    </button>
                  )}
                  {can(me, "roles.delete") && (
                    <button
                      onClick={() => remove(role)}
                      disabled={role.users > 0}
                      title={
                        role.users > 0
                          ? "People still have this role"
                          : undefined
                      }
                      className={`${BUTTON} text-rose-600 disabled:opacity-40`}
                    >
                      Delete
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {editing && me && (
        <RoleDialog
          me={me}
          role={editing === "new" ? null : editing}
          modules={modules}
          onClose={() => setEditing(null)}
          onSaved={async (message) => {
            setEditing(null);
            feedback.toast(message);
            await load();
          }}
          save={(body) =>
            editing === "new"
              ? request<Role>("POST", "team/roles", body)
              : request<Role>("PATCH", `team/roles/${editing.id}`, body)
          }
        />
      )}
    </ShopShell>
  );
}

const ACTION_LABELS: Record<string, string> = {
  view: "View",
  add: "Add",
  edit: "Edit",
  delete: "Delete",
};

function RoleDialog({
  me,
  role,
  modules,
  onClose,
  onSaved,
  save,
}: {
  me: Me;
  role: Role | null;
  modules: PermissionModule[];
  onClose: () => void;
  onSaved: (message: string) => Promise<void>;
  save: (body: Record<string, unknown>) => Promise<{ error: string | null }>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState<string[]>(role?.permissions ?? []);
  const [pinLogin, setPinLogin] = useState(role?.pin_login ?? false);
  const columns = ["view", "add", "edit", "delete"];

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  function toggle(key: string, on: boolean) {
    setPicked((list) => (on ? [...list, key] : list.filter((p) => p !== key)));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = (
      (new FormData(event.currentTarget).get("name") as string) ?? ""
    ).trim();
    setBusy(true);
    setError(null);
    const result = await save({
      name,
      permissions: picked,
      pin_login: pinLogin,
    });
    setBusy(false);
    if (result.error) {
      setError(result.error);
      return;
    }
    await onSaved(role ? `${name} saved` : `${name} added`);
  }

  return (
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
        className="dialog-in relative max-h-[92vh] w-full max-w-2xl space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
      >
        <h2 className="text-lg font-bold text-navy">
          {role ? `Edit ${role.name}` : "Add role"}
        </h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <TextInput
          label="Role name"
          name="name"
          maxLength={60}
          defaultValue={role?.name}
          required
          autoFocus
          placeholder="e.g. Supervisor"
        />

        <label className="flex items-start gap-3 rounded-xl border border-slate-200 p-4">
          <input
            type="checkbox"
            checked={pinLogin}
            onChange={(e) => setPinLogin(e.target.checked)}
            className="mt-0.5 h-4 w-4 accent-[#3056d3]"
          />
          <span>
            <span className="block text-sm font-semibold text-navy">
              Log in with a 4-digit PIN only
            </span>
            <span className="block text-xs text-muted">
              For cashiers: no password. They switch in with their PIN on a
              device an admin opened.
            </span>
          </span>
        </label>

        <div className="overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
              <tr>
                <th className="px-4 py-2.5 text-left">Permission</th>
                {columns.map((c) => (
                  <th key={c} className="px-3 py-2.5 text-center">
                    {ACTION_LABELS[c]}
                  </th>
                ))}
                <th className="px-3 py-2.5 text-center">All</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {modules.map((m) => {
                const keys = m.actions.map((a) => `${m.key}.${a}`);
                const grantable = keys.filter((k) => can(me, k));
                const allOn =
                  grantable.length > 0 &&
                  grantable.every((k) => picked.includes(k));
                return (
                  <tr key={m.key}>
                    <td className="px-4 py-2.5 font-medium text-navy">
                      {m.label}
                    </td>
                    {columns.map((c) => {
                      const key = `${m.key}.${c}`;
                      if (!m.actions.includes(c)) {
                        return (
                          <td
                            key={c}
                            className="px-3 py-2.5 text-center text-slate-200"
                          >
                            —
                          </td>
                        );
                      }
                      return (
                        <td key={c} className="px-3 py-2.5 text-center">
                          <input
                            type="checkbox"
                            aria-label={`${m.label}: ${ACTION_LABELS[c]}`}
                            checked={picked.includes(key)}
                            disabled={!can(me, key)}
                            title={
                              can(me, key)
                                ? undefined
                                : "You don't have this permission yourself"
                            }
                            onChange={(e) => toggle(key, e.target.checked)}
                            className="h-4 w-4 accent-[#3056d3] disabled:opacity-40"
                          />
                        </td>
                      );
                    })}
                    <td className="px-3 py-2.5 text-center">
                      <input
                        type="checkbox"
                        aria-label={`${m.label}: all`}
                        checked={allOn}
                        disabled={grantable.length === 0}
                        onChange={(e) =>
                          setPicked((list) =>
                            e.target.checked
                              ? [...new Set([...list, ...grantable])]
                              : list.filter((p) => !grantable.includes(p)),
                          )
                        }
                        className="h-4 w-4 accent-[#3056d3]"
                      />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-slate-400">
          More permissions (sales, products, reports) appear here as those parts
          of OpalPOS arrive.
        </p>

        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>
            {role ? "Save changes" : "Add role"}
          </SaveButton>
        </div>
      </form>
    </div>
  );
}
