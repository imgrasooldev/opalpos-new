"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { allShopRows, TablePager, usePageSize } from "@/components/data-table";
import { TextInput, Toggle } from "@/components/form-bits";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop, type Shop } from "@/components/shop-shell";
import { FILTER, HEAD, PRIMARY, SECONDARY } from "@/components/stock-docs";
import { itemName, money, qty, type Location } from "@/lib/catalog";
import {
  day,
  daysLeft,
  type AlertSettings,
  type ExpiryPage,
  type ExpiryRow,
} from "@/lib/stock-docs";
import { num, type ExportColumn } from "@/lib/export";

const COLUMNS: ExportColumn<ExpiryRow>[] = [
  ["Product", (r) => r.product_name],
  ["Variant", (r) => r.variant_name],
  ["SKU", (r) => r.sku],
  ["Location", (r) => r.branch_name],
  ["Batch", (r) => r.lot_code],
  ["Expires", (r) => r.expires_on],
  ["Days left", (r) => r.days_left],
  ["Quantity", (r) => num(r.quantity)],
  ["Value", (r) => num(r.value)],
];
const TABS: [string, string][] = [
  ["soon", "Expiring soon"],
  ["expired", "Expired"],
  ["all", "All batches"],
];

export default function ExpiryScreen() {
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const [locations, setLocations] = useState<Location[]>([]);
  const [branch, setBranch] = useState("");
  const [status, setStatus] = useState("soon");
  const [search, setSearch] = useState("");
  const [typed, setTyped] = useState("");
  const [pageNo, setPageNo] = useState(1);
  const [pageSize, setPageSize] = usePageSize("expiry", 50);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [page, setPage] = useState<ExpiryPage | null>(null);
  const [reload, setReload] = useState(0);
  const [editing, setEditing] = useState<ExpiryRow | null>(null);
  const [settings, setSettings] = useState(false);
  const canView = can(me, "inventory.view");
  const canEdit = can(me, "inventory.expiry");
  const canSettings = can(me, "inventory.levels");

  // Links from alerts: /inventory/expiry?status=expired
  useEffect(() => {
    const wanted = new URLSearchParams(window.location.search).get("status");
    if (wanted && TABS.some(([key]) => key === wanted)) {
      setStatus(wanted); // eslint-disable-line react-hooks/set-state-in-effect
    }
  }, []);

  useEffect(() => {
    if (!me || !canView) return;
    request<Location[]>("GET", "branches").then(({ data }) =>
      setLocations((data ?? []).filter((l) => l.is_active)),
    );
  }, [me, canView, request]);

  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(typed.trim());
      setPageNo(1);
    }, 300);
    return () => clearTimeout(t);
  }, [typed]);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    const p = new URLSearchParams({
      status,
      page: String(pageNo),
      page_size: String(pageSize),
    });
    if (branch) p.set("branch_id", branch);
    if (search) p.set("search", search);
    source.current = `inventory/expiry?${p}`;
    request<ExpiryPage>("GET", source.current).then(({ data }) => {
      if (live && data) setPage(data);
    });
    return () => {
      live = false;
    };
  }, [me, canView, request, branch, status, search, pageNo, pageSize, reload]);

  async function writeOff(row: ExpiryRow) {
    const ok = await feedback.confirm({
      title: `Write off ${qty(row.quantity)} × ${itemName(row.product_name, row.variant_name)}?`,
      message: `What's left of this batch at ${row.branch_name} comes off stock as expired. This can't be undone.`,
      confirmLabel: "Write off",
      danger: true,
    });
    if (!ok) return;
    const { error } = await request(
      "POST",
      `inventory/lots/${row.id}/write-off`,
      {},
    );
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast("Written off as expired");
    setReload((n) => n + 1);
  }

  const rows = page?.items ?? [];
  const tiles: [string, number | undefined, string, string][] = [
    [
      `Expiring in ${page?.warn_days ?? 30} days`,
      page?.expiring_soon,
      "soon",
      "text-amber-600",
    ],
    ["Already expired", page?.expired, "expired", "text-rose-600"],
  ];

  return (
    <ShopShell
      shop={shop}
      active="/inventory/expiry"
      title="Expiry"
      subtitle="Batches with an expiry date, soonest first. Sell these first, or write them off."
      breadcrumb={["Inventory", "Expiry"]}
      actions={
        canSettings && (
          <button onClick={() => setSettings(true)} className={SECONDARY}>
            <Icon name="bell" className="h-4 w-4" />
            Alert settings
          </button>
        )
      }
    >
      {me && !canView ? (
        <NoAccess what="expiry dates" />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2">
            {tiles.map(([label, count, tab, tone]) => (
              <button
                key={tab}
                onClick={() => {
                  setStatus(tab);
                  setPageNo(1);
                }}
                className={`rounded-2xl bg-white p-5 text-left shadow-sm ring-1 transition hover:ring-accent/40 ${status === tab ? "ring-accent" : "ring-slate-200/70"}`}
              >
                <p className="text-xs font-semibold uppercase tracking-wide text-muted">
                  {label}
                </p>
                <p
                  className={`mt-2 text-2xl font-bold tabular-nums ${count ? tone : "text-navy"}`}
                >
                  {count ?? "—"}
                </p>
              </button>
            ))}
          </div>
          <Card flush>
            <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-6 py-4">
              <div className="flex rounded-xl bg-slate-100 p-1">
                {TABS.map(([key, label]) => (
                  <button
                    key={key}
                    onClick={() => {
                      setStatus(key);
                      setPageNo(1);
                    }}
                    className={`h-8 rounded-lg px-3 text-sm font-semibold ${status === key ? "bg-white text-navy shadow-sm" : "text-muted hover:text-navy"}`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              {locations.length > 1 && (
                <select
                  aria-label="Location"
                  value={branch}
                  onChange={(e) => {
                    setBranch(e.target.value);
                    setPageNo(1);
                  }}
                  className={FILTER}
                >
                  <option value="">All locations</option>
                  {locations.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name}
                    </option>
                  ))}
                </select>
              )}
              <input
                aria-label="Search"
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                placeholder="Item, SKU, barcode or batch"
                className={`${FILTER} min-w-[220px] flex-1`}
              />
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] text-left text-sm">
                <thead className={HEAD}>
                  <tr>
                    <th className="px-6 py-3">Item</th>
                    <th className="px-4 py-3">Location</th>
                    <th className="px-4 py-3">Batch</th>
                    <th className="px-4 py-3">Expires</th>
                    <th className="px-4 py-3 text-right">Qty</th>
                    <th className="px-4 py-3 text-right">Value</th>
                    {canEdit && <th className="px-6 py-3" />}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {!page && (
                    <tr>
                      <td colSpan={7} className="px-6 py-3">
                        <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  )}
                  {page && rows.length === 0 && (
                    <tr>
                      <td colSpan={7} className="px-6 py-14 text-center">
                        <p className="font-semibold text-navy">
                          {status === "expired"
                            ? "Nothing has expired"
                            : status === "soon"
                              ? "Nothing expires soon"
                              : "No batches with an expiry date"}
                        </p>
                        <p className="mt-1 text-sm text-muted">
                          Enter the expiry date when you receive stock (purchase
                          order or Adjust → Received).
                        </p>
                      </td>
                    </tr>
                  )}
                  {rows.map((r) => (
                    <tr key={r.id} className="hover:bg-slate-50/60">
                      <td className="px-6 py-3">
                        <p className="font-semibold text-navy">
                          {itemName(r.product_name, r.variant_name)}
                        </p>
                        {r.sku && <p className="text-xs text-muted">{r.sku}</p>}
                      </td>
                      <td className="px-4 py-3 text-navy">{r.branch_name}</td>
                      <td className="px-4 py-3 text-muted">
                        {r.lot_code ?? "—"}
                      </td>
                      <td className="px-4 py-3">
                        <p className="tabular-nums text-navy">
                          {day(r.expires_on)}
                        </p>
                        <p
                          className={`text-xs font-semibold ${r.days_left < 0 ? "text-rose-600" : r.days_left <= (page?.warn_days ?? 30) ? "text-amber-600" : "text-muted"}`}
                        >
                          {daysLeft(r.days_left)}
                        </p>
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums">
                        {qty(r.quantity)}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-muted">
                        {r.value === null ? "—" : money(r.value)}
                      </td>
                      {canEdit && (
                        <td className="whitespace-nowrap px-6 py-3 text-right">
                          <button
                            onClick={() => setEditing(r)}
                            className="mr-3 text-sm font-semibold text-accent hover:underline"
                          >
                            Edit
                          </button>
                          <button
                            onClick={() => writeOff(r)}
                            className="text-sm font-semibold text-rose-600 hover:underline"
                          >
                            Write off
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {page && (
              <TablePager
                page={pageNo}
                pageSize={pageSize}
                total={page.total}
                onPage={setPageNo}
                onPageSize={setPageSize}
                exportAs={{
                  name: "expiry-dates",
                  columns: COLUMNS,
                  rows: () => allShopRows<ExpiryRow>(request, source.current),
                }}
              />
            )}
          </Card>
        </div>
      )}
      {editing && (
        <LotDialog
          shop={shop}
          row={editing}
          onClose={(saved) => {
            setEditing(null);
            if (saved) setReload((n) => n + 1);
          }}
        />
      )}
      {settings && (
        <SettingsDialog
          shop={shop}
          onClose={(saved) => {
            setSettings(false);
            if (saved) setReload((n) => n + 1);
          }}
        />
      )}
    </ShopShell>
  );
}

function Dialog({
  title,
  children,
  onClose,
}: {
  title: string;
  children: React.ReactNode;
  onClose: () => void;
}) {
  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div
        className="absolute inset-0 bg-navy/40 backdrop-blur-sm"
        onClick={onClose}
      />
      <div className="dialog-in relative w-full max-w-md space-y-4 rounded-2xl bg-white p-6 shadow-2xl">
        <h2 className="text-lg font-bold text-navy">{title}</h2>
        {children}
      </div>
    </div>,
    document.body,
  );
}

function LotDialog({
  shop,
  row,
  onClose,
}: {
  shop: Shop;
  row: ExpiryRow;
  onClose: (saved: boolean) => void;
}) {
  const [expires, setExpires] = useState(row.expires_on);
  const [code, setCode] = useState(row.lot_code ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setBusy(true);
    const { error: problem } = await shop.request(
      "PATCH",
      `inventory/lots/${row.id}`,
      { expires_on: expires, lot_code: code.trim() || null },
    );
    setBusy(false);
    if (problem) {
      setError(problem);
      return;
    }
    onClose(true);
  }

  return (
    <Dialog
      title={`Batch of ${itemName(row.product_name, row.variant_name)}`}
      onClose={() => onClose(false)}
    >
      {error && (
        <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
          {error}
        </p>
      )}
      <TextInput
        label="Expires on"
        type="date"
        value={expires}
        onChange={(e) => setExpires(e.target.value)}
      />
      <TextInput
        label="Batch / lot number (optional)"
        value={code}
        maxLength={60}
        onChange={(e) => setCode(e.target.value)}
      />
      <div className="flex justify-end gap-3 pt-2">
        <button onClick={() => onClose(false)} className={SECONDARY}>
          Cancel
        </button>
        <button onClick={save} disabled={busy || !expires} className={PRIMARY}>
          {busy ? "Saving…" : "Save"}
        </button>
      </div>
    </Dialog>
  );
}

function SettingsDialog({
  shop,
  onClose,
}: {
  shop: Shop;
  onClose: (saved: boolean) => void;
}) {
  const [data, setData] = useState<AlertSettings | null>(null);
  const [days, setDays] = useState("30");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { request } = shop;

  useEffect(() => {
    request<AlertSettings>("GET", "inventory/alert-settings").then(
      ({ data: found }) => {
        if (!found) return;
        setData(found);
        setDays(String(found.expiry_warn_days));
      },
    );
  }, [request]);

  async function save() {
    if (!data) return;
    setBusy(true);
    const { error: problem } = await request(
      "PUT",
      "inventory/alert-settings",
      { ...data, expiry_warn_days: Number(days) },
    );
    setBusy(false);
    if (problem) {
      setError(problem);
      return;
    }
    onClose(true);
  }

  const n = Number(days);
  return (
    <Dialog title="Stock alerts" onClose={() => onClose(false)}>
      <p className="text-sm text-muted">
        Every morning, people who look after stock get a summary per location:
        out of stock, low, expiring soon and expired. Items that run out ring
        the bell within the hour.
      </p>
      {error && (
        <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
          {error}
        </p>
      )}
      <TextInput
        label="Warn about batches expiring within (days)"
        type="number"
        min={1}
        max={365}
        value={days}
        disabled={!data}
        onChange={(e) => setDays(e.target.value)}
      />
      <Toggle
        label="Email the morning summary"
        description="To people who can change stock. The bell always shows it."
        checked={data?.stock_alert_email ?? true}
        disabled={!data}
        onChange={(value) =>
          data && setData({ ...data, stock_alert_email: value })
        }
      />
      <div className="flex justify-end gap-3 pt-2">
        <button onClick={() => onClose(false)} className={SECONDARY}>
          Cancel
        </button>
        <button
          onClick={save}
          disabled={busy || !data || !(n >= 1 && n <= 365)}
          className={PRIMARY}
        >
          {busy ? "Saving…" : "Save"}
        </button>
      </div>
    </Dialog>
  );
}
