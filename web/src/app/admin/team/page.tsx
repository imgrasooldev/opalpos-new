"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import {
  exportOf,
  SearchBox,
  SortSelect,
  TablePager,
  useServerList,
} from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";

import {
  AdminShell,
  ROLE_LABELS,
  sendAdmin,
  timeAgo,
  useAdmin,
  type AdminRole,
} from "../admin-kit";
import { stamp, type ExportColumn } from "@/lib/export";

type Member = {
  id: string;
  name: string;
  email: string;
  role: AdminRole;
  is_active: boolean;
  totp_enabled: boolean;
  last_login_at: string | null;
  created_at: string;
};

const ROLE_HELP: Record<AdminRole, string> = {
  super_admin: "Everything, including this team and deleting businesses",
  support: "Edit shops, reset passwords, open as owner",
  billing: "Plans, trials and subscriptions; view only for shops",
};

const COLUMNS: ExportColumn<Member>[] = [
  ["Name", (m) => m.name],
  ["Email", (m) => m.email],
  ["Role", (m) => ROLE_LABELS[m.role]],
  ["Active", (m) => m.is_active],
  ["2-step login", (m) => m.totp_enabled],
  ["Last login", (m) => stamp(m.last_login_at)],
  ["Added", (m) => stamp(m.created_at)],
];

