/** Customers: types, phone formatting and reading a US driver's license / state ID barcode. */

export type CustomerRow = {
  id: string;
  name: string;
  phone: string | null;
  email: string | null;
  company: string | null;
  birthday: string | null;
  groups: string[];
  email_marketing: boolean;
  sms_marketing: boolean;
  source: string;
  created_at: string;
};
export type CustomerPage = {
  items: CustomerRow[];
  total: number;
  page: number;
  page_size: number;
};
export type Customer = {
  id: string;
  name: string;
  first_name: string | null;
  last_name: string | null;
  phone: string | null;
  email: string | null;
  birthday: string | null;
  age: number | null;
  company: string | null;
  address: string | null;
  address_line2: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
  note: string | null;
  price_list_id: string | null;
  tax_exempt: boolean;
  tax_exempt_id: string | null;
  email_marketing: boolean;
  sms_marketing: boolean;
  marketing_updated_at: string | null;
  source: string;
  id_checked_at: string | null;
  group_ids: string[];
  created_at: string;
  updated_at: string;
};
export type Group = {
  id: string;
  name: string;
  members: number;
  /** Prices for everyone in the group. */
  price_list_id: string | null;
  price_list: string | null;
};

export const SOURCES: Record<string, string> = {
  manual: "Added by staff",
  checkout: "Added at checkout",
  id_scan: "ID scan",
  signup: "Sign-up form",
  import: "Imported",
};

/** "2125550123" → "(212) 555-0123"; other numbers as they are. */
export function showPhone(phone: string | null | undefined): string {
  if (!phone) return "";
  return /^\d{10}$/.test(phone)
    ? `(${phone.slice(0, 3)}) ${phone.slice(3, 6)}-${phone.slice(6)}`
    : phone;
}

/** Formats as the person types: 2125 → (212) 5. */
export function typePhone(value: string): string {
  if (value.trim().startsWith("+")) return value;
  const d = value
    .replace(/\D/g, "")
    .replace(/^1(?=\d{10})/, "")
    .slice(0, 10);
  if (d.length <= 3) return d;
  if (d.length <= 6) return `(${d.slice(0, 3)}) ${d.slice(3)}`;
  return `(${d.slice(0, 3)}) ${d.slice(3, 6)}-${d.slice(6)}`;
}

export function ageOn(birthday: string, day = new Date()): number {
  const [y, m, d] = birthday.split("-").map(Number);
  let age = day.getFullYear() - y;
  if (day.getMonth() + 1 < m || (day.getMonth() + 1 === m && day.getDate() < d))
    age -= 1;
  return age;
}

export type IdCard = {
  first_name: string | null;
  last_name: string | null;
  birthday: string | null; // YYYY-MM-DD
  expires: string | null; // YYYY-MM-DD
  address: string | null;
  address_line2: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
};

function title(value: string | undefined): string | null {
  const text = value?.trim();
  if (!text || /^(NONE|UNAVL|UNAVAIL)$/i.test(text)) return null;
  return text
    .toLowerCase()
    .replace(/(^|[\s'-])\p{L}/gu, (ch) => ch.toUpperCase());
}

/** "MMDDCCYY" (US) or "CCYYMMDD" (Canada) → "YYYY-MM-DD". */
function idDate(value: string | undefined): string | null {
  const v = value?.trim() ?? "";
  if (!/^\d{8}$/.test(v)) return null;
  const us = `${v.slice(4)}-${v.slice(0, 2)}-${v.slice(2, 4)}`;
  const ca = `${v.slice(0, 4)}-${v.slice(4, 6)}-${v.slice(6)}`;
  const ok = (s: string) => {
    const [y, m, d] = s.split("-").map(Number);
    return y > 1900 && y < 2100 && m >= 1 && m <= 12 && d >= 1 && d <= 31;
  };
  return ok(us) ? us : ok(ca) ? ca : null;
}

/**
 * Reads the PDF417 barcode on the back of a US / Canadian driver's license or ID (AAMVA standard),
 * as a 2D scanner types it. Only what the shop needs is kept: never the license number.
 */
export function readIdBarcode(raw: string): IdCard | null {
  if (!/ANSI |AAMVA/.test(raw)) return null;
  const fields: Record<string, string> = {};
  for (const part of raw.split(/[\r\n\x1e\x1d]+/)) {
    let line = part.trim();
    if (!/^D[A-Z]{2}/.test(line)) {
      // Header line: the first element comes after the subfile type "DL" / "ID".
      const start = /(?:DL|ID)(D[A-Z]{2}.*)$/.exec(line);
      if (!start) continue;
      line = start[1];
    }
    const key = line.slice(0, 3);
    if (!(key in fields)) fields[key] = line.slice(3).trim();
  }
  let first = fields.DAC ?? fields.DCT ?? null;
  let last = fields.DCS ?? fields.DAB ?? null;
  // Old cards: "LAST,FIRST,MIDDLE" in DAA.
  if (!first && !last && fields.DAA) {
    const parts = fields.DAA.split(/[,$]/);
    last = parts[0] ?? null;
    first = parts[1] ?? null;
  }
  if (first) first = first.split(/[,\s]/)[0];
  const zip = (fields.DAK ?? "").replace(/\D/g, "").slice(0, 5);
  const card: IdCard = {
    first_name: title(first ?? undefined),
    last_name: title(last ?? undefined),
    birthday: idDate(fields.DBB),
    expires: idDate(fields.DBA),
    address: title(fields.DAG),
    address_line2: title(fields.DAH),
    city: title(fields.DAI),
    state: /^[A-Z]{2}$/.test(fields.DAJ ?? "") ? fields.DAJ : null,
    postal_code: zip.length === 5 ? zip : null,
  };
  return card.first_name || card.last_name || card.birthday ? card : null;
}
