/** Departments inside a location, and staff transfers (see backend app/modules/staff). */

export type Department = {
  id: string;
  branch_id: string;
  branch_name: string;
  name: string;
  manager_id: string | null;
  manager_name: string | null;
  staff: number;
  registers: number;
  is_active: boolean;
};

export type Job = {
  id: string;
  name: string;
  /** Null for people without pay.view, or no rate set. */
  hourly_rate: string | null;
  people: number;
  is_active: boolean;
};

export type PersonJob = {
  job_id: string;
  name: string;
  /** Their own rate when set. */
  hourly_rate: string | null;
  /** What they are paid: their rate, else the job's. */
  pay_rate: string | null;
};

export type Move = {
  id: string;
  user_id: string;
  user_name: string;
  from_place: string | null;
  to_place: string;
  effective_on: string;
  status: "scheduled" | "done" | "cancelled";
  keep_access: boolean;
  reason: string | null;
  by_name: string | null;
  created_at: string;
  applied_at: string | null;
  held_reason: string | null;
};

/** "Dec 24, 2026" for a yyyy-mm-dd day. */
export function dayLabel(value: string): string {
  return new Date(`${value}T12:00:00`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

/** Today in the browser, as yyyy-mm-dd. */
export function todayIso(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}
