import { cookies } from "next/headers";

import {
  ADMIN_MFA_COOKIE,
  saveAdminToken,
  type AdminLoginResult,
} from "@/lib/admin-backend";
import { callApi } from "@/lib/backend";

/** Code step: send the app code (or a recovery code) with the ticket from the password step. */
export async function POST(request: Request): Promise<Response> {
  const jar = await cookies();
  const ticket = jar.get(ADMIN_MFA_COOKIE)?.value;
  if (!ticket) {
    return Response.json(
      {
        error: {
          code: "mfa_expired",
          message: "This sign-in took too long. Please start again.",
        },
      },
      { status: 401 },
    );
  }
  const { code } = (await request.json()) as { code?: string };
  const response = await callApi("/admin/auth/mfa", {
    method: "POST",
    body: JSON.stringify({ mfa_token: ticket, code: code ?? "" }),
  });
  if (!response.ok) {
    if (response.status === 401) {
      const body = await response.json();
      if (body?.error?.code === "mfa_expired") {
        jar.delete({ name: ADMIN_MFA_COOKIE, path: "/api/admin" });
      }
      return Response.json(body, { status: 401 });
    }
    return new Response(response.body, {
      status: response.status,
      headers: { "Content-Type": "application/json" },
    });
  }
  const result = (await response.json()) as AdminLoginResult;
  jar.delete({ name: ADMIN_MFA_COOKIE, path: "/api/admin" });
  await saveAdminToken(result.access_token!, result.expires_in!);
  return Response.json({ ok: true });
}
