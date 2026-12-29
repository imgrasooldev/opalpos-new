"use client";

import Link from "next/link";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { createPortal } from "react-dom";

import { Card } from "@/components/app-shell";
import { useFeedback } from "@/components/feedback";
import { Icon } from "@/components/icons";
import { looksScanned, NewItemDialog } from "@/components/new-item";
import { NoAccess } from "@/components/no-access";
import { Receipt, ReceiptPrintStyle } from "@/components/receipt";
import { ASK_DRAWER, DRAWER_STARTED } from "@/components/start-drawer";
import { can, ShopShell, useShop, type Shop } from "@/components/shop-shell";
import {
  itemName,
  money,
  qty,
  type ModifierPick,
  type SavedDiscount,
  type VariantHit,
} from "@/lib/catalog";
import { ageOn, readIdBarcode, type CustomerPage } from "@/lib/customers";
import { openForCash } from "@/lib/drawer-kick";
import type { Here } from "@/lib/registers";
import { canUse, type ShopAddon } from "@/lib/addons";
import { cardWords, type CardPayment, type Terminal } from "@/lib/terminals";
import {
  ago,
  cents,
  dollars,
  modifierWords,
  otherDiscount,
  type HeldSale,
  type AgeCheckSettings,
  type Discount,
  type PaymentIn,
  type PaymentSettings,
  type PickedModifier,
  type Quote,
  type RewardRules,
  type Sale,
} from "@/lib/sales";

/** What the cashier chose for an item: its price, when typed, and its modifiers. */
type Choice = { price: string | null; modifiers: PickedModifier[] };

type Line = Choice & {
  /** The same item with other modifiers is a line of its own. */
  key: string;
  variant_id: string;
  product_name: string;
  variant_name: string;
  quantity: number;
  allow_decimal: boolean;
  discount: Discount | null;
  /** For changing the modifiers; missing on a sale picked up again. */
  hit?: VariantHit;
};

function lineKey(variantId: string, { price, modifiers }: Choice): string {
  const picked = modifiers.map((m) => `${m.modifier_id}x${m.quantity}`).sort();
  return [variantId, price ?? "", ...picked].join(" ");
}

/** Groups there is something to pick from. */
const choices = (hit?: VariantHit): ModifierPick[] =>
  (hit?.modifier_groups ?? []).filter((g) => g.modifiers.length > 0);

/** At least this many; none when everything in the group is unavailable. */
const least = (group: ModifierPick): number =>
  group.modifiers.some((m) => m.available) ? group.min_required : 0;

type Person = { id: string; name: string };

const INPUT =
  "h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-accent focus:ring-2 focus:ring-accent/20";
const PRIMARY =
  "inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-accent px-5 text-sm font-semibold text-white shadow-lg shadow-accent/30 hover:bg-accent/90 disabled:opacity-50";
const SECONDARY =
  "inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50 disabled:opacity-50";

