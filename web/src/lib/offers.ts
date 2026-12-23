/** Automatic discounts (Sales > Discounts; see backend app/modules/offers). */

export type OfferKind = "percent" | "amount" | "bundle" | "buy_get";

export type Offer = {
  id: string;
  name: string;
  kind: OfferKind;
  value: string;
  buy_qty: number;
  get_qty: number;
  applies_to: "all" | "categories" | "products";
  targets: { id: string; name: string }[];
  branch_ids: string[] | null;
  /** Names; empty = every location. */
  locations: string[];
  starts_on: string | null;
  ends_on: string | null;
  /** 0 = Monday; empty = every day. */
  days: number[];
  from_time: string | null;
  to_time: string | null;
  is_active: boolean;
  status: "on" | "scheduled" | "ended" | "off";
  sales: number;
  saved: string;
};

export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const price = (value: string | number) =>
  `$${Number(value).toFixed(2).replace(/\.00$/, "")}`;

/** "2 for $30", "Buy 2, get 1 free", "10% off". */
export function dealText(
  offer: Pick<Offer, "kind" | "buy_qty" | "get_qty"> & {
    value: string | number;
  },
): string {
  const value = Number(offer.value);
  if (offer.kind === "percent") return `${value}% off`;
  if (offer.kind === "amount") return `${price(value)} off each`;
  if (offer.kind === "bundle") return `${offer.buy_qty} for ${price(value)}`;
  return `Buy ${offer.buy_qty}, get ${offer.get_qty} ${value === 100 ? "free" : `at ${value}% off`}`;
}

function day(value: string): string {
  return new Date(`${value}T12:00`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function clock(value: string): string {
  return new Date(`2000-01-01T${value}`)
    .toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })
    .replace(":00", "");
}

/** "Dec 24, 2026 to Dec 31, 2026 · Fri, Sat · 4 PM to 6 PM", or "Always". */
export function whenText(offer: Offer): string {
  const dates =
    offer.starts_on && offer.ends_on
      ? `${day(offer.starts_on)} to ${day(offer.ends_on)}`
      : offer.starts_on
        ? `From ${day(offer.starts_on)}`
        : offer.ends_on
          ? `Until ${day(offer.ends_on)}`
          : "";
  return (
    [
      dates,
      offer.days.map((d) => DAYS[d]).join(", "),
      offer.from_time && offer.to_time
        ? `${clock(offer.from_time)} to ${clock(offer.to_time)}`
        : "",
    ]
      .filter(Boolean)
      .join(" · ") || "Always"
  );
}
