"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import {
  exportOf,
  SearchBox,
  SortSelect,
  TablePager,
  useServerList,
} from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";
import { Thumb } from "@/components/item-bits";
import {
  priceRange,
  type LibraryFilters,
  LIBRARY_EXPORT,
  type LibraryRow,
} from "@/lib/library";
import { readAsCsv } from "@/lib/spreadsheet";

import { AdminShell, canManageShops, sendAdmin, useAdmin } from "../admin-kit";
import { LibraryEditor } from "./editor";
import { type ExportColumn } from "@/lib/export";

const SELECT =
  "h-10 max-w-[11rem] rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none focus:border-accent";

const TEMPLATE =
  "Item name,Option 1 name,Option 1 value,SKU,Barcode,Price,Category,Brand,Unit,E-liquid ml,Age restricted,Track stock,Description\n" +
  "Sample disposable 5000,Flavor,Mango,,,19.99,Disposables,Sample brand,Each,10,yes,yes,\n" +
  "Sample disposable 5000,Flavor,Mint,,,19.99,Disposables,Sample brand,Each,10,yes,yes,\n" +
  "Sample rolling papers 1 1/4,,,,,2.49,Rolling papers,Sample brand,Each,,yes,yes,\n";

type ImportResult = { created: number; updated: number; errors: string[] };

const LIBRARY_EXPORT_ADMIN: ExportColumn<LibraryRow>[] = [
  ...LIBRARY_EXPORT,
  ["Shown to shops", (r) => r.is_active],
  ["Shops", (r) => r.shops],
];

export default function LibraryPage() {
  const { admin, getJson, logout } = useAdmin();
  const feedback = useFeedback();
  const [version, setVersion] = useState(0);
  const [facets, setFacets] = useState<LibraryFilters | null>(null);
  const [category, setCategory] = useState("");
  const [brand, setBrand] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [importing, setImporting] = useState(false);
  // "new", a product id, or closed.
  const [editing, setEditing] = useState<string | null>(null);
  const list = useServerList<LibraryRow>(getJson, "library", {
    pageSize: 50,
    defaultSort: "name",
    filters: { category, brand },
    version,
  });
  const canEdit = canManageShops(admin);
  const rows = list.data?.items ?? [];
  const allPicked = rows.length > 0 && rows.every((r) => picked.includes(r.id));

  useEffect(() => {
    let live = true;
    getJson<LibraryFilters>("library/filters").then(
      (f) => live && setFacets(f),
    );
    return () => {
      live = false;
    };
  }, [getJson, version]);

  async function remove() {
    const ok = await feedback.confirm({
      title: `Delete ${picked.length} product(s) from the library?`,
      message: "Shops that already added them keep their own copies.",
      confirmLabel: "Delete",
      danger: true,
    });
    if (!ok) return;
    const { error } = await sendAdmin("POST", "library/delete", {
      ids: picked,
    });
    if (error) return feedback.toast(error, "error");
    feedback.toast("Deleted from the library");
    setPicked([]);
    setVersion((v) => v + 1);
  }

  return (
    <AdminShell
      admin={admin}
      onLogout={logout}
      active="/admin/library"
      title="Product library"
      subtitle="Ready-made smoke & vape products. Shops pick what they sell and set their own price and stock."
      breadcrumb={["Admin", "Platform", "Product library"]}
      actions={
        canEdit && (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setImporting(true)}
              className="h-10 rounded-xl bg-white px-4 text-sm font-semibold text-navy hover:bg-slate-50"
            >
              Import file
            </button>
            <button
              type="button"
              onClick={() => setEditing("new")}
              className="inline-flex h-10 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
            >
              <Icon name="plus" className="h-4 w-4" />
              Add product
            </button>
          </div>
        )
      }
    >
      <Card flush>
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-6 py-4">
          <SearchBox
            value={list.search}
            onChange={list.setSearch}
            placeholder="Search name, brand or barcode"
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
          <SortSelect
            value={list.sort}
            onChange={list.setSort}
            options={[
              ["name", "Name A–Z"],
              ["category", "Category"],
              ["brand", "Brand"],
              ["-created", "Newest"],
            ]}
          />
        </div>
        {picked.length > 0 && (
          <div className="flex items-center gap-4 border-b border-slate-100 bg-accent/5 px-6 py-3 text-sm">
            <span className="font-semibold text-navy">
              {picked.length} selected
            </span>
            <button
              type="button"
              onClick={remove}
              className="font-semibold text-rose-600 hover:underline"
            >
              Delete
            </button>
          </div>
        )}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
              <tr>
                <th className="w-10 py-3 pl-6">
                  {canEdit && (
                    <input
                      type="checkbox"
                      aria-label="Select all on this page"
                      checked={allPicked}
                      onChange={(e) =>
                        setPicked(e.target.checked ? rows.map((r) => r.id) : [])
                      }
                      className="h-4 w-4 accent-[#3056d3]"
                    />
                  )}
                </th>
                <th className="px-4 py-3">Product</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3 text-right">Suggested price</th>
                <th className="px-6 py-3 text-right">Shops</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {!list.data && (
                <tr>
                  <td colSpan={5} className="px-6 py-3">
                    <div className="h-10 animate-pulse rounded-lg bg-slate-100" />
                  </td>
                </tr>
              )}
              {list.data && rows.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-6 py-14 text-center">
                    <p className="font-semibold text-navy">
                      {facets?.total ? "No products match" : "No products yet"}
                    </p>
                    <p className="mt-1 text-muted">
                      {facets?.total
                        ? "Try another search or filter."
                        : "Import an Excel or CSV file to fill the library. A shop's product export works too."}
                    </p>
                  </td>
                </tr>
              )}
              {rows.map((row) => (
                <tr
                  key={row.id}
                  onClick={() => canEdit && setEditing(row.id)}
                  className={`${canEdit ? "cursor-pointer" : ""} hover:bg-slate-50 ${row.is_active ? "" : "opacity-60"}`}
                >
                  <td
                    className="py-3 pl-6"
                    onClick={(e) => e.stopPropagation()}
                  >
                    {canEdit && (
                      <input
                        type="checkbox"
                        aria-label={`Select ${row.name}`}
                        checked={picked.includes(row.id)}
                        onChange={(e) =>
                          setPicked((ids) =>
                            e.target.checked
                              ? [...ids, row.id]
                              : ids.filter((id) => id !== row.id),
                          )
                        }
                        className="h-4 w-4 accent-[#3056d3]"
                      />
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-3">
                      <Thumb src={row.thumbnail} name={row.name} />
                      <div className="min-w-0">
                        <p className="font-semibold text-navy">
                          {row.name}
                          {!row.is_active && (
                            <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-muted">
                              Hidden
                            </span>
                          )}
                        </p>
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
                  <td className="px-4 py-3 text-right font-semibold text-navy">
                    {priceRange(row) || "–"}
                  </td>
                  <td className="px-6 py-3 text-right text-muted">
                    {row.shops}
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
            onPageSize={list.setPageSize}
            total={list.data.total}
            onPage={list.setPage}
            exportAs={exportOf(
              "product-library",
              LIBRARY_EXPORT_ADMIN,
              list.all,
            )}
          />
        )}
      </Card>
      {importing && (
        <ImportFile
          onClose={() => setImporting(false)}
          onDone={() => setVersion((v) => v + 1)}
        />
      )}
      {editing && (
        <LibraryEditor
          productId={editing === "new" ? null : editing}
          facets={facets}
          getJson={getJson}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            setVersion((v) => v + 1);
          }}
        />
      )}
    </AdminShell>
  );
}

