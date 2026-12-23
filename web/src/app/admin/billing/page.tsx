"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";

import { Card, StatTile } from "@/components/app-shell";
import { BarChart, ACCENT, HBars, Legend, ROSE, SOFT } from "@/components/charts";
import { useFeedback } from "@/components/feedback";
import { SaveButton, TextInput } from "@/components/form-bits";
import {
  allRows,
  SearchBox,
  SortTh,
  TablePager,
  usePageSize,
} from "@/components/data-table";
import { Icon } from "@/components/icons";

import {
  AdminShell,
  canBill,
  formatMoney,
  sendAdmin,
  useAdmin,
} from "../admin-kit";
import { ShopPicker, type ShopRef } from "../shop-picker";
import { CouponsPanel, RefundDialog } from "./extras";
import { dollarsOf, stamp, type ExportColumn } from "@/lib/export";

type Invoice = {
  id: string;
  number: string;
  business_id: string | null;
  business_name: string;
  plan_name: string | null;
  description: string;
  period_start: string | null;
  period_end: string | null;
  amount_cents: number;
  discount_cents: number;
  discount_code: string | null;
  paid_cents: number;
  status: "open" | "paid" | "void";
  due_on: string;
  paid_at: string | null;
  notes: string | null;
  created_by: string;
  created_at: string;
  overdue: boolean;
};

type Payment = {
  id: string;
  business_id: string | null;
  business_name: string;
  invoice_id: string | null;
  invoice_number: string | null;
  amount_cents: number;
  method: Method;
  reference: string | null;
  received_on: string;
  notes: string | null;
  recorded_by: string;
  created_at: string;
  refunded_cents: number;
};

type Method = "card" | "ach" | "check" | "cash" | "credit" | "other";

type Paged<T> = { items: T[]; total: number; page: number; pages: number };

type Overview = {
  open_cents: number;
  open_count: number;
  overdue_cents: number;
  overdue_count: number;
  collected_this_month_cents: number;
  payments_this_month: number;
  collected_by_month: { month: string; cents: number }[];
  billed_by_month: { month: string; cents: number }[];
  aging: { label: string; cents: number; count: number }[];
};

function monthLabel(month: string, withYear = false) {
  const [year, m] = month.split("-").map(Number);
  return new Date(Date.UTC(year, m - 1, 1)).toLocaleDateString("en-US", {
    month: "short",
    year: withYear ? "numeric" : undefined,
    timeZone: "UTC",
  });
}

type InvoiceFilter = "" | "open" | "overdue" | "paid" | "void";

const METHODS: [Method, string][] = [
  ["card", "Card"],
  ["ach", "ACH / bank"],
  ["check", "Check"],
  ["cash", "Cash"],
  ["other", "Other"],
];

const FILTERS: [InvoiceFilter, string][] = [
  ["", "All"],
  ["open", "Open"],
  ["overdue", "Overdue"],
  ["paid", "Paid"],
  ["void", "Void"],
];

