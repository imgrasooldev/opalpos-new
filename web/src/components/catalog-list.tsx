"use client";

import {
  isValidElement,
  useCallback,
  useEffect,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { exportOf, TablePager, useLocalPages } from "@/components/data-table";
import { useFeedback } from "@/components/feedback";
import { SaveButton } from "@/components/form-bits";
import { Icon } from "@/components/icons";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { type ExportColumn, type ExportValue } from "@/lib/export";

type Row = { id: string; name: string };

/** The words a cell shows. */
function textOf(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return `${node}`;
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (isValidElement<{ children?: ReactNode }>(node))
    return textOf(node.props.children);
  return "";
}

export type Column<T> = {
  label: string;
  render: (row: T, rows: T[]) => ReactNode;
  /** For the export, when the words on screen aren't the value ("12 items" is 12). */
  value?: (row: T) => ExportValue;
  className?: string;
};

/**
 * A setup list of the item library (categories, brands, units, options, price lists):
 * a table plus an add / edit dialog. Edit needs products.edit, delete products.delete.
 */
export function CatalogList<T extends Row>({
  path,
  active,
  title,
  subtitle,
  noun,
  columns,
  empty,
  deleteMessage,
  form,
  toBody,
  extra,
  section = "Products",
  module = "products",
  sameLevel,
  wide = false,
  rowAction,
}: {
  path: string;
  active: string;
  title: string;
  subtitle: string;
  noun: string;
  columns: Column<T>[];
  empty: ReactNode;
  deleteMessage: (row: T) => string;
  form: (row: T | null, rows: T[]) => ReactNode;
  toBody: (form: FormData, row: T | null) => Record<string, unknown>;
  extra?: ReactNode;
  /** Breadcrumb section and permission module ("products" → products.view / edit / delete). */
  section?: string;
  module?: string;
  /** The list has an order of its own (PUT path/order): rows of the same level can be moved past each other. */
  sameLevel?: (a: T, b: T) => boolean;
  /** A wider add / edit dialog. */
  wide?: boolean;
  /** One more button per row for people who can edit; `reload` reads the list again. */
  rowAction?: (row: T, reload: () => Promise<void>) => ReactNode;
}) {
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const [rows, setRows] = useState<T[] | null>(null);
  const [search, setSearch] = useState("");
  const [editing, setEditing] = useState<T | "new" | null>(null);
  const canView = can(me, `${module}.view`);
  const canEdit = can(me, `${module}.edit`);
  const canDelete = can(me, `${module}.delete`);

  const load = useCallback(async () => {
    const { data } = await request<T[]>("GET", path);
    setRows(data ?? []);
  }, [request, path]);

  useEffect(() => {
    if (!me || !canView) return;
    let live = true;
    request<T[]>("GET", path).then(({ data }) => live && setRows(data ?? []));
    return () => {
      live = false;
    };
  }, [me, canView, request, path]);

  async function remove(row: T) {
    const ok = await feedback.confirm({
      title: `Delete ${row.name}?`,
      message: deleteMessage(row),
      confirmLabel: `Delete ${noun}`,
      danger: true,
    });
    if (!ok) return;
    const { error } = await request("DELETE", `${path}/${row.id}`);
    if (error) {
      feedback.toast(error, "error");
      return;
    }
    feedback.toast(`${row.name} deleted`);
    await load();
  }

  /** Where a row would go: the next one of its level, up or down. */
  function neighbour(row: T, step: 1 | -1): number {
    const all = rows ?? [];
    let at = all.indexOf(row) + step;
    while (all[at] && !sameLevel?.(row, all[at])) at += step;
    return all[at] ? at : -1;
  }

  async function move(row: T, step: 1 | -1) {
    const to = neighbour(row, step);
    if (!rows || to < 0) return;
    const next = [...rows];
    const from = next.indexOf(row);
    [next[from], next[to]] = [next[to], next[from]];
    setRows(next);
    const { error } = await request("PUT", `${path}/order`, {
      ids: next.map((r) => r.id),
    });
    if (error) {
      feedback.toast(error, "error");
      await load();
    }
  }

  const shown = (rows ?? []).filter((r) =>
    r.name.toLowerCase().includes(search.trim().toLowerCase()),
  );
  const span = columns.length + 2;
  const list = useLocalPages(path, rows && shown, search);

  return (
    <ShopShell
      shop={shop}
      active={active}
      title={title}
      subtitle={subtitle}
      breadcrumb={[section, title]}
      actions={
        canEdit && (
          <button
            onClick={() => setEditing("new")}
            className="inline-flex items-center gap-2 whitespace-nowrap rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90"
          >
            <Icon name="plus" className="h-4 w-4" />
            Add {noun}
          </button>
        )
      }
    >
      {me && !canView ? (
        <NoAccess what={title.toLowerCase()} />
      ) : (
        <div className="space-y-6">
          <Card
            flush
            title={rows ? `${rows.length} ${title.toLowerCase()}` : title}
            toolbar={
              <label className="relative block w-full sm:w-64">
                <Icon
                  name="search"
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search"
                  aria-label={`Search ${title.toLowerCase()}`}
                  className="h-10 w-full rounded-xl border border-slate-200 pl-9 pr-3 text-sm outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
                />
              </label>
            }
          >
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] text-left text-sm">
                <thead className="border-b border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-muted">
                  <tr>
                    <th className="px-6 py-3">Name</th>
                    {columns.map((c) => (
                      <th
                        key={c.label}
                        className={`px-4 py-3 ${c.className ?? ""}`}
                      >
                        {c.label}
                      </th>
                    ))}
                    <th className="px-6 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {!rows && (
                    <tr>
                      <td colSpan={span} className="px-6 py-3">
                        <div className="h-8 animate-pulse rounded-lg bg-slate-100" />
                      </td>
                    </tr>
                  )}
                  {rows && shown.length === 0 && (
                    <tr>
                      <td
                        colSpan={span}
                        className="px-6 py-10 text-center text-sm text-muted"
                      >
                        {rows.length === 0
                          ? empty
                          : "Nothing matches your search."}
                      </td>
                    </tr>
                  )}
                  {(list.rows ?? []).map((row) => (
                    <tr key={row.id}>
                      <td className="px-6 py-3 font-semibold text-navy">
                        {row.name}
                      </td>
                      {columns.map((c) => (
                        <td
                          key={c.label}
                          className={`px-4 py-3 ${c.className ?? ""}`}
                        >
                          {c.render(row, rows ?? [])}
                        </td>
                      ))}
                      <td className="px-6 py-3">
                        <div className="flex justify-end gap-2">
                          {canEdit &&
                            sameLevel &&
                            !search &&
                            ([-1, 1] as const).map((step) => (
                              <button
                                key={step}
                                aria-label={`Move ${row.name} ${step < 0 ? "up" : "down"}`}
                                disabled={neighbour(row, step) < 0}
                                onClick={() => move(row, step)}
                                className="rounded-lg px-2 py-1.5 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-30"
                              >
                                {step < 0 ? "↑" : "↓"}
                              </button>
                            ))}
                          {canEdit && rowAction?.(row, load)}
                          {canEdit && (
                            <button
                              onClick={() => setEditing(row)}
                              className="rounded-lg px-3 py-1.5 text-xs font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                            >
                              Edit
                            </button>
                          )}
                          {canDelete && (
                            <button
                              onClick={() => remove(row)}
                              className="rounded-lg px-3 py-1.5 text-xs font-semibold text-rose-600 ring-1 ring-slate-200 hover:bg-slate-50"
                            >
                              Delete
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <TablePager
              {...list.pager}
              exportAs={exportOf<T>(
                title.toLowerCase().replace(/\W+/g, "-"),
                [
                  ["Name", (row) => row.name],
                  ...columns.map((c): ExportColumn<T> => [
                    c.label,
                    (row) =>
                      c.value
                        ? c.value(row)
                        : textOf(c.render(row, rows ?? [])),
                  ]),
                ],
                () => rows && shown,
              )}
            />
          </Card>
          {extra}
        </div>
      )}

      {editing && (
        <ListDialog
          title={editing === "new" ? `Add ${noun}` : `Edit ${noun}`}
          onClose={() => setEditing(null)}
          wide={wide}
          submit={async (data) => {
            const row = editing === "new" ? null : editing;
            const body = toBody(data, row);
            const result = row
              ? await request("PATCH", `${path}/${row.id}`, body)
              : await request("POST", path, body);
            if (result.error) return result.error;
            setEditing(null);
            feedback.toast(
              row ? `${String(body.name)} saved` : `${String(body.name)} added`,
            );
            await load();
            return null;
          }}
        >
          {form(editing === "new" ? null : editing, rows ?? [])}
        </ListDialog>
      )}
    </ShopShell>
  );
}

export function ListDialog({
  title,
  onClose,
  submit,
  children,
  wide = false,
}: {
  wide?: boolean;
  title: string;
  onClose: () => void;
  submit: (form: FormData) => Promise<string | null>;
  children: ReactNode;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const problem = await submit(new FormData(event.currentTarget));
    setBusy(false);
    setError(problem);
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
      <form
        onSubmit={onSubmit}
        className={`dialog-in relative max-h-[90vh] w-full ${wide ? "max-w-2xl" : "max-w-md"} space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl`}
      >
        <h2 className="text-lg font-bold text-navy">{title}</h2>
        {error && (
          <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {error}
          </p>
        )}
        {children}
        <div className="flex justify-end gap-3 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-xl px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
          >
            Cancel
          </button>
          <SaveButton busy={busy}>Save</SaveButton>
        </div>
      </form>
    </div>,
    document.body,
  );
}

/** A plain checkbox row for dialog forms. */
export function CheckRow({
  name,
  label,
  description,
  defaultChecked,
}: {
  name: string;
  label: string;
  description?: string;
  defaultChecked?: boolean;
}) {
  return (
    <label className="flex items-start gap-3 rounded-xl border border-slate-200 p-4">
      <input
        type="checkbox"
        name={name}
        defaultChecked={defaultChecked}
        className="mt-0.5 h-4 w-4 accent-accent"
      />
      <span>
        <span className="block text-sm font-semibold text-navy">{label}</span>
        {description && (
          <span className="block text-xs text-muted">{description}</span>
        )}
      </span>
    </label>
  );
}

export function count(n: number, one: string, many = `${one}s`): string {
  return `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
}
