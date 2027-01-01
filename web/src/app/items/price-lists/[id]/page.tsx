"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import {
  Suspense,
  useCallback,
  useEffect,
  useState,
  type KeyboardEvent,
} from "react";

import { Card } from "@/components/app-shell";
import { SearchBox, TablePager, usePageSize } from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { NoAccess } from "@/components/no-access";
import { SetPrices } from "@/components/set-prices";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { money, type Category, type Page, type PriceList } from "@/lib/catalog";

type GroupPrice = {
  variant_id: string;
  product_id: string;
  product_name: string;
  variant_name: string;
  sku: string | null;
  normal: string;
  price: string | null;
};

const SHOW = {
  all: "All items",
  set: "Has a price here",
  missing: "No price here",
} as const;

const AMOUNT = /^\d{0,7}(\.\d{0,2})?$/;

const typedOf = (row: GroupPrice) =>
  row.price === null ? "" : Number(row.price).toFixed(2);

export default function GroupPricesPage() {
  return (
    <Suspense>
      <GroupPrices />
    </Suspense>
  );
}

/** The prices of one selling price group, typed next to the normal ones. */
function GroupPrices() {
  const { id } = useParams<{ id: string }>();
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const [group, setGroup] = useState<PriceList | null>(null);
  const [missing, setMissing] = useState(false);
  const [categories, setCategories] = useState<Category[]>([]);
  const [data, setData] = useState<Page<GroupPrice> | null>(null);
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [show, setShow] = useState<keyof typeof SHOW>("all");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = usePageSize("group-prices", 50);
  const [version, setVersion] = useState(0);
  /** Typed but not saved, also from other pages of the list: variant id -> text. */
  const [changes, setChanges] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const canView = can(me, "products.view");
  const canEdit = can(me, "products.edit");
  const waiting = Object.keys(changes).length;
  const reload = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    request<PriceList[]>("GET", "price-lists").then(({ data: all }) => {
      if (!live || !all) return;
      const found = all.find((g) => g.id === id) ?? null;
      setGroup(found);
      setMissing(!found);
    });
    return () => {
      live = false;
    };
  }, [me, canView, request, id, version]);

  useEffect(() => {
    if (!me || !canView) return;
    request<Category[]>("GET", "categories").then(({ data: all }) =>
      setCategories(all ?? []),
    );
  }, [me, canView, request]);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(typed.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [typed]);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    const params = new URLSearchParams({
      show,
      page: String(page),
      page_size: String(pageSize),
    });
    if (search) params.set("search", search);
    if (category) params.set("category_id", category);
    request<Page<GroupPrice>>("GET", `price-lists/${id}/prices?${params}`).then(
      ({ data: found }) => {
        if (live)
          setData(
            found ?? { items: [], total: 0, page: 1, page_size: pageSize },
          );
      },
    );
    return () => {
      live = false;
    };
  }, [
    me,
    canView,
    request,
    id,
    show,
    page,
    pageSize,
    search,
    category,
    version,
  ]);

  // Ask before leaving with unsaved prices.
  useEffect(() => {
    if (!waiting) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [waiting]);

  function type(row: GroupPrice, value: string) {
    if (!AMOUNT.test(value)) return;
    setChanges((current) => {
      const next = { ...current, [row.variant_id]: value };
      // Back to what is saved: nothing to save.
      const same =
        value.trim() === ""
          ? row.price === null
          : row.price !== null && Number(value) === Number(row.price);
      if (same) delete next[row.variant_id];
      return next;
    });
  }

  /** Enter and the arrows go to the next price, as in a spreadsheet. */
  function onKey(event: KeyboardEvent<HTMLInputElement>) {
    const step =
      event.key === "Enter" || event.key === "ArrowDown"
        ? 1
        : event.key === "ArrowUp"
          ? -1
          : 0;
    if (!step) return;
    event.preventDefault();
    const all = [
      ...document.querySelectorAll<HTMLInputElement>("[data-group-price]"),
    ];
    const next = all[all.indexOf(event.currentTarget) + step];
    next?.focus();
    next?.select();
  }

  async function save() {
    const entries = Object.entries(changes);
    if (entries.some(([, v]) => v.trim() !== "" && !(Number(v) > 0))) {
      feedback.toast(
        "A price must be above $0. Empty it to use the normal price.",
        "error",
      );
      return;
    }
    setBusy(true);
    // The API takes 1,000 at a time.
    for (let i = 0; i < entries.length; i += 1000) {
      const part = entries.slice(i, i + 1000);
      const { error } = await request("PUT", `price-lists/${id}/prices`, {
        prices: part.map(([variant_id, v]) => ({
          variant_id,
          price: v.trim() === "" ? null : Number(v).toFixed(2),
        })),
      });
      if (error) {
        setBusy(false);
        feedback.toast(error, "error");
        return;
      }
    }
    setBusy(false);
    // Shown at once; the list itself is read again after.
    setData(
      (current) =>
        current && {
          ...current,
          items: current.items.map((r) =>
            r.variant_id in changes
              ? {
                  ...r,
                  price:
                    changes[r.variant_id].trim() === ""
                      ? null
                      : changes[r.variant_id],
                }
              : r,
          ),
        },
    );
    setChanges({});
    feedback.toast(
      `${entries.length} ${entries.length === 1 ? "price" : "prices"} saved`,
    );
    reload();
  }

  const rows = data?.items ?? [];

  return (
    <ShopShell
      shop={shop}
      active="/items/price-lists"
      title={group?.name ?? "Selling price group"}
      subtitle={
        group
          ? group.locations.length
            ? `Used at ${group.locations.join(", ")}. Leave a price empty to sell at the normal one.`
            : "Leave a price empty to sell at the normal one."
          : "What each item sells at in this group."
      }
      breadcrumb={["Products", "Selling price groups", group?.name ?? "Prices"]}
      actions={
        <div className="flex flex-wrap gap-2">
          <Link
            href="/items/price-lists"
            className="inline-flex h-10 items-center rounded-xl bg-white px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            All groups
          </Link>
          {canEdit && group && (
            <SetPrices
              list={group}
              onDone={reload}
              className="h-10 rounded-xl px-4 text-sm"
            />
          )}
        </div>
      }
    >
      {me && !canView ? (
        <NoAccess what="selling price groups" />
      ) : missing ? (
        <Card title="This group doesn't exist anymore">
          <Link
            href="/items/price-lists"
            className="text-sm font-semibold text-accent hover:underline"
          >
            See all selling price groups
          </Link>
        </Card>
      ) : (
        <Card flush>
          <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-6 py-4">
            <SearchBox
              value={typed}
              onChange={setTyped}
              placeholder="Search by name, SKU or barcode"
              className="min-w-[220px] flex-1"
            />
            <select
              aria-label="Category"
              value={category}
              onChange={(e) => {
                setCategory(e.target.value);
                setPage(1);
              }}
              className="h-10 max-w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent sm:max-w-56"
            >
              <option value="">All categories</option>
              {categories
                .filter((c) => !c.parent_id)
                .flatMap((c) => [
                  c,
                  ...categories.filter((s) => s.parent_id === c.id),
                ])
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.parent_id ? `   ${c.name}` : c.name}
                  </option>
                ))}
            </select>
            <select
              aria-label="Prices"
              value={show}
              onChange={(e) => {
                setShow(e.target.value as keyof typeof SHOW);
                setPage(1);
              }}
              className="h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent"
            >
              {Object.entries(SHOW).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                <tr>
                  <th className="py-3 pl-4 pr-2 sm:pl-6">Item</th>
                  <th className="px-2 py-3 text-right">Normal price</th>
                  <th className="w-32 px-2 py-3 text-right">Price here</th>
                  <th className="hidden w-28 py-3 pl-2 pr-6 text-right sm:table-cell">
                    Difference
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!data &&
                  [0, 1, 2].map((i) => (
                    <tr key={i}>
                      <td colSpan={4} className="px-6 py-3">
                        <div className="h-9 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  ))}
                {data && rows.length === 0 && (
                  <tr>
                    <td
                      colSpan={4}
                      className="px-6 py-12 text-center text-sm text-muted"
                    >
                      {search || category || show !== "all"
                        ? "No items match."
                        : "No items on sale yet. Archived items don't show here."}
                    </td>
                  </tr>
                )}
                {rows.map((row) => {
                  const value = changes[row.variant_id] ?? typedOf(row);
                  const normal = Number(row.normal);
                  const off =
                    value.trim() && normal > 0
                      ? (Number(value) / normal - 1) * 100
                      : null;
                  return (
                    <tr key={row.variant_id}>
                      <td className="py-2 pl-4 pr-2 sm:pl-6">
                        <p className="font-semibold text-navy">
                          {row.product_name}
                        </p>
                        {(row.variant_name || row.sku) && (
                          <p className="text-xs text-muted">
                            {[row.variant_name, row.sku && `SKU ${row.sku}`]
                              .filter(Boolean)
                              .join(" · ")}
                          </p>
                        )}
                      </td>
                      <td className="px-2 py-2 text-right tabular-nums text-muted">
                        {money(row.normal)}
                      </td>
                      <td className="px-2 py-2 text-right">
                        {canEdit ? (
                          <span className="relative inline-block w-28">
                            <span className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted">
                              $
                            </span>
                            <input
                              data-group-price
                              inputMode="decimal"
                              aria-label={`Price of ${row.product_name} ${row.variant_name}`}
                              value={value}
                              placeholder={normal.toFixed(2)}
                              onChange={(e) => type(row, e.target.value)}
                              onKeyDown={onKey}
                              className={`h-9 w-full rounded-lg border bg-white pl-6 pr-2 text-right text-sm tabular-nums text-navy outline-none placeholder:text-slate-400 focus:border-accent focus:ring-2 focus:ring-accent/10 ${
                                row.variant_id in changes
                                  ? "border-accent"
                                  : "border-slate-200"
                              }`}
                            />
                          </span>
                        ) : (
                          <span className="tabular-nums">
                            {row.price === null ? "Normal" : money(row.price)}
                          </span>
                        )}
                      </td>
                      <td className="hidden py-2 pl-2 pr-6 text-right tabular-nums text-muted sm:table-cell">
                        {off === null
                          ? "—"
                          : `${off > 0 ? "+" : ""}${Number(off.toFixed(1))}%`}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {data && (
            <TablePager
              page={page}
              pageSize={pageSize}
              total={data.total}
              onPage={setPage}
              onPageSize={(size) => {
                setPageSize(size);
                setPage(1);
              }}
              exportAs={null}
            />
          )}
        </Card>
      )}
      {waiting > 0 && (
        <div className="fade-in sticky bottom-4 z-10 mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-white px-5 py-3 shadow-2xl ring-1 ring-slate-200">
          <p className="text-sm font-semibold text-navy">
            {waiting} unsaved {waiting === 1 ? "price" : "prices"}
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => setChanges({})}
              className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
            >
              Undo
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={save}
              className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-60"
            >
              {busy ? "Saving…" : "Save prices"}
            </button>
          </div>
        </div>
      )}
    </ShopShell>
  );
}
