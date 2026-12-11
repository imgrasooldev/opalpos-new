import {
  saveAdminToken,
  saveMfaTicket,
  type AdminLoginResult,
} from "@/lib/admin-backend";
import { callApi } from "@/lib/backend";

/** Password step. With two-step login on, the ticket goes into a short httpOnly cookie. */
export async function POST(request: Request): Promise<Response> {
  const response = await callApi("/admin/auth/login", {
    method: "POST",
    body: await request.text(),
  });
  if (!response.ok) {
    return new Response(response.body, {
      status: response.status,
      headers: { "Content-Type": "application/json" },
    });
  }
  const result = (await response.json()) as AdminLoginResult;
  if (result.mfa_required && result.mfa_token) {
    await saveMfaTicket(result.mfa_token);
    return Response.json({ mfa_required: true });
  }
  await saveAdminToken(result.access_token!, result.expires_in!);
  return Response.json({ ok: true });
}
