"use client";

import {
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactNode,
  type ThHTMLAttributes,
} from "react";

import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";
import {
  printTable,
  saveTable,
  type ExportColumn,
  type ExportFormat,
} from "@/lib/export";

/**
 * Pieces every list table uses, so they all look and work the same: a header you click to sort
 * (A to Z, then Z to A), a search box and a numbered pager. Searching, sorting and paging happen on
 * the server; these only hold the choice and send it.
 */

/** "name" sorts low to high, "-name" high to low. */
export type Sort = string;

/** Click on a column: first its natural order, then the other way. */
export function nextSort(
  current: Sort,
  field: string,
  firstDescending = false,
): Sort {
  if (current === field) return `-${field}`;
  if (current === `-${field}`) return field;
  return firstDescending ? `-${field}` : field;
}

export function SortTh({
  label,
  field,
  sort,
  onSort,
  firstDescending = false,
  align = "left",
  className = "",
  ...props
}: {
  label: ReactNode;
  field: string;
  sort: Sort;
  onSort: (sort: Sort) => void;
  /** Dates and amounts usually start newest / biggest first. */
  firstDescending?: boolean;
  align?: "left" | "right" | "center";
  className?: string;
} & Omit<ThHTMLAttributes<HTMLTableCellElement>, "onClick">) {
  const active = sort === field || sort === `-${field}`;
  const descending = sort === `-${field}`;
  return (
    <th
      {...props}
      className={className}
      aria-sort={active ? (descending ? "descending" : "ascending") : "none"}
    >
      <button
        type="button"
        onClick={() => onSort(nextSort(sort, field, firstDescending))}
        className={`group inline-flex items-center gap-1 uppercase tracking-[inherit] transition hover:text-navy ${
          active ? "text-navy" : ""
        } ${align === "right" ? "flex-row-reverse" : ""}`}
      >
        {label}
        <span
          className={`flex flex-col leading-none ${active ? "" : "opacity-30 group-hover:opacity-70"}`}
          aria-hidden="true"
        >
          <svg
            viewBox="0 0 10 6"
            className={`h-1.5 w-2.5 ${active && !descending ? "text-accent" : ""}`}
          >
            <path d="M5 0 10 6H0z" fill="currentColor" />
          </svg>
          <svg
            viewBox="0 0 10 6"
            className={`mt-0.5 h-1.5 w-2.5 ${descending ? "text-accent" : ""}`}
          >
            <path d="M5 6 0 0h10z" fill="currentColor" />
          </svg>
        </span>
      </button>
    </th>
  );
}

export function SearchBox({
  value,
  onChange,
  placeholder = "Search",
  className = "",
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  className?: string;
}) {
  return (
    <div className={`relative ${className}`}>
      <Icon
        name="search"
        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
      />
      <input
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        aria-label={placeholder}
        className="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm text-navy outline-none transition hover:border-slate-300 focus:border-accent focus:ring-4 focus:ring-accent/10"
      />
    </div>
  );
}

/** Rows per page people can pick. "All" asks for ALL_ROWS (the API's most per page). */
export const PAGE_SIZES = [10, 20, 25, 50, 100];
export const ALL_ROWS = 1000;

const sizeListeners = new Set<() => void>();

/** Rows per page for one list, remembered on this device (like Shopify / Square). */
export function usePageSize(
  key: string,
  fallback: number,
): [number, (size: number) => void] {
  const storageKey = `opalpos.rows.${key}`;
  const size = useSyncExternalStore(
    (listener) => {
      sizeListeners.add(listener);
      return () => sizeListeners.delete(listener);
    },
    () => {
      const saved = Number(localStorage.getItem(storageKey));
      return [...PAGE_SIZES, ALL_ROWS].includes(saved) ? saved : fallback;
    },
    () => fallback,
  );
  function setSize(next: number) {
    localStorage.setItem(storageKey, String(next));
    sizeListeners.forEach((listener) => listener());
  }
  return [size, setSize];
}

/** What "Export" saves: a file name and every row that matches, not only the page on screen. */
export type ExportSource<T> = {
  name: string;
  columns: ExportColumn<T>[];
  /** Null when the rows couldn't be loaded. */
  rows: () => Promise<T[] | null> | T[] | null;
};

/** The same, for columns written in place (it gives them their row type). */
export function exportOf<T>(
  name: string,
  columns: ExportColumn<T>[],
  rows: ExportSource<T>["rows"],
): ExportSource<T> {
  return { name, columns, rows };
}

