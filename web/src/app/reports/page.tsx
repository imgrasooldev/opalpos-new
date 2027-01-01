"use client";

import { useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import { BarChart, ACCENT } from "@/components/charts";
import {
  DateRangePicker,
  presetRange,
  rangeQuery,
  startOfToday,
  rangeWords,
  type DateRange,
} from "@/components/date-range-picker";
import {
  ALL_ROWS,
  exportOf,
  TablePager,
  useLocalPages,
  type ExportSource,
} from "@/components/data-table";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { Change, PeriodBars } from "@/components/trend-bits";
import { money, qty } from "@/lib/catalog";
import { num, type ExportColumn } from "@/lib/export";
import {
  hourLabel,
  type ItemRow,
  type ReportRow,
  type SalesReport,
} from "@/lib/reports";

const INPUT =
  "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-accent";

type Branch = { id: string; name: string; is_active: boolean };
type Tab =
  "items" | "categories" | "labels" | "modifiers" | "staff" | "locations";

const TABS: [Tab, string][] = [
  ["items", "Items"],
  ["categories", "Categories"],
  ["labels", "Labels"],
  ["modifiers", "Modifiers"],
  ["staff", "Staff"],
  ["locations", "Locations"],
];

const n = (value: string | null | undefined) => Number(value ?? 0);

export default function ReportsPage() {
  const shop = useShop();
  const { me, request } = shop;
  const allowed = can(me, "reports.view");
  const [range, setRange] = useState<DateRange>({
    preset: "today",
    from: "",
    to: "",
  });
  const [branches, setBranches] = useState<Branch[]>([]);
  const [branch, setBranch] = useState("");
  const [data, setData] = useState<SalesReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("items");
  const [timeZone, setTimeZone] = useState<string | null>(null);

  // Days are the shop's days: "today" in its time zone, wherever the owner is.
  useEffect(() => {
    if (!me || !allowed) return;
    request<{ timezone: string }>("GET", "business").then(({ data }) => {
      const zone = data?.timezone || "UTC";
      setTimeZone(zone);
      setRange((r) => (r.from ? r : presetRange(r.preset, startOfToday(zone))));
    });
  }, [me, allowed, request]);

  useEffect(() => {
    if (!me || !allowed) return;
    request<Branch[]>("GET", "branches").then((r) =>
      setBranches((r.data ?? []).filter((b) => b.is_active)),
    );
  }, [me, allowed, request]);

  useEffect(() => {
    if (!me || !allowed || !range.from) return;
    let active = true;
    const params = new URLSearchParams(rangeQuery(range));
    if (branch) params.set("branch_id", branch);
    request<SalesReport>("GET", `reports/sales?${params}`).then((r) => {
      if (!active) return;
      setData(r.data);
      setError(r.error);
    });
    return () => {
      active = false;
    };
  }, [me, allowed, request, range, branch]);

  const c = data?.current;
  const p = data?.previous;
  const words = rangeWords(range);
  const oneDay = data ? data.start === data.end : false;

  const costs = data?.show_cost ?? false;
  const fileName = data ? `${tab}-${data.start}-to-${data.end}` : tab;
  const itemsExport = exportOf<ItemRow>(
    fileName,
    [
      ["Item", (i) => i.name],
      ["SKU", (i) => i.sku],
      ["Category", (i) => i.category],
      ["Sold", (i) => num(i.sold)],
      ["Returned", (i) => num(i.returned)],
      ["Gross sales", (i) => num(i.gross)],
      ["Discounts", (i) => num(i.discounts)],
      ["Returns", (i) => num(i.returns)],
      ["Net sales", (i) => num(i.net)],
      ...costColumns<ItemRow>(costs),
    ],
    () => data?.items ?? null,
  );
  const groupExport = exportOf<ReportRow>(
    fileName,
    [
      [TABS.find(([k]) => k === tab)?.[1] ?? "", (r) => r.name],
      ["Sales", (r) => r.sales_count],
      ["Items sold", (r) => num(r.quantity)],
      ["Gross sales", (r) => num(r.gross)],
      ["Discounts", (r) => num(r.discounts)],
      ["Returns", (r) => num(r.returns)],
      ["Net sales", (r) => num(r.net)],
      ...costColumns<ReportRow>(costs),
    ],
    () =>
      data && tab !== "items" && tab !== "modifiers" ? (data[tab] ?? []) : null,
  );

  return (
    <ShopShell
      shop={shop}
      active="/reports"
      title="Reports"
      subtitle="Sales, returns, payments, taxes and profit for any days you pick."
      breadcrumb={["Business", "Reports"]}
    >
      {me && !allowed ? (
        <NoAccess what="reports" />
      ) : (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-3">
            <DateRangePicker
              value={range}
              onChange={setRange}
              timeZone={timeZone ?? undefined}
            />
            {branches.length > 1 && (
              <select
                aria-label="Location"
                value={branch}
                onChange={(e) => setBranch(e.target.value)}
                className={INPUT}
              >
                <option value="">All locations</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            )}
          </div>

          {error && (
            <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
              {error}
            </p>
          )}

          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Tile
              label="Net sales"
              value={c ? money(c.net) : null}
              change={
                c &&
                p && (
                  <Change
                    now={n(c.net)}
                    before={n(p.net)}
                    words={words}
                    format={(v) => money(v)}
                  />
                )
              }
            />
            <Tile
              label="Sales"
              value={c ? c.sales_count.toLocaleString("en-US") : null}
              change={
                c &&
                p && (
                  <Change
                    now={c.sales_count}
                    before={p.sales_count}
                    words={words}
                  />
                )
              }
            />
            <Tile
              label="Average sale"
              value={c ? money(c.average_sale) : null}
              note={c ? `${qty(c.items_sold)} items sold` : undefined}
            />
            {data?.show_cost ? (
              <Tile
                label="Gross profit"
                value={c ? money(c.profit) : null}
                note={c?.margin ? `${c.margin}% margin` : undefined}
              />
            ) : (
              <Tile
                label="Returns"
                value={c ? money(c.returns) : null}
                note={c ? `${c.returns_count} returns` : undefined}
              />
            )}
          </div>

          <Card
            title={oneDay ? "Net sales by hour" : "Net sales"}
            subtitle={
              data ? `Times in ${data.timezone.replace("_", " ")}` : undefined
            }
          >
            {oneDay && data ? (
              data.hours.length ? (
                <BarChart
                  labels={data.hours.map((h) => hourLabel(h.hour))}
                  series={[
                    {
                      name: "Net sales",
                      color: ACCENT,
                      values: data.hours.map((h) => n(h.net)),
                    },
                  ]}
                  format={(v) => money(v)}
                  tooltipTitle={(i) =>
                    `${hourLabel(data.hours[i].hour)} · ${data.hours[i].sales_count} sales`
                  }
                />
              ) : (
                <p className="py-10 text-center text-sm text-muted">
                  No sales on this day.
                </p>
              )
            ) : (
              <PeriodBars
                data={data}
                name="Net sales"
                pick={(point) => n(point.net)}
                format={(v) => money(v)}
              />
            )}
          </Card>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card title="Sales summary">
              {c ? (
                <dl className="divide-y divide-slate-100 text-sm">
                  <Line label="Gross sales" value={c.gross} />
                  <Line label="Discounts" value={c.discounts} minus />
                  <Line
                    label={`Returns (${c.returns_count})`}
                    value={c.returns}
                    minus
                  />
                  <Line label="Net sales" value={c.net} strong />
                  {n(c.non_revenue) !== 0 && (
                    <Line
                      label="Not revenue (gift cards…)"
                      value={c.non_revenue ?? null}
                    />
                  )}
                  <Line label="Tax" value={c.tax} />
                  {n(c.tips) !== 0 && <Line label="Tips" value={c.tips} />}
                  {n(c.rounding) !== 0 && (
                    <Line label="Cash rounding" value={c.rounding} />
                  )}
                  <Line label="Total collected" value={c.collected} strong />
                  {data?.show_cost && (
                    <>
                      <Line label="Cost of goods" value={c.cost} minus />
                      <Line
                        label="Gross profit"
                        value={c.profit}
                        strong
                        note={c.margin ? `${c.margin}%` : undefined}
                      />
                    </>
                  )}
                </dl>
              ) : (
                <Loading />
              )}
            </Card>

            <div className="space-y-6">
              <Card title="Payments" flush>
                {data ? (
                  data.payments.length ? (
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="text-left text-xs uppercase tracking-wide text-muted">
                          <th className="px-6 py-3 font-semibold">Method</th>
                          <th className="px-3 py-3 text-right font-semibold">
                            Paid
                          </th>
                          <th className="px-3 py-3 text-right font-semibold">
                            Refunded
                          </th>
                          <th className="px-6 py-3 text-right font-semibold">
                            Net
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {data.payments.map((row) => (
                          <tr key={row.name}>
                            <td className="px-6 py-3 text-navy">
                              {row.name}
                              <span className="ml-2 text-xs text-muted">
                                {row.count}
                              </span>
                            </td>
                            <td className="px-3 py-3 text-right tabular-nums">
                              {money(row.taken)}
                            </td>
                            <td className="px-3 py-3 text-right tabular-nums text-muted">
                              {n(row.refunded) ? money(row.refunded) : "—"}
                            </td>
                            <td className="px-6 py-3 text-right font-semibold tabular-nums text-navy">
                              {money(row.net)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <Empty />
                  )
                ) : (
                  <div className="p-6">
                    <Loading />
                  </div>
                )}
              </Card>

              <Card title="Taxes">
                {data ? (
                  data.taxes.length || n(data.tax_refunded) ? (
                    <dl className="divide-y divide-slate-100 text-sm">
                      {data.taxes.map((t) => (
                        <Line key={t.name} label={t.name} value={t.amount} />
                      ))}
                      {n(data.tax_refunded) !== 0 && (
                        <Line
                          label="Given back on returns"
                          value={data.tax_refunded}
                          minus
                        />
                      )}
                      <Line
                        label="Tax collected"
                        value={data.current.tax}
                        strong
                      />
                    </dl>
                  ) : (
                    <p className="text-sm text-muted">No tax in these days.</p>
                  )
                ) : (
                  <Loading />
                )}
              </Card>
            </div>
          </div>

          <Card
            flush
            toolbar={
              <div className="flex flex-wrap items-center justify-between gap-3 sm:w-full">
                <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
                  {TABS.map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setTab(key)}
                      className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${
                        tab === key
                          ? "bg-white text-navy shadow-sm"
                          : "text-muted hover:text-navy"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>
            }
          >
            {!data ? (
              <div className="p-6">
                <Loading />
              </div>
            ) : !data[tab]?.length ? (
              <Empty />
            ) : tab === "items" ? (
              <ItemsTable
                key={fileName}
                rows={data.items}
                cost={data.show_cost}
                exportAs={itemsExport}
              />
            ) : tab === "modifiers" ? (
              <ModifiersTable
                key={fileName}
                rows={data.modifiers ?? []}
                fileName={fileName}
              />
            ) : (
              <GroupTable
                key={fileName}
                exportAs={groupExport}
                rows={data[tab] ?? []}
                cost={data.show_cost}
                first={TABS.find(([k]) => k === tab)?.[1] ?? ""}
              />
            )}
          </Card>
        </div>
      )}
    </ShopShell>
  );
}

function Tile({
  label,
  value,
  change,
  note,
}: {
  label: string;
  value: string | null;
  change?: React.ReactNode;
  note?: string;
}) {
  return (
    <Card>
      <p className="text-xs font-semibold uppercase tracking-wide text-muted">
        {label}
      </p>
      <p className="mt-1 text-2xl font-bold tabular-nums text-navy">
        {value ?? "…"}
      </p>
      <div className="mt-2 min-h-6 text-xs text-muted">{change ?? note}</div>
    </Card>
  );
}

function Line({
  label,
  value,
  minus = false,
  strong = false,
  note,
}: {
  label: string;
  value: string | null;
  minus?: boolean;
  strong?: boolean;
  note?: string;
}) {
  const amount = n(value);
  return (
    <div
      className={`flex items-baseline justify-between gap-3 py-2.5 ${
        strong ? "font-semibold text-navy" : "text-slate-600"
      }`}
    >
      <dt>{label}</dt>
      <dd className="tabular-nums">
        {minus && amount ? `−${money(amount)}` : money(value)}
        {note && (
          <span className="ml-2 text-xs font-normal text-muted">{note}</span>
        )}
      </dd>
    </div>
  );
}

const TH = "px-3 py-3 text-right font-semibold";

/** Cost and profit, for people allowed to see them. */
function costColumns<T extends { cost: string | null; profit: string | null }>(
  show: boolean,
): ExportColumn<T>[] {
  return show
    ? [
        ["Cost", (r) => num(r.cost)],
        ["Profit", (r) => num(r.profit)],
      ]
    : [];
}

function ItemsTable({
  rows,
  cost,
  exportAs,
}: {
  rows: ItemRow[];
  cost: boolean;
  exportAs: ExportSource<ItemRow>;
}) {
  const list = useLocalPages("report-items", rows, "", ALL_ROWS);
  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-sm">
          <thead>
            <tr className="text-left text-xs uppercase tracking-wide text-muted">
              <th className="px-6 py-3 font-semibold">Item</th>
              <th className={TH}>Sold</th>
              <th className={TH}>Returned</th>
              <th className={TH}>Discounts</th>
              <th className={TH}>Net sales</th>
              {cost && <th className={TH}>Profit</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {list.rows?.map((row) => (
              <tr key={`${row.variant_id}-${row.name}`}>
                <td className="px-6 py-3">
                  <span className="font-semibold text-navy">{row.name}</span>
                  <span className="block text-xs text-muted">
                    {[row.sku, row.category].filter(Boolean).join(" · ")}
                  </span>
                </td>
                <td className="px-3 py-3 text-right tabular-nums">
                  {qty(row.sold)}
                </td>
                <td className="px-3 py-3 text-right tabular-nums text-muted">
                  {n(row.returned) ? qty(row.returned) : "—"}
                </td>
                <td className="px-3 py-3 text-right tabular-nums text-muted">
                  {n(row.discounts) ? money(row.discounts) : "—"}
                </td>
                <td className="px-3 py-3 text-right font-semibold tabular-nums text-navy">
                  {money(row.net)}
                </td>
                {cost && (
                  <td className="px-3 py-3 pr-6 text-right tabular-nums">
                    {money(row.profit)}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <TablePager {...list.pager} exportAs={exportAs} />
    </>
  );
}

type ModifierRow = NonNullable<SalesReport["modifiers"]>[number];

/** What was added to items; the money is already in the items' sales. */
function ModifiersTable({
  rows,
  fileName,
}: {
  rows: ModifierRow[];
  fileName: string;
}) {
  const list = useLocalPages("report-modifiers", rows, "", ALL_ROWS);
  return (
    <>
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs uppercase tracking-wide text-muted">
            <th className="px-6 py-3 font-semibold">Modifier</th>
            <th className={TH}>Added</th>
            <th className={`${TH} pr-6`}>Brought in</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {list.rows?.map((row) => (
            <tr key={row.name}>
              <td className="px-6 py-3 font-semibold text-navy">{row.name}</td>
              <td className="px-3 py-3 text-right tabular-nums">
                {qty(row.quantity)}
              </td>
              <td className="px-3 py-3 pr-6 text-right tabular-nums">
                {money(row.amount)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <TablePager
        {...list.pager}
        exportAs={exportOf<ModifierRow>(
          fileName,
          [
            ["Modifier", (r) => r.name],
            ["Added", (r) => num(r.quantity)],
            ["Brought in", (r) => num(r.amount)],
          ],
          () => rows,
        )}
      />
    </>
  );
}

function GroupTable({
  rows,
  cost,
  first,
  exportAs,
}: {
  rows: ReportRow[];
  cost: boolean;
  first: string;
  exportAs: ExportSource<ReportRow>;
}) {
  const list = useLocalPages("report-groups", rows, "", ALL_ROWS);
  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-sm">
          <thead>
            <tr className="text-left text-xs uppercase tracking-wide text-muted">
              <th className="px-6 py-3 font-semibold">{first}</th>
              <th className={TH}>Sales</th>
              <th className={TH}>Items sold</th>
              <th className={TH}>Discounts</th>
              <th className={TH}>Returns</th>
              <th className={TH}>Net sales</th>
              {cost && <th className={TH}>Profit</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {list.rows?.map((row) => (
              <tr key={`${row.id}-${row.name}`}>
                <td className="px-6 py-3 font-semibold text-navy">
                  {row.name}
                </td>
                <td className="px-3 py-3 text-right tabular-nums">
                  {row.sales_count}
                </td>
                <td className="px-3 py-3 text-right tabular-nums">
                  {qty(row.quantity)}
                </td>
                <td className="px-3 py-3 text-right tabular-nums text-muted">
                  {n(row.discounts) ? money(row.discounts) : "—"}
                </td>
                <td className="px-3 py-3 text-right tabular-nums text-muted">
                  {n(row.returns) ? money(row.returns) : "—"}
                </td>
                <td className="px-3 py-3 text-right font-semibold tabular-nums text-navy">
                  {money(row.net)}
                </td>
                {cost && (
                  <td className="px-3 py-3 pr-6 text-right tabular-nums">
                    {money(row.profit)}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <TablePager {...list.pager} exportAs={exportAs} />
    </>
  );
}

function Loading() {
  return <div className="h-40 animate-pulse rounded-xl bg-slate-100" />;
}

function Empty() {
  return (
    <p className="px-6 py-10 text-center text-sm text-muted">
      Nothing sold in these days.
    </p>
  );
}
