"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { AddonNeeded } from "@/components/addon-needed";
import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { SettingsFrame } from "@/components/settings-frame";
import { can, useShop } from "@/components/shop-shell";
import type { ShopAddon } from "@/lib/addons";
import type { Register } from "@/lib/registers";
import { PROVIDERS, type Terminal } from "@/lib/terminals";

type Place = { id: string; name: string; is_active: boolean };

const BUTTON =
  "rounded-lg px-3 py-1.5 text-xs font-semibold ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40";
const SELECT =
  "mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent";

export default function CardMachinesPage() {
  const shop = useShop();
  const { request, me } = shop;
  const feedback = useFeedback();
  const [terminals, setTerminals] = useState<Terminal[] | null>(null);
  const [registers, setRegisters] = useState<Register[]>([]);
  const [places, setPlaces] = useState<Place[]>([]);
  const [editing, setEditing] = useState<Terminal | "new" | null>(null);
  const [addon, setAddon] = useState<ShopAddon | null>(null);
  const canView = can(me, "registers.view") || can(me, "registers.edit");
  const canEdit = can(me, "registers.edit");

  const load = useCallback(async () => {
    const { data } = await request<Terminal[]>("GET", "card-terminals");
    setTerminals(data ?? []);
  }, [request]);

  useEffect(() => {
    if (!me || !canView) return;
    let active = true;
    Promise.all([
      request<Terminal[]>("GET", "card-terminals"),
      request<Register[]>("GET", "registers"),
      request<Place[]>("GET", "branches"),
      request<ShopAddon[]>("GET", "addons"),
    ]).then(([list, regs, placeList, addons]) => {
      if (!active) return;
      setAddon(addons.data?.find((a) => a.code === "card_machines") ?? null);
      setTerminals(list.data ?? []);
      setRegisters(regs.data ?? []);
      setPlaces((placeList.data ?? []).filter((p) => p.is_active));
    });
    return () => {
      active = false;
    };
  }, [request, me, canView]);

  async function remove(terminal: Terminal) {
    const ok = await feedback.confirm({
      title: `Remove ${terminal.name}?`,
      message:
        "The register stops sending card payments to it. Past payments stay.",
      confirmLabel: "Remove",
      danger: true,
    });
    if (!ok) return;
    const { error } = await request("DELETE", `card-terminals/${terminal.id}`);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${terminal.name} removed`);
    await load();
  }

  return (
    <SettingsFrame
      shop={shop}
      active="/settings/card-machines"
      title="Card machines"
      subtitle="Put a card machine next to a register: the register sends the amount, the customer taps or dips on the machine, and the sale gets the result. Card numbers never touch OpalPOS."
      actions={
        canEdit && (
          <button
            onClick={() => setEditing("new")}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="plus" className="h-4 w-4" />
            Add card machine
          </button>
        )
      }
    >
      {addon && !addon.usable && <AddonNeeded addon={addon} />}
      {me && !canView ? (
        <NoAccess what="card machines" />
      ) : !terminals ? (
        <Card>
          <div className="h-16 animate-pulse rounded-lg bg-slate-100" />
        </Card>
      ) : terminals.length === 0 ? (
        <Card title="No card machines yet">
          <p className="text-sm text-muted">
            Add your Valor (PAX) machine and choose the register it sits next
            to. Until then, take cards on the machine and record them as Card
            when you charge.
          </p>
        </Card>
      ) : (
        <Card flush>
          <ul className="divide-y divide-slate-100">
            {terminals.map((t) => (
              <li
                key={t.id}
                className="flex flex-wrap items-center gap-4 px-6 py-4"
              >
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
                  <Icon name="card" />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold text-navy">
                    {t.name}
                    {!t.is_active && (
                      <span className="ml-2 rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-semibold text-slate-600">
                        Off
                      </span>
                    )}
                  </p>
                  <p className="text-xs text-muted">
                    {[
                      t.provider_name,
                      t.branch_name,
                      t.register_name
                        ? `next to ${t.register_name}`
                        : "no register yet",
                      t.settings.epi ? `EPI ${t.settings.epi}` : null,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                  {!t.ready && t.note && (
                    <p className="mt-1 text-xs text-amber-700">{t.note}</p>
                  )}
                </div>
                <span
                  className={`rounded-full px-2.5 py-1 text-xs font-semibold ${t.ready && t.is_active ? "bg-teal/10 text-teal" : "bg-amber-50 text-amber-700"}`}
                >
                  {t.ready && t.is_active ? "Ready" : "Not ready"}
                </span>
                {canEdit && (
                  <div className="flex gap-2">
                    <button onClick={() => setEditing(t)} className={BUTTON}>
                      Edit
                    </button>
                    <button
                      onClick={() => remove(t)}
                      className={`${BUTTON} text-rose-600`}
                    >
                      Remove
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}
      {editing && (
        <TerminalDialog
          terminal={editing === "new" ? null : editing}
          places={places}
          registers={registers}
          onClose={() => setEditing(null)}
          onSave={async (body) => {
            const { error } = await request(
              editing === "new" ? "POST" : "PUT",
              editing === "new"
                ? "card-terminals"
                : `card-terminals/${editing.id}`,
              body,
            );
            if (error) return error;
            feedback.toast(editing === "new" ? "Card machine added" : "Saved");
            setEditing(null);
            await load();
            return null;
          }}
        />
      )}
    </SettingsFrame>
  );
}

function TerminalDialog({
  terminal,
  places,
  registers,
  onClose,
  onSave,
}: {
  terminal: Terminal | null;
  places: Place[];
  registers: Register[];
  onClose: () => void;
  onSave: (body: object) => Promise<string | null>;
}) {
  const [name, setName] = useState(terminal?.name ?? "");
  const [provider, setProvider] = useState<Terminal["provider"]>(
    terminal?.provider ?? "valor",
  );
  const [branch, setBranch] = useState(
    terminal?.branch_id ?? places[0]?.id ?? "",
  );
  const [register, setRegister] = useState(terminal?.register_id ?? "");
  const [channel, setChannel] = useState(terminal?.settings.channel_id ?? "");
  const [epi, setEpi] = useState(terminal?.settings.epi ?? "");
  const [active, setActive] = useState(terminal?.is_active ?? true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const here = registers.filter((r) => r.branch_id === branch && r.is_active);
  const info = PROVIDERS.find((p) => p.key === provider);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const problem = await onSave({
      name,
      provider,
      branch_id: branch,
      register_id: register || null,
      settings:
        provider === "valor"
          ? { channel_id: channel.trim(), epi: epi.trim() }
          : {},
      is_active: active,
    });
    setBusy(false);
    setError(problem);
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label={terminal ? `Edit ${terminal.name}` : "Add card machine"}
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <form
        onSubmit={submit}
        className="dialog-in relative max-h-[92vh] w-full max-w-lg space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
      >
        <h2 className="text-lg font-bold text-navy">
          {terminal ? `Edit ${terminal.name}` : "Add card machine"}
        </h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-600">
            {error}
          </p>
        )}
        <TextInput
          label="Name"
          value={name}
          maxLength={60}
          required
          autoFocus
          placeholder="e.g. Front counter PAX"
          onChange={(e) => setName(e.target.value)}
        />
        <label className="block">
          <span className="text-xs font-semibold text-muted">Provider</span>
          <select
            value={provider}
            onChange={(e) =>
              setProvider(e.target.value as Terminal["provider"])
            }
            className={SELECT}
          >
            {PROVIDERS.map((p) => (
              <option key={p.key} value={p.key}>
                {p.name}
              </option>
            ))}
          </select>
          {info && (
            <span className="mt-1 block text-xs text-muted">{info.hint}</span>
          )}
        </label>
        {provider === "valor" && (
          <div className="grid gap-4 sm:grid-cols-2">
            <TextInput
              label="Channel ID"
              value={channel}
              required
              maxLength={60}
              onChange={(e) => setChannel(e.target.value)}
            />
            <TextInput
              label="EPI (10 digits)"
              value={epi}
              required
              inputMode="numeric"
              pattern="\d{10}"
              maxLength={10}
              onChange={(e) => setEpi(e.target.value.replace(/\D/g, ""))}
            />
          </div>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <span className="text-xs font-semibold text-muted">Location</span>
            <select
              value={branch}
              onChange={(e) => {
                setBranch(e.target.value);
                setRegister("");
              }}
              className={SELECT}
            >
              {places.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="text-xs font-semibold text-muted">
              Next to register
            </span>
            <select
              value={register}
              onChange={(e) => setRegister(e.target.value)}
              className={SELECT}
            >
              <option value="">Not yet</option>
              {here.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="flex items-center gap-2 text-sm text-navy">
          <input
            type="checkbox"
            checked={active}
            onChange={(e) => setActive(e.target.checked)}
            className="h-4 w-4 accent-accent"
          />
          On
        </label>
        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>
            {terminal ? "Save changes" : "Add card machine"}
          </SaveButton>
        </div>
      </form>
    </div>,
    document.body,
  );
}