/** Every row of a server list: the same path the table shows, without its paging. */
export async function allRows<T>(
  get: (path: string) => Promise<{ items: T[]; total: number } | null>,
  path: string,
): Promise<T[] | null> {
  const [base, query] = path.split("?");
  const params = new URLSearchParams(query);
  params.set("page_size", String(ALL_ROWS));
  const rows: T[] = [];
  for (let page = 1; ; page++) {
    params.set("page", String(page));
    const data = await get(`${base}?${params}`);
    if (!data) return null;
    rows.push(...data.items);
    if (data.items.length === 0 || rows.length >= data.total) return rows;
  }
}

type ShopRequest = <R>(
  method: "GET",
  path: string,
) => Promise<{ data: R | null }>;

/** allRows for the shop's side of the app. */
export function allShopRows<T>(
  request: ShopRequest,
  path: string,
): Promise<T[] | null> {
  return allRows<T>(
    (p) => request<{ items: T[]; total: number }>("GET", p).then((r) => r.data),
    path,
  );
}

const SMALL_SELECT =
  "h-9 rounded-lg border border-slate-200 bg-white px-2 text-sm font-medium text-navy outline-none transition hover:border-slate-300 focus:border-accent focus:ring-4 focus:ring-accent/10 disabled:opacity-50";

/** "Export": Excel, CSV or JSON. */
function ExportSelect<T>({ source }: { source: ExportSource<T> }) {
  const feedback = useFeedback();
  const [busy, setBusy] = useState(false);

  async function run(format: ExportFormat | "print") {
    setBusy(true);
    const rows = await Promise.resolve()
      .then(source.rows)
      .catch(() => null);
    setBusy(false);
    if (rows) {
      const heads = source.columns.map(([label]) => label);
      const cells = rows.map((row) =>
        source.columns.map(([, value]) => value(row)),
      );
      if (format === "print") {
        const words = source.name.replaceAll("-", " ");
        printTable(words[0].toUpperCase() + words.slice(1), heads, cells);
      } else saveTable(source.name, format, heads, cells);
    } else feedback.toast("Couldn't export this list. Try again.", "error");
  }

  return (
    <select
      aria-label="Export"
      value=""
      disabled={busy}
      onChange={(event) => run(event.target.value as ExportFormat | "print")}
      className={`${SMALL_SELECT} print:hidden`}
    >
      <option value="" disabled hidden>
        {busy ? "Exporting…" : "Export"}
      </option>
      <option value="xlsx">Excel (.xlsx)</option>
      <option value="csv">CSV</option>
      <option value="json">JSON</option>
      <option value="print">Print or PDF</option>
    </select>
  );
}

/** Paging for a list the browser already has in full. Pass `pager` to TablePager. */
export function useLocalPages<T>(
  key: string,
  rows: T[] | null | undefined,
  /** Changes when the search or a filter does, which goes back to page 1. */
  filter = "",
  fallback = 25,
) {
  const [pageSize, onPageSize] = usePageSize(key, fallback);
  const [at, setAt] = useState({ page: 1, filter });
  const total = rows?.length ?? 0;
  const page =
    at.filter === filter
      ? Math.min(at.page, Math.max(1, Math.ceil(total / pageSize)))
      : 1;
  return {
    rows: rows?.slice((page - 1) * pageSize, page * pageSize) ?? null,
    pager: {
      page,
      pageSize,
      total,
      onPage: (next: number) => setAt({ page: next, filter }),
      onPageSize,
    },
  };
}

