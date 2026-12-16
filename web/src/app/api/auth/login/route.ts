import { callApi, saveTokens, type TokenResponse } from "@/lib/backend";
import { storeFromHost } from "@/lib/store";

export async function POST(request: Request): Promise<Response> {
  const body = (await request.json()) as Record<string, unknown>;
  // On a store's own address, only that store's accounts can log in.
  const store = storeFromHost(request.headers.get("host"));
  const response = await callApi("/auth/login", {
    method: "POST",
    body: JSON.stringify({ ...body, store }),
  });
  if (!response.ok) {
    return new Response(response.body, {
      status: response.status,
      headers: { "Content-Type": "application/json" },
    });
  }
  const data = (await response.json()) as
    TokenResponse | { two_step_required: true; two_step_token: string };
  if ("two_step_required" in data) {
    // Password right; the page asks for the authenticator code next.
    return Response.json({ two_step_token: data.two_step_token });
  }
  await saveTokens(data);
  return Response.json({ ok: true });
}