/** "2026-12-09" as Dec 9, 2026 (a calendar day, no time zone shift). */
function formatDay(day: string) {
  return new Date(`${day}T12:00:00Z`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
}

function todayIso() {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
}

function toCents(value: FormDataEntryValue | null) {
  const text = String(value ?? "").replace(/[$,\s]/g, "");
  if (!text) return null;
  return Math.round(Number(text) * 100);
}

type Dialog =
  | { kind: "invoice" }
  | { kind: "payment"; invoice: Invoice | null }
  | { kind: "run" };

const INVOICES: ExportColumn<Invoice>[] = [
  ["Invoice", (i) => i.number],
  ["Shop", (i) => i.business_name],
  ["Plan", (i) => i.plan_name],
  ["Description", (i) => i.description],
  ["Amount", (i) => dollarsOf(i.amount_cents)],
  ["Discount", (i) => dollarsOf(i.discount_cents)],
  ["Paid", (i) => dollarsOf(i.paid_cents)],
  ["Status", (i) => (i.overdue ? "overdue" : i.status)],
  ["Due", (i) => i.due_on],
  ["Paid on", (i) => stamp(i.paid_at)],
  ["Created", (i) => stamp(i.created_at)],
  ["Notes", (i) => i.notes],
];
const PAYMENTS: ExportColumn<Payment>[] = [
  ["Received", (p) => p.received_on],
  ["Shop", (p) => p.business_name],
  ["Amount", (p) => dollarsOf(p.amount_cents)],
  ["Refunded", (p) => dollarsOf(p.refunded_cents)],
  ["Method", (p) => p.method],
  ["Reference", (p) => p.reference],
  ["For", (p) => p.invoice_number ?? "Account credit"],
  ["Recorded by", (p) => p.recorded_by],
  ["Notes", (p) => p.notes],
];

export default function BillingPage() {
  return (
    <Suspense>
      <BillingView />
    </Suspense>
  );
}

function BillingView() {
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [tab, setTab] = useState<"invoices" | "payments" | "coupons">(
    "invoices",
  );
  const [refunding, setRefunding] = useState<Payment | null>(null);
  const [filter, setFilter] = useState<InvoiceFilter>("");
  const params = useSearchParams();
  const [shop, setShop] = useState<ShopRef | null>(() => {
    const id = params.get("business");
    return id ? { id, name: params.get("name") ?? "This shop" } : null;
  });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = usePageSize("billing", 50);
  /** What the table shows now, for the export. */
  const source = useRef("");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("");
  const [overview, setOverview] = useState<Overview | null>(null);
  const [invoices, setInvoices] = useState<Paged<Invoice> | null>(null);
  const [payments, setPayments] = useState<Paged<Payment> | null>(null);
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [version, setVersion] = useState(0);
  const allowed = canBill(admin);

  const reload = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    if (!allowed) return;
    let active = true;
    getJson<Overview>("billing").then((o) => active && setOverview(o));
    const query = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (shop) query.set("business_id", shop.id);
    if (search.trim()) query.set("q", search.trim());
    if (sort) query.set("sort", sort);
    if (tab === "coupons") {
      // The coupons tab loads its own list.
    } else if (tab === "invoices") {
      if (filter) query.set("status", filter);
      source.current = `billing/invoices?${query}`;
      getJson<Paged<Invoice>>(source.current).then(
        (p) => active && setInvoices(p),
      );
    } else {
      source.current = `billing/payments?${query}`;
      getJson<Paged<Payment>>(source.current).then(
        (p) => active && setPayments(p),
      );
    }
    return () => {
      active = false;
    };
  }, [
    allowed,
    getJson,
    tab,
    filter,
    shop,
    page,
    pageSize,
    version,
    search,
    sort,
  ]);

  function sortBy(next: string) {
    setSort(next);
    setPage(1);
  }

  async function voidInvoice(invoice: Invoice) {
    const ok = await feedback.confirm({
      title: `Void ${invoice.number}?`,
      message: `${invoice.business_name} will no longer owe ${formatMoney(invoice.amount_cents)} for it. This can't be undone.`,
      confirmLabel: "Void invoice",
      danger: true,
    });
    if (!ok) return;
    const { error } = await sendAdmin(
      "POST",
      `billing/invoices/${invoice.id}/void`,
    );
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${invoice.number} voided`);
    reload();
  }

  async function removePayment(payment: Payment) {
    const ok = await feedback.confirm({
      title: "Remove this payment?",
      message: `${formatMoney(payment.amount_cents)} from ${payment.business_name}${
        payment.invoice_number ? ` for ${payment.invoice_number}` : ""
      }. Use this only for a payment recorded by mistake; the invoice becomes open again.`,
      confirmLabel: "Remove payment",
      danger: true,
    });
    if (!ok) return;
    const { error } = await sendAdmin(
      "DELETE",
      `billing/payments/${payment.id}`,
    );
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast("Payment removed");
    reload();
  }

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/billing"
      title="Billing"
      subtitle="Invoices and payments, recorded by hand (card, ACH, check or cash)."
      breadcrumb={["Admin", "Platform", "Billing"]}
      actions={
        allowed && (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setDialog({ kind: "run" })}
              className="h-10 rounded-xl bg-white px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
            >
              Bill a month
            </button>
            <button
              type="button"
              onClick={() => setDialog({ kind: "payment", invoice: null })}
              className="h-10 rounded-xl bg-white px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
            >
              Record payment
            </button>
            <button
              type="button"
              onClick={() => setDialog({ kind: "invoice" })}
              className="inline-flex h-10 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white hover:bg-accent/90"
            >
              <Icon name="plus" className="h-4 w-4" />
              New invoice
            </button>
          </div>
        )
      }
    >
      {admin && !allowed ? (
        <Card>
          <p className="py-8 text-center text-sm text-muted">
            Billing and super admins can see billing.
          </p>
        </Card>
      ) : (
        <>
          <div className="mb-6 grid gap-4 sm:grid-cols-3">
            <StatTile
              label="Owed (open invoices)"
              value={overview ? formatMoney(overview.open_cents) : undefined}
              icon="receipt"
              hint={overview ? `${overview.open_count} open` : undefined}
            />
            <StatTile
              label="Overdue"
              value={overview ? formatMoney(overview.overdue_cents) : undefined}
              icon="clock"
              tone={overview?.overdue_count ? "red" : "blue"}
              hint={
                overview
                  ? `${overview.overdue_count} past the due date`
                  : undefined
              }
            />
            <StatTile
              label="Collected this month"
              value={
                overview
                  ? formatMoney(overview.collected_this_month_cents)
                  : undefined
              }
              icon="card"
              tone="green"
              hint={
                overview
                  ? `${overview.payments_this_month} payment${overview.payments_this_month === 1 ? "" : "s"}`
                  : undefined
              }
            />
          </div>

          {overview && (
            <div className="mb-6 grid gap-6 lg:grid-cols-3">
              <Card
                title="Billed and collected"
                subtitle="Invoices made and money received, last 6 months"
                className="lg:col-span-2"
              >
                <BarChart
                  labels={overview.billed_by_month.map((m) =>
                    monthLabel(m.month),
                  )}
                  tooltipTitle={(i) =>
                    monthLabel(overview.billed_by_month[i].month, true)
                  }
                  series={[
                    {
                      name: "Billed",
                      color: SOFT,
                      values: overview.billed_by_month.map((m) => m.cents),
                    },
                    {
                      name: "Collected",
                      color: ACCENT,
                      values: overview.collected_by_month.map((m) => m.cents),
                    },
                  ]}
                  format={formatMoney}
                />
                <Legend
                  items={[
                    ["Billed", SOFT],
                    ["Collected", ACCENT],
                  ]}
                />
              </Card>
              <Card
                title="Overdue by age"
                subtitle="Unpaid money past its due date"
              >
                {overview.overdue_count === 0 ? (
                  <p className="py-10 text-center text-sm text-muted">
                    Nothing overdue.
                  </p>
                ) : (
                  <HBars
                    format={formatMoney}
                    rows={overview.aging.map((bucket) => ({
                      label: bucket.label,
                      value: bucket.cents,
                      color: ROSE,
                      note: `${bucket.count} invoice${bucket.count === 1 ? "" : "s"}`,
                    }))}
                  />
                )}
              </Card>
            </div>
          )}

          <Card flush>
            <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-6 py-4">
              <div className="flex rounded-xl bg-slate-100 p-1">
                {(["invoices", "payments", "coupons"] as const).map((key) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => {
                      setTab(key);
                      setPage(1);
                      setSort("");
                    }}
                    className={`h-8 rounded-lg px-4 text-sm font-semibold capitalize ${
                      tab === key
                        ? "bg-white text-navy shadow-sm"
                        : "text-muted"
                    }`}
                  >
                    {key}
                  </button>
                ))}
              </div>
              {tab === "invoices" && (
                <div className="flex flex-wrap gap-1">
                  {FILTERS.map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => {
                        setFilter(key);
                        setPage(1);
                      }}
                      className={`h-8 rounded-lg px-3 text-sm font-semibold ${
                        filter === key
                          ? "bg-accent/10 text-accent"
                          : "text-muted hover:text-navy"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              )}
              {tab !== "coupons" && (
                <>
                  <SearchBox
                    value={search}
                    onChange={(value) => {
                      setSearch(value);
                      setPage(1);
                    }}
                    placeholder={
                      tab === "invoices"
                        ? "Search invoice # or shop"
                        : "Search shop or reference"
                    }
                    className="ml-auto w-full sm:w-56"
                  />
                  <div className="w-full sm:w-64">
                    {shop ? (
                      <div className="flex h-10 items-center justify-between rounded-xl bg-accent/5 px-3 text-sm ring-1 ring-accent/20">
                        <span className="truncate font-semibold text-accent">
                          {shop.name}
                        </span>
                        <button
                          type="button"
                          onClick={() => {
                            setShop(null);
                            setPage(1);
                            window.history.replaceState(
                              null,
                              "",
                              "/admin/billing",
                            );
                          }}
                          className="text-xs font-semibold text-muted hover:text-navy"
                        >
                          All shops
                        </button>
                      </div>
                    ) : (
                      <ShopPicker
                        label=""
                        value={[]}
                        onChange={(picked) => {
                          setShop(picked[0] ?? null);
                          setPage(1);
                        }}
                        getJson={getJson}
                      />
                    )}
                  </div>
                </>
              )}
            </div>

            {tab === "coupons" ? (
              <CouponsPanel getJson={getJson} />
            ) : tab === "invoices" ? (
              <InvoiceTable
                page={invoices}
                sort={sort}
                onSort={sortBy}
                onPay={(invoice) => setDialog({ kind: "payment", invoice })}
                onVoid={voidInvoice}
              />
            ) : (
              <PaymentTable
                page={payments}
                sort={sort}
                onSort={sortBy}
                canRemove={admin?.role === "super_admin"}
                onRemove={removePayment}
                onRefund={setRefunding}
              />
            )}

            {tab === "invoices" && invoices && (
              <TablePager
                page={page}
                pageSize={pageSize}
                total={invoices.total}
                onPage={setPage}
                onPageSize={setPageSize}
                exportAs={{
                  name: "invoices",
                  columns: INVOICES,
                  rows: () => allRows<Invoice>(getJson, source.current),
                }}
              />
            )}
            {tab === "payments" && payments && (
              <TablePager
                page={page}
                pageSize={pageSize}
                total={payments.total}
                onPage={setPage}
                onPageSize={setPageSize}
                exportAs={{
                  name: "payments",
                  columns: PAYMENTS,
                  rows: () => allRows<Payment>(getJson, source.current),
                }}
              />
            )}
          </Card>
        </>
      )}

      {dialog?.kind === "invoice" && (
        <InvoiceDialog
          shop={shop}
          getJson={getJson}
          onClose={() => setDialog(null)}
          onDone={() => {
            setDialog(null);
            reload();
          }}
        />
      )}
      {dialog?.kind === "payment" && (
        <PaymentDialog
          invoice={dialog.invoice}
          shop={shop}
          getJson={getJson}
          onClose={() => setDialog(null)}
          onDone={() => {
            setDialog(null);
            reload();
          }}
        />
      )}
      {refunding && (
        <RefundDialog
          payment={refunding}
          onClose={() => setRefunding(null)}
          onDone={() => {
            setRefunding(null);
            reload();
          }}
        />
      )}
      {dialog?.kind === "run" && (
        <RunDialog
          onClose={() => setDialog(null)}
          onDone={() => {
            setDialog(null);
            reload();
          }}
        />
      )}
    </AdminShell>
  );
}

