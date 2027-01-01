"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { SettingsFrame } from "@/components/settings-frame";
import { can, ownLogin, useShop } from "@/components/shop-shell";
import { money } from "@/lib/catalog";
import {
  dateTime,
  lockedFor,
  serialText,
  type Register,
} from "@/lib/registers";
import type { Department } from "@/lib/staff";

type CodeLock = { locked_until: string | null };
type Place = { id: string; name: string; is_active: boolean };

const BUTTON =
  "rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40";

export default function RegistersPage() {
  const shop = useShop();
  const { request, me } = shop;
  const feedback = useFeedback();
  const [registers, setRegisters] = useState<Register[] | null>(null);
  const [places, setPlaces] = useState<Place[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [editing, setEditing] = useState<Register | "new" | null>(null);
  const [code, setCode] = useState<Register | null>(null);
  const canView = can(me, "registers.view");
  const canEdit = can(me, "registers.edit");
  const withPassword = Boolean(me && (ownLogin(me) || me.admin_view));
  const canUnlock = can(me, "approvals.give") && withPassword;
  /** Until when this internet connection can't type activation codes. */
  const [codeLock, setCodeLock] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [list, lock] = await Promise.all([
      request<Register[]>("GET", "registers"),
      request<CodeLock>("GET", "registers/code-lock"),
    ]);
    setRegisters(list.data ?? []);
    setCodeLock(lock.data?.locked_until ?? null);
  }, [request]);

  useEffect(() => {
    if (!me || !canView) return;
    let active = true;
    Promise.all([
      request<Register[]>("GET", "registers"),
      request<Place[]>("GET", "branches"),
      request<Department[]>("GET", "departments"),
      request<CodeLock>("GET", "registers/code-lock"),
    ]).then(([list, placeList, deptList, lock]) => {
      if (!active) return;
      setRegisters(list.data ?? []);
      setPlaces(placeList.data ?? []);
      setDepartments(deptList.data ?? []);
      setCodeLock(lock.data?.locked_until ?? null);
    });
    return () => {
      active = false;
    };
  }, [request, me, canView]);

  async function act(
    register: Register,
    path: "code" | "unpair" | "unlock-pins",
  ): Promise<void> {
    if (path === "unpair") {
      const ok = await feedback.confirm({
        title: `Unpair ${register.name}?`,
        message:
          "The device stops working as this register right away. Pair a device again with a new code.",
        confirmLabel: "Unpair",
        danger: true,
      });
      if (!ok) return;
    }
    const { data, error } = await request<Register>(
      "POST",
      `registers/${register.id}/${path}`,
    );
    if (error || !data) {
      feedback.toast(error ?? "Couldn't do that", "error");
      return;
    }
    if (path === "code") setCode(data);
    else
      feedback.toast(
        `${register.name} ${path === "unpair" ? "unpaired" : "unlocked"}`,
      );
    await load();
  }

  async function resetCodeLock() {
    const { error } = await request("DELETE", "registers/code-lock");
    if (error) feedback.toast(error, "error");
    else feedback.toast("Lock reset. You can type a code again now.");
    await load();
  }

  async function toggle(register: Register) {
    if (register.is_active) {
      const ok = await feedback.confirm({
        title: `Turn off ${register.name}?`,
        message:
          "Its device is unpaired and it can't be used. Its cash drawer history stays.",
        confirmLabel: "Turn off",
        danger: true,
      });
      if (!ok) return;
    }
    const { error } = await request("PATCH", `registers/${register.id}`, {
      is_active: !register.is_active,
    });
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(
      register.is_active
        ? `${register.name} turned off`
        : `${register.name} is on`,
    );
    await load();
  }

  async function remove(register: Register) {
    const ok = await feedback.confirm({
      title: `Delete ${register.name}?`,
      message: "This can't be undone.",
      confirmLabel: "Delete",
      danger: true,
    });
    if (!ok) return;
    const { error } = await request("DELETE", `registers/${register.id}`);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${register.name} deleted`);
    await load();
  }

  const byPlace = places
    .map((place) => ({
      place,
      list: registers?.filter((r) => r.branch_id === place.id) ?? [],
    }))
    .filter(({ place, list }) => place.is_active || list.length > 0);

  return (
    <SettingsFrame
      shop={shop}
      active="/settings/registers"
      title="Registers"
      subtitle="Each shop device is its own register with its own cash drawer. Staff switch in with their PIN on any register at their location."
      actions={
        canEdit && (
          <button
            onClick={() => setEditing("new")}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="plus" className="h-4 w-4" />
            Add register
          </button>
        )
      }
    >
      {me && !canView ? (
        <NoAccess what="the shop's registers" />
      ) : (
        <>
          {lockedFor(codeLock) && (
            <Card>
              <div className="flex flex-wrap items-center gap-4">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-amber-700">
                    Too many wrong activation codes · {lockedFor(codeLock)} left
                  </p>
                  <p className="mt-0.5 text-xs text-muted">
                    Devices on this internet connection can&apos;t be activated
                    until then.
                  </p>
                </div>
                {canEdit && withPassword && (
                  <button
                    onClick={resetCodeLock}
                    className={`${BUTTON} text-amber-700`}
                  >
                    Reset lock
                  </button>
                )}
              </div>
            </Card>
          )}
          {!registers && (
            <Card>
              <div className="h-16 animate-pulse rounded-lg bg-slate-100" />
            </Card>
          )}
          {registers?.length === 0 && (
            <Card title="No registers yet">
              <p className="text-sm text-muted">
                Add a register for every device you sell on: a counter PC, an
                iPad, a phone. You get a code; open{" "}
                <span className="font-semibold text-navy">/registers</span> on
                the device and type the code to pair it.
              </p>
            </Card>
          )}
          {registers &&
            registers.length > 0 &&
            byPlace.map(({ place, list }) => (
              <Card
                key={place.id}
                title={place.name}
                subtitle={`${list.length} register${list.length === 1 ? "" : "s"}`}
                flush
              >
                <ul className="divide-y divide-slate-100">
                  {list.length === 0 && (
                    <li className="px-6 py-4 text-sm text-muted">
                      No registers here.
                    </li>
                  )}
                  {list.map((r) => (
                    <li
                      key={r.id}
                      className={`flex flex-wrap items-center gap-4 px-6 py-4 ${r.is_active ? "" : "bg-slate-50/60"}`}
                    >
                      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
                        <Icon name="cart" />
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="truncate font-semibold text-navy">
                          {r.name}
                          {r.department_name && (
                            <span className="ml-2 rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-semibold text-slate-600">
                              {r.department_name}
                            </span>
                          )}
                        </p>
                        <p className="truncate text-xs text-muted">
                          {!r.is_active
                            ? "Turned off"
                            : r.paired
                              ? `${r.device_name ?? "Paired device"} · last seen ${dateTime(r.last_seen_at)}`
                              : "No device paired"}
                        </p>
                        {r.device_serial && (
                          <p className="mt-0.5 truncate text-xs text-muted">
                            {r.paired ? "" : "Last device: "}
                            {serialText(r)}
                          </p>
                        )}
                        {r.pin_locked_until && (
                          <p className="mt-0.5 text-xs font-semibold text-amber-700">
                            Too many wrong PINs. Locked until{" "}
                            {dateTime(r.pin_locked_until)}
                          </p>
                        )}
                        {r.drawer && (
                          <p className="mt-0.5 truncate text-xs text-muted">
                            Drawer open since {dateTime(r.drawer.opened_at)}
                            {r.drawer.opened_by &&
                              ` by ${r.drawer.opened_by}`}{" "}
                            · expected {money(r.drawer.expected_cash)}
                          </p>
                        )}
                      </div>
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${
                          r.paired && r.is_active
                            ? "bg-teal/10 text-teal"
                            : "bg-slate-100 text-muted"
                        }`}
                      >
                        <span
                          className={`h-1.5 w-1.5 rounded-full ${r.paired && r.is_active ? "bg-teal" : "bg-slate-400"}`}
                        />
                        {r.paired && r.is_active ? "Paired" : "Not paired"}
                      </span>
                      {r.pin_locked_until && canUnlock && (
                        <button
                          onClick={() => act(r, "unlock-pins")}
                          className={`${BUTTON} text-amber-700`}
                        >
                          Unlock
                        </button>
                      )}
                      {canEdit && (
                        <div className="flex flex-wrap gap-2">
                          {r.is_active && (
                            <button
                              onClick={() => act(r, "code")}
                              className={`${BUTTON} text-accent`}
                            >
                              {r.paired ? "New code" : "Activation code"}
                            </button>
                          )}
                          {r.paired && (
                            <button
                              onClick={() => act(r, "unpair")}
                              className={`${BUTTON} text-slate-600`}
                            >
                              Unpair
                            </button>
                          )}
                          <button
                            onClick={() => setEditing(r)}
                            className={`${BUTTON} text-navy`}
                          >
                            Edit
                          </button>
                          <button
                            onClick={() => toggle(r)}
                            disabled={Boolean(r.drawer)}
                            title={
                              r.drawer ? "End its cash drawer first" : undefined
                            }
                            className={`${BUTTON} text-slate-600`}
                          >
                            {r.is_active ? "Turn off" : "Turn on"}
                          </button>
                          {!r.is_active && (
                            <button
                              onClick={() => remove(r)}
                              className={`${BUTTON} text-rose-600`}
                            >
                              Delete
                            </button>
                          )}
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              </Card>
            ))}
        </>
      )}

      {editing && (
        <RegisterDialog
          register={editing === "new" ? null : editing}
          places={places}
          departments={departments}
          onClose={() => setEditing(null)}
          save={(body) =>
            editing === "new"
              ? request<Register>("POST", "registers", body)
              : request<Register>("PATCH", `registers/${editing.id}`, body)
          }
          onSaved={async (saved) => {
            setEditing(null);
            if (saved.pair_code) setCode(saved);
            else feedback.toast(`${saved.name} saved`);
            await load();
          }}
        />
      )}
      {code && <CodeDialog register={code} onClose={() => setCode(null)} />}
    </SettingsFrame>
  );
}

