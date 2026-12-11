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
  await saveTokens((await response.json()) as TokenResponse);
  return Response.json({ ok: true });
}
