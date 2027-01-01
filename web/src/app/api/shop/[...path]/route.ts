import { cookies } from "next/headers";

import { callApiAsUser, REGISTER_COOKIE } from "@/lib/backend";

type Context = { params: Promise<{ path: string[] }> };

/** Only these shop API paths can be reached from the browser (with the user's cookie). */
const ALLOWED = [
  /^dashboard$/,
  /^search$/,
  /^dashboard\/layout$/,
  /^business$/,
  /^business\/export$/,
  /^branches$/,
  /^branches\/[0-9a-f-]{36}$/,
  /^settings$/,
  /^settings\/(receipt|numbering|payments|age_check|notifications|approvals|drawer)$/,
  /^taxes$/,
  /^taxes\/[0-9a-f-]{36}$/,
  /^(categories|brands|units|item-options|price-lists|labels|discounts|modifier-groups)$/,
  /^(categories|brands|units|item-options|price-lists|labels|discounts|modifier-groups)\/[0-9a-f-]{36}$/,
  /^(categories|modifier-groups)\/order$/,
  /^products$/,
  /^products\/(bulk|counts|export|import|sales)$/,
  /^products\/[0-9a-f-]{36}$/,
  /^variants$/,
  /^library(\/(filters|add))?$/,
  /^customers$/,
  /^customers\/(bulk|export|import|signup-form|qr)$/,
  /^customers\/[0-9a-f-]{36}$/,
  /^customers\/[0-9a-f-]{36}\/privacy-(export|delete)$/,
  /^privacy-requests$/,
  /^customer-groups$/,
  /^customer-groups\/[0-9a-f-]{36}$/,
  /^price-lists\/[0-9a-f-]{36}\/(fill|prices)$/,
  /^variants\/(prices|barcodes)$/,
  /^inventory$/,
  /^inventory\/(summary|adjust|history|reorder|transfers|counts|expiry|alerts|alert-settings)$/,
  /^inventory\/lots\/[0-9a-f-]{36}(\/write-off)?$/,
  /^inventory\/(transfers|counts)\/[0-9a-f-]{36}$/,
  /^inventory\/transfers\/[0-9a-f-]{36}\/(send|receive|cancel)$/,
  /^inventory\/counts\/[0-9a-f-]{36}\/(lines|scan|finish|cancel)$/,
  /^suppliers$/,
  /^suppliers\/[0-9a-f-]{36}$/,
  /^purchase-orders$/,
  /^purchase-orders\/(suggest|forecast|reorder)$/,
  /^purchase-orders\/[0-9a-f-]{36}$/,
  /^purchase-orders\/[0-9a-f-]{36}\/(order|receive|close|cancel)$/,
  /^registers$/,
  /^registers\/code-lock$/,
  /^registers\/[0-9a-f-]{36}$/,
  /^registers\/[0-9a-f-]{36}\/(code|unpair|unlock-pins)$/,
  /^register$/,
  /^register\/drawer\/(start|move|count|end|open)$/,
  /^register\/printer$/,
  /^register\/clock$/,
  /^register\/quote$/,
  /^register\/quick-items$/,
  /^offers(\/[0-9a-f-]{36})?$/,
  /^register\/sales$/,
  /^register\/held$/,
  /^register\/terminal$/,
  /^addons(\/[a-z_]{2,30})?$/,
  /^customers\/[0-9a-f-]{36}\/points$/,
  /^register\/card-payments(\/[0-9a-f-]{36}(\/(cancel|void))?)?$/,
  /^card-terminals(\/[0-9a-f-]{36})?$/,
  /^register\/held\/[0-9a-f-]{36}(\/resume)?$/,
  /^register\/sales\/[0-9a-f-]{36}\/return$/,
  /^sales$/,
  /^reports\/sales$/,
  /^sales\/[0-9a-f-]{36}(\/email)?$/,
  /^drawers$/,
  /^drawers\/[0-9a-f-]{36}(\/count)?$/,
  /^timecards$/,
  /^timecards\/[0-9a-f-]{36}$/,
  /^subscription$/,
  /^subscription\/plans$/,
  /^subscription\/invoices$/,
  /^subscription\/discount$/,
  /^referrals$/,
  /^whats-new(\/seen)?$/,
  /^nps$/,
  /^features$/,
  /^support\/tickets$/,
  /^support\/tickets\/[0-9a-f-]{36}$/,
  /^support\/tickets\/[0-9a-f-]{36}\/(messages|close)$/,
  /^notifications$/,
  /^notifications\/read-all$/,
  /^notifications\/[0-9a-f-]{36}\/read$/,
  /^team\/(permissions|roles|users|admins)$/,
  /^team\/(roles|users)\/[0-9a-f-]{36}$/,
  /^team\/users\/[0-9a-f-]{36}\/transfer$/,
  /^team\/transfers$/,
  /^team\/transfers\/[0-9a-f-]{36}\/cancel$/,
  /^departments$/,
  /^jobs$/,
  /^auth\/two-step\/(setup|enable|disable|recovery-codes)$/,
  /^team\/users\/[0-9a-f-]{36}\/reset-two-step$/,
  /^jobs\/[0-9a-f-]{36}$/,
  /^team\/users\/[0-9a-f-]{36}\/jobs$/,
  /^departments\/[0-9a-f-]{36}$/,
];

async function forward(
  request: Request,
  { params }: Context,
): Promise<Response> {
  const path = (await params).path.join("/");
  if (!ALLOWED.some((pattern) => pattern.test(path))) {
    return Response.json(
      { error: { code: "not_found", message: "Not found." } },
      { status: 404 },
    );
  }
  const search = new URL(request.url).search;
  const body = request.method === "GET" ? undefined : await request.text();
  // A paired register keeps its secret in an httpOnly cookie; the API reads it from this header.
  const device = (await cookies()).get(REGISTER_COOKIE)?.value;
  const response = await callApiAsUser(`/${path}${search}`, {
    method: request.method,
    body,
    headers: device ? { "X-Register-Token": device } : undefined,
  });
  if (response.status === 204) {
    return new Response(null, { status: 204 });
  }
  // The data export keeps its type and file name; everything else is JSON.
  const headers: Record<string, string> = {
    "Content-Type": response.headers.get("content-type") ?? "application/json",
  };
  const disposition = response.headers.get("content-disposition");
  if (disposition) headers["Content-Disposition"] = disposition;
  return new Response(response.body, { status: response.status, headers });
}

export const GET = forward;
export const POST = forward;
export const PATCH = forward;
export const PUT = forward;
export const DELETE = forward;