function useEscape(onClose: () => void) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
}

function RegisterDialog({
  register,
  places,
  departments,
  onClose,
  save,
  onSaved,
}: {
  register: Register | null;
  places: Place[];
  departments: Department[];
  onClose: () => void;
  save: (body: {
    name: string;
    branch_id: string;
    department_id: string | null;
  }) => Promise<{ data: Register | null; error: string | null }>;
  onSaved: (saved: Register) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [branchId, setBranchId] = useState(
    register?.branch_id ?? places.find((p) => p.is_active)?.id ?? "",
  );
  const choices = departments.filter(
    (d) =>
      d.branch_id === branchId &&
      (d.is_active || d.id === register?.department_id),
  );
  useEscape(onClose);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    const { data, error: failed } = await save({
      name: String(form.get("name") ?? "").trim(),
      branch_id: branchId,
      department_id: String(form.get("department_id") ?? "") || null,
    });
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
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <form
        onSubmit={submit}
        className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-2xl"
      >
        <h2 className="text-lg font-bold text-navy">
          {register ? "Edit register" : "Add register"}
        </h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <TextInput
          label="Register name"
          name="name"
          defaultValue={register?.name}
          required
          maxLength={60}
          autoFocus
          placeholder="e.g. Front counter"
        />
        <label className="block text-sm font-semibold text-navy">
          Location
          <select
            value={branchId}
            onChange={(e) => setBranchId(e.target.value)}
            className="mt-1 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent"
          >
            {places
              .filter((p) => p.is_active || p.id === register?.branch_id)
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
          </select>
        </label>
        {choices.length > 0 && (
          <label className="block text-sm font-semibold text-navy">
            Department
            <select
              key={branchId}
              name="department_id"
              defaultValue={register?.department_id ?? ""}
              className="mt-1 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent"
            >
              <option value="">Whole location</option>
              {choices.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </label>
        )}
        {!register && (
          <p className="text-xs text-muted">
            You get an activation code next. Type it on the device to make it
            this register.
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
            {register ? "Save changes" : "Add register"}
          </SaveButton>
        </div>
      </form>
    </div>,
    document.body,
  );
}

function CodeDialog({
  register,
  onClose,
}: {
  register: Register;
  onClose: () => void;
}) {
  useEscape(onClose);
  const [origin] = useState(() => window.location.origin);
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
      <div className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 text-center shadow-2xl">
        <h2 className="text-lg font-bold text-navy">
          Set up a device as {register.name}
        </h2>
        <p className="text-sm text-muted">
          On the device, open{" "}
          <span className="font-semibold text-navy">{origin}/activate</span> and
          type this code. After that, staff log in there with their PIN.
        </p>
        <p className="rounded-2xl bg-slate-50 py-5 font-mono text-3xl font-bold tracking-[0.2em] text-navy ring-1 ring-slate-200">
          {register.pair_code}
        </p>
        <p className="text-xs text-muted">
          Works once, until {dateTime(register.pair_code_expires_at)}.
        </p>
        <button
          onClick={onClose}
          className="h-10 w-full rounded-xl bg-accent text-sm font-semibold text-white hover:bg-accent/90"
        >
          Done
        </button>
      </div>
    </div>,
    document.body,
  );
}
