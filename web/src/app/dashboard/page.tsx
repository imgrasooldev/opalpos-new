"use client";

import Link from "next/link";
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { Card, StatTile } from "@/components/app-shell";
import { ACCENT, GainLossChart, Legend, ROSE } from "@/components/charts";
import {
  CustomizeButtons,
  DashboardGrid,
  DateRangePicker,
  DEFAULT_RANGE,
  rangeQuery,
  rangeWords,
  useDashboardLayout,
  type DateRange,
  type Slot,
  type Widget,
} from "@/components/dashboard-builder";
import { Icon, type IconName } from "@/components/icons";
import {
  BestSellersCard,
  BusyTimesCard,
  CategoriesCard,
  LocationsCard,
  PaymentsCard,
  SalesCard,
  StaffCard,
} from "@/components/sales-charts";
import { can, ShopShell, useShop, type Shop } from "@/components/shop-shell";
import {
  setupSubtitle,
  StoreSetup,
  useStoreSetup,
} from "@/components/store-setup";
import { Change, PeriodBars, type Unit } from "@/components/trend-bits";
import { money, qty, type StockRow, type StockSummary } from "@/lib/catalog";
import type { SalesReport } from "@/lib/reports";
import type { StockAlerts } from "@/lib/stock-docs";

type Point = {
  start: string;
  label: string;
  new_customers: number | null;
  units_received: string | null;
  units_lost: string | null;
  hours_worked: number | null;
  drawer_difference: string | null;
  drawers_closed: number | null;
};

type Totals = {
  new_customers: number | null;
  units_received: string | null;
  units_lost: string | null;
  hours_worked: number | null;
  drawer_difference: string | null;
};

type ShopTrends = {
  start: string;
  end: string;
  unit: Unit;
  timezone: string;
  points: Point[];
  current: Totals;
  previous: Totals;
};

type Total = { total: number };

/** The default order: rows of 6 columns (⅓ = 2, ½ = 3, full = 6). */
const ORDER = [
  "sales",
  "best-sellers",
  "sales-by-category",
  "busy-times",
  "sales-by-staff",
  "payments",
  "sales-by-location",
  "new-customers",
  "stock-moves",
  "staff-hours",
  "drawer-over-short",
  "key-numbers",
  "stock-alerts",
  "low-stock",
  "quick-actions",
  "getting-started",
  "account",
];

const hours = (value: number) =>
  `${value.toLocaleString("en-US", { maximumFractionDigits: 1 })} h`;
const units = (value: number) => qty(value);
const dollars = (value: number) => money(value);

/** A shop that has not sold anything yet gets its setup steps; every other one its numbers. */
export default function DashboardPage() {
  const shop = useShop();
  const { facts, hide } = useStoreSetup(shop);
  if (facts === null) return <Numbers shop={shop} />;
  return (
    <ShopShell
      shop={shop}
      active="/dashboard"
      title={facts ? `Welcome, ${facts.name}` : "Dashboard"}
      subtitle={facts ? setupSubtitle(facts) : undefined}
      breadcrumb={["Home", "Dashboard"]}
    >
      {facts && shop.me ? (
        <StoreSetup me={shop.me} facts={facts} onHide={hide} />
      ) : (
        <div className="h-96 animate-pulse rounded-2xl bg-white ring-1 ring-slate-100" />
      )}
    </ShopShell>
  );
}

