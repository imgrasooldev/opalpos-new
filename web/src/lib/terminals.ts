/** Card machines (GET /card-terminals) and card payments sent to them. */

export type Terminal = {
  id: string;
  name: string;
  branch_id: string;
  branch_name: string;
  register_id: string | null;
  register_name: string | null;
  provider: "simulator" | "valor";
  provider_name: string;
  settings: Record<string, string>;
  is_active: boolean;
  ready: boolean;
  note: string | null;
};

export type CardPayment = {
  id: string;
  terminal_name: string | null;
  amount: string;
  status:
    "waiting" | "approved" | "declined" | "failed" | "cancelled" | "voided";
  message: string | null;
  card_brand: string | null;
  last4: string | null;
  auth_code: string | null;
  created_at: string;
  completed_at: string | null;
};

export const PROVIDERS: {
  key: Terminal["provider"];
  name: string;
  hint: string;
}[] = [
  {
    key: "valor",
    name: "Valor PayTech (PAX)",
    hint: "Valor machines such as VL100, VL110, VL550. Channel ID and EPI are in the Valor portal under My Settings > Valor Connect.",
  },
  {
    key: "simulator",
    name: "Test machine (simulator)",
    hint: "A pretend machine for trying OpalPOS out: it approves after 2 seconds. Amounts ending in .13 are declined, .14 get no answer.",
  },
];

/** "Visa ••4242" */
export function cardWords(p: CardPayment) {
  return [p.card_brand, p.last4 ? `••${p.last4}` : null]
    .filter(Boolean)
    .join(" ");
}