export default function AdminTeamPage() {
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Member | null>(null);
  const [version, setVersion] = useState(0);
  const list = useServerList<Member>(getJson, "admins", {
    defaultSort: "added",
    version,
  });
  const members = list.rows;
  const load = useCallback(async () => setVersion((v) => v + 1), []);

  async function update(
    member: Member,
    body: Partial<Pick<Member, "role" | "is_active">>,
    message: string,
  ) {
    const { error } = await sendAdmin("PATCH", `admins/${member.id}`, body);
    if (error) {
      feedback.toast(error, "error");
      await load();
      return;
    }
    feedback.toast(message);
    await load();
  }

  async function toggleActive(member: Member) {
    const turningOff = member.is_active;
    const ok = await feedback.confirm({
      title: turningOff
        ? `Turn off ${member.name}?`
        : `Turn on ${member.name}?`,
      message: turningOff
        ? "They are signed out now and can't log in until you turn them on again."
        : "They can log in again with their password.",
      confirmLabel: turningOff ? "Turn off" : "Turn on",
      danger: turningOff,
    });
    if (ok) {
      await update(
        member,
        { is_active: !member.is_active },
        turningOff
          ? `${member.name} turned off`
          : `${member.name} can log in again`,
      );
    }
  }

  async function reset2fa(member: Member) {
    const ok = await feedback.confirm({
      title: `Reset two-step login for ${member.name}?`,
      message:
        "Use this when they lost their phone and recovery codes. They log in with only a password until they set it up again.",
      confirmLabel: "Reset",
      danger: true,
    });
    if (!ok) return;
    const { error } = await sendAdmin("POST", `admins/${member.id}/reset-2fa`);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`Two-step login reset for ${member.name}`);
    await load();
  }

  if (admin && admin.role !== "super_admin") {
    return (
      <AdminShell
        admin={admin}
        onLogout={logout}
        active="/admin/team"
        title="Admin team"
        breadcrumb={["Admin", "System", "Admin team"]}
      >
        <Card>
          <p className="py-8 text-center text-sm text-muted">
            Only super admins can manage the admin team.
          </p>
        </Card>
      </AdminShell>
    );
  }

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/team"
      title="Admin team"
      subtitle="Who can sign in to this admin portal, and what they can do."
      breadcrumb={["Admin", "System", "Admin team"]}
      actions={
        <button
          onClick={() => setAdding(true)}
          className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
        >
          <Icon name="plus" className="h-4 w-4" />
          Add admin
        </button>
      }
    >
      <div className="grid gap-6 lg:grid-cols-3">
        <Card
          title="Admins"
          subtitle={list.data ? `${list.data.total} in the team` : undefined}
          toolbar={
            <div className="flex flex-wrap gap-2">
              <SearchBox
                value={list.search}
                onChange={list.setSearch}
                placeholder="Search name or email"
                className="w-full sm:w-52"
              />
              <SortSelect
                value={list.sort}
                onChange={list.setSort}
                options={[
                  ["added", "Added first"],
                  ["-added", "Added last"],
                  ["name", "Name A–Z"],
                  ["-name", "Name Z–A"],
                  ["role", "Role"],
                  ["-last_login", "Last login"],
                  ["-status", "Active first"],
                ]}
              />
            </div>
          }
          flush
          className="lg:col-span-2"
        >
          <ul className="divide-y divide-slate-100">
            {!members &&
              [0, 1].map((i) => (
                <li key={i} className="px-6 py-4">
                  <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                </li>
              ))}
            {members?.map((member) => {
              const isMe = member.id === admin?.id;
              return (
                <li
                  key={member.id}
                  className={`flex flex-wrap items-center gap-4 px-6 py-4 ${member.is_active ? "" : "opacity-60"}`}
                >
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-accent/10 text-sm font-bold text-accent">
                    {member.name
                      .split(" ")
                      .map((part) => part[0])
                      .slice(0, 2)
                      .join("")
                      .toUpperCase()}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-navy">
                      {member.name}
                      {isMe && (
                        <span className="ml-2 text-xs font-medium text-muted">
                          (you)
                        </span>
                      )}
                    </p>
                    <p className="truncate text-xs text-muted">
                      {member.email} ·{" "}
                      {member.last_login_at
                        ? `last login ${timeAgo(member.last_login_at)}`
                        : "never logged in"}
                    </p>
                  </div>
                  <span
                    title={
                      member.totp_enabled
                        ? "Two-step login on"
                        : "Two-step login off"
                    }
                    className={`flex h-8 w-8 items-center justify-center rounded-lg ${
                      member.totp_enabled
                        ? "bg-teal/10 text-teal"
                        : "bg-rose-50 text-rose-500"
                    }`}
                  >
                    <Icon name="shield" className="h-4 w-4" />
                  </span>
                  <select
                    value={member.role}
                    disabled={isMe || !member.is_active}
                    onChange={(e) =>
                      update(
                        member,
                        { role: e.target.value as AdminRole },
                        `${member.name} is now ${ROLE_LABELS[e.target.value as AdminRole]}`,
                      )
                    }
                    className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-sm text-navy outline-none focus:border-accent disabled:bg-slate-50 disabled:text-muted"
                    aria-label={`Role of ${member.name}`}
                  >
                    {(Object.keys(ROLE_LABELS) as AdminRole[]).map((role) => (
                      <option key={role} value={role}>
                        {ROLE_LABELS[role]}
                      </option>
                    ))}
                  </select>
                  <div className="flex gap-2">
                    <button
                      onClick={() => setEditing(member)}
                      className="rounded-lg px-3 py-1.5 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                    >
                      Edit
                    </button>
                    {!isMe && (
                      <>
                        {member.totp_enabled && (
                          <button
                            onClick={() => reset2fa(member)}
                            className="rounded-lg px-3 py-1.5 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                          >
                            Reset 2FA
                          </button>
                        )}
                        <button
                          onClick={() => toggleActive(member)}
                          className={`rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ${
                            member.is_active
                              ? "text-rose-600 ring-rose-200 hover:bg-rose-50"
                              : "text-accent ring-accent/30 hover:bg-accent/5"
                          }`}
                        >
                          {member.is_active ? "Turn off" : "Turn on"}
                        </button>
                      </>
                    )}
                  </div>
                </li>
              );
            })}
            {members?.length === 0 && (
              <li className="px-6 py-10 text-center text-sm text-muted">
                No admin matches your search.
              </li>
            )}
          </ul>
          {list.data && (
            <TablePager
              page={list.page}
              pageSize={list.pageSize}
              onPageSize={list.setPageSize}
              total={list.data.total}
              onPage={list.setPage}
              exportAs={exportOf("admin-team", COLUMNS, list.all)}
            />
          )}
        </Card>

        <Card title="Roles" subtitle="What each role can do">
          <ul className="space-y-4">
            {(Object.keys(ROLE_LABELS) as AdminRole[]).map((role) => (
              <li key={role}>
                <p className="text-sm font-semibold text-navy">
                  {ROLE_LABELS[role]}
                </p>
                <p className="text-xs text-muted">{ROLE_HELP[role]}</p>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      {editing && (
        <EditAdminDialog
          member={editing}
          isMe={editing.id === admin?.id}
          onClose={() => setEditing(null)}
          onSaved={async (message) => {
            setEditing(null);
            feedback.toast(message);
            await load();
          }}
        />
      )}

      {adding && (
        <AddAdminDialog
          onClose={() => setAdding(false)}
          onAdded={async (name) => {
            setAdding(false);
            feedback.toast(
              `${name} added. Share the password with them privately.`,
            );
            await load();
          }}
        />
      )}
    </AdminShell>
  );
}

function AddAdminDialog({
  onClose,
  onAdded,
}: {
  onClose: () => void;
  onAdded: (name: string) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [password, setPassword] = useState("");

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  function generate() {
    setPassword(randomPassword());
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const name = (form.get("name") as string).trim();
    setBusy(true);
    setError(null);
    const { error: failed } = await sendAdmin("POST", "admins", {
      name,
      email: (form.get("email") as string).trim(),
      role: form.get("role"),
      password,
    });
    setBusy(false);
    if (failed) {
      setError(failed);
      return;
    }
    await onAdded(name);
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
        className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-2xl"
      >
        <h2 className="text-lg font-bold text-navy">Add admin</h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <TextInput
          label="Full name"
          name="name"
          maxLength={150}
          required
          minLength={2}
          autoFocus
        />
        <TextInput label="Work email" name="email" type="email" required />
        <label className="block">
          <span className="text-xs font-semibold text-muted">Role</span>
          <select
            name="role"
            defaultValue="support"
            className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
          >
            {(Object.keys(ROLE_LABELS) as AdminRole[]).map((role) => (
              <option key={role} value={role}>
                {ROLE_LABELS[role]} — {ROLE_HELP[role]}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="text-xs font-semibold text-muted">
            First password
          </span>
          <div className="mt-1.5 flex gap-2">
            <input
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={10}
              autoComplete="new-password"
              placeholder="At least 10 characters"
              maxLength={128}
              className="h-11 min-w-0 flex-1 rounded-xl border border-slate-200 px-3 font-mono text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
            />
            <button
              type="button"
              onClick={generate}
              className="h-11 rounded-xl px-3 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
            >
              Generate
            </button>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            They should change it under My account and turn on two-step login.
          </p>
        </label>
        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>Add admin</SaveButton>
        </div>
      </form>
    </div>
  );
}

function randomPassword() {
  const chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789";
  const values = crypto.getRandomValues(new Uint32Array(14));
  return Array.from(values, (v) => chars[v % chars.length]).join("");
}

function EditAdminDialog({
  member,
  isMe,
  onClose,
  onSaved,
}: {
  member: Member;
  isMe: boolean;
  onClose: () => void;
  onSaved: (message: string) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [password, setPassword] = useState("");

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const name = (form.get("name") as string).trim();
    const email = (form.get("email") as string).trim().toLowerCase();
    const body: Record<string, string> = {};
    if (name !== member.name) body.name = name;
    if (email !== member.email) body.email = email;
    if (password) body.password = password;
    if (Object.keys(body).length === 0) {
      onClose();
      return;
    }
    setBusy(true);
    setError(null);
    const { error: failed } = await sendAdmin(
      "PATCH",
      `admins/${member.id}`,
      body,
    );
    setBusy(false);
    if (failed) {
      setError(failed);
      return;
    }
    await onSaved(
      password
        ? `${name} saved. Share the new password with them privately.`
        : `${name} saved`,
    );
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
        className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-2xl"
      >
        <h2 className="text-lg font-bold text-navy">Edit {member.name}</h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <TextInput
          label="Full name"
          name="name"
          maxLength={150}
          defaultValue={member.name}
          required
          minLength={2}
          autoFocus
        />
        <TextInput
          label="Work email"
          name="email"
          type="email"
          defaultValue={member.email}
          required
        />
        {isMe ? (
          <p className="text-xs text-slate-400">
            Change your own password under My account.
          </p>
        ) : (
          <label className="block">
            <span className="text-xs font-semibold text-muted">
              New password
            </span>
            <div className="mt-1.5 flex gap-2">
              <input
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                minLength={10}
                autoComplete="new-password"
                placeholder="Leave empty to keep the current one"
                maxLength={128}
                className="h-11 min-w-0 flex-1 rounded-xl border border-slate-200 px-3 font-mono text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
              />
              <button
                type="button"
                onClick={() => setPassword(randomPassword())}
                className="h-11 rounded-xl px-3 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
              >
                Generate
              </button>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              A new email or password signs them out everywhere.
            </p>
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
          <SaveButton busy={busy}>Save</SaveButton>
        </div>
      </form>
    </div>
  );
}
