import { cookies } from "next/headers";

import { callApi, callApiAsUser, REFRESH_COOKIE, saveTokens, type TokenResponse } from "@/lib/backend";

/** Switch the person on this device with a 4-digit PIN; the old session ends and the new one takes the cookies. */
export async function POST(request: Request): Promise<Response> {
  const body = (await request.json()) as { pin?: unknown };
  const response = await callApiAsUser("/auth/pin", {
    method: "POST",
    body: JSON.stringify({ pin: body.pin }),
  });
  if (!response.ok) {
    return new Response(response.body, {
      status: response.status,
      headers: { "Content-Type": "application/json" },
    });
  }
  const tokens = (await response.json()) as TokenResponse;
  // Read after the call: callApiAsUser may have refreshed (and replaced) the refresh token.
  const previous = (await cookies()).get(REFRESH_COOKIE)?.value;
  if (previous) {
    await callApi("/auth/logout", { method: "POST", body: JSON.stringify({ refresh_token: previous }) });
  }
  await saveTokens(tokens);
  return Response.json({ ok: true });
}
