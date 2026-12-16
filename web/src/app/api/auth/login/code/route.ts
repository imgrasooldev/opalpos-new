import { callApi, saveTokens, type TokenResponse } from "@/lib/backend";

/** Second step of a two-step login: the code from the authenticator app (or a recovery code). */
export async function POST(request: Request): Promise<Response> {
  const body = (await request.json()) as Record<string, unknown>;
  const response = await callApi("/auth/login/code", {
    method: "POST",
    body: JSON.stringify({
      two_step_token: body.two_step_token,
      code: body.code,
      device_name: body.device_name,
    }),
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
