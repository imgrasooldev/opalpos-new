"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { exportOf, TablePager, useLocalPages } from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop, type Me } from "@/components/shop-shell";
import { PersonJobsDialog } from "@/components/person-jobs-dialog";
import { TransferDialog } from "@/components/transfer-dialog";
import { money } from "@/lib/catalog";
import type { Department, Job, PersonJob } from "@/lib/staff";
import type { Role } from "@/lib/team";
import { num, stamp } from "@/lib/export";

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
  /** Locations they may work at; empty = every location. */
  branch_ids: string[];
  home_branch_id: string | null;
  department_id: string | null;
  department_name: string | null;
  jobs: PersonJob[];
  /** Two-step login is on. */
  two_step: boolean;
  is_active: boolean;
  last_login_at: string | null;
};

type Place = { id: string; name: string; is_active: boolean };

const BUTTON =
  "rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ring-slate-200 hover:bg-slate-50";

function StatusText({ active }: { active: boolean }) {
  return (
    <span
      className={`text-xs font-semibold ${active ? "text-teal" : "text-muted"}`}
    >
      {active ? "Active" : "Inactive"}
    </span>
  );
}

export default function UsersPage() {
  const shop = useShop();
  const { request, me } = shop;
  const feedback = useFeedback();
  const [users, setUsers] = useState<User[] | null>(null);
  const [roles, setRoles] = useState<Role[]>([]);
  const [admins, setAdmins] = useState<Person[]>([]);
  const [places, setPlaces] = useState<Place[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [moving, setMoving] = useState<User | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [jobsFor, setJobsFor] = useState<User | null>(null);
  const [editing, setEditing] = useState<User | "new" | null>(null);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<"all" | "active" | "inactive">("all");
  const [toggling, setToggling] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [list, roleList, adminList] = await Promise.all([
      request<User[]>("GET", "team/users"),
      request<Role[]>("GET", "team/roles"),
      request<Person[]>("GET", "team/admins"),
    ]);
    const [deptList, jobList] = await Promise.all([
      request<Department[]>("GET", "departments"),
      request<Job[]>("GET", "jobs"),
    ]);
    setDepartments(deptList.data ?? []);
    setJobs(jobList.data ?? []);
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
      request<Place[]>("GET", "branches"),
      request<Department[]>("GET", "departments"),
      request<Job[]>("GET", "jobs"),
    ]).then(([list, roleList, adminList, placeList, deptList, jobList]) => {
      if (!active) return;
      setJobs(jobList.data ?? []);
      setPlaces(placeList.data ?? []);
      setDepartments(deptList.data ?? []);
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

  async function resetTwoStep(user: User) {
    const ok = await feedback.confirm({
      title: `Turn off ${user.name}'s two-step login?`,
      message:
        "Do this when they lost their phone. They are signed out everywhere and log in with just their password, then can turn it on again in Your account.",
      confirmLabel: "Turn off",
      danger: true,
    });
    if (!ok) return;
    const { error } = await request(
      "POST",
      `team/users/${user.id}/reset-two-step`,
    );
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${user.name}'s two-step login is off`);
    await load();
  }

  async function setActive(user: User, isActive: boolean) {
    if (!isActive) {
      const ok = await feedback.confirm({
        title: `Make ${user.name} inactive?`,
        message:
          "They are signed out and can't log in or use their PIN until you make them active again. Nothing is deleted.",
        confirmLabel: "Make inactive",
        danger: true,
      });
      if (!ok) return;
    }
    setToggling(user.id);
    const { error } = await request("PATCH", `team/users/${user.id}`, {
      is_active: isActive,
    });
    setToggling(null);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${user.name} is now ${isActive ? "active" : "inactive"}`);
    await load();
  }

  const needle = query.trim().toLowerCase();
  const activeCount = users?.filter((u) => u.is_active).length ?? 0;
  const inactiveCount = (users?.length ?? 0) - activeCount;
  const shown = users?.filter(
    (u) =>
      (status === "all" || u.is_active === (status === "active")) &&
      (!needle ||
        [u.username, u.name, u.email ?? "", u.role_name].some((value) =>
          value.toLowerCase().includes(needle),
        )),
  );
  const list = useLocalPages("users", shown, `${status}|${needle}`);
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
          subtitle="Everyone has a 4-digit PIN to switch in on a shop device. Admins also log in with a password."
          flush
        >
          <div className="flex flex-wrap items-center gap-3 px-6 pb-4">
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search by name, username, email or role"
              aria-label="Search users"
              className="h-10 w-full max-w-sm rounded-xl border border-slate-200 px-3 text-sm outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
            />
            <div className="inline-flex rounded-xl bg-slate-100 p-1 text-xs font-semibold">
              {(
                [
                  ["all", "All", users?.length ?? 0],
                  ["active", "Active", activeCount],
                  ["inactive", "Inactive", inactiveCount],
                ] as const
              ).map(([value, label, count]) => (
                <button
                  key={value}
                  onClick={() => setStatus(value)}
                  className={`rounded-lg px-3 py-1.5 ${
                    status === value
                      ? "bg-white text-navy shadow-sm"
                      : "text-muted hover:text-navy"
                  }`}
                >
                  {label}
                  <span className="ml-1.5 tabular-nums text-muted">
                    {count}
                  </span>
                </button>
              ))}
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1000px] text-left text-sm">
              <thead className="border-y border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-6 py-3">Username</th>
                  <th className="px-4 py-3">Name</th>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Email</th>
                  <th className="px-4 py-3 text-right">Sales commission (%)</th>
                  <th className="px-4 py-3">Assigned admin</th>
                  <th className="px-4 py-3">Works at</th>
                  <th className="px-4 py-3">Jobs</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-6 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!shown &&
                  [0, 1, 2].map((i) => (
                    <tr key={i}>
                      <td colSpan={10} className="px-6 py-3">
                        <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  ))}
                {shown?.length === 0 && (
                  <tr>
                    <td
                      colSpan={10}
                      className="px-6 py-10 text-center text-muted"
                    >
                      {needle
                        ? `No users match “${query}”.`
                        : `No ${status} users.`}
                    </td>
                  </tr>
                )}
                {list.rows?.map((user) => {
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
                          {user.two_step && (
                            <span
                              className="rounded bg-teal/10 px-1.5 font-semibold text-teal"
                              title="Two-step login is on"
                            >
                              2-step
                            </span>
                          )}
                        </p>
                      </td>
                      <td className="px-4 py-3">{user.name}</td>
                      <td className="px-4 py-3">
                        <span
                          className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                            user.is_owner
                              ? "bg-active text-on-active"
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
                      <td className="min-w-40 px-4 py-3 text-xs">
                        {user.home_branch_id && (
                          <p className="font-semibold text-navy">
                            {places.find((p) => p.id === user.home_branch_id)
                              ?.name ?? "Home"}
                            {user.department_name &&
                              ` · ${user.department_name}`}
                          </p>
                        )}
                        {user.branch_ids.length === 0 ? (
                          <span className="text-muted">All</span>
                        ) : (
                          places
                            .filter((p) => user.branch_ids.includes(p.id))
                            .map((p) => p.name)
                            .join(", ")
                        )}
                      </td>
                      <td className="min-w-32 px-4 py-3 text-xs">
                        {(user.jobs ?? []).map((j) => (
                          <p key={j.job_id} className="text-navy">
                            {j.name}
                            {j.pay_rate && (
                              <span className="text-muted">
                                {" "}
                                · {money(j.pay_rate)}/hr
                              </span>
                            )}
                          </p>
                        ))}
                        {canEdit && (
                          <button
                            onClick={() => setJobsFor(user)}
                            className="font-semibold text-accent hover:underline"
                          >
                            {(user.jobs ?? []).length ? "Change" : "Set jobs"}
                          </button>
                        )}
                        {!canEdit && (user.jobs ?? []).length === 0 && (
                          <span className="text-slate-300">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        {canEdit && !user.is_owner && !self ? (
                          <button
                            role="switch"
                            aria-checked={user.is_active}
                            aria-label={`${user.name} is ${user.is_active ? "active" : "inactive"}`}
                            disabled={toggling === user.id}
                            onClick={() => setActive(user, !user.is_active)}
                            className="inline-flex items-center gap-2 disabled:opacity-50"
                          >
                            <span
                              className={`relative h-5 w-9 rounded-full transition ${
                                user.is_active ? "bg-accent" : "bg-slate-300"
                              }`}
                            >
                              <span
                                className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-all ${
                                  user.is_active ? "left-[18px]" : "left-0.5"
                                }`}
                              />
                            </span>
                            <StatusText active={user.is_active} />
                          </button>
                        ) : (
                          <StatusText active={user.is_active} />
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
                          {canEdit && !user.is_owner && user.is_active && (
                            <button
                              onClick={() => setMoving(user)}
                              className={`${BUTTON} text-navy`}
                            >
                              Transfer
                            </button>
                          )}
                          {!user.is_owner && (
                            <Link
                              href={`/users/transfers?user=${user.id}`}
                              className={`${BUTTON} text-navy`}
                            >
                              History
                            </Link>
                          )}
                          {canEdit &&
                            !me?.device_register &&
                            !me?.device_admin &&
                            user.two_step &&
                            !user.is_owner &&
                            !self && (
                              <button
                                onClick={() => resetTwoStep(user)}
                                className={`${BUTTON} text-navy`}
                                title="They lost their phone"
                              >
                                Reset 2-step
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
          <TablePager
            {...list.pager}
            exportAs={exportOf<User>(
              "users",
              [
                ["Username", (u) => u.username],
                ["Name", (u) => u.name],
                ["Role", (u) => u.role_name],
                ["Email", (u) => u.email],
                ["Phone", (u) => u.phone],
                ["Commission %", (u) => num(u.commission_percent)],
                [
                  "Assigned admin",
                  (u) => u.admins.map((a) => a.name).join(", "),
                ],
                [
                  "Works at",
                  (u) =>
                    u.branch_ids.length === 0
                      ? "All"
                      : places
                          .filter((p) => u.branch_ids.includes(p.id))
                          .map((p) => p.name)
                          .join(", "),
                ],
                ["Jobs", (u) => (u.jobs ?? []).map((j) => j.name).join(", ")],
                ["Has PIN", (u) => u.has_pin],
                ["Active", (u) => u.is_active],
                ["Last login", (u) => stamp(u.last_login_at)],
              ],
              () => shown ?? null,
            )}
          />
        </Card>
      )}

      {jobsFor && (
        <PersonJobsDialog
          person={jobsFor}
          jobs={jobs}
          onClose={() => setJobsFor(null)}
          onSaved={async () => {
            feedback.toast(`${jobsFor.name}'s jobs saved`);
            setJobsFor(null);
            await load();
          }}
        />
      )}

      {moving && (
        <TransferDialog
          person={moving}
          places={places}
          departments={departments}
          onClose={() => setMoving(null)}
          onDone={async (move) => {
            setMoving(null);
            feedback.toast(
              move.status === "done"
                ? `${move.user_name} now works at ${move.to_place}`
                : `${move.user_name}'s transfer is scheduled`,
            );
            await load();
          }}
        />
      )}

      {editing && me && (
        <UserDialog
          me={me}
          user={editing === "new" ? null : editing}
          roles={roles}
          admins={admins}
          places={places}
          departments={departments}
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
  places,
  departments,
  onClose,
  onSaved,
  save,
}: {
  me: Me;
  user: User | null;
  roles: Role[];
  admins: Person[];
  places: Place[];
  departments: Department[];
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
  const [worksAt, setWorksAt] = useState<string[]>(user?.branch_ids ?? []);
  const [home, setHome] = useState("");
  const self = user?.id === me.id;
  // Only these fields when someone edits their own account without users.edit, or edits the owner.
  const limited = Boolean(user?.is_owner) || (self && !can(me, "users.edit"));
  const role = roles.find((r) => r.id === roleId);
  const pinLogin = !user?.is_owner && Boolean(role?.pin_login);
  // In with a PIN: passwords and log-in emails need their own password log-in (the API refuses them).
  const byPin = Boolean(me.device_register || me.device_admin);
  const pinLocked = byPin && !can(me, "users.edit");
  const emailLocked = byPin && Boolean(user) && !user?.pin_login;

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
      phone: text("phone") || null,
    };
    if (!emailLocked) body.email = text("email") || null;
    if (text("password")) body.password = text("password");
    if (text("pin")) body.pin = text("pin");
    if (form.get("remove_pin")) body.remove_pin = true;
    if (!limited) {
      body.username = text("username");
      body.role_id = roleId;
      body.commission_percent = text("commission") || null;
      body.admin_ids = pinLogin ? assigned : [];
      body.branch_ids = worksAt;
      if (!user && home) {
        body.home_branch_id = home;
        body.department_id = text("department_id") || null;
        if (worksAt.length > 0 && !worksAt.includes(home))
          body.branch_ids = [...worksAt, home];
      }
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
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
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
            maxLength={150}
            defaultValue={user?.name}
            required
            autoFocus
          />
          <TextInput
            label="Username"
            name="username"
            title="3–30 letters, numbers, dot, dash or underscore"
            defaultValue={user?.username}
            required
            minLength={3}
            maxLength={30}
            pattern="[A-Za-z0-9._\-]+"
            disabled={limited}
            hint="Letters, numbers, dot, dash, underscore."
          />
          <TextInput
            label="Email"
            name="email"
            type="email"
            defaultValue={user?.email ?? ""}
            disabled={emailLocked}
            hint={
              emailLocked
                ? "To change the email, password or your own PIN, log in with your password."
                : undefined
            }
          />
          <TextInput
            label="Phone"
            name="phone"
            type="tel"
            maxLength={30}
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
                  <option
                    key={r.id}
                    value={r.id}
                    disabled={byPin && !r.pin_login && r.id !== user?.role_id}
                  >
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
          {!pinLogin && !byPin && (
            <TextInput
              label={user ? "New password" : "Password"}
              name="password"
              maxLength={128}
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
          {!pinLocked && (
            <TextInput
              label={user?.has_pin ? "New 4-digit PIN" : "4-digit PIN"}
              name="pin"
              minLength={4}
              title="Exactly 4 digits"
              inputMode="numeric"
              pattern="[0-9]{4}"
              maxLength={4}
              required={!user?.is_owner && !user?.has_pin}
              autoComplete="off"
              hint={
                user?.has_pin
                  ? "Leave empty to keep the current PIN. A new one ends their open PIN log-ins."
                  : pinLogin
                    ? "They log in with this PIN on a shop device."
                    : user?.is_owner
                      ? "Optional: to log in at a register. Settings and staff still need your password."
                      : "To switch in quickly on a shop device. Every user has one."
              }
            />
          )}
        </div>

        {user?.has_pin && user.is_owner && (
          <label className="flex items-center gap-2 text-sm text-navy">
            <input
              type="checkbox"
              name="remove_pin"
              className="h-4 w-4 accent-accent"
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

        {!limited && places.length > 1 && (
          <fieldset className="rounded-xl border border-slate-200 p-4">
            <legend className="px-1 text-xs font-semibold text-muted">
              Works at
            </legend>
            <p className="mb-3 text-xs text-slate-400">
              The locations where they can use a register and clock in. They
              switch in with their PIN on any register there.
            </p>
            <div className="flex flex-wrap gap-2">
              {[{ id: "", name: "All locations", is_active: true }, ...places]
                .filter((p) => p.is_active || worksAt.includes(p.id))
                .map((p) => {
                  const on = p.id
                    ? worksAt.includes(p.id)
                    : worksAt.length === 0;
                  return (
                    <button
                      key={p.id || "all"}
                      type="button"
                      onClick={() =>
                        setWorksAt(
                          !p.id
                            ? []
                            : on
                              ? worksAt.filter((id) => id !== p.id)
                              : [...worksAt, p.id],
                        )
                      }
                      aria-pressed={on}
                      className={`rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ${
                        on
                          ? "bg-accent text-white ring-accent"
                          : "text-navy ring-slate-200 hover:bg-slate-50"
                      }`}
                    >
                      {p.name}
                    </button>
                  );
                })}
            </div>
          </fieldset>
        )}

        {!user && !limited && (
          <fieldset className="grid gap-3 rounded-xl border border-slate-200 p-4 sm:grid-cols-2">
            <legend className="px-1 text-xs font-semibold text-muted">
              Home location (optional)
            </legend>
            <label className="block text-xs font-semibold text-muted">
              Location
              <select
                value={home}
                onChange={(e) => setHome(e.target.value)}
                className="mt-1 h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy"
              >
                <option value="">Not set</option>
                {places
                  .filter((p) => p.is_active)
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
              </select>
            </label>
            <label className="block text-xs font-semibold text-muted">
              Department
              <select
                key={home}
                name="department_id"
                disabled={!home}
                className="mt-1 h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy disabled:bg-slate-50"
              >
                <option value="">No department</option>
                {departments
                  .filter((d) => d.branch_id === home && d.is_active)
                  .map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
              </select>
            </label>
            <p className="text-xs text-slate-400 sm:col-span-2">
              Where they normally work. Change it later with Transfer, which
              keeps a history.
            </p>
          </fieldset>
        )}

        {user && !self && !limited && (
          <label className="flex items-center gap-2 text-sm text-navy">
            <input
              type="checkbox"
              name="is_active"
              defaultChecked={user.is_active}
              className="h-4 w-4 accent-accent"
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
