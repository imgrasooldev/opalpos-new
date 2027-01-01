"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Card } from "@/components/app-shell";
import { allRows, TablePager, usePageSize } from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";
import { APP_VERSION } from "@/components/shop-shell";

import {
  AdminShell,
  canManageShops,
  formatDate,
  sendAdmin,
  timeAgo,
  useAdmin,
} from "../admin-kit";
import { stamp, type ExportColumn } from "@/lib/export";
import { lockedFor, serialText, type SerialKind } from "@/lib/registers";

type Show = "all" | "online" | "offline" | "quiet" | "unpaired" | "outdated";
type Device = {
  id: string;
  business_id: string;
  shop: string;
  branch: string;
  name: string;
  device_name: string | null;
  device_serial: string | null;
  device_serial_kind: SerialKind | null;
  same_device: string[];
  browser: string | null;
  app_version: string | null;
  paired: boolean;
  paired_at: string | null;
  last_seen_at: string | null;
  online: boolean;
  outdated: boolean;
  drawer_open: boolean;
  is_active: boolean;
  pin_locked_until?: string | null;
};
type DevicesPage = {
  items: Device[];
  total: number;
  counts: Record<Show, number>;
  versions: { version: string; registers: number; current: boolean }[];
  /** Missing while the API is still the release before this one. */
  locked_addresses?: {
    address: string;
    locked_until: string;
    shops: string[];
  }[];
  online_minutes: number;
  quiet_days: number;
};

const TABS: [Show, string][] = [
  ["all", "All"],
  ["online", "Online"],
  ["offline", "Offline"],
  ["quiet", "Quiet"],
  ["unpaired", "Not paired"],
  ["outdated", "Old version"],
];

const RESET =
  "whitespace-nowrap rounded-lg bg-white px-2.5 py-1 text-xs font-semibold text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50";

const short = (v: string) => (/^[0-9a-f]{12,}$/.test(v) ? v.slice(0, 7) : v);

