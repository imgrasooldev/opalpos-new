import { callAdminApi } from "@/lib/admin-backend";

type Context = { params: Promise<{ path: string[] }> };

/** Only these admin API paths can be reached from the browser. */
const ID = "[0-9a-f-]{36}";
const ALLOWED = [
  /^dashboard-layout$/,
  /^auth\/me$/,
  /^stats$/,
  /^trends$/,
  /^search$/,
  /^shop-health$/,
  /^emails$/,
  /^emails\/test$/,
  /^emails\/templates$/,
  /^emails\/templates\/[a-z_]{2,40}(\/preview|\/test)?$/,
  /^emails\/sms(\/test)?$/,
  /^businesses$/,
  new RegExp(`^businesses/${ID}$`),
  new RegExp(
    `^businesses/${ID}/(approve|owner|owner/password|sign-out|activity|export|backup|logins|deletion|test-data)$`,
  ),
  /^auth\/2fa\/(setup|enable|disable|recovery-codes)$/,
  /^admins$/,
  /^plans$/,
  /^addons$/,
  /^addons\/[a-z_]{2,30}$/,
  new RegExp(`^addons/shops/${ID}(/[a-z_]{2,30})?$`),
  new RegExp(`^plans/${ID}$`),
  new RegExp(`^businesses/${ID}/subscription$`),
  /^notifications$/,
  /^notifications\/read-all$/,
  new RegExp(`^notifications/${ID}/read$`),
  /^announcements$/,
  /^tickets$/,
  /^tickets\/assignees$/,
  /^tickets\/replies$/,
  new RegExp(`^tickets/replies/${ID}$`),
  new RegExp(`^tickets/${ID}(/messages)?$`),
  /^monitoring$/,
  /^monitoring\/alerts(\/settings|\/test)?$/,
  /^reports$/,
  /^reports\/export$/,
  /^monitoring\/errors$/,
  /^monitoring\/errors\/[0-9a-f]{16}(\/fixed)?$/,
  new RegExp(`^admins/${ID}(/reset-2fa)?$`),
  /^settings$/,
  /^feature-flags$/,
  new RegExp(`^feature-flags/${ID}$`),
  /^audit-log$/,
  /^backups\/(all|server)$/,
  /^onboarding$/,
  /^devices(\/unlock-address)?$/,
  new RegExp(`^devices/${ID}/unlock$`),
  /^referrals(\/settings)?$/,
  new RegExp(`^referrals/${ID}$`),
  /^changelog$/,
  /^library(\/(filters|import|delete))?$/,
  new RegExp(`^library/${ID}$`),
  new RegExp(`^changelog/${ID}$`),
  /^nps(\/settings)?$/,
  /^privacy(\/requests|\/retention)?$/,
  new RegExp(`^privacy/requests/${ID}$`),
  new RegExp(`^businesses/${ID}/onboarding(/remind)?$`),
  new RegExp(
    `^businesses/${ID}/setup(/codes|/registers/${ID}|/registers/${ID}/code|/stores|/stores/${ID}/(registers|shipped))?$`,
  ),
  /^auth\/(sessions|logins)$/,
  new RegExp(`^auth/sessions/${ID}$`),
  /^auth\/sessions\/sign-out-others$/,
  /^security\/(sessions|logins|allowed-ips)$/,
  new RegExp(`^security/sessions/${ID}$`),
  /^billing$/,
  /^billing\/(invoices|payments|invoices\/run)$/,
  new RegExp(`^billing/invoices/${ID}/void$`),
  new RegExp(`^billing/payments/${ID}(/refunds)?$`),
  /^billing\/coupons$/,
  new RegExp(`^billing/coupons/${ID}$`),
  new RegExp(`^billing/shops/${ID}/(extras|discount|credit)$`),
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
  const response = await callAdminApi(`/${path}${search}`, {
    method: request.method,
    body,
  });
  if (response.status === 204) {
    return new Response(null, { status: 204 });
  }
  // CSV downloads keep their type and file name; everything else is JSON.
  const headers: Record<string, string> = {
    "Content-Type": response.headers.get("content-type") ?? "application/json",
  };
  const disposition = response.headers.get("content-disposition");
  if (disposition) headers["Content-Disposition"] = disposition;
  return new Response(response.body, { status: response.status, headers });
}

export const GET = forward;
export const PATCH = forward;
export const PUT = forward;
export const POST = forward;
export const DELETE = forward;
