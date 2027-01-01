"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";

import { Card } from "@/components/app-shell";
import { BarcodeCamera } from "@/components/barcode-camera";
import { VariantPicker } from "@/components/item-bits";
import { NewItemDialog } from "@/components/new-item";
import { NoAccess } from "@/components/no-access";
import { can, ShopShell, useShop } from "@/components/shop-shell";
import { PRIMARY, SECONDARY } from "@/components/stock-docs";
import { itemName, qty } from "@/lib/catalog";
import type { CountScanned, StockCount } from "@/lib/stock-docs";

export default function CountScanPage() {
  return (
    <Suspense>
      <CountScan />
    </Suspense>
  );
}

/** Counting with a phone in the aisle: scan, see the item, fix the number, next. */
function CountScan() {
  const { id } = useParams<{ id: string }>();
  const shop = useShop();
  const { me, request } = shop;
  const [count, setCount] = useState<StockCount | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [tally, setTally] = useState({ items: 0, counted: 0 });
  /** What was scanned, the last one first. */
  const [done, setDone] = useState<CountScanned[]>([]);
  const [unknown, setUnknown] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const waiting = useRef<Promise<unknown>>(Promise.resolve());
  const canCount = can(me, "inventory.count");
  const open = count?.status === "open";

  useEffect(() => {
    if (!me || !canCount) return;
    request<StockCount>("GET", `inventory/counts/${id}`).then((answer) => {
      if (!answer.data) {
        setFailed(answer.error);
        return;
      }
      setCount(answer.data);
      setTally({
        items: answer.data.items,
        counted: answer.data.counted_items,
      });
    });
  }, [me, canCount, request, id]);

  /** One after the other, so the number on the screen is always the last one. */
  function send(body: {
    code?: string;
    variant_id?: string;
    quantity?: string;
    replace?: boolean;
  }): Promise<boolean> {
    const next = waiting.current.then(async () => {
      const answer = await request<CountScanned>(
        "POST",
        `inventory/counts/${id}/scan`,
        body,
      );
      if (!answer.data) {
        if (answer.code === "unknown_barcode" && body.code)
          setUnknown(body.code);
        else setError(answer.error);
        return false;
      }
      const item = answer.data;
      setError(null);
      setUnknown(null);
      setCreating(false);
      setTally({ items: item.items, counted: item.counted_items });
      setDone((all) =>
        [item, ...all.filter((x) => x.variant_id !== item.variant_id)].slice(
          0,
          30,
        ),
      );
      return true;
    });
    waiting.current = next;
    return next;
  }

  const [now, ...earlier] = done;

  return (
    <ShopShell
      shop={shop}
      active="/inventory/counts"
      title={count ? count.name : "Count by scanning"}
      subtitle={
        count
          ? `${count.branch_name} · ${tally.counted} of ${tally.items} items counted`
          : undefined
      }
      breadcrumb={["Inventory", "Stock counts", count?.number ?? "…"]}
      actions={
        <Link href={`/inventory/counts/${id}`} className={SECONDARY}>
          Review count
        </Link>
      }
    >
      {me && !canCount ? (
        <NoAccess what="stock counts" />
      ) : failed ? (
        <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
          {failed}
        </p>
      ) : count && !open ? (
        <Card title="This count is finished">
          <p className="text-sm text-muted">
            Its numbers can&apos;t be changed any more. Start a new count to
            scan again.
          </p>
        </Card>
      ) : (
        count && (
          <div className="mx-auto max-w-xl space-y-4">
            <BarcodeCamera
              onCode={(code) => send({ code })}
              paused={unknown !== null}
            />
            {error && (
              <p
                role="alert"
                className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600"
              >
                {error}
              </p>
            )}

            {unknown !== null ? (
              <Card title="No item has this barcode">
                <p className="text-sm text-muted">
                  <span className="font-semibold text-navy">{unknown}</span>
                  {can(me, "products.edit")
                    ? " Choose the item it is on. The barcode is saved, so the next scan finds it."
                    : " Ask someone who can edit products to add it, or search for the item to count it by hand."}
                </p>
                <div className="mt-4 space-y-3">
                  {can(me, "products.edit") && (
                    <VariantPicker
                      key={unknown}
                      shop={shop}
                      branchId={count.branch_id}
                      onlyTracked
                      placeholder="Search the item by name"
                      onPick={(hit) =>
                        void send({ code: unknown, variant_id: hit.variant_id })
                      }
                    />
                  )}
                  <div className="flex flex-wrap gap-2">
                    {can(me, "products.add") && (
                      <button
                        type="button"
                        onClick={() => setCreating(true)}
                        className={PRIMARY}
                      >
                        Add new product
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => setUnknown(null)}
                      className={SECONDARY}
                    >
                      Skip it
                    </button>
                  </div>
                </div>
              </Card>
            ) : (
              <>
                {now && (
                  <Counted
                    key={`${now.variant_id}-${now.counted}`}
                    item={now}
                    onSet={(quantity) =>
                      void send({
                        variant_id: now.variant_id,
                        quantity,
                        replace: true,
                      })
                    }
                    onMore={() => void send({ variant_id: now.variant_id })}
                  />
                )}
                <VariantPicker
                  shop={shop}
                  branchId={count.branch_id}
                  onlyTracked
                  placeholder="No barcode? Search the item by name"
                  onPick={(hit) =>
                    void send(
                      hit.pack?.barcode
                        ? { code: hit.pack.barcode }
                        : { variant_id: hit.variant_id },
                    )
                  }
                />
              </>
            )}

            {earlier.length > 0 && (
              <Card title="Counted before" flush>
                <ul className="divide-y divide-slate-100">
                  {earlier.map((item) => (
                    <li key={item.variant_id}>
                      <button
                        type="button"
                        title="Change this count"
                        onClick={() =>
                          setDone((all) => [
                            item,
                            ...all.filter(
                              (x) => x.variant_id !== item.variant_id,
                            ),
                          ])
                        }
                        className="flex w-full items-center justify-between gap-4 px-6 py-3 text-left text-sm hover:bg-slate-50"
                      >
                        <span className="min-w-0 truncate font-semibold text-navy">
                          {itemName(item.product_name, item.variant_name)}
                        </span>
                        <span className="tabular-nums text-muted">
                          {qty(item.counted)}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </div>
        )
      )}
      {creating && unknown !== null && count && (
        <NewItemDialog
          shop={shop}
          text={unknown}
          branchId={count.branch_id}
          onClose={() => setCreating(false)}
          onCreated={(hit) => void send({ variant_id: hit.variant_id })}
        />
      )}
    </ShopShell>
  );
}

/** The item just scanned, with its count to put right. */
function Counted({
  item,
  onSet,
  onMore,
}: {
  item: CountScanned;
  onSet: (quantity: string) => void;
  onMore: () => void;
}) {
  const counted = String(Number(item.counted));
  const [text, setText] = useState(counted);

  function save() {
    const value = text.trim();
    if (value === "" || Number(value) === Number(counted)) setText(counted);
    else onSet(value);
  }

  return (
    <Card>
      <div aria-live="polite">
        <p className="font-bold text-navy">
          {itemName(item.product_name, item.variant_name)}
        </p>
        <p className="text-xs text-muted">
          {[
            item.pack_units &&
              `${item.pack_name ?? "Pack"} of ${item.pack_units}: ${qty(item.added)} added`,
            item.barcode ?? (item.sku && `SKU ${item.sku}`),
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>
      <div className="mt-4 flex items-center gap-3">
        <button
          type="button"
          aria-label="One less"
          disabled={Number(counted) < 1}
          onClick={() => onSet(String(Number(counted) - 1))}
          className="h-14 w-14 shrink-0 rounded-xl text-2xl font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-40"
        >
          −
        </button>
        <input
          aria-label={`How many of ${itemName(item.product_name, item.variant_name)}`}
          inputMode={item.decimals ? "decimal" : "numeric"}
          value={text}
          onFocus={(e) => e.target.select()}
          onChange={(e) => {
            const value = e.target.value;
            if (
              (item.decimals ? /^\d{0,7}(\.\d{0,3})?$/ : /^\d{0,7}$/).test(
                value,
              )
            )
              setText(value);
          }}
          onBlur={save}
          onKeyDown={(e) => {
            if (e.key === "Enter") e.currentTarget.blur();
          }}
          className="h-14 w-full min-w-0 rounded-xl border border-slate-200 bg-white text-center text-2xl font-bold tabular-nums text-navy outline-none focus:border-accent focus:ring-4 focus:ring-accent/10"
        />
        <button
          type="button"
          aria-label="One more"
          onClick={onMore}
          className="h-14 w-14 shrink-0 rounded-xl bg-accent text-2xl font-semibold text-white hover:bg-accent/90"
        >
          +
        </button>
      </div>
      <p className="mt-2 text-center text-xs text-muted">
        24 on the shelf? Scan one, then type 24.
      </p>
    </Card>
  );
}
