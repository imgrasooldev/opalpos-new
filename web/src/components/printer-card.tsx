"use client";

import { useState, type FormEvent } from "react";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import {
  SaveButton,
  SelectInput,
  TextInput,
  Toggle,
} from "@/components/form-bits";
import { openCashDrawer, type Printer } from "@/lib/drawer-kick";

/** This register's receipt printer, which opens its cash drawer. */
export function PrinterCard({
  printer,
  onSave,
}: {
  printer: Printer | null;
  /** Returns what went wrong, or null. */
  onSave: (printer: Printer | null) => Promise<string | null>;
}) {
  const feedback = useFeedback();
  const [kind, setKind] = useState<Printer["kind"] | "">(printer?.kind ?? "");
  const [address, setAddress] = useState(printer?.address ?? "");
  const [secure, setSecure] = useState(printer?.secure ?? false);
  const [busy, setBusy] = useState(false);
  const [testing, setTesting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const network = kind === "epson" || kind === "star";
  const draft: Printer | null = kind
    ? {
        kind,
        address: network ? address.trim() : null,
        secure: network && secure,
      }
    : null;

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    const problem = await onSave(draft);
    setBusy(false);
    setError(problem);
    if (!problem) feedback.toast("Printer saved");
  }

  async function test() {
    if (!draft) return;
    setTesting(true);
    setError(null);
    const problem = await openCashDrawer(draft);
    setTesting(false);
    setError(problem);
    if (!problem) feedback.toast("The printer opened the drawer");
  }

  return (
    <Card
      title="Receipt printer"
      subtitle="The cash drawer plugs into the printer. OpalPOS tells it to open on every cash sale."
    >
      <form onSubmit={save} className="max-w-xl space-y-4">
        <SelectInput
          label="Printer"
          value={kind}
          onChange={(e) => setKind(e.target.value as Printer["kind"] | "")}
          options={[
            ["", "None: open the drawer by hand"],
            ["epson", "Epson on the network (e.g. TM-m30III)"],
            ["star", "Star on the network (e.g. mC-Print3)"],
            ["driver", "USB printer"],
          ]}
        />
        {network && (
          <>
            <TextInput
              label="Printer IP address"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              required
              maxLength={80}
              autoComplete="off"
              placeholder="e.g. 192.168.1.50"
              hint={
                kind === "epson"
                  ? "It's on the printer's network status page. ePOS-Print must be on in the printer's settings."
                  : "It's on the printer's self-test page. WebPRNT must be on in the printer's settings."
              }
            />
            <Toggle
              label="Secure connection (https)"
              description="Leave off for Chrome or Edge on a computer or Android; allow “local network” when it asks. iPads need this on, and the printer's certificate trusted on the iPad."
              checked={secure}
              onChange={setSecure}
            />
          </>
        )}
        {kind === "driver" && (
          <p className="rounded-xl bg-slate-50 px-4 py-3 text-sm text-navy">
            In the printer&apos;s own driver settings, turn on{" "}
            <b>open cash drawer when printing</b>. OpalPOS prints the receipt
            after each cash sale, and the drawer opens with it. Printing a card
            receipt opens it too.
          </p>
        )}
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        <div className="flex flex-wrap gap-3">
          <SaveButton busy={busy}>Save printer</SaveButton>
          {network && (
            <button
              type="button"
              onClick={test}
              disabled={testing || !address.trim()}
              className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40"
            >
              {testing ? "Opening…" : "Test: open the drawer"}
            </button>
          )}
        </div>
      </form>
    </Card>
  );
}
