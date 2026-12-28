"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import {
  allShopRows,
  exportOf,
  TablePager,
  usePageSize,
} from "@/components/data-table";
import { count } from "@/components/catalog-list";
import { CustomerDialog, Initials } from "@/components/customer-form";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { byPin, can, ShopShell, useShop } from "@/components/shop-shell";
import type { PriceList } from "@/lib/catalog";
import {
  showPhone,
  SOURCES,
  type CustomerPage,
  type CustomerRow,
  type Group,
} from "@/lib/customers";
import { stamp, type ExportColumn } from "@/lib/export";

const FILTER =
  "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10";
const BULK =
  "h-9 rounded-xl bg-white px-3 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40";
const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

const COLUMNS: ExportColumn<CustomerRow>[] = [
  ["Customer", (r) => r.name],
  ["Company", (r) => r.company],
  ["Phone", (r) => showPhone(r.phone)],
  ["Email", (r) => r.email],
  ["Birthday", (r) => r.birthday],
  ["Groups", (r) => r.groups.join(", ")],
  ["SMS marketing", (r) => r.sms_marketing],
  ["Email marketing", (r) => r.email_marketing],
  ["Came from", (r) => SOURCES[r.source] ?? r.source],
  ["Since", (r) => stamp(r.created_at)],
];

type Filters = {
  search: string;
  group_id: string;
  marketing: "" | "email" | "sms" | "none";
  birthday_month: string;
  sort: string;
  page: number;
};
const START: Filters = {
  search: "",
  group_id: "",
  marketing: "",
  birthday_month: "",
  sort: "name",
  page: 1,
};

function query(filters: Filters, pageSize: number): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== "") params.set(key, String(value));
  }
  params.set("page_size", String(pageSize));
  return params.toString();
}

