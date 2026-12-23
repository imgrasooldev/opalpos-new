/**
 * Pops the cash drawer open. The drawer's cable plugs into the receipt printer, so the printer does it:
 * - epson / star: this browser sends the printer its "open the drawer" command over the shop's network.
 * - driver: a USB printer. Browsers can't reach it; its driver opens the drawer when a receipt prints.
 */

export type Printer = {
  kind: "epson" | "star" | "driver";
  /** IP address (or name.local), with an optional :port. Null for a USB printer. */
  address: string | null;
  /** Talk to the printer over https (it needs a certificate this device trusts). */
  secure: boolean;
};

const EPSON =
  '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>' +
  '<epos-print xmlns="http://www.epson-pos.com/schemas/2011/03/epos-print">' +
  '<pulse drawer="drawer_1" time="pulse_100"/>' +
  "</epos-print></s:Body></s:Envelope>";

// Star wants the request itself escaped inside <Request>.
const STAR =
  '<StarWebPrint xmlns="http://www.star-m.jp" xmlns:i="http://www.w3.org/2001/XMLSchema-instance">' +
  '<Request>&lt;root&gt;&lt;peripheral channel="1" on="200" off="200"/&gt;&lt;/root&gt;</Request>' +
  "</StarWebPrint>";

const NOT_REACHED =
  "Couldn't reach the receipt printer, so the drawer didn't open. Check that it's on and on the same network.";
const NOT_OPENED =
  "The receipt printer answered but didn't open the drawer. Check its cover, paper and the drawer cable.";

/** Null when it worked, otherwise what to tell the cashier. */
export async function openCashDrawer(printer: Printer): Promise<string | null> {
  if (printer.kind === "driver" || !printer.address) return null;
  const epson = printer.kind === "epson";
  const base = `${printer.secure ? "https" : "http"}://${printer.address}`;
  const host = printer.address.split(":")[0];
  const options: RequestInit & { targetAddressSpace?: string } = {
    method: "POST",
    body: epson ? EPSON : STAR,
    // Epson takes it without a type, which saves the printer a preflight request.
    headers: epson ? undefined : { "Content-Type": "text/xml; charset=UTF-8" },
    signal: AbortSignal.timeout(8000),
    // Chrome asks once to reach devices on the local network, then lets https pages use http there.
    targetAddressSpace:
      host === "localhost" || host.startsWith("127.") ? "loopback" : "local",
  };
  try {
    const response = await fetch(
      epson
        ? `${base}/cgi-bin/epos/service.cgi?devid=local_printer&timeout=5000`
        : `${base}/StarWebPRNT/SendMessage`,
      options,
    );
    if (!response.ok) return NOT_REACHED;
    const answer = await response.text();
    const worked = epson
      ? /<response[^>]*\ssuccess="(true|1)"/.test(answer)
      : /(<|&lt;)success(>|&gt;)true/.test(answer);
    return worked ? null : NOT_OPENED;
  } catch {
    return NOT_REACHED;
  }
}

/** After a sale or return: open the drawer when cash changed hands. */
export async function openForCash(
  printer: Printer | null | undefined,
  payments: { method: string; amount: string }[],
): Promise<string | null> {
  if (!printer) return null;
  if (!payments.some((p) => p.method === "cash" && Number(p.amount) !== 0))
    return null;
  if (printer.kind === "driver") {
    // Once the receipt is on screen. The driver opens the drawer as it prints.
    setTimeout(() => window.print(), 300);
    return null;
  }
  return openCashDrawer(printer);
}
