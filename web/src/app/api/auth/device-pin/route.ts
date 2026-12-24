import { cookies } from "next/headers";

import {
  callApi,
  REGISTER_COOKIE,
  saveTokens,
  type TokenResponse,
} from "@/lib/backend";

/** Log in on this register with a 4-digit PIN; no password log-in on the device is needed. */
export async function POST(request: Request): Promise<Response> {
  const body = (await request.json().catch(() => ({}))) as { pin?: unknown };
  const token = (await cookies()).get(REGISTER_COOKIE)?.value;
  const response = await callApi("/auth/device-pin", {
    method: "POST",
    body: JSON.stringify({ pin: body.pin }),
    headers: token ? { "X-Register-Token": token } : {},
  });
  if (!response.ok) {
    return new Response(response.body, {
      status: response.status,
      headers: { "Content-Type": "application/json" },
    });
  }
  await saveTokens((await response.json()) as TokenResponse);
  return Response.json({ ok: true });
}
