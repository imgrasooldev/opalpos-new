/** Registers, cash drawers and the time clock (see backend app/modules/registers). */

import type { Printer } from "@/lib/drawer-kick";

export type OpenDrawer = {
  id: string;
  opened_at: string;
  opened_by: string | null;
  opening_cash: string;
  drops: string;
  /** Null with blind count on, for people who can't see it. */
  expected_cash: string | null;
  blind: boolean;
  /** Holds more than the shop's safe drop amount. */
  drop_due: boolean;
};

export type SerialKind = "serial" | "android_id";

/** "Serial no. PX123", or "Android ID 9f2c…" when the app can't read the serial number. */
export function serialText(d: {
  device_serial: string | null;
  device_serial_kind: SerialKind | null;
}): string {
  if (!d.device_serial) return "";
  return `${d.device_serial_kind === "android_id" ? "Android ID" : "Serial no."} ${d.device_serial}`;
}

export type Register = {
  id: string;
  name: string;
  branch_id: string;
  branch_name: string;
  department_id: string | null;
  department_name: string | null;
  is_active: boolean;
  paired: boolean;
  device_name: string | null;
  /** The device's own number. Without a device paired: the last one it had. */
  device_serial: string | null;
  device_serial_kind: SerialKind | null;
  /** Too many wrong PINs: locked until then, or until someone unlocks it. */
  pin_locked_until: string | null;
  paired_at: string | null;
  last_seen_at: string | null;
  pair_code: string | null;
  pair_code_expires_at: string | null;
  drawer: OpenDrawer | null;
  printer: Printer | null;
};

export type ClockState = {
  clocked_in: boolean;
  since: string | null;
  branch_name: string | null;
  job_name: string | null;
};

export type Here = {
  /** The last drawer here, ended by itself overnight and not counted yet. */
  uncounted: {
    id: string;
    opened_at: string;
    expected_cash: string | null;
  } | null;
  /** The shop's usual starting cash; null = ask. */
  starting_cash: string | null;
  device: Register;
  allowed_here: boolean;
  can_use_drawer: boolean;
  clock: ClockState;
  /** Jobs they can clock in as; with more than one they pick. */
  jobs: { id: string; name: string }[];
};

export type DrawerEvent = {
  id: string;
  kind: "pay_in" | "pay_out" | "drop" | "count" | "open";
  amount: string;
  /** For a count: what the drawer should have held then. */
  expected: string | null;
  note: string | null;
  user_name: string | null;
  approved_by: string | null;
  created_at: string;
};

export type Drawer = {
  id: string;
  register_id: string;
  register_name: string;
  branch_id: string;
  branch_name: string;
  opened_at: string;
  opened_by: string | null;
  opening_cash: string;
  pay_in: string;
  pay_out: string;
  drops: string;
  /** Cash taken on sales less cash given back on returns. */
  cash_sales: string;
  /** Null in a blind count's answer to the cashier. */
  expected_cash: string | null;
  closed_at: string | null;
  closed_by: string | null;
  close_approved_by: string | null;
  /** Ended by itself overnight; counted_cash is null until someone counts it. */
  auto_closed: boolean;
  counted_cash: string | null;
  difference: string | null;
  note: string | null;
  events: DrawerEvent[];
};

export type CountResult = {
  counted_cash: string;
  expected_cash: string | null;
  difference: string | null;
};

export const EVENT_LABEL: Record<DrawerEvent["kind"], string> = {
  pay_in: "Pay in",
  pay_out: "Pay out",
  drop: "Safe drop",
  count: "Count",
  open: "Opened by hand",
};

export type TimeEntry = {
  id: string;
  user_id: string;
  user_name: string;
  branch_id: string;
  branch_name: string;
  clock_in: string;
  clock_out: string | null;
  hours: string | null;
  job_name: string | null;
  /** Rate and pay only for people with pay.view. */
  hourly_rate: string | null;
  pay: string | null;
  note: string | null;
  edited: boolean;
};

/** "Dec 10, 2:05 PM" in this browser's time. */
/** "41 min" or "3 h" until a lock ends, null when it is over. */
export function lockedFor(until: string | null | undefined): string | null {
  const minutes = until
    ? Math.ceil((new Date(until).getTime() - Date.now()) / 60_000)
    : 0;
  if (minutes <= 0) return null;
  return minutes < 120 ? `${minutes} min` : `${Math.ceil(minutes / 60)} h`;
}

export function dateTime(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

/** Value for <input type="datetime-local"> in this browser's time. */
export function localInput(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Short: under / over / even, for a drawer's counted minus expected. */
export function differenceTone(value: string | null): string {
  const n = Number(value ?? 0);
  if (n < 0) return "text-rose-600";
  if (n > 0) return "text-amber-600";
  return "text-teal";
}
