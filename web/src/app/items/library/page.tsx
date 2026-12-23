"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { Card } from "@/components/app-shell";
import {
  exportOf,
  SearchBox,
  TablePager,
  useServerList,
} from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { Thumb } from "@/components/item-bits";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import {
  LIBRARY_EXPORT,
  priceRange,
  type LibraryFilters,
  type LibraryRow,
} from "@/lib/library";

const SELECT =
  "h-10 max-w-[11rem] rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent";
/** The most one "Add" may send. */
const MOST = 200;

/** Ready-made products from OpalPOS: tick what the shop sells, fix the price, add. */
export default function LibraryPage() {
  const shop = useShop();
  const { me, request } = shop;
  const canAdd = can(me, "products.add");
  return (
    <ShopShell
      shop={shop}
      active="/items/library"
      title="Product library"
      subtitle="Ready-made smoke & vape products. Pick what you sell, set your price, and add your stock later."
      breadcrumb={["Products", "Product library"]}
    >
      {me && !canAdd ? (
        <NoAccess what="the product library" />
      ) : (
        me && <Picker request={request} />
      )}
    </ShopShell>
  );
}

function Picker({
  request,
}: {
  request: ReturnType<typeof useShop>["request"];
}) {
  const feedback = useFeedback();
  const [version, setVersion] = useState(0);
  const [facets, setFacets] = useState<LibraryFilters | null>(null);
  const [category, setCategory] = useState("");
  const [brand, setBrand] = useState("");
  const [hide, setHide] = useState(true);
  // Picked products stay picked across pages and searches.
  const [picked, setPicked] = useState<Record<string, LibraryRow>>({});
  const [prices, setPrices] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [problems, setProblems] = useState<string[]>([]);
  const getJson = useCallback(
    async <T,>(path: string) => (await request<T>("GET", path)).data,
    [request],
  );
  const list = useServerList<LibraryRow>(getJson, "library", {
    pageSize: 50,
    defaultSort: "name",
    filters: { category, brand, hide_added: String(hide) },
    version,
  });
  const rows = list.data?.items ?? [];
  const free = rows.filter((r) => !r.added);
  const chosen = Object.values(picked);
  const unpriced = chosen.filter(
    (r) => r.price_min === null && !prices[r.id]?.trim(),
  );

  useEffect(() => {
    let live = true;
    getJson<LibraryFilters>("library/filters").then(
      (f) => live && setFacets(f),
    );
    return () => {
      live = false;
    };
  }, [getJson]);

  function pick(some: LibraryRow[], on: boolean) {
    setPicked((now) => {
      const next = { ...now };
      for (const row of some) {
        if (on) next[row.id] = row;
        else delete next[row.id];
      }
      return next;
    });
  }

  async function add() {
    if (chosen.length > MOST) {
      feedback.toast(`Add up to ${MOST} products at a time.`, "error");
      return;
    }
    if (unpriced.length > 0) {
      feedback.toast(`Type a price for ${unpriced[0].name}.`, "error");
      return;
    }
    setBusy(true);
    const { data, error } = await request<{ added: number; errors: string[] }>(
      "POST",
      "library/add",
      {
        items: chosen.map((r) => ({
          id: r.id,
          price: prices[r.id]?.trim() || null,
        })),
      },
    );
    setBusy(false);
    if (!data) {
      feedback.toast(error ?? "Could not add the products.", "error");
      return;
    }
    feedback.toast(
      `${data.added} product${data.added === 1 ? "" : "s"} added to your shop`,
    );
    setProblems(data.errors);
    setPicked({});
    setPrices({});
    setVersion((v) => v + 1);
  }

  return (
    <>
      {problems.length > 0 && (
        <div className="mb-4 rounded-2xl bg-rose-50 p-4 text-sm text-rose-700">
          <p className="font-semibold">Not added</p>
          <ul className="mt-1 list-disc pl-5">
            {problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </div>
      )}
      <Card flush>
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-6 py-4">
          <SearchBox
            value={list.search}
            onChange={list.setSearch}
            placeholder="Search name or brand, or scan a barcode"
            className="min-w-[220px] flex-1"
          />
          <select
            aria-label="Category"
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              list.setPage(1);
            }}
            className={SELECT}
          >
            <option value="">All categories</option>
            {facets?.categories.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
          <select
            aria-label="Brand"
            value={brand}
            onChange={(e) => {
              setBrand(e.target.value);
              list.setPage(1);
            }}
            className={SELECT}
          >
            <option value="">All brands</option>
            {facets?.brands.map((b) => (
              <option key={b}>{b}</option>
            ))}
          </select>
          <label className="flex items-center gap-2 px-2 text-sm text-navy">
            <input
              type="checkbox"
              checked={hide}
              onChange={(e) => {
                setHide(e.target.checked);
                list.setPage(1);
              }}
              className="h-4 w-4 accent-accent"
            />
            Hide what I have
          </label>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[680px] text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
              <tr>
                <th className="w-10 py-3 pl-6">
                  <input
                    type="checkbox"
                    aria-label="Select all on this page"
                    checked={free.length > 0 && free.every((r) => picked[r.id])}
                    onChange={(e) => pick(free, e.target.checked)}
                    className="h-4 w-4 accent-accent"
                  />
                </th>
                <th className="px-4 py-3">Product</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-6 py-3 text-right">Your price</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {!list.data && (
                <tr>
                  <td colSpan={4} className="px-6 py-3">
                    <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                  </td>
                </tr>
              )}
              {list.data && rows.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-6 py-14 text-center">
                    <p className="font-semibold text-navy">
                      {facets?.total
                        ? "Nothing to add here"
                        : "The library is being filled"}
                    </p>
                    <p className="mt-1 text-muted">
                      {facets?.total
                        ? "Try another search, or show what you already have."
                        : "Ready-made products will show here soon."}{" "}
                      <Link
                        href="/items/new"
                        className="font-semibold text-accent hover:underline"
                      >
                        Add a product yourself
                      </Link>
                    </p>
                  </td>
                </tr>
              )}
              {rows.map((row) => (
                <tr
                  key={row.id}
                  onClick={() => !row.added && pick([row], !picked[row.id])}
                  className={
                    row.added
                      ? "opacity-60"
                      : `cursor-pointer ${picked[row.id] ? "bg-accent/5" : "hover:bg-slate-50"}`
                  }
                >
                  <td className="py-3 pl-6">
                    <input
                      type="checkbox"
                      aria-label={`Select ${row.name}`}
                      disabled={row.added}
                      checked={Boolean(picked[row.id])}
                      onClick={(e) => e.stopPropagation()}
                      onChange={(e) => pick([row], e.target.checked)}
                      className="h-4 w-4 accent-accent"
                    />
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-3">
                      <Thumb src={row.thumbnail} name={row.name} />
                      <div className="min-w-0">
                        <p className="font-semibold text-navy">{row.name}</p>
                        <p className="max-w-md truncate text-xs text-muted">
                          {[
                            row.brand,
                            row.variants > 1 && `${row.variants} variants`,
                            row.detail,
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </p>
                      </div>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-muted">
                    {row.category ?? "–"}
                  </td>
                  <td className="px-6 py-3 text-right">
                    {row.added ? (
                      <span className="rounded-full bg-teal/10 px-2.5 py-1 text-xs font-semibold text-teal">
                        In your shop
                      </span>
                    ) : (
                      <label
                        className="inline-flex items-center gap-1 text-muted"
                        onClick={(e) => e.stopPropagation()}
                      >
                        $
                        <input
                          aria-label={`Price of ${row.name}`}
                          inputMode="decimal"
                          value={prices[row.id] ?? ""}
                          placeholder={
                            priceRange(row).replaceAll("$", "") || "Price"
                          }
                          onChange={(e) => {
                            setPrices({ ...prices, [row.id]: e.target.value });
                            if (e.target.value) pick([row], true);
                          }}
                          className="h-9 w-32 rounded-lg border border-slate-200 px-2 text-right text-sm text-navy outline-none focus:border-accent"
                        />
                      </label>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {list.data && (
          <TablePager
            page={list.page}
            pageSize={list.pageSize}
            total={list.data.total}
            onPage={list.setPage}
            onPageSize={list.setPageSize}
            exportAs={exportOf("product-library", LIBRARY_EXPORT, list.all)}
          />
        )}
      </Card>
      {chosen.length > 0 && (
        <div className="sticky bottom-4 z-20 mx-auto mt-4 flex max-w-2xl flex-wrap items-center gap-3 theme-dark rounded-2xl bg-raised px-5 py-3 text-sm ring-1 ring-slate-200 shadow-2xl">
          <p className="min-w-0 flex-1">
            <b>{chosen.length} selected.</b>{" "}
            <span className="text-muted">
              {unpriced.length > 0
                ? `${unpriced.length} still need a price.`
                : "An empty price uses the suggested one."}
            </span>
          </p>
          <button
            type="button"
            onClick={() => setPicked({})}
            className="px-2 font-semibold text-muted hover:text-navy"
          >
            Clear
          </button>
          <button
            type="button"
            onClick={add}
            disabled={busy}
            className="h-10 rounded-xl bg-accent px-5 font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
          >
            {busy ? "Adding…" : "Add to my shop"}
          </button>
        </div>
      )}
    </>
  );
}