/** "Rows per page", "Export", "Showing 21–40 of 132" and page buttons. Hidden when the list is empty. */
export function TablePager<T>({
  page,
  pageSize,
  total,
  onPage,
  onPageSize,
  exportAs,
  className = "",
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
  /** "Rows per page"; the list goes back to page 1. */
  onPageSize: (size: number) => void;
  /** Null when this person may not export the list. */
  exportAs: ExportSource<T> | null;
  className?: string;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (total === 0) return null;
  const first = (page - 1) * pageSize + 1;
  const last = Math.min(total, page * pageSize);
  const start = Math.max(1, Math.min(page - 2, pages - 4));
  const numbers = Array.from(
    { length: Math.min(5, pages) },
    (_, i) => start + i,
  );
  const base =
    "flex h-9 min-w-9 items-center justify-center rounded-lg px-2 text-sm font-medium transition";
  return (
    <div
      className={`flex flex-col items-center justify-between gap-3 border-t border-slate-100 px-6 py-4 text-sm text-muted sm:flex-row print:hidden ${className}`}
    >
      <div className="flex flex-wrap items-center justify-center gap-x-5 gap-y-2">
        <label className="flex items-center gap-2">
          Rows per page
          <select
            value={pageSize}
            onChange={(event) => {
              onPageSize(Number(event.target.value));
              onPage(1);
            }}
            className={SMALL_SELECT}
          >
            {PAGE_SIZES.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
            <option value={ALL_ROWS}>All</option>
          </select>
        </label>
        {exportAs && <ExportSelect source={exportAs} />}
        <p>
          Showing{" "}
          <span className="font-semibold text-navy">
            {first.toLocaleString("en-US")}
          </span>
          –
          <span className="font-semibold text-navy">
            {last.toLocaleString("en-US")}
          </span>{" "}
          of{" "}
          <span className="font-semibold text-navy">
            {total.toLocaleString("en-US")}
          </span>
        </p>
      </div>
      {pages > 1 && (
        <div className="flex items-center gap-1">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => onPage(page - 1)}
            className={`${base} text-muted hover:bg-slate-100 disabled:opacity-40`}
            aria-label="Previous page"
          >
            <Icon name="chevronLeft" className="h-4 w-4" />
          </button>
          {numbers.map((n) => (
            <button
              key={n}
              type="button"
              onClick={() => onPage(n)}
              aria-current={n === page ? "page" : undefined}
              className={`${base} ${n === page ? "bg-accent text-white" : "text-navy hover:bg-slate-100"}`}
            >
              {n}
            </button>
          ))}
          <button
            type="button"
            disabled={page >= pages}
            onClick={() => onPage(page + 1)}
            className={`${base} text-muted hover:bg-slate-100 disabled:opacity-40`}
            aria-label="Next page"
          >
            <Icon name="chevronRight" className="h-4 w-4" />
          </button>
        </div>
      )}
    </div>
  );
}

export type ListPage<T> = {
  items: T[];
  total: number;
  page: number;
  page_size: number;
};

/**
 * One server-side list: search (sent 300 ms after typing stops), sort and page, plus any filters.
 * Changing the search, sort or a filter goes back to page 1. Bump `version` to load again.
 */
export function useServerList<T>(
  getJson: <R>(path: string) => Promise<R | null>,
  path: string,
  {
    pageSize: initialPageSize = 25,
    defaultSort = "",
    filters = {},
    version = 0,
  }: {
    /** The starting rows per page; people can change it (remembered per list). */
    pageSize?: number;
    defaultSort?: string;
    filters?: Record<string, string>;
    version?: number;
  } = {},
) {
  const [search, setSearchText] = useState("");
  const [q, setQ] = useState("");
  const [sort, setSortValue] = useState(defaultSort);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = usePageSize(path, initialPageSize);
  const [data, setData] = useState<ListPage<T> | null>(null);
  const filterKey = JSON.stringify(filters);
  const shown = useRef("");

  useEffect(() => {
    const timer = setTimeout(() => setQ(search.trim()), 300);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    let active = true;
    const query = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
      ...(JSON.parse(filterKey) as Record<string, string>),
    });
    if (q) query.set("q", q);
    if (sort) query.set("sort", sort);
    shown.current = `${path}?${query}`;
    getJson<ListPage<T>>(shown.current).then((result) => {
      if (active) setData(result);
    });
    return () => {
      active = false;
    };
  }, [getJson, path, page, pageSize, q, sort, filterKey, version]);

  return {
    data,
    rows: data?.items ?? null,
    search,
    setSearch: (value: string) => {
      setSearchText(value);
      setPage(1);
    },
    sort,
    setSort: (value: string) => {
      setSortValue(value);
      setPage(1);
    },
    page,
    setPage,
    pageSize,
    setPageSize: (size: number) => {
      setPageSize(size);
      setPage(1);
    },
    /** Every row that matches, for the export. */
    all: () => allRows<T>(getJson, shown.current),
    /** Use when a filter changes, so the list starts on page 1. */
    firstPage: () => setPage(1),
  };
}

/** For lists shown as rows rather than a table: "Sort: Name A–Z" and so on. */
export function SortSelect({
  value,
  onChange,
  options,
  className = "",
}: {
  value: string;
  onChange: (value: string) => void;
  options: [string, string][];
  className?: string;
}) {
  return (
    <select
      value={value}
      onChange={(event) => onChange(event.target.value)}
      aria-label="Sort"
      className={`h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-navy outline-none transition hover:border-slate-300 focus:border-accent focus:ring-4 focus:ring-accent/10 ${className}`}
    >
      {options.map(([key, label]) => (
        <option key={key} value={key}>
          Sort: {label}
        </option>
      ))}
    </select>
  );
}