function InvoicePill({ invoice }: { invoice: Invoice }) {
  const [text, tone] = invoice.overdue
    ? ["Overdue", "bg-rose-50 text-rose-600"]
    : invoice.status === "paid"
      ? ["Paid", "bg-teal/10 text-teal"]
      : invoice.status === "void"
        ? ["Void", "bg-slate-100 text-muted"]
        : invoice.paid_cents > 0
          ? ["Part paid", "bg-accent/10 text-accent"]
          : ["Open", "bg-accent/10 text-accent"];
  return (
    <span
      className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${tone}`}
    >
      {text}
    </span>
  );
}

function Empty({ text }: { text: string }) {
  return (
    <tr>
      <td colSpan={6} className="px-6 py-12 text-center text-sm text-muted">
        {text}
      </td>
    </tr>
  );
}

function Loading() {
  return (
    <>
      {Array.from({ length: 4 }, (_, i) => (
        <tr key={i}>
          <td colSpan={6} className="px-6 py-3">
            <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
          </td>
        </tr>
      ))}
    </>
  );
}

function InvoiceTable({
  page,
  sort,
  onSort,
  onPay,
  onVoid,
}: {
  page: Paged<Invoice> | null;
  sort: string;
  onSort: (sort: string) => void;
  onPay: (invoice: Invoice) => void;
  onVoid: (invoice: Invoice) => void;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="bg-slate-50 text-xs uppercase tracking-wide text-muted">
          <tr>
            <SortTh
              label="Invoice"
              field="number"
              firstDescending
              sort={sort}
              onSort={onSort}
              className="px-6 py-3 font-semibold"
            />
            <SortTh
              label="Shop"
              field="shop"
              sort={sort}
              onSort={onSort}
              className="px-6 py-3 font-semibold"
            />
            <SortTh
              label="Amount"
              field="amount"
              firstDescending
              align="right"
              sort={sort}
              onSort={onSort}
              className="px-6 py-3 text-right font-semibold"
            />
            <SortTh
              label="Due"
              field="due"
              sort={sort}
              onSort={onSort}
              className="px-6 py-3 font-semibold"
            />
            <SortTh
              label="Status"
              field="status"
              sort={sort}
              onSort={onSort}
              className="px-6 py-3 font-semibold"
            />
            <th className="px-6 py-3" />
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {!page && <Loading />}
          {page?.items.length === 0 && <Empty text="No invoices here yet." />}
          {page?.items.map((invoice) => (
            <tr key={invoice.id} className="align-top">
              <td className="px-6 py-3">
                <p className="font-semibold text-navy">{invoice.number}</p>
                <p className="mt-0.5 text-xs text-muted">
                  {invoice.description}
                </p>
              </td>
              <td className="px-6 py-3">
                {invoice.business_id ? (
                  <Link
                    href={`/admin/businesses/${invoice.business_id}`}
                    className="font-medium text-navy hover:text-accent"
                  >
                    {invoice.business_name}
                  </Link>
                ) : (
                  <span className="text-muted">{invoice.business_name}</span>
                )}
              </td>
              <td className="whitespace-nowrap px-6 py-3 text-right">
                <p className="font-semibold text-navy">
                  {formatMoney(invoice.amount_cents)}
                </p>
                {invoice.discount_cents > 0 && (
                  <p className="text-xs text-teal">
                    {invoice.discount_code} −
                    {formatMoney(invoice.discount_cents)}
                  </p>
                )}
                {invoice.paid_cents > 0 && invoice.status === "open" && (
                  <p className="text-xs text-muted">
                    {formatMoney(invoice.amount_cents - invoice.paid_cents)}{" "}
                    left
                  </p>
                )}
              </td>
              <td className="whitespace-nowrap px-6 py-3 text-muted">
                {formatDay(invoice.due_on)}
              </td>
              <td className="px-6 py-3">
                <InvoicePill invoice={invoice} />
              </td>
              <td className="whitespace-nowrap px-6 py-3 text-right">
                {invoice.status === "open" && (
                  <div className="flex justify-end gap-3">
                    <button
                      type="button"
                      onClick={() => onPay(invoice)}
                      className="text-sm font-semibold text-accent hover:underline"
                    >
                      Record payment
                    </button>
                    {invoice.paid_cents === 0 && (
                      <button
                        type="button"
                        onClick={() => onVoid(invoice)}
                        className="text-sm font-semibold text-muted hover:text-rose-600"
                      >
                        Void
                      </button>
                    )}
                  </div>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PaymentTable({
  page,
  sort,
  onSort,
  canRemove,
  onRemove,
  onRefund,
}: {
  page: Paged<Payment> | null;
  sort: string;
  onSort: (sort: string) => void;
  canRemove: boolean;
  onRemove: (payment: Payment) => void;
  onRefund: (payment: Payment) => void;
}) {
  const label = Object.fromEntries(METHODS) as Record<Method, string>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="bg-slate-50 text-xs uppercase tracking-wide text-muted">
          <tr>
            <SortTh
              label="Received"
              field="received"
              firstDescending
              sort={sort}
              onSort={onSort}
              className="px-6 py-3 font-semibold"
            />
            <SortTh
              label="Shop"
              field="shop"
              sort={sort}
              onSort={onSort}
              className="px-6 py-3 font-semibold"
            />
            <SortTh
              label="Amount"
              field="amount"
              firstDescending
              align="right"
              sort={sort}
              onSort={onSort}
              className="px-6 py-3 text-right font-semibold"
            />
            <SortTh
              label="Method"
              field="method"
              sort={sort}
              onSort={onSort}
              className="px-6 py-3 font-semibold"
            />
            <th className="px-6 py-3 font-semibold">For</th>
            <th className="px-6 py-3" />
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {!page && <Loading />}
          {page?.items.length === 0 && (
            <Empty text="No payments recorded yet." />
          )}
          {page?.items.map((payment) => (
            <tr key={payment.id} className="align-top">
              <td className="whitespace-nowrap px-6 py-3 text-muted">
                {formatDay(payment.received_on)}
              </td>
              <td className="px-6 py-3 font-medium text-navy">
                {payment.business_name}
                <p className="text-xs font-normal text-slate-400">
                  by {payment.recorded_by}
                </p>
              </td>
              <td className="whitespace-nowrap px-6 py-3 text-right font-semibold text-navy">
                {formatMoney(payment.amount_cents)}
                {payment.refunded_cents > 0 && (
                  <p className="text-xs font-medium text-rose-600">
                    −{formatMoney(payment.refunded_cents)} refunded
                  </p>
                )}
              </td>
              <td className="px-6 py-3 text-muted">
                {label[payment.method] ?? "OpalPOS credit"}
                {payment.reference && (
                  <span className="text-slate-400"> · {payment.reference}</span>
                )}
              </td>
              <td className="px-6 py-3 text-muted">
                {payment.invoice_number ?? "Account credit"}
              </td>
              <td className="whitespace-nowrap px-6 py-3 text-right">
                {payment.refunded_cents < payment.amount_cents && (
                  <button
                    type="button"
                    onClick={() => onRefund(payment)}
                    className="mr-4 text-sm font-semibold text-accent hover:underline"
                  >
                    Refund
                  </button>
                )}
                {canRemove && payment.refunded_cents === 0 && (
                  <button
                    type="button"
                    aria-label="Remove payment"
                    onClick={() => onRemove(payment)}
                    className="text-slate-400 hover:text-rose-600"
                  >
                    <Icon name="trash" className="h-4 w-4" />
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Modal({
  title,
  onSubmit,
  error,
  children,
}: {
  title: string;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  error: string | null;
  children: React.ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-overlay p-4">
      <form
        onSubmit={onSubmit}
        className="max-h-[90vh] w-full max-w-lg space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-xl"
      >
        <h2 className="text-lg font-bold text-navy">{title}</h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        {children}
      </form>
    </div>
  );
}

function Buttons({
  busy,
  label,
  onClose,
}: {
  busy: boolean;
  label: string;
  onClose: () => void;
}) {
  return (
    <div className="flex justify-end gap-3 pt-2">
      <button
        type="button"
        onClick={onClose}
        className="h-10 rounded-xl px-4 text-sm font-semibold text-muted hover:bg-slate-100"
      >
        Cancel
      </button>
      <SaveButton busy={busy}>{label}</SaveButton>
    </div>
  );
}

function InvoiceDialog({
  shop,
  getJson,
  onClose,
  onDone,
}: {
  shop: ShopRef | null;
  getJson: <T>(path: string) => Promise<T | null>;
  onClose: () => void;
  onDone: () => void;
}) {
  const feedback = useFeedback();
  const [picked, setPicked] = useState<ShopRef[]>(shop ? [shop] : []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!picked[0]) {
      setError("Pick a shop first.");
      return;
    }
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim() || null;
    setBusy(true);
    setError(null);
    const { data, error: failed } = await sendAdmin<Invoice>(
      "POST",
      "billing/invoices",
      {
        business_id: picked[0].id,
        amount_cents: toCents(form.get("amount")),
        description: text("description"),
        period_start: text("period_start"),
        due_on: text("due_on"),
        notes: text("notes"),
      },
    );
    setBusy(false);
    if (!data) {
      setError(failed);
      return;
    }
    feedback.toast(`${data.number} made for ${formatMoney(data.amount_cents)}`);
    onDone();
  }

  return (
    <Modal title="New invoice" onSubmit={submit} error={error}>
      <ShopPicker
        label="Shop"
        value={picked}
        onChange={setPicked}
        getJson={getJson}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextInput
          label="Amount ($)"
          name="amount"
          inputMode="decimal"
          pattern="\$?(?!0+(\.0+)?$)[0-9,]{1,7}(\.[0-9]{1,2})?"
          title="An amount between $0.01 and $100,000, e.g. 49.99"
          placeholder="Plan price"
          hint="Empty: the shop's monthly plan price"
        />
        <TextInput
          label="Due on"
          name="due_on"
          type="date"
          hint="Empty: in 7 days"
        />
        <TextInput
          label="Month it covers"
          name="period_start"
          type="date"
          hint="Empty: this month"
        />
        <TextInput
          label="Description"
          name="description"
          maxLength={255}
          placeholder="e.g. Growth plan, December 2026"
        />
      </div>
      <TextInput label="Notes (only admins see)" name="notes" maxLength={500} />
      <p className="text-xs text-muted">
        The shop owner gets a notification and sees it under Plan &amp; billing.
      </p>
      <Buttons busy={busy} label="Make invoice" onClose={onClose} />
    </Modal>
  );
}

function PaymentDialog({
  invoice,
  shop,
  getJson,
  onClose,
  onDone,
}: {
  invoice: Invoice | null;
  shop: ShopRef | null;
  getJson: <T>(path: string) => Promise<T | null>;
  onClose: () => void;
  onDone: () => void;
}) {
  const feedback = useFeedback();
  const [picked, setPicked] = useState<ShopRef[]>(
    invoice?.business_id
      ? [{ id: invoice.business_id, name: invoice.business_name }]
      : shop
        ? [shop]
        : [],
  );
  const [open, setOpen] = useState<Invoice[] | null>(null);
  const [invoiceId, setInvoiceId] = useState(invoice?.id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const shopId = picked[0]?.id;

  useEffect(() => {
    if (!shopId) return;
    let active = true;
    getJson<Paged<Invoice>>(
      `billing/invoices?status=open&business_id=${shopId}`,
    ).then((page) => active && setOpen(page?.items ?? []));
    return () => {
      active = false;
    };
  }, [shopId, getJson]);

  const chosen = open?.find((i) => i.id === invoiceId) ?? invoice;
  const owed = chosen ? chosen.amount_cents - chosen.paid_cents : null;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!shopId) {
      setError("Pick a shop first.");
      return;
    }
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim() || null;
    setBusy(true);
    setError(null);
    const { data, error: failed } = await sendAdmin<Payment>(
      "POST",
      "billing/payments",
      {
        business_id: shopId,
        invoice_id: invoiceId || null,
        amount_cents: toCents(form.get("amount")),
        method: form.get("method"),
        reference: text("reference"),
        received_on: text("received_on"),
        notes: text("notes"),
      },
    );
    setBusy(false);
    if (!data) {
      setError(failed);
      return;
    }
    feedback.toast(`Payment of ${formatMoney(data.amount_cents)} recorded`);
    onDone();
  }

  return (
    <Modal title="Record payment" onSubmit={submit} error={error}>
      <ShopPicker
        label="Shop"
        value={picked}
        onChange={(shops) => {
          setPicked(shops);
          setInvoiceId("");
        }}
        getJson={getJson}
      />
      <label className="block">
        <span className="text-xs font-semibold text-muted">For invoice</span>
        <select
          value={invoiceId}
          onChange={(event) => setInvoiceId(event.target.value)}
          className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
        >
          <option value="">No invoice (account credit)</option>
          {invoice && !open?.some((i) => i.id === invoice.id) && (
            <option value={invoice.id}>{invoice.number}</option>
          )}
          {open?.map((i) => (
            <option key={i.id} value={i.id}>
              {i.number} · {formatMoney(i.amount_cents - i.paid_cents)} owed
            </option>
          ))}
        </select>
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <TextInput
          key={invoiceId}
          label="Amount ($)"
          name="amount"
          required
          inputMode="decimal"
          pattern="\$?(?!0+(\.0+)?$)[0-9,]{1,7}(\.[0-9]{1,2})?"
          title="An amount between $0.01 and $100,000, e.g. 49.99"
          defaultValue={owed ? (owed / 100).toFixed(2) : ""}
        />
        <label className="block">
          <span className="text-xs font-semibold text-muted">Method</span>
          <select
            name="method"
            defaultValue="card"
            className="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
          >
            {METHODS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <TextInput
          label="Received on"
          name="received_on"
          type="date"
          max={todayIso()}
          defaultValue={todayIso()}
        />
        <TextInput
          label="Reference"
          name="reference"
          maxLength={100}
          placeholder="Check no., last 4, ACH trace"
        />
      </div>
      <TextInput label="Notes (only admins see)" name="notes" maxLength={500} />
      <p className="text-xs text-muted">
        A paid-up shop marked “Payment due” goes back to active.
      </p>
      <Buttons busy={busy} label="Record payment" onClose={onClose} />
    </Modal>
  );
}

function RunDialog({
  onClose,
  onDone,
}: {
  onClose: () => void;
  onDone: () => void;
}) {
  const feedback = useFeedback();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    const { data, error: failed } = await sendAdmin<{
      created: number;
      skipped: number;
    }>("POST", "billing/invoices/run", {
      month: String(form.get("month")),
      due_in_days: Number(form.get("due_in_days")),
    });
    setBusy(false);
    if (!data) {
      setError(failed);
      return;
    }
    feedback.toast(
      `${data.created} invoice${data.created === 1 ? "" : "s"} made` +
        (data.skipped ? `, ${data.skipped} already billed` : ""),
    );
    onDone();
  }

  return (
    <Modal title="Bill a month" onSubmit={submit} error={error}>
      <p className="text-sm text-muted">
        Makes one invoice at the plan price for every paying shop (Paying or
        Payment due, on a paid plan). Shops already billed for that month are
        skipped, so it is safe to run again.
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <TextInput
          label="Month"
          name="month"
          type="month"
          required
          defaultValue={todayIso().slice(0, 7)}
        />
        <TextInput
          label="Due in (days)"
          name="due_in_days"
          step={1}
          type="number"
          min={0}
          max={90}
          required
          defaultValue={7}
        />
      </div>
      <Buttons busy={busy} label="Make invoices" onClose={onClose} />
    </Modal>
  );
}