function ImportFile({
  onClose,
  onDone,
}: {
  onClose: () => void;
  onDone: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);

  function template() {
    const url = URL.createObjectURL(
      new Blob(["\ufeff", TEMPLATE], { type: "text/csv" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "opalpos-library-template.csv";
    link.click();
    URL.revokeObjectURL(url);
  }

  async function start() {
    if (!file) return;
    if (file.size > 4_500_000) {
      return setError("The file is too big. Split it into files under 4.5 MB.");
    }
    setBusy(true);
    setError(null);
    try {
      const { data, error: problem } = await sendAdmin<ImportResult>(
        "POST",
        "library/import",
        { csv: await readAsCsv(file) },
      );
      if (!data) return setError(problem ?? "Could not import the file.");
      setResult(data);
      onDone();
    } catch (problem) {
      setError(
        problem instanceof Error ? problem.message : "Could not read the file.",
      );
    } finally {
      setBusy(false);
    }
  }

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Import into the library"
    >
      <div
        className="absolute inset-0 bg-navy/40 backdrop-blur-sm"
        onClick={onClose}
      />
      <div className="dialog-in relative max-h-[90vh] w-full max-w-lg space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl">
        <h2 className="text-lg font-bold text-navy">Import into the library</h2>
        {result ? (
          <p className="text-sm text-navy">
            <b>{result.created}</b> new, <b>{result.updated}</b> updated.
          </p>
        ) : (
          <>
            <p className="text-sm text-muted">
              An Excel or CSV file with one row per variant. Rows with the same
              item name become one product. A name already in the library is
              updated. Stock and cost are not kept.{" "}
              <button
                type="button"
                onClick={template}
                className="font-semibold text-accent hover:underline"
              >
                Download the template
              </button>
            </p>
            <label className="block cursor-pointer rounded-xl border-2 border-dashed border-slate-200 p-5 text-center hover:border-accent">
              <input
                type="file"
                accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                className="sr-only"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
              <span className="text-sm font-semibold text-navy">
                {file ? file.name : "Choose an Excel or CSV file"}
              </span>
              <span className="mt-1 block text-xs text-muted">
                Up to 5,000 rows at a time
              </span>
            </label>
          </>
        )}
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        {result && result.errors.length > 0 && (
          <div className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">
            <p className="font-semibold">Skipped</p>
            <ul className="mt-1 list-disc space-y-0.5 pl-5">
              {result.errors.map((e) => (
                <li key={e}>{e}</li>
              ))}
            </ul>
          </div>
        )}
        <div className="flex justify-end gap-3">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            {result ? "Done" : "Cancel"}
          </button>
          {!result && (
            <button
              type="button"
              onClick={start}
              disabled={!file || busy}
              className="h-10 rounded-xl bg-accent px-5 text-sm font-semibold text-white hover:bg-accent/90 disabled:opacity-50"
            >
              {busy ? "Importing…" : "Import"}
            </button>
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}
