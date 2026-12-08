"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop, type Me } from "@/components/shop-shell";
import type { Role } from "@/lib/team";

type Person = { id: string; name: string };
type User = {
  id: string;
  username: string;
  name: string;
  email: string | null;
  phone: string | null;
  is_owner: boolean;
  role_id: string | null;
  role_name: string;
  pin_login: boolean;
  has_pin: boolean;
  commission_percent: string | null;
  admins: Person[];
  is_active: boolean;
  last_login_at: string | null;
};

const BUTTON =
  "rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ring-slate-200 hover:bg-slate-50";

export default function UsersPage() {
  const shop = useShop();
  const { request, me } = shop;
  const feedback = useFeedback();
  const [users, setUsers] = useState<User[] | null>(null);
  const [roles, setRoles] = useState<Role[]>([]);
  const [admins, setAdmins] = useState<Person[]>([]);
  const [editing, setEditing] = useState<User | "new" | null>(null);
  const [query, setQuery] = useState("");

  const load = useCallback(async () => {
    const [list, roleList, adminList] = await Promise.all([
      request<User[]>("GET", "team/users"),
      request<Role[]>("GET", "team/roles"),
      request<Person[]>("GET", "team/admins"),
    ]);
    setUsers(list.data ?? []);
    setRoles(roleList.data ?? []);
    setAdmins(adminList.data ?? []);
  }, [request]);

  useEffect(() => {
    if (!me || !can(me, "users.view")) return;
    let active = true;
    Promise.all([
      request<User[]>("GET", "team/users"),
      request<Role[]>("GET", "team/roles"),
      request<Person[]>("GET", "team/admins"),
    ]).then(([list, roleList, adminList]) => {
      if (!active) return;
      setUsers(list.data ?? []);
      setRoles(roleList.data ?? []);
      setAdmins(adminList.data ?? []);
    });
    return () => {
      active = false;
    };
  }, [request, me]);

  async function remove(user: User) {
    const ok = await feedback.confirm({
      title: `Delete ${user.name}?`,
      message:
        "They can't log in any more. Their past work stays in your records. This can't be undone.",
      confirmLabel: "Delete user",
      danger: true,
    });
    if (!ok) return;
    const { error } = await request("DELETE", `team/users/${user.id}`);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${user.name} deleted`);
    await load();
  }

  const needle = query.trim().toLowerCase();
  const shown = users?.filter(
    (u) =>
      !needle ||
      [u.username, u.name, u.email ?? "", u.role_name].some((value) =>
        value.toLowerCase().includes(needle),
      ),
  );
  const canAdd = can(me, "users.add");
  const canEdit = can(me, "users.edit");
  const canDelete = can(me, "users.delete");

  return (
    <ShopShell
      shop={shop}
      active="/users"
      title="Users"
      subtitle="Everyone who works in your shop, their role and how they log in."
      breadcrumb={["Home", "User management", "Users"]}
      actions={
        canAdd && (
          <button
            onClick={() => setEditing("new")}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="plus" className="h-4 w-4" />
            Add user
          </button>
        )
      }
    >
      {me && !can(me, "users.view") ? (
        <NoAccess what="the shop's users" />
      ) : (
        <Card
          title={
            users
              ? `${users.length} user${users.length === 1 ? "" : "s"}`
              : "Users"
          }
          subtitle="Cashiers log in with a 4-digit PIN on a device an admin opened."
          flush
        >
          <div className="px-6 pb-4">
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search by name, username, email or role"
              className="h-10 w-full max-w-sm rounded-xl border border-slate-200 px-3 text-sm outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
            />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-left text-sm">
              <thead className="border-y border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-6 py-3">Username</th>
                  <th className="px-4 py-3">Name</th>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Email</th>
                  <th className="px-4 py-3 text-right">Sales commission (%)</th>
                  <th className="px-4 py-3">Assigned admin</th>
                  <th className="px-6 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!shown &&
                  [0, 1, 2].map((i) => (
                    <tr key={i}>
                      <td colSpan={7} className="px-6 py-3">
                        <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  ))}
                {shown?.length === 0 && (
                  <tr>
                    <td
                      colSpan={7}
                      className="px-6 py-10 text-center text-muted"
                    >
                      No users match “{query}”.
                    </td>
                  </tr>
                )}
                {shown?.map((user) => {
                  const self = user.id === me?.id;
                  const editable = user.is_owner ? self : canEdit || self;
                  return (
                    <tr
                      key={user.id}
                      className={
                        user.is_active ? "" : "bg-slate-50/60 text-muted"
                      }
                    >
                      <td className="px-6 py-3">
                        <p className="font-semibold text-navy">
                          @{user.username}
                        </p>
                        <p className="mt-0.5 flex gap-1.5 text-[11px]">
                          {user.has_pin && (
                            <span className="rounded bg-accent/10 px-1.5 font-semibold text-accent">
                              PIN
                            </span>
                          )}
                          {!user.is_active && (
                            <span className="rounded bg-slate-200 px-1.5 font-semibold text-slate-600">
                              Off
                            </span>
                          )}
                        </p>
                      </td>
                      <td className="px-4 py-3">{user.name}</td>
                      <td className="px-4 py-3">
                        <span
                          className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                            user.is_owner
                              ? "bg-navy text-white"
                              : "bg-slate-100 text-navy"
                          }`}
                        >
                          {user.role_name}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        {user.email ?? (
                          <span className="text-slate-300">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums">
                        {user.commission_percent !== null ? (
                          Number(user.commission_percent).toString()
                        ) : (
                          <span className="text-slate-300">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        {user.admins.length > 0 ? (
                          <span className="flex flex-wrap gap-1">
                            {user.admins.map((a) => (
                              <span
                                key={a.id}
                                className="rounded-md bg-teal/10 px-2 py-0.5 text-xs font-semibold text-teal"
                              >
                                {a.name}
                              </span>
                            ))}
                          </span>
                        ) : (
                          <span className="text-slate-300">—</span>
                        )}
                      </td>
                      <td className="px-6 py-3">
                        <div className="flex justify-end gap-2">
                          {editable && (
                            <button
                              onClick={() => setEditing(user)}
                              className={`${BUTTON} text-navy`}
                            >
                              Edit
                            </button>
                          )}
                          {canDelete && !user.is_owner && !self && (
                            <button
                              onClick={() => remove(user)}
                              className={`${BUTTON} text-rose-600`}
                            >
                              Delete
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {editing && me && (
        <UserDialog
          me={me}
          user={editing === "new" ? null : editing}
          roles={roles}
          admins={admins}
          onClose={() => setEditing(null)}
          onSaved={async (message) => {
            setEditing(null);
            feedback.toast(message);
            await load();
          }}
          save={(body) =>
            editing === "new"
              ? request<User>("POST", "team/users", body)
              : request<User>("PATCH", `team/users/${editing.id}`, body)
          }
        />
      )}
    </ShopShell>
  );
}

function UserDialog({
  me,
  user,
  roles,
  admins,
  onClose,
  onSaved,
  save,
}: {
  me: Me;
  user: User | null;
  roles: Role[];
  admins: Person[];
  onClose: () => void;
  onSaved: (message: string) => Promise<void>;
  save: (body: Record<string, unknown>) => Promise<{ error: string | null }>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [roleId, setRoleId] = useState(
    user?.role_id ?? roles.find((r) => r.pin_login)?.id ?? roles[0]?.id ?? "",
  );
  const [assigned, setAssigned] = useState<string[]>(
    user?.admins.map((a) => a.id) ?? [],
  );
  const self = user?.id === me.id;
  // Only these fields when someone edits their own account without users.edit, or edits the owner.
  const limited = Boolean(user?.is_owner) || (self && !can(me, "users.edit"));
  const role = roles.find((r) => r.id === roleId);
  const pinLogin = !user?.is_owner && Boolean(role?.pin_login);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (key: string) =>
      ((form.get(key) as string | null) ?? "").trim();
    const body: Record<string, unknown> = {
      name: text("name"),
      email: text("email") || null,
      phone: text("phone") || null,
    };
    if (text("password")) body.password = text("password");
    if (text("pin")) body.pin = text("pin");
    if (form.get("remove_pin")) body.remove_pin = true;
    if (!limited) {
      body.username = text("username");
      body.role_id = roleId;
      body.commission_percent = text("commission") || null;
      body.admin_ids = pinLogin ? assigned : [];
      if (user && !self) body.is_active = form.get("is_active") === "on";
    }
    setBusy(true);
    setError(null);
    const result = await save(body);
    setBusy(false);
    if (result.error) {
      setError(result.error);
      return;
    }
    await onSaved(user ? `${body.name} saved` : `${body.name} added`);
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
          {user ? `Edit ${user.name}` : "Add user"}
        </h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextInput
            label="Full name"
            name="name"
            defaultValue={user?.name}
            required
            autoFocus
          />
          <TextInput
            label="Username"
            name="username"
            defaultValue={user?.username}
            required
            minLength={3}
            pattern="[A-Za-z0-9._\-]+"
            disabled={limited}
            hint="Letters, numbers, dot, dash, underscore."
          />
          <TextInput
            label="Email"
            name="email"
            type="email"
            defaultValue={user?.email ?? ""}
          />
          <TextInput
            label="Phone"
            name="phone"
            defaultValue={user?.phone ?? ""}
          />
          {!user?.is_owner && (
            <label className="block">
              <span className="text-xs font-semibold text-muted">Role</span>
              <select
                value={roleId}
                onChange={(e) => setRoleId(e.target.value)}
                disabled={limited}
                required
                className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10 disabled:bg-slate-50 disabled:text-muted"
              >
                {roles.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} {r.pin_login ? "(PIN login)" : "(password login)"}
                  </option>
                ))}
              </select>
            </label>
          )}
          {!user?.is_owner && (
            <TextInput
              label="Sales commission (%)"
              name="commission"
              type="number"
              min={0}
              max={100}
              step="0.01"
              defaultValue={user?.commission_percent ?? ""}
              disabled={limited}
              placeholder="e.g. 2.5"
            />
          )}
          {!pinLogin && (
            <TextInput
              label={user ? "New password" : "Password"}
              name="password"
              type="password"
              minLength={8}
              required={!user}
              autoComplete="new-password"
              hint={
                user
                  ? "Leave empty to keep the current password."
                  : "At least 8 characters."
              }
            />
          )}
          <TextInput
            label={user?.has_pin ? "New 4-digit PIN" : "4-digit PIN"}
            name="pin"
            inputMode="numeric"
            pattern="[0-9]{4}"
            maxLength={4}
            required={pinLogin && !user?.has_pin}
            autoComplete="off"
            hint={
              pinLogin
                ? "They log in with this PIN on a shop device."
                : "Optional: to switch back in quickly on a shop device."
            }
          />
        </div>

        {user?.has_pin && !pinLogin && (
          <label className="flex items-center gap-2 text-sm text-navy">
            <input
              type="checkbox"
              name="remove_pin"
              className="h-4 w-4 accent-[#3056d3]"
            />
            Remove their PIN
          </label>
        )}

        {pinLogin && !limited && (
          <fieldset className="rounded-xl border border-slate-200 p-4">
            <legend className="px-1 text-xs font-semibold text-muted">
              Assigned admins
            </legend>
            <p className="mb-3 text-xs text-slate-400">
              They can switch in with their PIN on devices these people opened.
              The owner&apos;s devices always work.
            </p>
            <div className="flex flex-wrap gap-2">
              {admins
                .filter((a) => a.id !== user?.id)
                .map((a) => {
                  const on = assigned.includes(a.id);
                  return (
                    <button
                      key={a.id}
                      type="button"
                      onClick={() =>
                        setAssigned(
                          on
                            ? assigned.filter((id) => id !== a.id)
                            : [...assigned, a.id],
                        )
                      }
                      aria-pressed={on}
                      className={`rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ${
                        on
                          ? "bg-accent text-white ring-accent"
                          : "text-navy ring-slate-200 hover:bg-slate-50"
                      }`}
                    >
                      {a.name}
                    </button>
                  );
                })}
              {admins.length === 0 && (
                <span className="text-xs text-muted">
                  Nobody logs in with a password yet.
                </span>
              )}
            </div>
          </fieldset>
        )}

        {user && !self && !limited && (
          <label className="flex items-center gap-2 text-sm text-navy">
            <input
              type="checkbox"
              name="is_active"
              defaultChecked={user.is_active}
              className="h-4 w-4 accent-[#3056d3]"
            />
            Can log in (turn off to block without deleting)
          </label>
        )}

        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>
            {user ? "Save changes" : "Add user"}
          </SaveButton>
        </div>
      </form>
    </div>
  );
}
