"use client";

import { useEffect, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import { Icon } from "@/components/icons";

import { formatDate, sendAdmin, timeAgo } from "../admin-kit";

export type StoreDraft = {
  name: string;
  address: string;
  city: string;
  state: string;
  postal_code: string;
  registers: string;
};

export function emptyStore(number: number): StoreDraft {
  return {
    name: `Store ${number}`,
    address: "",
    city: "",
    state: "",
    postal_code: "",
    registers: "1",
  };
}

export function storeBody(store: StoreDraft) {
  return {
    name: store.name.trim(),
    address: store.address.trim() || null,
    city: store.city.trim() || null,
    state: store.state.trim().toUpperCase() || null,
    postal_code: store.postal_code.trim() || null,
    registers: Number(store.registers) || 0,
  };
}

/** Name, address and number of registers of one store. */
export function StoreFields({
  store,
  onChange,
}: {
  store: StoreDraft;
  onChange: (store: StoreDraft) => void;
}) {
  const field = (key: keyof StoreDraft) => ({
    value: store[key],
    onChange: (event: { target: { value: string } }) =>
      onChange({ ...store, [key]: event.target.value }),
  });
  return (
    <div className="grid grid-cols-6 gap-3">
      <TextInput
        label="Store name"
        className="col-span-4"
        required
        minLength={2}
        maxLength={150}
        {...field("name")}
      />
      <TextInput
        label="Registers"
        className="col-span-2"
        type="number"
        min={0}
        max={20}
        required
        {...field("registers")}
      />
      <TextInput
        label="Street address"
        className="col-span-6"
        maxLength={500}
        {...field("address")}
      />
      <TextInput
        label="City"
        className="col-span-3"
        maxLength={100}
        {...field("city")}
      />
      <TextInput
        label="State"
        className="col-span-1"
        maxLength={2}
        placeholder="TX"
        {...field("state")}
      />
      <TextInput
        label="ZIP"
        className="col-span-2"
        maxLength={10}
        {...field("postal_code")}
      />
    </div>
  );
}

type SetupRegister = {
  id: string;
  name: string;
  paired: boolean;
  last_seen_at: string | null;
  code_expires_at: string | null;
};

type SetupStore = {
  id: string;
  name: string;
  address: string | null;
  stage: "setup" | "shipped" | "paired" | "live";
  shipped_at: string | null;
  paired: number;
  registers: SetupRegister[];
};

type ShopSetup = { stores: SetupStore[] };

type Sheet = {
  business: string;
  /** Where the codes are typed on the devices. */
  activate_url: string;
  expires_at: string;
  codes: {
    store: string;
    address: string | null;
    register_name: string;
    code: string;
  }[];
};

const STAGES: [SetupStore["stage"], string][] = [
  ["setup", "Setup"],
  ["shipped", "Shipped"],
  ["paired", "Paired"],
  ["live", "Live"],
];

const SMALL =
  "inline-flex h-8 items-center gap-1.5 whitespace-nowrap rounded-lg px-3 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-50";

function Stages({ stage }: { stage: SetupStore["stage"] }) {
  const at = STAGES.findIndex(([key]) => key === stage);
  return (
    <ol className="flex flex-wrap items-center gap-1.5 text-xs font-semibold">
      {STAGES.map(([key, label], i) => (
        <li
          key={key}
          aria-current={i === at ? "step" : undefined}
          className={`rounded-full px-2.5 py-1 ${
            i === at
              ? key === "live"
                ? "bg-teal text-white"
                : "bg-accent text-white"
              : i < at
                ? "bg-teal/10 text-teal"
                : "bg-slate-100 text-slate-500"
          }`}
        >
          {label}
        </li>
      ))}
    </ol>
  );
}

/** Business page: every store with its registers, how far it is, and the activation codes to print. */
export function StoresCard({
  businessId,
  getJson,
  canManage,
  onChange,
  onFill,
}: {
  businessId: string;
  getJson: <T>(path: string) => Promise<T | null>;
  canManage: boolean;
  onChange: () => void;
  /** Opens the shop in setup mode; missing while the shop is suspended. */
  onFill?: () => void;
}) {
  const feedback = useFeedback();
  const [shop, setShop] = useState<ShopSetup | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState<StoreDraft | null>(null);
  const [sheet, setSheet] = useState<Sheet | null>(null);
  const [phoneCode, setPhoneCode] = useState<Sheet | null>(null);
  const url = `businesses/${businessId}/setup`;

  useEffect(() => {
    let active = true;
    getJson<ShopSetup>(url).then((data) => {
      if (!active) return;
      setShop(data);
      setFailed(data === null);
    });
    return () => {
      active = false;
    };
  }, [getJson, url]);

  async function send(
    method: "POST" | "PUT" | "DELETE",
    path: string,
    body: unknown,
    done: string,
  ) {
    setBusy(true);
    const { data, error } = await sendAdmin<ShopSetup>(
      method,
      `${url}/${path}`,
      body,
    );
    setBusy(false);
    if (!data) {
      feedback.toast(error ?? "Could not save. Please try again.", "error");
      return false;
    }
    setShop(data);
    feedback.toast(done);
    onChange();
    return true;
  }

  async function removeRegister(register: SetupRegister) {
    const ok = await feedback.confirm({
      title: `Remove ${register.name}?`,
      message: `${
        register.paired
          ? "Its device is unpaired and can't sell any more."
          : register.code_expires_at
            ? "Its activation code stops working."
            : "It has no device yet."
      } If it was ever used, its sales and drawer history stay, and the shop can turn it on again under Settings → Registers.`,
      confirmLabel: "Remove",
      danger: true,
    });
    if (!ok) return;
    await send(
      "DELETE",
      `registers/${register.id}`,
      undefined,
      `${register.name} removed.`,
    );
  }

  /** The shop is on the phone: its app was removed, or the device was replaced. */
  async function newCode(register: SetupRegister) {
    const ok = await feedback.confirm({
      title: `New code for ${register.name}?`,
      message: `Give it only to the owner or a manager you know: whoever types it gets this register. ${
        register.paired
          ? "The device it has now stops being this register when the code is used."
          : register.code_expires_at
            ? "The code it has now stops working."
            : ""
      }`.trim(),
      confirmLabel: "Make code",
    });
    if (!ok) return;
    setBusy(true);
    const { data, error } = await sendAdmin<Sheet>(
      "POST",
      `${url}/registers/${register.id}/code`,
    );
    setBusy(false);
    if (!data) {
      feedback.toast(error ?? "Could not make the code.", "error");
      return;
    }
    setPhoneCode(data);
    getJson<ShopSetup>(url).then((fresh) => fresh && setShop(fresh));
  }

  async function printCodes(store: SetupStore | null) {
    const mine = (store ? [store] : (shop?.stores ?? [])).flatMap(
      (s) => s.registers,
    );
    if (mine.some((r) => r.code_expires_at)) {
      const ok = await feedback.confirm({
        title: "Make new activation codes?",
        message:
          "Codes already printed or given out for these registers stop working. Devices already paired are not affected.",
        confirmLabel: "Make new codes",
      });
      if (!ok) return;
    }
    setBusy(true);
    const { data, error } = await sendAdmin<Sheet>("POST", `${url}/codes`, {
      branch_id: store?.id ?? null,
    });
    setBusy(false);
    if (!data) {
      feedback.toast(error ?? "Could not make the codes.", "error");
      return;
    }
    setSheet(data);
    getJson<ShopSetup>(url).then((fresh) => fresh && setShop(fresh));
  }

  async function addStore(event: FormEvent) {
    event.preventDefault();
    if (!adding) return;
    const ok = await send(
      "POST",
      "stores",
      storeBody(adding),
      `${adding.name.trim()} added.`,
    );
    if (ok) setAdding(null);
  }

  const waiting = (shop?.stores ?? [])
    .flatMap((s) => s.registers)
    .filter((r) => !r.paired).length;

  return (
    <Card
      title="Stores & registers"
      subtitle="Set the shop up here: this stays, unlike what is added while opened as owner."
      toolbar={
        canManage &&
        waiting > 0 && (
          <button
            type="button"
            disabled={busy}
            onClick={() => printCodes(null)}
            className={SMALL}
          >
            <Icon name="receipt" className="h-3.5 w-3.5" />
            Print all codes
          </button>
        )
      }
    >
      {failed && (
        <p className="text-sm text-rose-600">
          Could not load the stores. Reload the page to try again.
        </p>
      )}
      {!shop && !failed && (
        <div className="h-40 animate-pulse rounded-xl bg-slate-100" />
      )}
      {shop && (
        <div className="space-y-4">
          {canManage && onFill && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-accent/5 p-4">
              <p className="min-w-0 flex-1 text-sm text-navy">
                <span className="font-semibold">
                  Products, stock, taxes and staff
                </span>
                <span className="block text-xs text-muted">
                  Opens the shop so you can fill it for the owner. What you add
                  stays.
                </span>
              </p>
              <button
                type="button"
                onClick={onFill}
                className="h-9 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90"
              >
                Fill the shop
              </button>
            </div>
          )}
          {shop.stores.map((store) => (
            <section
              key={store.id}
              className="space-y-3 rounded-xl p-4 ring-1 ring-slate-200"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="font-semibold text-navy">{store.name}</h3>
                  <p className="text-xs text-muted">
                    {store.address ?? "No address yet"}
                  </p>
                </div>
                <Stages stage={store.stage} />
              </div>
              {store.registers.length === 0 ? (
                <p className="text-sm text-muted">No registers yet.</p>
              ) : (
                <ul className="divide-y divide-slate-100 text-sm">
                  {store.registers.map((register) => (
                    <li
                      key={register.id}
                      className="flex flex-wrap items-center justify-between gap-2 py-2"
                    >
                      <span className="min-w-0 flex-1 text-navy">
                        {register.name}
                      </span>
                      <span
                        className={`text-xs ${register.paired ? "font-semibold text-teal" : "text-muted"}`}
                      >
                        {register.paired
                          ? register.last_seen_at
                            ? `Paired · seen ${timeAgo(register.last_seen_at)}`
                            : "Paired"
                          : register.code_expires_at
                            ? `Code works until ${formatDate(register.code_expires_at)}`
                            : "No device or code yet"}
                      </span>
                      {canManage && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => newCode(register)}
                          aria-label={`New code for ${register.name}`}
                          className="rounded-lg px-2 py-1 text-xs font-semibold text-accent hover:bg-accent/5 disabled:opacity-50"
                        >
                          New code
                        </button>
                      )}
                      {canManage && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => removeRegister(register)}
                          aria-label={`Remove ${register.name}`}
                          className="rounded-lg px-2 py-1 text-xs font-semibold text-rose-600 hover:bg-rose-50 disabled:opacity-50"
                        >
                          Remove
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
              {canManage && (
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      send(
                        "POST",
                        `stores/${store.id}/registers`,
                        { count: 1 },
                        "Register added.",
                      )
                    }
                    className={SMALL}
                  >
                    Add register
                  </button>
                  {store.paired < store.registers.length && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => printCodes(store)}
                      className={SMALL}
                    >
                      Print codes
                    </button>
                  )}
                  {(store.stage === "setup" || store.stage === "shipped") &&
                    store.registers.length > 0 && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() =>
                          send(
                            "PUT",
                            `stores/${store.id}/shipped`,
                            { shipped: !store.shipped_at },
                            store.shipped_at
                              ? "Marked as not shipped."
                              : "Marked as shipped.",
                          )
                        }
                        className={SMALL}
                      >
                        {store.shipped_at ? "Undo shipped" : "Mark shipped"}
                      </button>
                    )}
                  {store.shipped_at && (
                    <span className="text-xs text-muted">
                      Shipped {formatDate(store.shipped_at)}
                    </span>
                  )}
                </div>
              )}
            </section>
          ))}
          {canManage &&
            (adding ? (
              <form
                onSubmit={addStore}
                className="space-y-4 rounded-xl bg-slate-50 p-4"
              >
                <StoreFields store={adding} onChange={setAdding} />
                <div className="flex justify-end gap-3">
                  <button
                    type="button"
                    onClick={() => setAdding(null)}
                    className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-white"
                  >
                    Cancel
                  </button>
                  <SaveButton busy={busy}>Add store</SaveButton>
                </div>
              </form>
            ) : (
              <button
                type="button"
                onClick={() => setAdding(emptyStore(shop.stores.length + 1))}
                className="text-sm font-semibold text-accent hover:underline"
              >
                + Add store
              </button>
            ))}
        </div>
      )}
      {sheet && <CodeSheet sheet={sheet} onClose={() => setSheet(null)} />}
      {phoneCode && (
        <PhoneCode sheet={phoneCode} onClose={() => setPhoneCode(null)} />
      )}
    </Card>
  );
}