function Status({ d }: { d: Device }) {
  const [label, tone] = !d.is_active
    ? ["Turned off", "bg-slate-100 text-slate-500"]
    : !d.paired
      ? ["Not paired", "bg-slate-100 text-slate-500"]
      : d.online
        ? ["Online", "bg-teal/10 text-teal"]
        : ["Offline", "bg-amber-50 text-amber-700"];
  return (
    <span
      className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${tone}`}
    >
      {label}
    </span>
  );
}

const COLUMNS: ExportColumn<Device>[] = [
  ["Register", (d) => d.name],
  ["Branch", (d) => d.branch],
  ["Shop", (d) => d.shop],
  ["Paired", (d) => d.paired],
  ["Online", (d) => d.online],
  ["Drawer open", (d) => d.drawer_open],
  ["Last used", (d) => stamp(d.last_seen_at)],
  ["Device", (d) => d.device_name],
  ["Serial number", (d) => d.device_serial],
  ["Browser", (d) => d.browser],
  ["Version", (d) => d.app_version],
  ["Needs reload", (d) => d.outdated],
];

export default function RegistersAdminPage() {
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const canReset = canManageShops(admin);
  const [show, setShow] = useState<Show>("all");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [pageSize, setPageSize] = usePageSize("registers", 25);
  const [data, setData] = useState<DevicesPage | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setQ(search);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    let active = true;
    const query = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
      show,
      current: APP_VERSION,
    });
    if (q.trim()) query.set("q", q.trim());
    source.current = `devices?${query}`;
    const load = () =>
      getJson<DevicesPage>(source.current).then((r) => active && setData(r));
    load();
    const timer = setInterval(load, 60_000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [getJson, page, pageSize, q, show]);

  async function reset(path: string, body: unknown, what: string) {
    const { error } = await sendAdmin("POST", path, body);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${what}: lock reset. They can try again now.`);
    const fresh = await getJson<DevicesPage>(source.current);
    if (fresh) setData(fresh);
  }

  const paired = data ? data.counts.all - data.counts.unpaired : 0;

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/registers"
      title="Registers"
      subtitle="Every shop's registers in one place: which are online, when each was last used, and the app version it runs."
      breadcrumb={["Admin", "Platform", "Registers"]}
    >
      <div className="space-y-6">
        <div className="grid gap-6 md:grid-cols-3">
          <Card title="Online now">
            {!data ? (
              <div className="h-12 animate-pulse rounded-xl bg-slate-100" />
            ) : (
              <>
                <p className="text-3xl font-bold text-navy">
                  {data.counts.online}
                  <span className="ml-1 text-base font-medium text-muted">
                    of {paired} paired
                  </span>
                </p>
                <p className="mt-1 text-xs text-muted">
                  Used in the last {data.online_minutes} minutes.
                </p>
              </>
            )}
          </Card>
          <Card title="Quiet">
            {!data ? (
              <div className="h-12 animate-pulse rounded-xl bg-slate-100" />
            ) : (
              <>
                <p className="text-3xl font-bold text-navy">
                  {data.counts.quiet}
                </p>
                <p className="mt-1 text-xs text-muted">
                  Paired but not used for {data.quiet_days}+ days.
                </p>
              </>
            )}
          </Card>
          <Card title="App versions" subtitle={`Latest: ${short(APP_VERSION)}`}>
            {!data ? (
              <div className="h-12 animate-pulse rounded-xl bg-slate-100" />
            ) : data.versions.length === 0 ? (
              <p className="text-sm text-muted">
                No register has reported yet.
              </p>
            ) : (
              <ul className="space-y-1.5 text-sm">
                {data.versions.slice(0, 4).map((v) => (
                  <li
                    key={v.version}
                    className="flex items-center justify-between gap-2"
                  >
                    <span className="font-mono text-xs text-navy">
                      {short(v.version)}
                      {v.current && (
                        <span className="ml-2 rounded-full bg-teal/10 px-2 py-0.5 font-sans text-[11px] font-semibold text-teal">
                          Latest
                        </span>
                      )}
                    </span>
                    <span className="text-muted">
                      {v.registers} register{v.registers === 1 ? "" : "s"}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

        {data && (data.locked_addresses ?? []).length > 0 && (
          <Card
            title="Locked out of activating"
            subtitle="Too many wrong activation codes from these internet addresses. The wait ends by itself after an hour."
            flush
          >
            <ul className="divide-y divide-slate-100">
              {data.locked_addresses?.map((a) => (
                <li
                  key={a.address}
                  className="flex flex-wrap items-center gap-4 px-6 py-4"
                >
                  <div className="min-w-0 flex-1">
                    <p className="font-mono text-sm font-semibold text-navy">
                      {a.address}
                    </p>
                    <p className="text-xs text-muted">
                      {a.shops.length > 0
                        ? `Logged in from here before: ${a.shops.join(", ")}`
                        : "No shop has logged in from here"}
                    </p>
                  </div>
                  <span className="text-xs font-semibold text-rose-600">
                    {lockedFor(a.locked_until) ?? "0 min"} left
                  </span>
                  {canReset && (
                    <button
                      type="button"
                      onClick={() =>
                        reset(
                          "devices/unlock-address",
                          { address: a.address },
                          a.address,
                        )
                      }
                      className={RESET}
                    >
                      Reset lock
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </Card>
        )}

        <Card flush>
          <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-6 py-4">
            <div className="flex flex-wrap gap-1 rounded-xl bg-slate-100 p-1">
              {TABS.map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => {
                    setShow(value);
                    setPage(1);
                  }}
                  className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${
                    show === value
                      ? "bg-white text-navy shadow-sm"
                      : "text-muted hover:text-navy"
                  }`}
                >
                  {label}
                  {data && (
                    <span className="ml-1.5 text-xs font-medium text-muted">
                      {data.counts[value]}
                    </span>
                  )}
                </button>
              ))}
            </div>
            <div className="relative min-w-56 flex-1">
              <Icon
                name="search"
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search shop, register, device or serial number"
                className="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
              />
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-6 py-3 font-semibold">Register</th>
                  <th className="px-6 py-3 font-semibold">Shop</th>
                  <th className="px-6 py-3 font-semibold">Status</th>
                  <th className="px-6 py-3 font-semibold">Last used</th>
                  <th className="px-6 py-3 font-semibold">Device</th>
                  <th className="px-6 py-3 font-semibold">Version</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!data &&
                  Array.from({ length: 5 }, (_, i) => (
                    <tr key={i}>
                      <td colSpan={6} className="px-6 py-3">
                        <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  ))}
                {data?.items.length === 0 && (
                  <tr>
                    <td
                      colSpan={6}
                      className="px-6 py-12 text-center text-muted"
                    >
                      No registers here.
                    </td>
                  </tr>
                )}
                {data?.items.map((d) => (
                  <tr key={d.id} className="align-top">
                    <td className="px-6 py-3">
                      <p className="font-semibold text-navy">{d.name}</p>
                      <p className="text-xs text-muted">{d.branch}</p>
                      {d.drawer_open && (
                        <p className="mt-1 text-xs font-semibold text-accent">
                          Drawer open
                        </p>
                      )}
                    </td>
                    <td className="px-6 py-3">
                      <Link
                        href={`/admin/businesses/${d.business_id}`}
                        className="font-semibold text-navy hover:text-accent"
                      >
                        {d.shop}
                      </Link>
                    </td>
                    <td className="px-6 py-3">
                      <Status d={d} />
                      {lockedFor(d.pin_locked_until) && (
                        <p className="mt-1.5 text-xs font-semibold text-rose-600">
                          Wrong PINs: locked {lockedFor(d.pin_locked_until)}
                        </p>
                      )}
                      {canReset && d.paired && d.is_active && (
                        <button
                          type="button"
                          onClick={() =>
                            reset(`devices/${d.id}/unlock`, undefined, d.name)
                          }
                          title="Lets this device try PINs again right away"
                          className={`mt-2 block ${RESET}`}
                        >
                          Reset lock
                        </button>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-6 py-3 text-muted">
                      {d.last_seen_at ? (
                        <>
                          {timeAgo(d.last_seen_at)}
                          <p className="text-xs text-slate-400">
                            {formatDate(d.last_seen_at)}
                          </p>
                        </>
                      ) : (
                        "Never"
                      )}
                    </td>
                    <td className="px-6 py-3 text-navy">
                      {d.device_name ?? (
                        <span className="text-muted">No name</span>
                      )}
                      {d.device_serial && (
                        <p className="text-xs text-muted">
                          {d.paired ? "" : "Last device: "}
                          <span className="select-all">{serialText(d)}</span>
                        </p>
                      )}
                      {d.same_device.length > 0 && (
                        <p
                          className="mt-1 text-xs font-semibold text-amber-700"
                          title="Another register was set up on this same device. The older one can be unpaired."
                        >
                          Same device as {d.same_device.join(", ")}
                        </p>
                      )}
                      {d.browser && (
                        <p className="text-xs text-muted">{d.browser}</p>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-6 py-3">
                      {d.app_version ? (
                        <span className="font-mono text-xs text-navy">
                          {short(d.app_version)}
                        </span>
                      ) : (
                        <span className="text-muted">Unknown</span>
                      )}
                      {d.outdated && (
                        <p
                          className="mt-1 text-xs font-semibold text-amber-700"
                          title="This tab was not reloaded after the last release. Reloading the register page updates it."
                        >
                          Needs reload
                        </p>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data && (
            <TablePager
              page={page}
              pageSize={pageSize}
              total={data.total}
              onPage={setPage}
              onPageSize={setPageSize}
              exportAs={{
                name: "registers",
                columns: COLUMNS,
                rows: () => allRows<Device>(getJson, source.current),
              }}
            />
          )}
        </Card>
        <p className="text-xs text-muted">
          Registers run in the browser, so the version is the OpalPOS release
          the register&apos;s tab loaded. It updates when the register page is
          opened or reloaded.
        </p>
      </div>
    </AdminShell>
  );
}
