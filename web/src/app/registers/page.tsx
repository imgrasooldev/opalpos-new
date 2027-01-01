"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { DRAWER_STARTED, StartDrawer } from "@/components/start-drawer";
import { PrinterCard } from "@/components/printer-card";
import { money } from "@/lib/catalog";
import { openCashDrawer } from "@/lib/drawer-kick";
import {
  dateTime,
  differenceTone,
  type CountResult,
  type Drawer,
  serialText,
  type Here,
} from "@/lib/registers";

type Dialog = "pay_in" | "pay_out" | "drop" | "count" | "start" | "end" | null;

async function call<T>(
  method: "GET" | "POST" | "PUT",
  path: string,
  body?: unknown,
): Promise<{
  data: T | null;
  status: number;
  error: string | null;
  code?: string;
}> {
  try {
    const response = await fetch(path, {
      method,
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const json = await response.json().catch(() => null);
    if (response.ok)
      return { data: json as T, status: response.status, error: null };
    return {
      data: null,
      status: response.status,
      code: json?.error?.code,
      error:
        json?.error?.details?.[0]?.message ??
        json?.error?.message ??
        "Something went wrong.",
    };
  } catch {
    return { data: null, status: 0, error: "Cannot reach the server." };
  }
}

export default function RegisterPage() {
  const shop = useShop();
  const { me } = shop;
  const feedback = useFeedback();
  // undefined = loading, null = this device isn't a register.
  const [here, setHere] = useState<Here | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);
  const [dialog, setDialog] = useState<Dialog>(null);
  const [ended, setEnded] = useState<Drawer | null>(null);
  const [counted, setCounted] = useState<CountResult | null>(null);

  const load = useCallback(async () => {
    const result = await call<Here>("GET", "/api/shop/register");
    if (result.status === 409) {
      setHere(null);
    } else if (result.data) {
      setHere(result.data);
      setError(null);
    } else {
      setError(result.error);
    }
  }, []);

  useEffect(() => {
    let active = true;
    call<Here>("GET", "/api/shop/register").then((result) => {
      if (!active) return;
      if (result.status === 409) setHere(null);
      else if (result.data) setHere(result.data);
      else setError(result.error);
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    window.addEventListener(DRAWER_STARTED, load);
    return () => window.removeEventListener(DRAWER_STARTED, load);
  }, [load]);

  const [jobId, setJobId] = useState("");

  async function clock(action: "in" | "out") {
    const result = await call<{
      clock: Here["clock"];
      ended_elsewhere: string | null;
    }>("POST", "/api/shop/register/clock", {
      action,
      job_id: action === "in" ? jobId || null : null,
    });
    if (!result.data) {
      feedback.toast(result.error ?? "Couldn't clock you", "error");
      return;
    }
    feedback.toast(
      action === "out"
        ? "Clocked out"
        : result.data.ended_elsewhere
          ? `Clocked in here. Your shift at ${result.data.ended_elsewhere} ended.`
          : "Clocked in",
    );
    await load();
  }

  async function forget() {
    const ok = await feedback.confirm({
      title: "Forget this device?",
      message:
        "This browser stops being a register. To use it again, make a new code under Settings → Registers.",
      confirmLabel: "Forget device",
      danger: true,
    });
    if (!ok) return;
    await fetch("/api/device/forget", { method: "POST" });
    setHere(null);
  }

  const device = here?.device;
  const drawer = device?.drawer;
  const canKick = Boolean(device?.printer && device.printer.kind !== "driver");

  async function kick() {
    if (!device?.printer) return;
    const problem = await openCashDrawer(device.printer);
    if (problem) feedback.toast(problem, "error");
  }

  async function openByHand() {
    // Recorded first, so an opening is never missing from the drawer's history.
    const result = await call<Here>(
      "POST",
      "/api/shop/register/drawer/open",
      {},
    );
    if (result.error) feedback.toast(result.error, "error");
    else await kick();
  }

  const drawerOk = Boolean(here?.allowed_here && here.can_use_drawer);

  return (
    <ShopShell
      shop={shop}
      active="/registers"
      title={device ? device.name : "This register"}
      subtitle={
        device
          ? [device.branch_name, device.device_name, serialText(device)]
              .filter(Boolean)
              .join(" · ")
          : "Pair this device as one of your shop's registers."
      }
      breadcrumb={["Home", "Registers", "This register"]}
    >
      {error && (
        <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
          {error}
        </p>
      )}
      {here === undefined && !error && (
        <Card>
          <div className="h-24 animate-pulse rounded-lg bg-slate-100" />
        </Card>
      )}
      {here === null && <PairForm onPaired={load} />}
      {here && device && (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
          <div className="min-w-0 space-y-6">
            {!here.allowed_here && (
              <p className="flex items-start gap-3 rounded-2xl bg-amber-50 px-5 py-4 text-sm text-amber-900 ring-1 ring-amber-200">
                <Icon name="lock" className="mt-0.5 h-4 w-4 shrink-0" />
                <span>
                  {me?.name ?? "You"} isn&apos;t set up to work at{" "}
                  {device.branch_name}. Switch in with another PIN, or ask the
                  owner to add this location under Users.
                </span>
              </p>
            )}
            <Card
              title="Cash drawer"
              subtitle="One drawer for this register, shared by everyone who works on it."
              toolbar={
                drawerOk &&
                (drawer ? (
                  <button
                    onClick={() => setDialog("end")}
                    className="h-10 rounded-xl bg-active px-4 text-sm font-semibold text-on-active hover:bg-active/80"
                  >
                    End drawer
                  </button>
                ) : (
                  <button
                    onClick={() => setDialog("start")}
                    className="h-10 rounded-xl bg-accent px-4 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
                  >
                    Start drawer
                  </button>
                ))
              }
            >
              {drawer ? (
                <div className="space-y-5">
                  {drawer.drop_due && drawerOk && (
                    <p className="flex items-start gap-3 rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-900 ring-1 ring-amber-200">
                      <Icon name="lock" className="mt-0.5 h-4 w-4 shrink-0" />
                      <span>
                        The drawer is holding a lot of cash. Move some to the
                        safe with a <b>Safe drop</b>.
                      </span>
                    </p>
                  )}
                  {drawer.blind ? (
                    <dl className="grid gap-4 sm:grid-cols-2">
                      <Figure
                        label="Starting cash"
                        value={money(drawer.opening_cash)}
                      />
                      <Figure label="Expected in drawer" value="Blind count" />
                    </dl>
                  ) : (
                    <dl className="grid gap-4 sm:grid-cols-3">
                      <Figure
                        label="Starting cash"
                        value={money(drawer.opening_cash)}
                      />
                      <Figure
                        label={
                          Number(drawer.drops) > 0
                            ? `Paid in / out · safe drops ${money(drawer.drops)}`
                            : "Paid in / out"
                        }
                        value={money(
                          Number(drawer.expected_cash) -
                            Number(drawer.opening_cash) +
                            Number(drawer.drops),
                        )}
                      />
                      <Figure
                        label="Expected in drawer"
                        value={money(drawer.expected_cash)}
                        strong
                      />
                    </dl>
                  )}
                  <p className="text-xs text-muted">
                    Started {dateTime(drawer.opened_at)}
                    {drawer.opened_by && ` by ${drawer.opened_by}`}. Cash sales
                    are added by themselves.
                  </p>
                  {drawerOk && (
                    <div className="flex flex-wrap gap-2">
                      <button
                        onClick={() => setDialog("pay_in")}
                        className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                      >
                        Pay in
                      </button>
                      <button
                        onClick={() => setDialog("pay_out")}
                        className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                      >
                        Pay out
                      </button>
                      <button
                        onClick={() => setDialog("drop")}
                        className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                      >
                        Safe drop
                      </button>
                      <button
                        onClick={() => setDialog("count")}
                        className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                      >
                        Count drawer
                      </button>
                      {canKick && (
                        <button
                          onClick={openByHand}
                          className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                        >
                          Open drawer
                        </button>
                      )}
                    </div>
                  )}
                </div>
              ) : (
                <p className="text-sm text-muted">
                  The drawer isn&apos;t started. Count the cash and start it
                  before the first sale.
                </p>
              )}
              {here.allowed_here && !here.can_use_drawer && (
                <p className="mt-4 text-xs text-muted">
                  Your role can&apos;t use the cash drawer.
                </p>
              )}
            </Card>
            {can(me, "registers.edit") && (
              <PrinterCard
                key={device.id}
                printer={device.printer}
                onSave={async (printer) => {
                  const result = await call<Here>(
                    "PUT",
                    "/api/shop/register/printer",
                    { printer },
                  );
                  if (result.data) setHere(result.data);
                  return result.error;
                }}
              />
            )}
          </div>

          <div className="space-y-6">
            <Card title="Time clock">
              <div className="space-y-4">
                <div className="flex items-center gap-3">
                  <span
                    className={`flex h-10 w-10 items-center justify-center rounded-xl ${here.clock.clocked_in ? "bg-teal/10 text-teal" : "bg-slate-100 text-muted"}`}
                  >
                    <Icon name="clock" />
                  </span>
                  <div className="min-w-0">
                    <p className="font-semibold text-navy">{me?.name}</p>
                    <p className="text-xs text-muted">
                      {here.clock.clocked_in
                        ? `Clocked in${here.clock.job_name ? ` as ${here.clock.job_name}` : ""} at ${here.clock.branch_name} since ${dateTime(here.clock.since)}`
                        : "Not clocked in"}
                    </p>
                  </div>
                </div>
                {(here.jobs ?? []).length > 1 &&
                  !(
                    here.clock.clocked_in &&
                    here.clock.branch_name === device.branch_name
                  ) && (
                    <label className="block text-xs font-semibold text-muted">
                      Job
                      <select
                        value={jobId}
                        onChange={(e) => setJobId(e.target.value)}
                        className="mt-1 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy"
                      >
                        <option value="">
                          Pick the job you&apos;re working
                        </option>
                        {(here.jobs ?? []).map((j) => (
                          <option key={j.id} value={j.id}>
                            {j.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                {here.clock.clocked_in &&
                here.clock.branch_name === device.branch_name ? (
                  <button
                    onClick={() => clock("out")}
                    className="h-11 w-full rounded-xl text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                  >
                    Clock out
                  </button>
                ) : (
                  <button
                    onClick={() => clock("in")}
                    disabled={
                      !here.allowed_here ||
                      ((here.jobs ?? []).length > 1 && !jobId)
                    }
                    className="h-11 w-full rounded-xl bg-accent text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-40"
                  >
                    {here.clock.clocked_in
                      ? `Clock in here (ends ${here.clock.branch_name})`
                      : "Clock in"}
                  </button>
                )}
                <p className="text-xs text-muted">
                  Someone else? Use{" "}
                  <span className="font-semibold">Switch user</span> at the top
                  and type their PIN.
                </p>
              </div>
            </Card>
            {can(me, "registers.edit") && (
              <button
                onClick={forget}
                className="text-xs font-semibold text-muted hover:text-rose-600"
              >
                Forget this device
              </button>
            )}
          </div>
        </div>
      )}

      {dialog === "start" && here && (
        <StartDrawer
          here={here}
          onClose={() => setDialog(null)}
          onStarted={() => {
            setDialog(null);
            feedback.toast("Saved");
            void load();
          }}
        />
      )}
      {dialog && dialog !== "start" && device && (
        <DrawerDialog
          kind={dialog}
          expected={drawer?.expected_cash ?? null}
          onClose={() => setDialog(null)}
          onDone={async (result) => {
            setDialog(null);
            if (result && "id" in result) setEnded(result);
            else if (result) setCounted(result);
            else {
              feedback.toast("Saved");
              void kick();
            }
            await load();
          }}
        />
      )}
      {ended && <EndedDialog drawer={ended} onClose={() => setEnded(null)} />}
      {counted && (
        <CountedDialog result={counted} onClose={() => setCounted(null)} />
      )}
    </ShopShell>
  );
}

function Figure({
  label,
  value,
  strong,
}: {
  label: string;
  value: string;
  strong?: boolean;
}) {
  return (
    <div className="rounded-xl bg-slate-50 px-4 py-3">
      <dt className="text-xs font-semibold text-muted">{label}</dt>
      <dd
        className={`mt-1 tabular-nums ${strong ? "text-xl font-bold text-navy" : "text-lg font-semibold text-navy"}`}
      >
        {value}
      </dd>
    </div>
  );
}

function PairForm({ onPaired }: { onPaired: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    const result = await call("POST", "/api/device/pair", {
      code: String(form.get("code") ?? "").trim(),
      device_name: String(form.get("device_name") ?? "").trim() || null,
    });
    setBusy(false);
    if (result.error) {
      setError(result.error);
      return;
    }
    await onPaired();
  }

  return (
    <Card title="Set up this device">
      <form onSubmit={submit} className="max-w-md space-y-4">
        <p className="text-sm text-muted">
          Ask the owner or a manager for an activation code from{" "}
          <span className="font-semibold text-navy">Settings → Registers</span>.
          After that, anyone allowed at that location switches in here with
          their PIN.
        </p>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <TextInput
          label="Activation code"
          name="code"
          required
          minLength={8}
          maxLength={12}
          autoFocus
          autoComplete="off"
          inputMode="numeric"
          placeholder="1234-5678"
          className="[&_input]:font-mono [&_input]:tracking-widest"
        />
        <TextInput
          label="Device name (optional)"
          name="device_name"
          maxLength={100}
          placeholder="e.g. Counter iPad"
        />
        <SaveButton busy={busy}>Set up device</SaveButton>
      </form>
    </Card>
  );
}

function DrawerDialog({
  kind,
  expected,
  onClose,
  onDone,
}: {
  kind: Exclude<Dialog, null | "start">;
  expected: string | null;
  onClose: () => void;
  onDone: (result: Drawer | CountResult | null) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Set when the shop wants a manager to approve: why, shown above the PIN box.
  const [approval, setApproval] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  const titles = {
    pay_in: "Pay in",
    pay_out: "Pay out",
    drop: "Safe drop",
    count: "Count drawer",
    end: "End cash drawer",
  };

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const amount = String(form.get("amount") ?? "");
    const note = String(form.get("note") ?? "").trim();
    const approverPin = String(form.get("approver_pin") ?? "") || null;
    setBusy(true);
    setError(null);
    const result =
      kind === "end"
        ? await call<Drawer>("POST", "/api/shop/register/drawer/end", {
            counted_cash: amount,
            note: note || null,
            approver_pin: approverPin,
          })
        : kind === "count"
          ? await call<CountResult>("POST", "/api/shop/register/drawer/count", {
              counted_cash: amount,
              note: note || null,
            })
          : await call("POST", "/api/shop/register/drawer/move", {
              kind,
              amount,
              note: note || null,
              approver_pin: approverPin,
            });
    setBusy(false);
    if (result.code === "approval_needed") {
      setApproval(result.error);
      setError(null);
      return;
    }
    if (result.error) {
      setError(result.error);
      return;
    }
    await onDone(
      kind === "end"
        ? (result.data as Drawer)
        : kind === "count"
          ? (result.data as CountResult)
          : null,
    );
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
        className="dialog-in relative w-full max-w-sm space-y-4 rounded-2xl bg-white p-6 shadow-2xl"
      >
        <h2 className="text-lg font-bold text-navy">{titles[kind]}</h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <TextInput
          label={
            kind === "end" || kind === "count"
              ? "Cash counted in the drawer ($)"
              : kind === "drop"
                ? "Cash moved to the safe ($)"
                : "Amount ($)"
          }
          name="amount"
          max={1000000}
          type="number"
          min={kind === "end" || kind === "count" ? 0 : 0.01}
          step="0.01"
          required
          autoFocus
          inputMode="decimal"
          hint={
            kind === "end"
              ? "Count everything in the drawer. You see the difference after you end it."
              : kind === "count"
                ? "A check during the day, e.g. when cashiers hand over. No cash moves."
                : kind === "drop"
                  ? "Put the cash in the safe; it's taken off what the drawer should hold."
                  : undefined
          }
        />
        <TextInput
          label={
            kind === "pay_in" || kind === "pay_out"
              ? "Reason"
              : "Note (optional)"
          }
          name="note"
          required={kind === "pay_in" || kind === "pay_out"}
          maxLength={kind === "end" ? 500 : 200}
          placeholder={
            kind === "pay_out"
              ? "e.g. Ice for the cooler"
              : kind === "pay_in"
                ? "e.g. Change from the bank"
                : undefined
          }
        />
        {approval && (
          <div className="space-y-3 rounded-xl bg-amber-50 p-4">
            <p className="flex items-center gap-2 text-sm font-semibold text-amber-800">
              <Icon name="key" className="h-4 w-4" />
              {approval}
            </p>
            <TextInput
              label="Manager PIN"
              name="approver_pin"
              type="password"
              inputMode="numeric"
              pattern="[0-9]{4}"
              maxLength={4}
              required
              autoFocus
              autoComplete="off"
              hint="A manager types their own 4-digit PIN to approve."
            />
          </div>
        )}
        {(kind === "pay_out" || kind === "drop") && expected && (
          <p className="text-xs text-muted">
            In the drawer now: {money(expected)}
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
            {approval ? "Approve" : titles[kind]}
          </SaveButton>
        </div>
      </form>
    </div>,
    document.body,
  );
}

function EndedDialog({
  drawer,
  onClose,
}: {
  drawer: Drawer;
  onClose: () => void;
}) {
  const diff = Number(drawer.difference ?? 0);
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
      <div className="dialog-in relative w-full max-w-sm space-y-4 rounded-2xl bg-white p-6 shadow-2xl">
        <h2 className="text-lg font-bold text-navy">Drawer ended</h2>
        <dl className="divide-y divide-slate-100 text-sm">
          {(
            [
              ["Starting cash", money(drawer.opening_cash)],
              ["Paid in", money(drawer.pay_in)],
              ["Paid out", money(drawer.pay_out)],
              ["Safe drops", money(drawer.drops)],
              [
                "Expected",
                drawer.expected_cash === null
                  ? "—"
                  : money(drawer.expected_cash),
              ],
              ["Counted", money(drawer.counted_cash)],
            ] as const
          )
            .filter(
              ([, value]) => drawer.expected_cash !== null || value !== "—",
            )
            .map(([label, value]) => (
              <div key={label} className="flex justify-between py-2">
                <dt className="text-muted">{label}</dt>
                <dd className="font-semibold tabular-nums text-navy">
                  {value}
                </dd>
              </div>
            ))}
          {drawer.difference === null ? (
            <p className="py-3 text-sm text-muted">
              Blind count: your manager sees whether the drawer is over or
              short.
            </p>
          ) : (
            <div className="flex justify-between py-2">
              <dt className="font-semibold text-navy">
                {diff < 0 ? "Short" : diff > 0 ? "Over" : "Difference"}
              </dt>
              <dd
                className={`font-bold tabular-nums ${differenceTone(drawer.difference)}`}
              >
                {money(drawer.difference)}
              </dd>
            </div>
          )}
        </dl>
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

function CountedDialog({
  result,
  onClose,
}: {
  result: CountResult;
  onClose: () => void;
}) {
  const diff = Number(result.difference ?? 0);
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
      <div className="dialog-in relative w-full max-w-sm space-y-4 rounded-2xl bg-white p-6 shadow-2xl">
        <h2 className="text-lg font-bold text-navy">Drawer counted</h2>
        <dl className="divide-y divide-slate-100 text-sm">
          <div className="flex justify-between py-2">
            <dt className="text-muted">Counted</dt>
            <dd className="font-semibold tabular-nums text-navy">
              {money(result.counted_cash)}
            </dd>
          </div>
          {result.expected_cash !== null && (
            <div className="flex justify-between py-2">
              <dt className="text-muted">Expected</dt>
              <dd className="font-semibold tabular-nums text-navy">
                {money(result.expected_cash)}
              </dd>
            </div>
          )}
          {result.difference !== null ? (
            <div className="flex justify-between py-2">
              <dt className="font-semibold text-navy">
                {diff < 0 ? "Short" : diff > 0 ? "Over" : "Difference"}
              </dt>
              <dd
                className={`font-bold tabular-nums ${differenceTone(result.difference)}`}
              >
                {money(result.difference)}
              </dd>
            </div>
          ) : (
            <p className="py-3 text-sm text-muted">
              Saved. Your manager sees whether it matches.
            </p>
          )}
        </dl>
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