/** One code to read out. */
function PhoneCode({ sheet, onClose }: { sheet: Sheet; onClose: () => void }) {
  const [row] = sheet.codes;
  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Activation code"
    >
      <div className="absolute inset-0 bg-overlay backdrop-blur-sm" />
      <div className="dialog-in relative w-full max-w-sm rounded-2xl bg-white p-6 text-center shadow-2xl">
        <h2 className="text-lg font-bold text-navy">{row.register_name}</h2>
        <p className="mt-1 text-sm text-muted">{sheet.business}</p>
        <p className="my-5 rounded-xl bg-slate-50 py-4 font-mono text-3xl font-bold tracking-widest text-navy">
          {row.code}
        </p>
        <p className="text-sm text-muted">
          They type it in the OpalPOS app on the device, or at{" "}
          <span className="font-semibold text-navy">
            {sheet.activate_url.replace(/^https?:\/\//, "")}
          </span>
          . It works once, for 24 hours, and can&apos;t be shown again.
        </p>
        <button
          type="button"
          onClick={onClose}
          className="mt-5 h-10 w-full rounded-xl bg-accent text-sm font-semibold text-white hover:bg-accent/90"
        >
          Done
        </button>
      </div>
    </div>
  );
}

/** One label per register, to put in the box with its device. The codes can't be shown again. */
function CodeSheet({ sheet, onClose }: { sheet: Sheet; onClose: () => void }) {
  const until = formatDate(sheet.expires_at);
  const labels = (
    <>
      <p className="mb-3 text-sm font-semibold text-navy">
        {sheet.business} · codes work until {until}
      </p>
      <div className="grid gap-3 sm:grid-cols-2 print:grid-cols-2">
        {sheet.codes.map((row) => (
          <div
            key={row.register_name}
            className="break-inside-avoid rounded-xl border border-dashed border-slate-400 p-4"
          >
            <p className="font-bold text-navy">{row.register_name}</p>
            {row.address && <p className="text-xs text-muted">{row.address}</p>}
            <p className="my-2 font-mono text-2xl font-bold tracking-widest text-navy">
              {row.code}
            </p>
            <p className="text-xs text-muted">
              Turn on and connect to Wi-Fi. Open{" "}
              <span className="font-semibold">
                {sheet.activate_url.replace(/^https?:\/\//, "")}
              </span>{" "}
              and type this code. Staff then log in with their PIN.
            </p>
          </div>
        ))}
      </div>
    </>
  );
  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Activation codes"
    >
      <style>{`
        @media print {
          @page { size: letter; margin: 12mm; }
          body > *:not(#code-print) { display: none !important; }
          #code-print { display: block !important; }
        }
      `}</style>
      {/* Printed from the top of the page, so a long list runs over several sheets of paper. */}
      {createPortal(
        <div id="code-print" className="hidden">
          {labels}
        </div>,
        document.body,
      )}
      <div className="absolute inset-0 bg-overlay backdrop-blur-sm" />
      <div className="dialog-in relative flex max-h-[90vh] w-full max-w-2xl flex-col gap-4 rounded-2xl bg-white p-6 shadow-2xl">
        <div>
          <h2 className="text-lg font-bold text-navy">Activation codes</h2>
          <p className="mt-1 text-sm text-muted">
            Print them now: these codes can&apos;t be shown again. Put each
            label in the box of its device.
          </p>
        </div>
        <div className="min-h-0 overflow-y-auto">{labels}</div>
        <div className="flex justify-end gap-3">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Close
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:opacity-90"
          >
            Print
          </button>
        </div>
      </div>
    </div>
  );
}