export default function CustomersPage() {
  const shop = useShop();
  const { me, request } = shop;
  const router = useRouter();
  const feedback = useFeedback();
  const [filters, setFilters] = useState<Filters>(START);
  const [pageSize, setPageSize] = usePageSize("customers", 50);
  const [typed, setTyped] = useState("");
  const [page, setPage] = useState<CustomerPage | null>(null);
  const [groups, setGroups] = useState<Group[]>([]);
  const [priceLists, setPriceLists] = useState<PriceList[]>([]);
  const [picked, setPicked] = useState<string[]>([]);
  const [adding, setAdding] = useState(false);
  const [importing, setImporting] = useState(false);
  const canView = can(me, "customers.view");
  const canAdd = can(me, "customers.add");
  const canEdit = can(me, "customers.edit");
  // The whole list with contact details needs a password log-in.
  const canExport = canEdit && !byPin(me);
  const canDelete = can(me, "customers.delete");

  useEffect(() => {
    if (!me || !canView) return;
    request<Group[]>("GET", "customer-groups").then(({ data }) =>
      setGroups(data ?? []),
    );
    if (can(me, "products.view"))
      request<PriceList[]>("GET", "price-lists").then(({ data }) =>
        setPriceLists(data ?? []),
      );
  }, [me, canView, request]);

  const load = useCallback(async () => {
    const { data } = await request<CustomerPage>(
      "GET",
      `customers?${query(filters, pageSize)}`,
    );
    setPage(data ?? { items: [], total: 0, page: 1, page_size: pageSize });
  }, [request, filters, pageSize]);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    request<CustomerPage>("GET", `customers?${query(filters, pageSize)}`).then(
      ({ data }) => {
        if (live)
          setPage(
            data ?? { items: [], total: 0, page: 1, page_size: pageSize },
          );
      },
    );
    return () => {
      live = false;
    };
  }, [me, canView, request, filters, pageSize]);

  useEffect(() => {
    const timer = setTimeout(
      () =>
        setFilters((f) =>
          f.search === typed ? f : { ...f, search: typed, page: 1 },
        ),
      300,
    );
    return () => clearTimeout(timer);
  }, [typed]);

  function set<K extends keyof Filters>(key: K, value: Filters[K]) {
    setPicked([]);
    setFilters((f) => ({
      ...f,
      [key]: value,
      page: key === "page" ? (value as number) : 1,
    }));
  }

  async function bulk(action: string, groupId: string | null = null) {
    if (action === "delete") {
      const ok = await feedback.confirm({
        title: `Delete ${count(picked.length, "customer")}?`,
        message:
          "Their contact details, notes and message consent are deleted. This can't be undone.",
        confirmLabel: "Delete",
        danger: true,
      });
      if (!ok) return;
    }
    const { data, error } = await request<{ changed: number }>(
      "POST",
      "customers/bulk",
      { ids: picked, action, group_id: groupId },
    );
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${count(data?.changed ?? 0, "customer")} updated`);
    setPicked([]);
    await load();
    const { data: fresh } = await request<Group[]>("GET", "customer-groups");
    setGroups(fresh ?? []);
  }

  async function exportCsv() {
    const response = await fetch("/api/shop/customers/export");
    if (!response.ok) {
      feedback.toast("Couldn't export the customers.", "error");
      return;
    }
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = `customers-${new Date().toISOString().slice(0, 10)}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  const rows = page?.items ?? [];
  const allPicked = rows.length > 0 && rows.every((r) => picked.includes(r.id));
  const filtered =
    filters.search ||
    filters.group_id ||
    filters.marketing ||
    filters.birthday_month;
  const canPick = canEdit || canDelete;

  return (
    <ShopShell
      shop={shop}
      active="/customers"
      title="Customers"
      subtitle="Everyone who shops with you: contact details, groups and message consent."
      breadcrumb={["Customers", "Customer list"]}
      actions={
        canView && (
          <div className="flex flex-wrap gap-2">
            {canEdit && canAdd && (
              <button
                onClick={() => setImporting(true)}
                className="h-10 rounded-xl bg-white px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
              >
                Import
              </button>
            )}
            {canExport && (
              <button
                onClick={exportCsv}
                className="h-10 rounded-xl bg-white px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
              >
                Export for import
              </button>
            )}
            {canAdd && (
              <button
                onClick={() => setAdding(true)}
                className="inline-flex h-10 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
              >
                <Icon name="plus" className="h-4 w-4" />
                Add customer
              </button>
            )}
          </div>
        )
      }
    >
      {me && !canView ? (
        <NoAccess what="customers" />
      ) : (
        <Card flush>
          <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-6 py-4">
            <label className="relative min-w-[220px] flex-1">
              <Icon
                name="search"
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              />
              <input
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                placeholder="Search by name, phone or email"
                aria-label="Search customers"
                className={`${FILTER} w-full pl-9`}
              />
            </label>
            <select
              aria-label="Group"
              value={filters.group_id}
              onChange={(e) => set("group_id", e.target.value)}
              className={FILTER}
            >
              <option value="">All groups</option>
              {groups.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.name}
                </option>
              ))}
            </select>
            <select
              aria-label="Messages"
              value={filters.marketing}
              onChange={(e) =>
                set("marketing", e.target.value as Filters["marketing"])
              }
              className={FILTER}
            >
              <option value="">Any messages</option>
              <option value="sms">Agreed to texts</option>
              <option value="email">Agreed to email</option>
              <option value="none">No messages</option>
            </select>
            <select
              aria-label="Birthday month"
              value={filters.birthday_month}
              onChange={(e) => set("birthday_month", e.target.value)}
              className={FILTER}
            >
              <option value="">Any birthday</option>
              {MONTHS.map((m, i) => (
                <option key={m} value={String(i + 1)}>
                  Birthday in {m}
                </option>
              ))}
            </select>
            <select
              aria-label="Sort"
              value={filters.sort}
              onChange={(e) => set("sort", e.target.value)}
              className={FILTER}
            >
              <option value="name">Name A–Z</option>
              <option value="-name">Name Z–A</option>
              <option value="-created">Newest first</option>
              <option value="created">Oldest first</option>
            </select>
          </div>

          <div className="flex min-h-[52px] flex-wrap items-center justify-between gap-3 px-6 py-3">
            {picked.length > 0 ? (
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <span className="font-semibold text-navy">
                  {picked.length} selected
                </span>
                {canEdit && groups.length > 0 && (
                  <>
                    <select
                      aria-label="Add to group"
                      value=""
                      onChange={(e) =>
                        e.target.value && bulk("add_group", e.target.value)
                      }
                      className={FILTER}
                    >
                      <option value="">Add to group…</option>
                      {groups.map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.name}
                        </option>
                      ))}
                    </select>
                    <select
                      aria-label="Remove from group"
                      value=""
                      onChange={(e) =>
                        e.target.value && bulk("remove_group", e.target.value)
                      }
                      className={FILTER}
                    >
                      <option value="">Remove from group…</option>
                      {groups.map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.name}
                        </option>
                      ))}
                    </select>
                  </>
                )}
                {canDelete && (
                  <button
                    onClick={() => bulk("delete")}
                    className={`${BULK} text-rose-600`}
                  >
                    Delete
                  </button>
                )}
              </div>
            ) : (
              <p className="text-sm text-muted">
                {page ? count(page.total, "customer") : "Loading…"}
              </p>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead className="border-y border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                <tr>
                  <th className="w-10 py-3 pl-6">
                    {canPick && (
                      <input
                        type="checkbox"
                        aria-label="Select all on this page"
                        checked={allPicked}
                        onChange={(e) =>
                          setPicked(
                            e.target.checked ? rows.map((r) => r.id) : [],
                          )
                        }
                        className="h-4 w-4 accent-accent"
                      />
                    )}
                  </th>
                  <th className="px-4 py-3">Customer</th>
                  <th className="px-4 py-3">Phone</th>
                  <th className="px-4 py-3">Email</th>
                  <th className="px-4 py-3">Groups</th>
                  <th className="px-4 py-3">Messages</th>
                  <th className="px-6 py-3 text-right">Since</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!page &&
                  [0, 1, 2].map((i) => (
                    <tr key={i}>
                      <td colSpan={7} className="px-6 py-3">
                        <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  ))}
                {page && rows.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-6 py-14 text-center">
                      <p className="font-semibold text-navy">
                        {filtered ? "No customers match" : "No customers yet"}
                      </p>
                      <p className="mt-1 text-sm text-muted">
                        {filtered
                          ? "Try another search or filter."
                          : "Add one, scan an ID, import your list, or put the sign-up QR code on the counter."}
                      </p>
                    </td>
                  </tr>
                )}
                {rows.map((row) => (
                  <tr
                    key={row.id}
                    onClick={() => router.push(`/customers/${row.id}`)}
                    className="cursor-pointer hover:bg-slate-50"
                  >
                    <td
                      className="py-3 pl-6"
                      onClick={(e) => e.stopPropagation()}
                    >
                      {canPick && (
                        <input
                          type="checkbox"
                          aria-label={`Select ${row.name}`}
                          checked={picked.includes(row.id)}
                          onChange={(e) =>
                            setPicked((list) =>
                              e.target.checked
                                ? [...list, row.id]
                                : list.filter((id) => id !== row.id),
                            )
                          }
                          className="h-4 w-4 accent-accent"
                        />
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <Initials name={row.name} />
                        <div className="min-w-0">
                          <p className="truncate font-semibold text-navy">
                            {row.name}
                          </p>
                          <p className="text-xs text-muted">
                            {row.company ?? SOURCES[row.source] ?? ""}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3 tabular-nums">
                      {showPhone(row.phone) || "—"}
                    </td>
                    <td className="max-w-[220px] truncate px-4 py-3 text-muted">
                      {row.email ?? "—"}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        {row.groups.map((g) => (
                          <span
                            key={g}
                            className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-navy"
                          >
                            {g}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex gap-1">
                        {row.sms_marketing && (
                          <span className="rounded-full bg-teal/10 px-2 py-0.5 text-xs font-semibold text-teal">
                            SMS
                          </span>
                        )}
                        {row.email_marketing && (
                          <span className="rounded-full bg-accent/10 px-2 py-0.5 text-xs font-semibold text-accent">
                            Email
                          </span>
                        )}
                        {!row.sms_marketing && !row.email_marketing && (
                          <span className="text-xs text-muted">—</span>
                        )}
                      </div>
                    </td>
                    <td className="px-6 py-3 text-right text-muted">
                      {new Date(row.created_at).toLocaleDateString("en-US", {
                        month: "short",
                        day: "numeric",
                        year: "numeric",
                      })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {page && (
            <TablePager
              page={filters.page}
              pageSize={pageSize}
              total={page.total}
              onPage={(next) => set("page", next)}
              onPageSize={setPageSize}
              exportAs={
                canExport
                  ? exportOf("customers", COLUMNS, () =>
                      allShopRows<CustomerRow>(
                        request,
                        `customers?${query(filters, pageSize)}`,
                      ),
                    )
                  : null
              }
            />
          )}
        </Card>
      )}

      {adding && (
        <CustomerDialog
          shop={shop}
          customer={null}
          groups={groups}
          priceLists={priceLists}
          onClose={() => setAdding(false)}
          onSaved={async (c) => {
            setAdding(false);
            feedback.toast(`${c.name} added`);
            await load();
          }}
        />
      )}
      {importing && (
        <ImportDialog
          onClose={() => setImporting(false)}
          onDone={load}
          send={(csv) =>
            request<ImportResult>("POST", "customers/import", { csv })
          }
        />
      )}
    </ShopShell>
  );
}

type ImportResult = {
  created: number;
  updated: number;
  skipped: number;
  errors: string[];
};

const TEMPLATE =
  "First Name,Last Name,Phone Number,Email Address,Birthday,Company Name,Street Address 1,City,State,Postal Code,Groups,Email Subscription,SMS Subscription,Tax Exempt,Note\n" +
  "Ana,Lopez,(512) 555-0188,ana@example.com,1995-04-25,,1200 Congress Ave,Austin,TX,78701,VIP,yes,yes,no,Likes mango\n" +
  "Ben,Ray,(737) 555-0101,,1990-01-02,Ray Vape LLC,,,,,Wholesale,,no,yes,\n";

function ImportDialog({
  onClose,
  onDone,
  send,
}: {
  onClose: () => void;
  onDone: () => Promise<void>;
  send: (
    csv: string,
  ) => Promise<{ data: ImportResult | null; error: string | null }>;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  function template() {
    const url = URL.createObjectURL(new Blob([TEMPLATE], { type: "text/csv" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "opalpos-customers-template.csv";
    link.click();
    URL.revokeObjectURL(url);
  }

  async function start() {
    if (!file) return;
    if (file.size > 4_500_000) {
      setError("The file is too big. Split it into files under 4.5 MB.");
      return;
    }
    setBusy(true);
    setError(null);
    const { data, error: problem } = await send(await file.text());
    setBusy(false);
    if (problem) {
      setError(problem);
      return;
    }
    setResult(data);
    await onDone();
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <div className="dialog-in relative max-h-[90vh] w-full max-w-lg space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl">
        <h2 className="text-lg font-bold text-navy">Import customers</h2>
        {result ? (
          <>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-teal/10 p-4">
                <p className="text-2xl font-bold text-navy">{result.created}</p>
                <p className="text-xs text-muted">new customers</p>
              </div>
              <div className="rounded-xl bg-accent/10 p-4">
                <p className="text-2xl font-bold text-navy">{result.updated}</p>
                <p className="text-xs text-muted">updated</p>
              </div>
            </div>
            {result.errors.length > 0 && (
              <div className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">
                <p className="font-semibold">
                  {count(result.skipped, "row")} skipped
                </p>
                <ul className="mt-1 list-disc space-y-0.5 pl-5">
                  {result.errors.map((e) => (
                    <li key={e}>{e}</li>
                  ))}
                </ul>
              </div>
            )}
            <div className="flex justify-end">
              <button
                onClick={onClose}
                className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white"
              >
                Done
              </button>
            </div>
          </>
        ) : (
          <>
            <p className="text-sm text-muted">
              A CSV file from Square, Clover, Excel or Google Sheets. A known
              phone number or email updates that customer; everyone else is
              added. Up to 5,000 rows.
            </p>
            <button
              onClick={template}
              className="text-sm font-semibold text-accent hover:underline"
            >
              Download the template
            </button>
            <p className="rounded-xl bg-amber-50 px-4 py-3 text-xs text-amber-800">
              Only mark &quot;SMS Subscription&quot; or &quot;Email
              Subscription&quot; yes for people who agreed to get messages from
              you.
            </p>
            {error && (
              <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
                {error}
              </p>
            )}
            <input
              type="file"
              accept=".csv,text/csv"
              aria-label="CSV file"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full text-sm text-navy file:mr-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-semibold"
            />
            <div className="flex justify-end gap-2">
              <button
                onClick={onClose}
                className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                onClick={start}
                disabled={!file || busy}
                className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white shadow-lg shadow-accent/30 disabled:opacity-50"
              >
                {busy ? "Importing…" : "Import"}
              </button>
            </div>
          </>
        )}
      </div>
    </div>,
    document.body,
  );
}