export default function SellPage() {
  const shop = useShop();
  const { me, request } = shop;
  const feedback = useFeedback();
  const [here, setHere] = useState<Here | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [payments, setPayments] = useState<PaymentSettings | null>(null);
  const [ageRules, setAgeRules] = useState<AgeCheckSettings | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [customer, setCustomer] = useState<Person | null>(null);
  const [cartDiscount, setCartDiscount] = useState<Discount | null>(null);
  const [redeem, setRedeem] = useState(0);
  // Tip asked for on the charge screen (dollars), part of the quote.
  const [tip, setTip] = useState("0");
  const [addons, setAddons] = useState<ShopAddon[] | null>(null);
  const [rewardRules, setRewardRules] = useState<RewardRules | null>(null);
  const [quote, setQuote] = useState<Quote | null>(null);
  const [quoteError, setQuoteError] = useState<string | null>(null);
  const [dialog, setDialog] = useState<
    | null
    | { kind: "discount"; index: number | null }
    | { kind: "customer" }
    | { kind: "pay" }
    | { kind: "hold" }
    | { kind: "held" }
    | { kind: "item"; hit: VariantHit; index: number | null }
  >(null);
  const [named, setNamed] = useState<SavedDiscount[]>([]);
  const [held, setHeld] = useState<HeldSale[]>([]);
  const [terminal, setTerminal] = useState<Terminal | null>(null);
  const [done, setDone] = useState<Sale | null>(null);
  const cartBox = useRef<HTMLElement>(null);
  const list = useRef<HTMLDivElement>(null);

  const added = useRef<string | null>(null);

  // Keep the item just added in view, also when it was in the sale already.
  useEffect(() => {
    const box = list.current;
    const row = box?.querySelector<HTMLElement>(
      `[data-line="${added.current}"]`,
    );
    added.current = null;
    if (!box || !row) return;
    const top = row.offsetTop;
    if (top < box.scrollTop) box.scrollTop = top;
    else if (top + row.offsetHeight > box.scrollTop + box.clientHeight)
      box.scrollTop = top + row.offsetHeight - box.clientHeight;
  }, [lines]);

  const canSell = can(me, "sales.sell");

  const loadHere = useCallback(async () => {
    const result = await request<Here>("GET", "register");
    if (result.data) {
      setHere(result.data);
      setProblem(null);
    } else {
      setHere(null);
      setProblem(
        result.code === "not_paired"
          ? "not_paired"
          : (result.error ?? "Can't reach this register."),
      );
    }
  }, [request]);

  useEffect(() => {
    if (!me || !canSell) return;
    let active = true;
    Promise.all([
      request<Here>("GET", "register"),
      request<{
        payments: PaymentSettings;
        age_check: AgeCheckSettings;
        rewards: RewardRules;
      }>("GET", "settings"),
    ]).then(([place, settings]) => {
      if (!active) return;
      if (place.data) setHere(place.data);
      else
        setProblem(
          place.code === "not_paired"
            ? "not_paired"
            : (place.error ?? "Can't reach this register."),
        );
      if (settings.data) {
        setPayments(settings.data.payments);
        setAgeRules(settings.data.age_check);
        setRewardRules(settings.data.rewards);
      }
    });
    return () => {
      active = false;
    };
  }, [me, canSell, request]);

  useEffect(() => {
    window.addEventListener(DRAWER_STARTED, loadHere);
    return () => window.removeEventListener(DRAWER_STARTED, loadHere);
  }, [loadHere]);

  const loadHeld = useCallback(async () => {
    const result = await request<HeldSale[]>("GET", "register/held");
    if (result.data) setHeld(result.data);
  }, [request]);

  useEffect(() => {
    if (!here) return;
    const id = setTimeout(loadHeld, 0);
    return () => clearTimeout(id);
  }, [here, loadHeld]);

  useEffect(() => {
    let active = true;
    request<ShopAddon[]>("GET", "addons").then(
      ({ data }) => active && setAddons(data ?? []),
    );
    return () => {
      active = false;
    };
  }, [request]);
  useEffect(() => {
    if (!me || !canSell) return;
    let active = true;
    request<SavedDiscount[]>("GET", "discounts").then(
      ({ data }) => active && setNamed(data ?? []),
    );
    return () => {
      active = false;
    };
  }, [me, canSell, request]);
  const tipsOn = Boolean(payments?.tips.enabled) && canUse(addons, "tips");

  // The card machine next to this register, if any.
  const registerId = here?.device.id;
  useEffect(() => {
    if (!registerId) return;
    let active = true;
    request<Terminal | null>("GET", "register/terminal").then((r) => {
      if (active) setTerminal(r.data ?? null);
    });
    return () => {
      active = false;
    };
  }, [registerId, request]);

  const cartBody = useMemo(
    () => ({
      lines: lines.map((l) => ({
        variant_id: l.variant_id,
        quantity: String(l.quantity),
        discount: l.discount,
        ...(l.price ? { price: l.price } : {}),
        ...(l.modifiers.length ? { modifiers: l.modifiers } : {}),
      })),
      customer_id: customer?.id ?? null,
      discount: cartDiscount,
      redeem_points: customer ? redeem : 0,
      tip,
    }),
    [lines, customer, cartDiscount, redeem, tip],
  );

  // Totals always come from the server, a moment after the cart changes.
  useEffect(() => {
    if (lines.length === 0) return;
    let active = true;
    const timer = setTimeout(async () => {
      const result = await request<Quote>("POST", "register/quote", cartBody);
      if (!active) return;
      setQuote(result.data);
      setQuoteError(result.data ? null : result.error);
    }, 200);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [cartBody, lines.length, request]);

  /** A tap or a scan: straight into the sale, or first ask what the item needs. */
  function pick(hit: VariantHit) {
    if (hit.available === false) {
      feedback.toast(
        `${itemName(hit.product_name, hit.variant_name)} isn't available now.`,
        "error",
      );
      return;
    }
    if (
      hit.price_type === "variable" ||
      choices(hit).some((g) => g.show_by_default || least(g) > 0)
    ) {
      setDialog({ kind: "item", hit, index: null });
      return;
    }
    add(hit, { price: null, modifiers: [] });
  }

  function add(hit: VariantHit, choice: Choice) {
    const key = lineKey(hit.variant_id, choice);
    // A carton's barcode: as many as it holds.
    const count = hit.pack?.units ?? 1;
    if (count > 1) feedback.toast(`${hit.pack?.name}: ${count} added`);
    added.current = key;
    setLines((list) => {
      if (list.some((l) => l.key === key)) {
        return list.map((l) =>
          l.key === key ? { ...l, quantity: l.quantity + count } : l,
        );
      }
      return [
        ...list,
        {
          ...choice,
          key,
          variant_id: hit.variant_id,
          product_name: hit.product_name,
          variant_name: hit.variant_name,
          quantity: count,
          allow_decimal: hit.allow_decimal,
          discount: null,
          hit,
        },
      ];
    });
  }

  /** Other modifiers or another price for a line; it joins a line that is the same now. */
  function change(index: number, choice: Choice) {
    setLines((list) => {
      const line = list[index];
      if (!line) return list;
      const key = lineKey(line.variant_id, choice);
      const same = list.findIndex((l, i) => i !== index && l.key === key);
      if (same < 0)
        return list.map((l, i) => (i === index ? { ...l, ...choice, key } : l));
      return list
        .map((l, i) =>
          i === same ? { ...l, quantity: l.quantity + line.quantity } : l,
        )
        .filter((_, i) => i !== index);
    });
  }

  function setQty(index: number, value: number) {
    setLines((list) =>
      value <= 0
        ? list.filter((_, i) => i !== index)
        : list.map((l, i) => (i === index ? { ...l, quantity: value } : l)),
    );
  }

  function clear() {
    setLines([]);
    setCustomer(null);
    setCartDiscount(null);
    setRedeem(0);
    setTip("0");
    setQuote(null);
    setQuoteError(null);
  }

  async function holdSale(name: string) {
    const result = await request<HeldSale>("POST", "register/held", {
      ...cartBody,
      name: name.trim() || null,
    });
    if (!result.data) {
      feedback.toast(result.error ?? "Couldn't put the sale on hold.", "error");
      return;
    }
    setDialog(null);
    clear();
    feedback.toast(`On hold: ${result.data.name ?? result.data.summary}`);
    loadHeld();
  }

  async function resumeSale(item: HeldSale) {
    if (
      lines.length > 0 &&
      !(await feedback.confirm({
        title: "Replace the current sale?",
        message:
          "The items in the cart now will be removed. Put them on hold first to keep them.",
        confirmLabel: "Replace",
        danger: true,
      }))
    ) {
      return;
    }
    const result = await request<HeldSale>(
      "POST",
      `register/held/${item.id}/resume`,
    );
    loadHeld();
    if (!result.data) {
      feedback.toast(result.error ?? "Couldn't open this sale.", "error");
      return;
    }
    const cart = result.data.cart;
    // Names and prices as they are now (they may have changed while it waited).
    const priced = await request<Quote>("POST", "register/quote", cart);
    setLines(
      cart.lines.map((l, i) => {
        const line = priced.data?.lines[i];
        const quantity = Number(l.quantity);
        const choice = { price: l.price ?? null, modifiers: l.modifiers ?? [] };
        return {
          ...choice,
          key: lineKey(l.variant_id, choice),
          variant_id: l.variant_id,
          product_name: line?.product_name ?? "Item",
          variant_name: line?.variant_name ?? "",
          quantity,
          allow_decimal: !Number.isInteger(quantity),
          discount: l.discount,
        };
      }),
    );
    setCustomer(
      result.data.customer_id
        ? {
            id: result.data.customer_id,
            name: result.data.customer_name ?? "Customer",
          }
        : null,
    );
    setCartDiscount(cart.discount);
    setRedeem(cart.redeem_points ?? 0);
    setTip("0");
    setQuote(priced.data);
    setQuoteError(priced.data ? null : priced.error);
    setDialog(null);
  }

  function finished(sale: Sale) {
    setDialog(null);
    setDone(sale);
    clear();
    loadHere();
    void openForCash(here?.device.printer, sale.payments).then(
      (problem) => problem && feedback.toast(problem, "error"),
    );
  }

  const branchId = here?.device.branch_id ?? null;
  const drawerOpen = Boolean(here?.device.drawer);
  const showQuote = lines.length > 0 ? quote : null;
  // Discounts the cashier gave, next to the automatic ones and rewards.
  const byHand = showQuote
    ? (cents(otherDiscount(showQuote)) - cents(showQuote.reward)) / 100
    : 0;
  const canCharge = Boolean(showQuote && payments);
  const pieces = lines.reduce((sum, l) => sum + l.quantity, 0);

  let body;
  if (me && !canSell) {
    body = <NoAccess what="sales" />;
  } else if (problem === "not_paired") {
    body = (
      <Card>
        <div className="space-y-3 p-8 text-center">
          <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-accent/10 text-accent">
            <Icon name="cart" className="h-7 w-7" />
          </span>
          <h2 className="text-lg font-bold text-navy">
            This device isn&apos;t a register yet
          </h2>
          <p className="text-sm text-muted">
            Sales are rung up on a register. Pair this device with a code first.
          </p>
          <Link href="/registers" className={PRIMARY}>
            Go to This register
          </Link>
        </div>
      </Card>
    );
  } else if (problem) {
    body = (
      <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
        {problem}
      </p>
    );
  } else if (done) {
    body = (
      <Done
        sale={done}
        onNew={() => setDone(null)}
        email={async (address) => {
          const result = await request("POST", `sales/${done.id}/email`, {
            email: address,
          });
          if (result.error) feedback.toast(result.error, "error");
          else feedback.toast(`Receipt sent to ${address}`);
        }}
      />
    );
  } else {
    body = (
      <div
        className={`grid gap-4 lg:h-full lg:grid-cols-[minmax(0,1fr)_380px] lg:grid-rows-[minmax(0,1fr)] ${lines.length > 0 ? "pb-20 lg:pb-0" : ""}`}
      >
        <div className="flex min-w-0 flex-col gap-4 lg:min-h-0">
          {here && !drawerOpen && (
            <p className="flex items-center gap-2 rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-700">
              <Icon name="card" className="h-4 w-4 shrink-0" />
              The cash drawer isn&apos;t started, so this register can take card
              only.{" "}
              <button
                type="button"
                onClick={() => window.dispatchEvent(new Event(ASK_DRAWER))}
                className="font-semibold underline"
              >
                Start it
              </button>
            </p>
          )}
          <ItemSearch branchId={branchId} onPick={pick} shop={shop} />
        </div>
        {/* On large screens only the list of items scrolls: the total and Charge stay in view. */}
        <section
          ref={cartBox}
          aria-label="Current sale"
          className="flex min-w-0 scroll-mt-20 flex-col rounded-2xl bg-white shadow-[0_8px_30px_rgba(15,23,42,0.06)] ring-1 ring-slate-200/70 lg:min-h-0 lg:overflow-y-auto"
        >
          <div className="shrink-0 space-y-3 px-5 pb-3 pt-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-base font-bold text-navy">Current sale</h2>
              {lines.length > 0 && (
                <button
                  onClick={clear}
                  className="text-xs font-semibold text-rose-600 hover:underline"
                >
                  Clear
                </button>
              )}
            </div>
            <button
              onClick={() => setDialog({ kind: "customer" })}
              className="flex w-full items-center gap-3 rounded-xl border border-dashed border-slate-300 px-3 py-2.5 text-left text-sm hover:bg-slate-50"
            >
              <Icon name="user" className="h-4 w-4 text-muted" />
              <span
                className={customer ? "font-semibold text-navy" : "text-muted"}
              >
                {customer ? customer.name : "Add a customer (optional)"}
              </span>
              {customer && (
                <span
                  role="button"
                  tabIndex={0}
                  aria-label="Remove customer"
                  onClick={(e) => {
                    e.stopPropagation();
                    setCustomer(null);
                    setRedeem(0);
                  }}
                  className="ml-auto text-xs font-semibold text-rose-600"
                >
                  Remove
                </span>
              )}
            </button>
          </div>

          <div
            ref={list}
            className="relative min-h-24 flex-1 border-t border-slate-100 px-5 lg:overflow-y-auto"
          >
            {lines.length === 0 ? (
              <p className="py-10 text-center text-sm text-muted">
                Scan an item, or tap one to add it.
              </p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {lines.map((line, i) => {
                  const priced = showQuote?.lines[i];
                  return (
                    <li key={line.key} data-line={line.key} className="py-3">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-navy">
                            {itemName(line.product_name, line.variant_name)}
                          </p>
                          {priced?.modifiers?.map((m, at) => (
                            <p key={at} className="text-xs text-navy">
                              + {modifierWords(m)}
                            </p>
                          ))}
                          <p className="text-xs text-muted">
                            {priced ? money(priced.unit_price) : "…"} each
                            {priced?.age_restricted && (
                              <span className="ml-2 rounded bg-amber-50 px-1.5 py-0.5 font-semibold text-amber-700">
                                {priced.minimum_age ?? 21}+
                              </span>
                            )}
                            {priced?.offers && priced.offers.length > 0 && (
                              <span className="ml-2 font-semibold text-emerald-600">
                                {priced.offers.join(", ")}
                              </span>
                            )}
                          </p>
                        </div>
                        <div className="text-right">
                          <p className="text-sm font-semibold tabular-nums text-navy">
                            {priced ? money(priced.total) : "…"}
                          </p>
                          {priced && Number(priced.discount) > 0 && (
                            <p className="text-xs text-emerald-600">
                              -{money(priced.discount)}
                            </p>
                          )}
                        </div>
                      </div>
                      <div className="mt-2 flex items-center gap-2">
                        <button
                          aria-label={`One less ${line.product_name}`}
                          onClick={() => setQty(i, line.quantity - 1)}
                          className="h-8 w-8 rounded-lg text-lg font-bold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                        >
                          −
                        </button>
                        <input
                          aria-label={`Quantity of ${line.product_name}`}
                          inputMode="decimal"
                          value={line.quantity}
                          onChange={(e) => {
                            const value = Number(e.target.value);
                            if (!Number.isNaN(value))
                              setQty(
                                i,
                                line.allow_decimal ? value : Math.floor(value),
                              );
                          }}
                          className="h-8 w-14 rounded-lg border border-slate-200 text-center text-sm tabular-nums"
                        />
                        <button
                          aria-label={`One more ${line.product_name}`}
                          onClick={() => setQty(i, line.quantity + 1)}
                          className="h-8 w-8 rounded-lg text-lg font-bold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
                        >
                          +
                        </button>
                        {line.hit &&
                          (line.price !== null ||
                            choices(line.hit).length > 0) && (
                            <button
                              onClick={() =>
                                line.hit &&
                                setDialog({
                                  kind: "item",
                                  hit: line.hit,
                                  index: i,
                                })
                              }
                              className="ml-auto text-xs font-semibold text-accent hover:underline"
                            >
                              {choices(line.hit).length > 0
                                ? "Extras"
                                : "Price"}
                            </button>
                          )}
                        <button
                          onClick={() =>
                            setDialog({ kind: "discount", index: i })
                          }
                          className="ml-auto text-xs font-semibold text-accent hover:underline"
                        >
                          {line.discount ? "Edit discount" : "Discount"}
                        </button>
                        <button
                          aria-label={`Remove ${line.product_name}`}
                          onClick={() => setQty(i, 0)}
                          className="text-slate-400 hover:text-rose-600"
                        >
                          <Icon name="trash" className="h-4 w-4" />
                        </button>
                      </div>
                      {priced?.track_stock &&
                        priced.on_hand !== null &&
                        Number(priced.on_hand) < line.quantity && (
                          <p className="mt-1 text-xs text-amber-700">
                            {Number(priced.on_hand) > 0
                              ? `Only ${qty(priced.on_hand)} in stock here.`
                              : "Out of stock here."}
                          </p>
                        )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className="shrink-0 space-y-3 rounded-b-2xl border-t border-slate-100 bg-white px-5 pb-4 pt-3 lg:sticky lg:bottom-0">
            {lines.length > 0 && (
              <div className="space-y-1 text-sm">
                <Total label="Subtotal" value={showQuote?.subtotal} />
                {showQuote?.offers?.map((o) => (
                  <Total
                    key={o.name}
                    label={o.name}
                    value={`-${money(o.amount)}`}
                    raw
                    good
                  />
                ))}
                {showQuote && byHand > 0 && (
                  <Total
                    label="Discounts"
                    value={`-${money(byHand.toFixed(2))}`}
                    raw
                  />
                )}
                {showQuote && Number(showQuote.reward) > 0 && (
                  <Total
                    label={`Reward (${showQuote.points_used} points)`}
                    value={`-${money(showQuote.reward)}`}
                    raw
                  />
                )}
                {showQuote?.taxes.map((t) => (
                  <Total key={t.name} label={t.name} value={t.amount} />
                ))}
                <button
                  onClick={() => setDialog({ kind: "discount", index: null })}
                  className="text-xs font-semibold text-accent hover:underline"
                >
                  {cartDiscount
                    ? "Edit sale discount"
                    : "Discount the whole sale"}
                </button>
                <div className="flex items-center justify-between pt-1 text-xl font-bold text-navy">
                  <span>Total</span>
                  <span className="tabular-nums">
                    {showQuote ? money(showQuote.total) : "…"}
                  </span>
                </div>
                {showQuote?.rewards_on &&
                  showQuote.points_balance !== null &&
                  rewardRules && (
                    <PointsBar
                      quote={showQuote}
                      rules={rewardRules}
                      redeem={redeem}
                      onRedeem={setRedeem}
                    />
                  )}
              </div>
            )}
            {quoteError && (
              <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-600">
                {quoteError}
              </p>
            )}
            <div className="flex gap-2">
              {lines.length > 0 && (
                <button
                  onClick={() => setDialog({ kind: "hold" })}
                  disabled={!showQuote}
                  className={`${SECONDARY} h-12 flex-1 lg:flex-none`}
                  title="Put this sale aside and ring up someone else"
                >
                  <Icon name="pause" className="h-4 w-4" />
                  Hold
                </button>
              )}
              <button
                disabled={!canCharge}
                onClick={() => setDialog({ kind: "pay" })}
                className={`${PRIMARY} h-12 flex-1 text-base ${lines.length > 0 ? "max-lg:hidden" : ""}`}
              >
                {showQuote ? `Charge ${money(showQuote.total)}` : "Charge"}
              </button>
            </div>
          </div>
        </section>

        {/* Phones and small tablets: the sale is further down, so its total and Charge follow along. */}
        {lines.length > 0 && (
          <div className="fixed inset-x-0 bottom-0 z-20 flex items-center gap-3 border-t border-slate-200 bg-white px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 shadow-[0_-8px_24px_rgba(15,23,42,0.08)] lg:hidden">
            <button
              onClick={() =>
                cartBox.current?.scrollIntoView({ behavior: "smooth" })
              }
              className="h-12 min-w-0 rounded-xl px-3 text-left text-sm font-semibold text-accent ring-1 ring-slate-200"
            >
              {qty(String(pieces))} {pieces === 1 ? "item" : "items"}
            </button>
            <button
              disabled={!canCharge}
              onClick={() => setDialog({ kind: "pay" })}
              className={`${PRIMARY} h-12 flex-1 text-base`}
            >
              {showQuote ? `Charge ${money(showQuote.total)}` : "Charge"}
            </button>
          </div>
        )}
      </div>
    );
  }

  return (
    <ShopShell
      shop={shop}
      active="/sell"
      title="Sell"
      subtitle={
        here
          ? `${here.device.name} · ${here.device.branch_name}`
          : "Ring up a sale on this register."
      }
      breadcrumb={["Sales", "Sell"]}
      compact
      actions={
        <div className="flex flex-wrap gap-2">
          {here && (
            <button
              onClick={() => {
                loadHeld();
                setDialog({ kind: "held" });
              }}
              className={SECONDARY}
            >
              <Icon name="pause" className="h-4 w-4" />
              On hold
              {held.length > 0 && (
                <span className="rounded-full bg-accent px-2 py-0.5 text-xs text-white">
                  {held.length}
                </span>
              )}
            </button>
          )}
          <Link href="/sales" className={SECONDARY}>
            <Icon name="receipt" className="h-4 w-4" />
            Sales history
          </Link>
        </div>
      }
    >
      {body}
      {dialog?.kind === "item" && (
        <ItemDialog
          hit={dialog.hit}
          value={dialog.index === null ? null : (lines[dialog.index] ?? null)}
          onClose={() => setDialog(null)}
          onSave={(choice) => {
            if (dialog.index === null) add(dialog.hit, choice);
            else change(dialog.index, choice);
            setDialog(null);
          }}
        />
      )}
      {dialog?.kind === "discount" && (
        <DiscountDialog
          named={named}
          title={
            dialog.index === null
              ? "Discount the whole sale"
              : `Discount: ${lines[dialog.index]?.product_name ?? ""}`
          }
          value={
            dialog.index === null
              ? cartDiscount
              : (lines[dialog.index]?.discount ?? null)
          }
          onClose={() => setDialog(null)}
          onSave={(d) => {
            if (dialog.index === null) setCartDiscount(d);
            else
              setLines((list) =>
                list.map((l, i) =>
                  i === dialog.index ? { ...l, discount: d } : l,
                ),
              );
            setDialog(null);
          }}
        />
      )}
      {dialog?.kind === "customer" && (
        <CustomerPicker
          request={request}
          onClose={() => setDialog(null)}
          onPick={(person) => {
            setCustomer(person);
            setRedeem(0);
            setDialog(null);
          }}
        />
      )}
      {dialog?.kind === "hold" && (
        <HoldDialog
          suggested={customer?.name ?? ""}
          total={showQuote ? money(showQuote.total) : ""}
          onClose={() => setDialog(null)}
          onHold={holdSale}
        />
      )}
      {dialog?.kind === "held" && (
        <HeldList
          items={held}
          onClose={() => setDialog(null)}
          onResume={resumeSale}
          onDelete={async (item) => {
            const ok = await feedback.confirm({
              title: "Delete this held sale?",
              message: `${item.name ?? item.summary} · ${money(item.total)}`,
              confirmLabel: "Delete",
              danger: true,
            });
            if (!ok) return;
            const result = await request("DELETE", `register/held/${item.id}`);
            if (result.error) feedback.toast(result.error, "error");
            loadHeld();
          }}
        />
      )}
      {dialog?.kind === "pay" && showQuote && payments && (
        <PayDialog
          quote={showQuote}
          settings={payments}
          ageRules={ageRules}
          drawerOpen={drawerOpen}
          terminal={terminal}
          request={request}
          tips={tipsOn ? payments.tips : null}
          tip={tip}
          onTip={setTip}
          onClose={() => {
            setTip("0");
            setDialog(null);
          }}
          submit={(extra) =>
            request<Sale>("POST", "register/sales", { ...cartBody, ...extra })
          }
          onDone={finished}
        />
      )}
    </ShopShell>
  );
}

/** The customer's points: what this sale earns, and Use points for money off. */
function PointsBar({
  quote,
  rules,
  redeem,
  onRedeem,
}: {
  quote: Quote;
  rules: RewardRules;
  redeem: number;
  onRedeem: (points: number) => void;
}) {
  const balance = quote.points_balance ?? 0;
  const value = Number(rules.reward_value);
  // Before this reward: what's left to pay before tax.
  const room =
    Number(quote.subtotal) - (Number(quote.discount) - Number(quote.reward));
  const rewards = Math.min(
    Math.floor(balance / rules.reward_points),
    value > 0 ? Math.floor((room + 0.0001) / value) : 0,
  );
  return (
    <div className="mt-2 flex items-center gap-3 rounded-xl bg-amber-50 px-3 py-2">
      <Icon name="sparkles" className="h-4 w-4 shrink-0 text-amber-600" />
      <p className="min-w-0 flex-1 text-xs text-amber-800">
        <b>{balance.toLocaleString("en-US")} points</b>
        {quote.points_earned > 0 && <> · earns {quote.points_earned} more</>}
      </p>
      {redeem > 0 ? (
        <button
          onClick={() => onRedeem(0)}
          className="text-xs font-semibold text-amber-800 hover:underline"
        >
          Don&apos;t use points
        </button>
      ) : (
        <button
          onClick={() => onRedeem(rewards * rules.reward_points)}
          disabled={rewards < 1}
          title={
            rewards < 1
              ? `${rules.reward_points} points are needed for ${money(rules.reward_value)} off`
              : undefined
          }
          className="rounded-lg bg-white px-2.5 py-1 text-xs font-semibold text-amber-800 ring-1 ring-amber-200 hover:bg-amber-100 disabled:opacity-40"
        >
          {rewards < 1
            ? "Not enough to use"
            : `Use ${rewards * rules.reward_points} for ${money((rewards * value).toFixed(2))} off`}
        </button>
      )}
    </div>
  );
}

function Total({
  label,
  value,
  raw,
  good,
}: {
  label: string;
  value: string | undefined;
  raw?: boolean;
  good?: boolean;
}) {
  return (
    <div
      className={`flex items-center justify-between ${good ? "font-semibold text-emerald-600" : "text-slate-600"}`}
    >
      <span>{label}</span>
      <span className="tabular-nums">
        {value === undefined ? "…" : raw ? value : money(value)}
      </span>
    </div>
  );
}

type Request = ReturnType<typeof useShop>["request"];

/** Touch screens: focusing the search box after a tap would open the on-screen keyboard. */
const hasMouse = () => window.matchMedia("(pointer: fine)").matches;

/** Scan (a barcode scanner types the code and Enter), search by name, or tap a best seller. */
function ItemSearch({
  branchId,
  onPick,
  shop,
}: {
  branchId: string | null;
  onPick: (hit: VariantHit) => void;
  shop: Shop;
}) {
  const { request } = shop;
  const canAdd = can(shop.me, "products.add");
  // What was scanned and no item has: the form to add it.
  const [adding, setAdding] = useState<string | null>(null);
  const box = useRef<HTMLInputElement>(null);
  const [text, setText] = useState("");
  const [hits, setHits] = useState<VariantHit[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [quick, setQuick] = useState<VariantHit[]>([]);

  useEffect(() => {
    if (hasMouse()) box.current?.focus();
  }, []);

  // A scan or typing with nothing selected goes to the search box.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key.length !== 1 || event.key === " ") return;
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      const at = event.target as HTMLElement | null;
      if (at?.closest("input, textarea, select, [contenteditable=true]"))
        return;
      if (document.querySelector("[role=dialog]")) return;
      box.current?.focus();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (!branchId) return;
    let active = true;
    request<VariantHit[]>("GET", "register/quick-items").then((result) => {
      if (active) setQuick(result.data ?? []);
    });
    return () => {
      active = false;
    };
  }, [branchId, request]);

  function pick(hit: VariantHit) {
    onPick(hit);
    if (hasMouse()) box.current?.focus();
  }

  const find = useCallback(
    async (search: string) => {
      const params = new URLSearchParams({
        search,
        limit: "24",
        on_pos: "true",
      });
      if (branchId) params.set("branch_id", branchId);
      const result = await request<VariantHit[]>(
        "GET",
        `variants?${params.toString()}`,
      );
      return result.data ?? [];
    },
    [branchId, request],
  );

  useEffect(() => {
    const search = text.trim();
    if (search.length < 2) return;
    let active = true;
    const timer = setTimeout(async () => {
      const found = await find(search);
      if (active) setHits(found);
    }, 250);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [text, find]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const search = text.trim();
    if (!search) return;
    const found = await find(search);
    const lower = search.toLowerCase();
    const exact = found.filter(
      (h) =>
        h.pack ||
        h.barcode?.toLowerCase() === lower ||
        h.sku?.toLowerCase() === lower,
    );
    if (exact.length === 1 || found.length === 1) {
      onPick(exact[0] ?? found[0]);
      setText("");
      setHits([]);
      setMessage(null);
    } else if (found.length === 0) {
      setMessage(`Nothing found for “${search}”.`);
      setHits([]);
      if (canAdd && looksScanned(search)) {
        setAdding(search);
        return;
      }
    } else {
      setHits(found);
    }
    box.current?.focus();
  }

  const searching = text.trim().length >= 2;
  const shown = searching ? hits : quick;

  return (
    <Card flush className="lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
      <div className="space-y-4 p-4">
        <form onSubmit={submit} className="relative">
          <Icon
            name="search"
            className="pointer-events-none absolute left-3 top-4 h-4 w-4 text-muted"
          />
          <input
            ref={box}
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              setMessage(null);
            }}
            aria-label="Scan or search items"
            placeholder="Scan a barcode, or search by name or SKU"
            className={`${INPUT} h-12 pl-9 text-base`}
          />
        </form>
        {message && (
          <p className="text-sm text-muted">
            {message}{" "}
            {canAdd && (
              <button
                type="button"
                onClick={() => setAdding(text.trim())}
                className="font-semibold text-accent hover:underline"
              >
                Add it as a new product
              </button>
            )}
          </p>
        )}
        {adding && (
          <NewItemDialog
            shop={shop}
            text={adding}
            branchId={branchId}
            askStock
            onClose={() => setAdding(null)}
            onCreated={(hit) => {
              setAdding(null);
              setText("");
              setMessage(null);
              pick(hit);
            }}
          />
        )}
        {!searching && quick.length > 0 && (
          <h2 className="text-sm font-semibold text-muted">Quick add</h2>
        )}
        {shown.length > 0 && (
          <div className="grid grid-cols-[repeat(auto-fill,minmax(150px,1fr))] gap-2.5">
            {shown.map((hit) => (
              <ItemTile
                key={hit.variant_id}
                hit={hit}
                onPick={() => pick(hit)}
              />
            ))}
          </div>
        )}
      </div>
    </Card>
  );
}

/** One tap adds it to the sale. */
function ItemTile({ hit, onPick }: { hit: VariantHit; onPick: () => void }) {
  const out = hit.track_stock && Number(hit.stock) <= 0;
  const off = hit.available === false;
  return (
    <button
      type="button"
      onClick={onPick}
      aria-disabled={off}
      style={hit.color ? { borderLeft: `4px solid ${hit.color}` } : undefined}
      className={`${off ? "opacity-50" : ""} flex min-h-24 flex-col justify-between gap-2 rounded-xl border border-slate-100 bg-slate-50 p-3 text-left hover:border-accent hover:bg-accent/5 active:bg-accent/10`}
    >
      <span className="flex items-start gap-2">
        {hit.thumbnail && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={hit.thumbnail}
            alt=""
            className="h-10 w-10 shrink-0 rounded-lg object-cover"
          />
        )}
        <span className="line-clamp-3 min-w-0 text-sm font-semibold leading-snug text-navy">
          {itemName(hit.product_name, hit.variant_name)}
          {hit.pack && hit.pack.units > 1 && (
            <span className="block text-xs font-normal text-muted">
              {hit.pack.name} of {hit.pack.units}
            </span>
          )}
        </span>
      </span>
      <span className="flex flex-wrap items-baseline justify-between gap-x-2">
        <span className="text-sm font-bold tabular-nums text-navy">
          {hit.price_type === "variable" ? "Type price" : money(hit.price)}
        </span>
        {off && !out ? (
          <span className="text-xs font-semibold text-rose-600">
            Unavailable
          </span>
        ) : null}
        {hit.track_stock && (out || !off) && (
          <span
            className={`text-xs ${out ? "font-semibold text-rose-600" : "text-muted"}`}
          >
            {out ? "Out of stock" : `${qty(hit.stock)} left`}
          </span>
        )}
      </span>
    </button>
  );
}

function Dialog({
  title,
  onClose,
  children,
  wide,
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
  wide?: boolean;
}) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div
        className="absolute inset-0 bg-overlay backdrop-blur-sm"
        onClick={onClose}
      />
      <div
        className={`dialog-in relative max-h-[92vh] w-full ${wide ? "max-w-xl" : "max-w-md"} space-y-4 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl`}
      >
        <h2 className="text-lg font-bold text-navy">{title}</h2>
        {children}
      </div>
    </div>,
    document.body,
  );
}

function HoldDialog({
  suggested,
  total,
  onClose,
  onHold,
}: {
  suggested: string;
  total: string;
  onClose: () => void;
  onHold: (name: string) => Promise<void>;
}) {
  const [name, setName] = useState(suggested);
  const [busy, setBusy] = useState(false);
  return (
    <Dialog
      title={`Hold this sale${total ? ` · ${total}` : ""}`}
      onClose={onClose}
    >
      <form
        className="space-y-4"
        onSubmit={async (event) => {
          event.preventDefault();
          setBusy(true);
          await onHold(name);
          setBusy(false);
        }}
      >
        <label className="block space-y-1.5 text-sm">
          <span className="font-semibold text-navy">Name it (optional)</span>
          <input
            autoFocus
            value={name}
            maxLength={60}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Mike, or red hoodie"
            className={INPUT}
          />
          <span className="block text-xs text-muted">
            Any register at this location can pick it up again. Stock isn&apos;t
            held for it.
          </span>
        </label>
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className={SECONDARY}>
            Cancel
          </button>
          <button type="submit" disabled={busy} className={PRIMARY}>
            Put on hold
          </button>
        </div>
      </form>
    </Dialog>
  );
}

function HeldList({
  items,
  onClose,
  onResume,
  onDelete,
}: {
  items: HeldSale[];
  onClose: () => void;
  onResume: (item: HeldSale) => Promise<void>;
  onDelete: (item: HeldSale) => Promise<void>;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  return (
    <Dialog title="Sales on hold" onClose={onClose} wide>
      {items.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted">
          Nothing on hold at this location.
        </p>
      ) : (
        <ul className="divide-y divide-slate-100">
          {items.map((item) => (
            <li key={item.id} className="flex items-center gap-3 py-3">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold text-navy">
                  {item.name ?? item.customer_name ?? item.summary}
                </p>
                {(item.name || item.customer_name) && (
                  <p className="truncate text-xs text-slate-500">
                    {item.summary}
                  </p>
                )}
                <p className="text-xs text-muted">
                  {[
                    `${qty(item.item_count)} items`,
                    item.cashier,
                    item.register_name,
                    ago(item.created_at),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </div>
              <span className="text-sm font-bold tabular-nums text-navy">
                {money(item.total)}
              </span>
              <button
                aria-label={`Delete ${item.name ?? "held sale"}`}
                onClick={() => onDelete(item)}
                className="rounded-lg p-2 text-muted hover:bg-rose-50 hover:text-rose-600"
              >
                <Icon name="trash" className="h-4 w-4" />
              </button>
              <button
                disabled={busy !== null}
                onClick={async () => {
                  setBusy(item.id);
                  await onResume(item);
                  setBusy(null);
                }}
                className={`${PRIMARY} h-10 px-4`}
              >
                Resume
              </button>
            </li>
          ))}
        </ul>
      )}
    </Dialog>
  );
}

/** The price of an item without a fixed one, and what is added to it. */
function ItemDialog({
  hit,
  value,
  onClose,
  onSave,
}: {
  hit: VariantHit;
  /** The line as it is, when changing it. */
  value: Choice | null;
  onClose: () => void;
  onSave: (choice: Choice) => void;
}) {
  const variable = hit.price_type === "variable";
  const groups = choices(hit);
  const [price, setPrice] = useState(value?.price ?? "");
  const [picked, setPicked] = useState<Record<string, number>>(() =>
    Object.fromEntries(
      (value?.modifiers ?? []).map((m) => [m.modifier_id, m.quantity]),
    ),
  );
  const countIn = (group: ModifierPick) =>
    group.modifiers.reduce((sum, m) => sum + (picked[m.id] ?? 0), 0);

  function tap(group: ModifierPick, id: string) {
    setPicked((now) => {
      const count = countIn(group);
      const max = group.max_allowed;
      // Only one can be picked: another tap changes it, or takes it off.
      if (max === 1) {
        const rest = { ...now };
        for (const m of group.modifiers) delete rest[m.id];
        return now[id] ? rest : { ...rest, [id]: 1 };
      }
      if (max !== null && count >= max) return now;
      return { ...now, [id]: (now[id] ?? 0) + 1 };
    });
  }

  function less(id: string) {
    setPicked((now) => ({ ...now, [id]: Math.max((now[id] ?? 0) - 1, 0) }));
  }

  const extra = groups
    .flatMap((g) => g.modifiers)
    .reduce((sum, m) => sum + cents(m.price) * (picked[m.id] ?? 0), 0);
  const base = cents(variable ? price || "0" : hit.price);
  const ready =
    (!variable || base > 0) && groups.every((g) => countIn(g) >= least(g));

  function rule(group: ModifierPick): string {
    const min = least(group);
    const max = group.max_allowed;
    if (min && max === min) return `Pick ${min}`;
    if (min) return `Pick at least ${min}${max ? `, up to ${max}` : ""}`;
    return max ? `Optional, up to ${max}` : "Optional";
  }

  return (
    <Dialog
      title={itemName(hit.product_name, hit.variant_name)}
      onClose={onClose}
      wide={groups.length > 0}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!ready) return;
          onSave({
            price: variable ? (base / 100).toFixed(2) : null,
            modifiers: groups
              .flatMap((g) => g.modifiers)
              .filter((m) => (picked[m.id] ?? 0) > 0)
              .map((m) => ({ modifier_id: m.id, quantity: picked[m.id] })),
          });
        }}
        className="space-y-5"
      >
        {variable && (
          <label className="block text-sm font-semibold text-navy">
            Price
            <span className="relative mt-1.5 block">
              <span className="absolute left-3 top-1/2 -translate-y-1/2 text-muted">
                $
              </span>
              <input
                autoFocus
                inputMode="decimal"
                value={price}
                onChange={(e) =>
                  setPrice(e.target.value.replace(/[^\d.]/g, ""))
                }
                placeholder="0.00"
                className={`${INPUT} pl-7 font-normal`}
              />
            </span>
          </label>
        )}
        {groups.map((group) => (
          <fieldset key={group.id} className="space-y-2">
            <legend className="flex w-full items-baseline justify-between gap-3">
              <span className="text-sm font-semibold text-navy">
                {group.name}
              </span>
              <span
                className={`text-xs ${countIn(group) < least(group) ? "font-semibold text-amber-700" : "text-muted"}`}
              >
                {rule(group)}
              </span>
            </legend>
            <div className="grid gap-2 sm:grid-cols-2">
              {group.modifiers.map((m) => {
                const count = picked[m.id] ?? 0;
                return (
                  <div
                    key={m.id}
                    className={`flex items-stretch overflow-hidden rounded-xl ring-1 ${count ? "bg-accent/5 ring-2 ring-accent" : "ring-slate-200"} ${m.available ? "" : "opacity-50"}`}
                  >
                    <button
                      type="button"
                      disabled={!m.available}
                      aria-pressed={count > 0}
                      onClick={() => tap(group, m.id)}
                      className="flex min-h-12 min-w-0 flex-1 items-center justify-between gap-2 px-3 py-2 text-left text-sm hover:bg-slate-50 disabled:hover:bg-transparent"
                    >
                      <span className="font-semibold text-navy">
                        {m.name}
                        {count > 1 && ` x${count}`}
                      </span>
                      <span className="shrink-0 text-xs tabular-nums text-muted">
                        {!m.available
                          ? "Unavailable"
                          : Number(m.price)
                            ? `+${money(m.price)}`
                            : "Free"}
                      </span>
                    </button>
                    {count > 0 && (
                      <button
                        type="button"
                        aria-label={`One less ${m.name}`}
                        onClick={() => less(m.id)}
                        className="w-11 border-l border-slate-200 text-lg font-bold text-navy hover:bg-slate-50"
                      >
                        −
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </fieldset>
        ))}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className={SECONDARY}>
            Cancel
          </button>
          <button type="submit" disabled={!ready} className={PRIMARY}>
            {value ? "Save" : "Add"} {money(((base + extra) / 100).toFixed(2))}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

function DiscountDialog({
  named,
  title,
  value,
  onClose,
  onSave,
}: {
  /** The shop's own discounts, to pick by name. */
  named: SavedDiscount[];
  title: string;
  value: Discount | null;
  onClose: () => void;
  onSave: (d: Discount | null) => void;
}) {
  const [kind, setKind] = useState<Discount["kind"]>(value?.kind ?? "percent");
  const [amount, setAmount] = useState(value?.value ?? "");
  return (
    <Dialog title={title} onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const n = Number(amount);
          onSave(n > 0 ? { kind, value: n.toFixed(2) } : null);
        }}
        className="space-y-4"
      >
        {named.length > 0 && (
          <div className="grid max-h-60 grid-cols-2 gap-2 overflow-y-auto p-0.5">
            {named.map((d) => (
              <button
                key={d.id}
                type="button"
                onClick={() => onSave({ kind: d.kind, value: d.value })}
                className="flex min-h-11 items-center justify-between gap-2 rounded-xl px-3 py-2 text-left text-sm font-semibold text-navy ring-1 ring-slate-200 hover:bg-slate-50"
              >
                {d.name}
                <span className="shrink-0 text-xs text-muted">
                  {d.kind === "percent"
                    ? `${Number(d.value)}%`
                    : money(d.value)}
                </span>
              </button>
            ))}
          </div>
        )}
        <div className="flex gap-2">
          {(["percent", "amount"] as const).map((k) => (
            <button
              key={k}
              type="button"
              onClick={() => setKind(k)}
              className={`h-10 flex-1 rounded-xl text-sm font-semibold ring-1 ${kind === k ? "bg-accent text-white ring-accent" : "text-navy ring-slate-200"}`}
            >
              {k === "percent" ? "Percent (%)" : "Amount ($)"}
            </button>
          ))}
        </div>
        <input
          autoFocus
          inputMode="decimal"
          aria-label="Discount"
          value={amount}
          onChange={(e) => setAmount(e.target.value.replace(/[^\d.]/g, ""))}
          placeholder={kind === "percent" ? "10" : "5.00"}
          className={INPUT}
        />
        <p className="text-xs text-muted">
          Without the discount permission, a manager types their PIN when you
          charge.
        </p>
        <div className="flex justify-end gap-2">
          {value && (
            <button
              type="button"
              onClick={() => onSave(null)}
              className={`${SECONDARY} mr-auto text-rose-600`}
            >
              Remove
            </button>
          )}
          <button type="button" onClick={onClose} className={SECONDARY}>
            Cancel
          </button>
          <button type="submit" className={PRIMARY}>
            Apply
          </button>
        </div>
      </form>
    </Dialog>
  );
}

function CustomerPicker({
  request,
  onClose,
  onPick,
}: {
  request: Request;
  onClose: () => void;
  onPick: (p: Person) => void;
}) {
  const [text, setText] = useState("");
  const [found, setFound] = useState<CustomerPage["items"]>([]);
  useEffect(() => {
    const search = text.trim();
    if (search.length < 2) return;
    let active = true;
    const timer = setTimeout(async () => {
      const result = await request<CustomerPage>(
        "GET",
        `customers?search=${encodeURIComponent(search)}&page_size=8`,
      );
      if (active) setFound(result.data?.items ?? []);
    }, 250);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [text, request]);
  const shown = text.trim().length >= 2 ? found : [];
  return (
    <Dialog title="Add a customer" onClose={onClose}>
      <input
        autoFocus
        value={text}
        onChange={(e) => setText(e.target.value)}
        aria-label="Search customers"
        placeholder="Name, phone or email"
        className={INPUT}
      />
      <ul className="divide-y divide-slate-100">
        {shown.map((c) => (
          <li key={c.id}>
            <button
              onClick={() => onPick({ id: c.id, name: c.name })}
              className="flex w-full items-center justify-between gap-3 py-2.5 text-left hover:bg-slate-50"
            >
              <span className="text-sm font-semibold text-navy">{c.name}</span>
              <span className="text-xs text-muted">
                {c.phone ?? c.email ?? ""}
              </span>
            </button>
          </li>
        ))}
        {text.trim().length >= 2 && shown.length === 0 && (
          <li className="py-3 text-sm text-muted">No customers found.</li>
        )}
      </ul>
      <div className="flex justify-between gap-2">
        <Link href="/customers" className="text-sm font-semibold text-accent">
          New customer
        </Link>
        <button onClick={onClose} className={SECONDARY}>
          Cancel
        </button>
      </div>
    </Dialog>
  );
}

type Extra = {
  payments: PaymentIn[];
  age?: { method: "scanned" | "entered"; birth_date: string } | null;
  approval_pin?: string | null;
};

function PayDialog({
  quote,
  settings,
  ageRules,
  drawerOpen,
  terminal,
  request,
  tips,
  tip,
  onTip,
  onClose: close,
  submit,
  onDone,
}: {
  quote: Quote;
  settings: PaymentSettings;
  ageRules: AgeCheckSettings | null;
  drawerOpen: boolean;
  terminal: Terminal | null;
  request: ReturnType<typeof useShop>["request"];
  tips: PaymentSettings["tips"] | null;
  tip: string;
  onTip: (dollars: string) => void;
  onClose: () => void;
  submit: (extra: Extra) => Promise<{
    data: Sale | null;
    error: string | null;
    code?: string;
  }>;
  onDone: (sale: Sale) => void;
}) {
  const methods = settings.methods.filter((m) => m.enabled);
  const [paid, setPaid] = useState<PaymentIn[]>([]);
  const [method, setMethod] = useState(
    methods.find((m) => m.key === "cash" && drawerOpen)?.key ??
      methods.find((m) => m.key !== "cash")?.key ??
      "cash",
  );
  const [amount, setAmount] = useState("");
  const [age, setAge] = useState<Extra["age"]>(null);
  const [step, setStep] = useState<"pay" | "age" | "pin">("pay");
  const [pin, setPin] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [card, setCard] = useState<CardPayment | null>(null);
  const [customTip, setCustomTip] = useState("");
  // The total waits for the server to add a new tip.
  const syncing = Number(quote.tip).toFixed(2) !== Number(tip).toFixed(2);
  // Amount to send to the card machine once the ID is checked.
  const [toSend, setToSend] = useState<number | null>(null);

  const allCash = [...paid.map((p) => p.method), method].every(
    (m) => m === "cash",
  );
  const due = cents(allCash ? quote.cash_total : quote.total);
  const paidSoFar = paid.reduce((sum, p) => sum + cents(p.amount), 0);
  const left = Math.max(due - paidSoFar, 0);
  const typed = amount === "" ? left : cents(amount);
  const isCash = method === "cash";
  const onMachine = method === "card" && Boolean(terminal?.ready);

  // Leaving without a sale: give back what the card machine already took.
  async function onClose() {
    for (const p of paid) {
      if (p.card_payment_id) {
        await request(
          "POST",
          `register/card-payments/${p.card_payment_id}/void`,
        );
      }
    }
    close();
  }

  async function sendToMachine(value: number, checked = age) {
    if (value <= 0) return;
    if (value > left) {
      setError(`That's more than the ${dollars(left)} left to pay.`);
      return;
    }
    // Check the ID before the card is charged, not after.
    if (quote.needs_age_check && !checked) {
      setToSend(value);
      setStep("age");
      return;
    }
    setError(null);
    setBusy(true);
    const result = await request<CardPayment>(
      "POST",
      "register/card-payments",
      {
        amount: dollars(value),
      },
    );
    setBusy(false);
    if (!result.data) {
      setError(result.error ?? "Couldn't reach the card machine.");
      return;
    }
    setAmount("");
    setCard(result.data);
  }

  // Ask for the machine's answer every second while it waits.
  const waitingId = card?.status === "waiting" ? card.id : null;
  useEffect(() => {
    if (!waitingId) return;
    const timer = setInterval(async () => {
      const result = await request<CardPayment>(
        "GET",
        `register/card-payments/${waitingId}`,
      );
      const now = result.data;
      if (!now || now.status === "waiting") return;
      clearInterval(timer);
      setCard(null);
      if (now.status !== "approved") {
        setError(now.message ?? "The card didn't go through.");
        return;
      }
      setPaid((before) => {
        const next = [
          ...before,
          {
            method: "card",
            amount: now.amount,
            card_payment_id: now.id,
            reference: cardWords(now),
          },
        ];
        const total = next.reduce((sum, p) => sum + cents(p.amount), 0);
        if (total >= due) setTimeout(() => finish(next), 0);
        return next;
      });
    }, 1000);
    return () => clearInterval(timer);
    // finish/due are read when the answer comes; the timer only restarts for a new payment.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [waitingId, request]);

  async function cancelCard() {
    if (!card) return;
    const result = await request<CardPayment>(
      "POST",
      `register/card-payments/${card.id}/cancel`,
    );
    const now = result.data;
    setCard(null);
    if (now?.status === "approved") {
      // It went through just before the cancel: keep it.
      setPaid((before) => [
        ...before,
        {
          method: "card",
          amount: now.amount,
          card_payment_id: now.id,
          reference: cardWords(now),
        },
      ]);
      return;
    }
    setError("Cancelled. Nothing was charged.");
  }

  async function finish(payments: PaymentIn[], ageNow = age, pinNow = pin) {
    if (quote.needs_age_check && !ageNow) {
      setPaid(payments);
      setStep("age");
      return;
    }
    setBusy(true);
    setError(null);
    const result = await submit({
      payments,
      age: ageNow,
      approval_pin: pinNow || null,
    });
    setBusy(false);
    if (result.data) {
      onDone(result.data);
      return;
    }
    setPaid(payments);
    // Ended overnight while this page stayed open: ask to start today's.
    if (result.code === "drawer_closed")
      window.dispatchEvent(new Event(ASK_DRAWER));
    if (
      result.code === "approval_needed" ||
      result.code === "invalid_approval"
    ) {
      setStep("pin");
      setPin("");
      setError(result.code === "invalid_approval" ? result.error : null);
      return;
    }
    if (result.code === "too_young" || result.code === "no_birth_date") {
      setAge(null);
      setStep("age");
    }
    setError(result.error);
  }

  function take(value: number, tendered?: number) {
    if (value <= 0) return;
    if (isCash && !drawerOpen) {
      setError("Start the cash drawer to take cash.");
      return;
    }
    const applied = Math.min(value, left);
    const payment: PaymentIn = {
      method,
      amount: dollars(applied),
      tendered: isCash ? dollars(tendered ?? value) : null,
    };
    if (!isCash && value > left) {
      setError(`That's more than the ${dollars(left)} left to pay.`);
      return;
    }
    const next = [...paid, payment];
    setAmount("");
    setError(null);
    if (paidSoFar + applied >= due) finish(next);
    else setPaid(next);
  }

  const quick = isCash
    ? [left, ...settings.quick_cash.map((d) => d * 100).filter((c) => c > left)]
        .filter((v, i, list) => list.indexOf(v) === i)
        .slice(0, 6)
    : [];

  if (step === "age") {
    return (
      <AgeCheck
        minimum={quote.minimum_age}
        allowManual={ageRules?.allow_manual_entry ?? true}
        error={error}
        onClose={onClose}
        onChecked={(checked) => {
          setAge(checked);
          setError(null);
          if (toSend !== null) {
            setStep("pay");
            setToSend(null);
            sendToMachine(toSend, checked);
            return;
          }
          finish(paid, checked);
        }}
      />
    );
  }

  if (card) {
    return (
      <Dialog
        title={`Charge ${money(card.amount)} on the card machine`}
        onClose={cancelCard}
      >
        <div className="flex flex-col items-center gap-4 py-6 text-center">
          <span className="flex h-16 w-16 animate-pulse items-center justify-center rounded-2xl bg-accent/10 text-accent">
            <Icon name="card" className="h-8 w-8" />
          </span>
          <p className="text-base font-semibold text-navy">
            Ask the customer to tap, insert or swipe their card
          </p>
          <p className="text-sm text-muted">
            Waiting on {card.terminal_name ?? "the card machine"}…
          </p>
        </div>
        <div className="flex justify-end">
          <button type="button" onClick={cancelCard} className={SECONDARY}>
            Cancel
          </button>
        </div>
      </Dialog>
    );
  }

  if (step === "pin") {
    return (
      <Dialog title="Manager approval" onClose={onClose}>
        <p className="text-sm text-muted">
          A discount needs a manager. Ask a manager to type their PIN.
        </p>
        {error && (
          <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-600">
            {error}
          </p>
        )}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            finish(paid, age, pin);
          }}
          className="space-y-4"
        >
          <input
            autoFocus
            type="password"
            inputMode="numeric"
            maxLength={4}
            aria-label="Manager PIN"
            value={pin}
            onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))}
            className={`${INPUT} text-center text-2xl tracking-[0.5em]`}
          />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={onClose} className={SECONDARY}>
              Cancel
            </button>
            <button disabled={pin.length !== 4 || busy} className={PRIMARY}>
              Approve
            </button>
          </div>
        </form>
      </Dialog>
    );
  }

  return (
    <Dialog title={`Charge ${money(dollars(due))}`} onClose={onClose} wide>
      {error && (
        <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-600">
          {error}
        </p>
      )}
      {tips && paid.length === 0 && (
        <TipPicker
          tips={tips}
          base={Number(quote.total) - Number(quote.tip)}
          tip={tip}
          custom={customTip}
          onCustom={setCustomTip}
          onTip={(value) => {
            setError(null);
            onTip(value);
          }}
        />
      )}
      {paid.length > 0 && (
        <ul className="space-y-1 rounded-xl bg-slate-50 p-3 text-sm">
          {paid.map((p, i) => (
            <li key={i} className="flex justify-between">
              <span>
                {methods.find((m) => m.key === p.method)?.name ?? p.method}
                {p.reference && (
                  <span className="ml-2 text-xs text-muted">{p.reference}</span>
                )}
              </span>
              <span className="tabular-nums">{money(p.amount)}</span>
            </li>
          ))}
          <li className="flex justify-between font-semibold text-navy">
            <span>Left to pay</span>
            <span className="tabular-nums">{money(dollars(left))}</span>
          </li>
        </ul>
      )}
      <div className="flex flex-wrap gap-2">
        {methods.map((m) => (
          <button
            key={m.key}
            type="button"
            onClick={() => {
              setMethod(m.key);
              setAmount("");
              setError(null);
            }}
            disabled={m.key === "cash" && !drawerOpen}
            title={
              m.key === "cash" && !drawerOpen
                ? "Start the cash drawer first"
                : undefined
            }
            className={`h-11 min-w-24 flex-1 rounded-xl px-3 text-sm font-semibold ring-1 disabled:opacity-40 ${method === m.key ? "bg-accent text-white ring-accent" : "text-navy ring-slate-200 hover:bg-slate-50"}`}
          >
            {m.name}
          </button>
        ))}
      </div>
      {isCash && (
        <div className="grid grid-cols-3 gap-2">
          {quick.map((value) => (
            <button
              key={value}
              type="button"
              disabled={busy || syncing}
              onClick={() => take(left, value)}
              className="h-12 rounded-xl bg-slate-50 text-sm font-bold text-navy ring-1 ring-slate-200 hover:bg-slate-100"
            >
              {value === left
                ? `Exact ${money(dollars(value))}`
                : money(dollars(value))}
            </button>
          ))}
        </div>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (isCash) take(Math.min(typed, left) || left, typed);
          else if (onMachine) sendToMachine(typed);
          else take(typed);
        }}
        className="space-y-3"
      >
        <label className="block text-sm font-semibold text-navy">
          {isCash ? "Cash handed over" : "Amount"}
          <input
            inputMode="decimal"
            value={amount}
            onChange={(e) => setAmount(e.target.value.replace(/[^\d.]/g, ""))}
            placeholder={dollars(left)}
            className={`${INPUT} mt-1.5 text-lg`}
          />
        </label>
        {isCash && typed > left && (
          <p className="text-lg font-bold text-emerald-600">
            Change: {money(dollars(typed - left))}
          </p>
        )}
        {method === "card" && terminal && !terminal.ready && (
          <p className="text-xs text-amber-700">
            {terminal.name} isn&apos;t switched on yet: take the card on the
            machine, then record it here.
          </p>
        )}
        {quote.needs_age_check && !age && (
          <p className="flex items-center gap-2 text-xs text-amber-700">
            <Icon name="shield" className="h-4 w-4" />
            {quote.minimum_age}+ items: you&apos;ll check the customer&apos;s ID
            next.
          </p>
        )}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className={SECONDARY}>
            Cancel
          </button>
          <button disabled={busy || syncing} className={PRIMARY}>
            {busy
              ? "Saving…"
              : syncing
                ? "Adding tip…"
                : onMachine
                  ? `Send ${money(dollars(Math.min(typed, left)))} to ${terminal?.name ?? "card machine"}`
                  : !isCash && typed < left
                    ? `Take ${money(dollars(typed))}`
                    : "Complete sale"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

/** Tip buttons (percent of the total), a custom amount, or no tip. */
function TipPicker({
  tips,
  base,
  tip,
  custom,
  onCustom,
  onTip,
}: {
  tips: PaymentSettings["tips"];
  base: number;
  tip: string;
  custom: string;
  onCustom: (value: string) => void;
  onTip: (dollars: string) => void;
}) {
  const chosen = Number(tip);
  const options = tips.percents.map((p) => ({
    percent: p,
    amount: (Math.round(base * p) / 100).toFixed(2),
  }));
  const button = (on: boolean) =>
    `h-12 min-w-20 flex-1 rounded-xl px-2 text-sm font-semibold ring-1 ${on ? "bg-accent text-white ring-accent" : "text-navy ring-slate-200 hover:bg-slate-50"}`;
  return (
    <div className="space-y-2">
      <p className="text-sm font-semibold text-navy">Tip</p>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => {
            onCustom("");
            onTip("0");
          }}
          className={button(chosen === 0)}
        >
          No tip
        </button>
        {options.map((o) => (
          <button
            key={o.percent}
            type="button"
            onClick={() => {
              onCustom("");
              onTip(o.amount);
            }}
            className={button(
              !custom && chosen > 0 && Number(o.amount) === chosen,
            )}
          >
            {o.percent}%
            <span className="block text-xs font-normal opacity-80">
              {money(o.amount)}
            </span>
          </button>
        ))}
        {tips.allow_custom && (
          <input
            inputMode="decimal"
            aria-label="Custom tip"
            placeholder="Other $"
            value={custom}
            onChange={(e) => {
              const value = e.target.value.replace(/[^\d.]/g, "");
              onCustom(value);
              onTip(
                value && Number(value) > 0 ? Number(value).toFixed(2) : "0",
              );
            }}
            className={`h-12 w-28 rounded-xl border px-3 text-sm ${custom ? "border-accent" : "border-slate-200"}`}
          />
        )}
      </div>
    </div>
  );
}

function AgeCheck({
  minimum,
  allowManual,
  error,
  onClose,
  onChecked,
}: {
  minimum: number;
  allowManual: boolean;
  error: string | null;
  onClose: () => void;
  onChecked: (age: {
    method: "scanned" | "entered";
    birth_date: string;
  }) => void;
}) {
  const box = useRef<HTMLTextAreaElement>(null);
  const [scan, setScan] = useState("");
  const [birth, setBirth] = useState("");
  const [problem, setProblem] = useState<string | null>(error);
  const [manual, setManual] = useState(false);

  useEffect(() => {
    if (!manual) box.current?.focus();
  }, [manual]);

  useEffect(() => {
    if (!scan) return;
    const timer = setTimeout(() => {
      const card = readIdBarcode(scan);
      setScan("");
      if (!card?.birthday) {
        setProblem("Couldn't read that ID. Scan the big barcode on the back.");
        return;
      }
      const today = new Date().toISOString().slice(0, 10);
      if (card.expires && card.expires < today) {
        setProblem("This ID has expired. Ask for a valid ID.");
        return;
      }
      if (ageOn(card.birthday) < minimum) {
        setProblem(`Under ${minimum}. This sale can't go ahead.`);
        return;
      }
      onChecked({ method: "scanned", birth_date: card.birthday });
    }, 400);
    return () => clearTimeout(timer);
  }, [scan, minimum, onChecked]);

  return (
    <Dialog title={`Check ID: ${minimum}+ only`} onClose={onClose}>
      {problem && (
        <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-600">
          {problem}
        </p>
      )}
      {!manual ? (
        <div className="space-y-3 text-center">
          <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-accent/10 text-accent">
            <Icon name="shield" className="h-7 w-7" />
          </span>
          <p className="text-sm text-muted">
            Scan the barcode on the back of the driver&apos;s license or state
            ID.
          </p>
          <textarea
            ref={box}
            value={scan}
            onChange={(e) => {
              setProblem(null);
              setScan(e.target.value);
            }}
            aria-label="Scanner input"
            rows={2}
            className="w-full resize-none rounded-xl border border-dashed border-slate-300 bg-slate-50 px-3 py-2 text-center text-xs text-muted outline-none"
            placeholder="Waiting for the scanner…"
          />
          {allowManual && (
            <button
              type="button"
              onClick={() => setManual(true)}
              className="text-sm font-semibold text-accent hover:underline"
            >
              Can&apos;t scan? Type the date of birth
            </button>
          )}
        </div>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!birth) return;
            if (ageOn(birth) < minimum) {
              setProblem(`Under ${minimum}. This sale can't go ahead.`);
              return;
            }
            onChecked({ method: "entered", birth_date: birth });
          }}
          className="space-y-3"
        >
          <label className="block text-sm font-semibold text-navy">
            Date of birth on the ID
            <input
              type="date"
              autoFocus
              value={birth}
              onChange={(e) => {
                setBirth(e.target.value);
                setProblem(null);
              }}
              className={`${INPUT} mt-1.5`}
            />
          </label>
          <div className="flex justify-end">
            <button disabled={!birth} className={PRIMARY}>
              Confirm age
            </button>
          </div>
        </form>
      )}
      <div className="flex justify-end">
        <button type="button" onClick={onClose} className={SECONDARY}>
          Cancel
        </button>
      </div>
    </Dialog>
  );
}

function Done({
  sale,
  onNew,
  email,
}: {
  sale: Sale;
  onNew: () => void;
  email: (address: string) => Promise<void>;
}) {
  const [address, setAddress] = useState(sale.customer_email ?? "");
  const change = sale.payments.reduce((sum, p) => sum + cents(p.change), 0);
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
      <ReceiptPrintStyle />
      <Card>
        <div className="space-y-5 p-8 text-center">
          <span className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
            <Icon name="check" className="h-8 w-8" />
          </span>
          <div>
            <h2 className="text-2xl font-bold text-navy">
              {money(sale.total)} paid
            </h2>
            <p className="text-sm text-muted">Sale {sale.code}</p>
          </div>
          {change > 0 && (
            <p className="text-3xl font-bold text-emerald-600">
              Change {money(dollars(change))}
            </p>
          )}
          <div className="flex flex-wrap justify-center gap-2">
            <button onClick={() => window.print()} className={SECONDARY}>
              <Icon name="receipt" className="h-4 w-4" />
              Print receipt
            </button>
            <button autoFocus onClick={onNew} className={PRIMARY}>
              New sale
            </button>
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (address.trim()) email(address.trim());
            }}
            className="mx-auto flex max-w-sm gap-2"
          >
            <input
              type="email"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              aria-label="Email the receipt"
              placeholder="Email the receipt"
              className={INPUT}
            />
            <button className={SECONDARY}>Send</button>
          </form>
        </div>
      </Card>
      <Receipt sale={sale} />
    </div>
  );
}