function Numbers({ shop }: { shop: Shop }) {
  const { me, request } = shop;
  const [range, setRange] = useState<DateRange>(DEFAULT_RANGE);
  const [trends, setTrends] = useState<ShopTrends | null>(null);
  const [sales, setSales] = useState<SalesReport | null>(null);
  const [stores, setStores] = useState(0);
  const [failed, setFailed] = useState<string | null>(null);
  const [stock, setStock] = useState<StockSummary | null>(null);
  const [low, setLow] = useState<StockRow[] | null>(null);
  const [alerts, setAlerts] = useState<StockAlerts | null>(null);
  const [products, setProducts] = useState<number | null>(null);
  const [customers, setCustomers] = useState<number | null>(null);
  const [people, setPeople] = useState<number | null>(null);

  const see = useMemo(
    () => ({
      sales: can(me, "reports.view"),
      products: can(me, "products.view"),
      stock: can(me, "inventory.view"),
      customers: can(me, "customers.view"),
      hours: can(me, "timecards.view"),
      drawers: can(me, "registers.view"),
      users: can(me, "users.view"),
    }),
    [me],
  );

  useEffect(() => {
    if (!me) return;
    let active = true;
    request<ShopTrends>("GET", `dashboard?${rangeQuery(range)}`).then(
      ({ data, error }) => {
        if (!active) return;
        setTrends(data);
        setFailed(error);
      },
    );
    if (see.sales) {
      request<SalesReport>("GET", `reports/sales?${rangeQuery(range)}`).then(
        ({ data, error }) => {
          if (!active) return;
          setSales(data);
          if (error) setFailed(error);
        },
      );
    }
    return () => {
      active = false;
    };
  }, [me, request, range, see.sales]);

  useEffect(() => {
    if (!me) return;
    if (see.sales) {
      request<{ is_active: boolean }[]>("GET", "branches").then(({ data }) =>
        setStores((data ?? []).filter((b) => b.is_active).length),
      );
    }
    if (see.stock) {
      request<StockSummary>("GET", "inventory/summary").then(({ data }) =>
        setStock(data),
      );
      request<{ items: StockRow[] }>(
        "GET",
        "inventory?status=low&page=1&page_size=6",
      ).then(({ data }) => setLow(data?.items ?? []));
      request<StockAlerts>("GET", "inventory/alerts").then(({ data }) =>
        setAlerts(data),
      );
    }
    if (see.products) {
      request<Total>("GET", "products?page=1&page_size=1").then(({ data }) =>
        setProducts(data?.total ?? 0),
      );
    }
    if (see.customers) {
      request<Total>("GET", "customers?page=1&page_size=1").then(({ data }) =>
        setCustomers(data?.total ?? 0),
      );
    }
    if (see.users) {
      request<unknown[]>("GET", "team/users").then(({ data }) =>
        setPeople(data?.length ?? 0),
      );
    }
  }, [me, request, see]);

  const words = rangeWords(range);
  const firstName = me?.name.split(" ")[0];

  const steps: [string, boolean | null, string][] = [
    ["Create your account", true, "/settings"],
    [
      "Add your products and prices",
      products === null ? null : products > 0,
      "/items/new",
    ],
    [
      "Add your first customer",
      customers === null ? null : customers > 0,
      "/customers",
    ],
    ["Invite your staff", people === null ? null : people > 1, "/users"],
  ];
  const known = steps.filter(([, done]) => done !== null);
  const done = known.filter(([, d]) => d).length;

  const quick: {
    label: string;
    hint: string;
    icon: IconName;
    href: string;
    show: boolean;
  }[] = [
    {
      label: "Add product",
      hint: "Vapes, e-liquids, glass",
      icon: "box",
      href: "/items/new",
      show: can(me, "products.add"),
    },
    {
      label: "Receive stock",
      hint: "Count in a delivery",
      icon: "layers",
      href: "/inventory",
      show: can(me, "inventory.adjust"),
    },
    {
      label: "Customers",
      hint: "Look up or add",
      icon: "users",
      href: "/customers",
      show: see.customers,
    },
    {
      label: "Cash drawers",
      hint: "Shifts and counts",
      icon: "card",
      href: "/registers/drawers",
      show: see.drawers,
    },
    {
      label: "Time cards",
      hint: "Who worked when",
      icon: "clock",
      href: "/registers/timecards",
      show: see.hours,
    },
    {
      label: "Stock history",
      hint: "Every change",
      icon: "history",
      href: "/inventory/history",
      show: see.stock,
    },
  ];

  const widgets: Widget[] = [];
  if (see.sales) {
    widgets.push({
      id: "sales",
      title: "Sales",
      size: "full",
      render: () => <SalesCard data={sales} words={words} />,
    });
    const half: [string, string, () => ReactNode][] = [
      ["best-sellers", "Best sellers", () => <BestSellersCard data={sales} />],
      [
        "sales-by-category",
        "Sales by category",
        () => <CategoriesCard data={sales} />,
      ],
      ["busy-times", "Busy times", () => <BusyTimesCard data={sales} />],
      ["payments", "How customers paid", () => <PaymentsCard data={sales} />],
      ...(stores > 1
        ? [
            [
              "sales-by-location",
              "Sales by location",
              () => <LocationsCard data={sales} />,
            ] as [string, string, () => ReactNode],
          ]
        : []),
      ["sales-by-staff", "Sales by staff", () => <StaffCard data={sales} />],
    ];
    for (const [id, title, render] of half)
      widgets.push({ id, title, size: "half", render });
  }
  if (see.products || see.stock || see.customers) {
    widgets.push({
      id: "key-numbers",
      title: "Key numbers",
      size: "full",
      render: () => (
        <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
          {see.products && (
            <StatTile
              label="Products"
              value={products ?? undefined}
              icon="box"
              tone="violet"
              hint="In your catalog"
            />
          )}
          {see.customers && (
            <StatTile
              label="Customers"
              value={customers ?? undefined}
              icon="users"
              tone="amber"
              hint={
                trends?.current.new_customers != null
                  ? `+${trends.current.new_customers} in this period`
                  : undefined
              }
            />
          )}
          {see.stock && (
            <StatTile
              label="Stock value"
              value={stock ? money(stock.value_at_price) : undefined}
              icon="layers"
              hint={
                stock ? `${qty(stock.units)} units at selling price` : undefined
              }
            />
          )}
          {see.stock && (
            <StatTile
              label="Low stock"
              value={alerts?.low_stock}
              icon="bolt"
              tone="red"
              hint={alerts ? `${alerts.out_of_stock} out of stock` : undefined}
            />
          )}
        </div>
      ),
    });
  }
  if (see.customers) {
    widgets.push({
      id: "new-customers",
      title: "New customers",
      size: "half",
      render: () => (
        <Card
          title="New customers"
          subtitle="Saved in this period"
          toolbar={
            trends?.current.new_customers != null && (
              <Change
                now={trends.current.new_customers}
                before={trends.previous.new_customers ?? 0}
                words={words}
              />
            )
          }
        >
          <PeriodBars
            data={trends}
            name="New customers"
            pick={(p) => p.new_customers ?? 0}
          />
        </Card>
      ),
    });
  }
  if (see.stock) {
    widgets.push({
      id: "stock-moves",
      title: "Stock in and lost",
      size: "half",
      render: () => (
        <Card
          title="Stock in and lost"
          subtitle="Units received or returned, against damaged, stolen or lost"
          toolbar={
            trends?.current.units_received != null && (
              <Legend
                items={[
                  [`In · ${qty(trends.current.units_received)}`, ACCENT],
                  [`Lost · ${qty(trends.current.units_lost)}`, ROSE],
                ]}
              />
            )
          }
        >
          <PeriodBars
            data={trends}
            format={units}
            series={[
              ["Received", ACCENT, (p) => Number(p.units_received ?? 0)],
              ["Lost", ROSE, (p) => Number(p.units_lost ?? 0)],
            ]}
          />
        </Card>
      ),
    });
    widgets.push({
      id: "stock-alerts",
      title: "Stock alerts",
      size: "third",
      render: () => {
        const items: [string, number | undefined, string, string, IconName][] =
          [
            [
              "Out of stock",
              alerts?.out_of_stock,
              "/inventory?status=out",
              "bg-rose-50 text-rose-600",
              "layers",
            ],
            [
              "Running low",
              alerts?.low_stock,
              "/inventory?status=low",
              "bg-amber-50 text-amber-700",
              "layers",
            ],
            [
              `Expiring in ${alerts?.warn_days ?? 30} days`,
              alerts?.expiring_soon,
              "/inventory/expiry",
              "bg-amber-50 text-amber-700",
              "calendar",
            ],
            [
              "Expired",
              alerts?.expired,
              "/inventory/expiry?status=expired",
              "bg-rose-50 text-rose-600",
              "calendar",
            ],
          ];
        return (
          <Card
            title="Stock alerts"
            subtitle="At your locations, right now"
            flush
          >
            <ul className="divide-y divide-slate-100">
              {items.map(([label, count, href, tone, icon]) => (
                <li key={label}>
                  <Link
                    href={href}
                    className="flex items-center gap-3 px-6 py-3 hover:bg-slate-50/60"
                  >
                    <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-slate-100 text-muted">
                      <Icon name={icon} className="h-4 w-4" />
                    </span>
                    <span className="flex-1 text-sm font-semibold text-navy">
                      {label}
                    </span>
                    {count === undefined ? (
                      <span className="h-6 w-10 animate-pulse rounded-full bg-slate-100" />
                    ) : (
                      <span
                        className={`rounded-full px-2.5 py-1 text-xs font-semibold tabular-nums ${count > 0 ? tone : "bg-teal/10 text-teal"}`}
                      >
                        {count}
                      </span>
                    )}
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
        );
      },
    });
    widgets.push({
      id: "low-stock",
      title: "Running low",
      size: "third",
      render: () => (
        <Card
          title="Running low"
          subtitle="At or below the reorder point"
          flush
          toolbar={
            <Link
              href="/inventory?status=low"
              className="flex items-center gap-1 text-sm font-semibold text-accent hover:underline"
            >
              View all
              <Icon name="arrowRight" className="h-4 w-4" />
            </Link>
          }
        >
          <ul className="divide-y divide-slate-100">
            {!low &&
              [0, 1, 2].map((i) => (
                <li key={i} className="px-6 py-3">
                  <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
                </li>
              ))}
            {low?.length === 0 && (
              <li className="flex flex-col items-center px-6 py-8 text-center">
                <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-teal/10 text-teal">
                  <Icon name="check" className="h-5 w-5" />
                </span>
                <p className="mt-2 text-sm font-semibold text-navy">
                  Nothing is running low
                </p>
              </li>
            )}
            {low?.map((row) => (
              <li
                key={row.variant_id}
                className="flex items-center gap-3 px-6 py-3"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold text-navy">
                    {row.product_name}
                  </p>
                  <p className="truncate text-xs text-muted">
                    {row.variant_name || row.sku || "—"}
                  </p>
                </div>
                <span
                  className={`rounded-full px-2.5 py-1 text-xs font-semibold ${Number(row.on_hand) <= 0 ? "bg-rose-50 text-rose-600" : "bg-amber-50 text-amber-700"}`}
                >
                  {qty(row.on_hand)} left
                </span>
              </li>
            ))}
          </ul>
        </Card>
      ),
    });
  }
  if (see.hours) {
    widgets.push({
      id: "staff-hours",
      title: "Staff hours",
      size: "half",
      render: () => (
        <Card
          title="Staff hours"
          subtitle="Time clocked in, by the day the shift started"
          toolbar={
            trends?.current.hours_worked != null && (
              <Change
                now={trends.current.hours_worked}
                before={trends.previous.hours_worked ?? 0}
                words={words}
                format={hours}
              />
            )
          }
        >
          <PeriodBars
            data={trends}
            name="Hours"
            pick={(p) => p.hours_worked ?? 0}
            format={hours}
          />
        </Card>
      ),
    });
  }
  if (see.drawers) {
    widgets.push({
      id: "drawer-over-short",
      title: "Cash over / short",
      size: "half",
      render: () => (
        <Card
          title="Cash over / short"
          subtitle="Counted cash against expected, when drawers were closed"
          toolbar={
            trends?.current.drawer_difference != null && (
              <span
                className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${
                  Number(trends.current.drawer_difference) < 0
                    ? "bg-rose-50 text-rose-600"
                    : "bg-slate-100 text-navy"
                }`}
              >
                {Number(trends.current.drawer_difference) > 0 ? "+" : ""}
                {money(trends.current.drawer_difference)} in all
              </span>
            )
          }
        >
          {!trends ? (
            <div className="h-56 animate-pulse rounded-xl bg-slate-100" />
          ) : (
            <GainLossChart
              labels={trends.points.map((p) => p.label)}
              gains={trends.points.map((p) =>
                Math.max(0, Number(p.drawer_difference ?? 0)),
              )}
              losses={trends.points.map((p) =>
                Math.max(0, -Number(p.drawer_difference ?? 0)),
              )}
              format={dollars}
              details={(i) => (
                <p className="text-slate-500">
                  {trends.points[i].drawers_closed ?? 0} drawer
                  {trends.points[i].drawers_closed === 1 ? "" : "s"} closed
                </p>
              )}
            />
          )}
        </Card>
      ),
    });
  }
  if (quick.some((q) => q.show)) {
    widgets.push({
      id: "quick-actions",
      title: "Quick actions",
      size: "third",
      render: () => (
        <Card title="Quick actions" subtitle="Shortcuts for the counter">
          <div className="grid grid-cols-2 gap-3">
            {quick
              .filter((q) => q.show)
              .map((q) => (
                <Link
                  key={q.label}
                  href={q.href}
                  className="flex flex-col items-start rounded-2xl bg-slate-50 p-3.5 ring-1 ring-slate-200/70 transition hover:bg-white hover:shadow-lg"
                >
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent/10 text-accent">
                    <Icon name={q.icon} className="h-5 w-5" />
                  </span>
                  <p className="mt-3 text-sm font-semibold text-navy">
                    {q.label}
                  </p>
                  <p className="mt-0.5 text-xs text-slate-400">{q.hint}</p>
                </Link>
              ))}
          </div>
        </Card>
      ),
    });
  }
  if (known.length > 1) {
    widgets.push({
      id: "getting-started",
      title: "Getting started",
      size: "third",
      render: () => (
        <Card
          title="Getting started"
          subtitle={`${done} of ${known.length} done`}
        >
          <div className="h-2 overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full rounded-full bg-accent"
              style={{ width: `${(done / known.length) * 100}%` }}
            />
          </div>
          <ol className="mt-5 space-y-3">
            {known.map(([step, finished, href], index) => (
              <li key={step}>
                <Link
                  href={href}
                  className="flex items-center gap-3 text-sm hover:text-accent"
                >
                  <span
                    className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                      finished
                        ? "bg-teal text-white"
                        : "bg-slate-100 text-slate-400"
                    }`}
                  >
                    {finished ? (
                      <Icon name="check" className="h-4 w-4" />
                    ) : (
                      index + 1
                    )}
                  </span>
                  <span
                    className={
                      finished
                        ? "text-slate-400 line-through"
                        : "font-medium text-slate-700"
                    }
                  >
                    {step}
                  </span>
                </Link>
              </li>
            ))}
          </ol>
        </Card>
      ),
    });
  }
  widgets.push({
    id: "account",
    title: "Your account",
    size: "full",
    render: () => (
      <Card title="Your account">
        {me ? (
          <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
            <span className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-accent text-xl font-bold text-white">
              {me.name
                .split(" ")
                .map((p) => p[0])
                .slice(0, 2)
                .join("")
                .toUpperCase()}
            </span>
            <dl className="grid flex-1 grid-cols-2 gap-4 text-sm md:grid-cols-4">
              {[
                ["Name", me.name],
                ["Username", `@${me.username}`],
                ["Email", me.email ?? "–"],
                ["Phone", me.phone ?? "–"],
              ].map(([label, value]) => (
                <div key={label} className="rounded-xl bg-slate-50 px-4 py-3">
                  <dt className="text-xs text-slate-400">{label}</dt>
                  <dd className="mt-1 truncate font-semibold text-navy">
                    {value}
                  </dd>
                </div>
              ))}
            </dl>
            <span className="w-fit rounded-full bg-accent/10 px-3 py-1 text-xs font-semibold capitalize text-accent">
              {me.role_name}
            </span>
          </div>
        ) : (
          <div className="h-16 animate-pulse rounded-xl bg-slate-100" />
        )}
      </Card>
    ),
  });

  widgets.sort((a, b) => ORDER.indexOf(a.id) - ORDER.indexOf(b.id));

  const loadLayout = useCallback(async () => {
    const { data } = await request<{ widgets: Slot[] | null }>(
      "GET",
      "dashboard/layout",
    );
    return data;
  }, [request]);
  const saveLayout = useCallback(
    async (slots: Slot[] | null) =>
      (await request("PUT", "dashboard/layout", { widgets: slots })).error,
    [request],
  );
  const layout = useDashboardLayout(widgets, loadLayout, saveLayout);

  return (
    <ShopShell
      shop={shop}
      active="/dashboard"
      title={me ? `Hello, ${firstName}` : "Dashboard"}
      subtitle="Here is how your shop is doing."
      breadcrumb={["Home", "Dashboard"]}
    >
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <DateRangePicker value={range} onChange={setRange} />
          <CustomizeButtons widgets={widgets} layout={layout} />
        </div>
        {failed && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700 ring-1 ring-rose-200">
            {failed}
          </p>
        )}
        {layout.editing && (
          <p className="rounded-xl bg-accent/5 px-4 py-3 text-sm text-navy ring-1 ring-accent/20">
            Drag a card to move it, or use the arrows. Pick a width or hide a
            card, then press Save layout.
          </p>
        )}
        <DashboardGrid widgets={widgets} layout={layout} />
        {trends && (
          <p className="text-center text-xs text-slate-400">
            Dates are in your shop&apos;s time zone ({trends.timezone}).
          </p>
        )}
      </div>
    </ShopShell>
  );
}
