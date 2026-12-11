import { callApi, saveTokens, type TokenResponse } from "@/lib/backend";

export async function POST(request: Request): Promise<Response> {
  const body = await request.text();
  const response = await callApi("/auth/register", { method: "POST", body });
  if (!response.ok) {
    return new Response(response.body, {
      status: response.status,
      headers: { "Content-Type": "application/json" },
    });
  }
  await saveTokens((await response.json()) as TokenResponse);
  return Response.json({ ok: true }, { status: 201 });
}
