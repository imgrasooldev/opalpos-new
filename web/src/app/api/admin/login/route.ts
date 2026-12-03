import { saveAdminToken } from "@/lib/admin-backend";
import { callApi } from "@/lib/backend";

export async function POST(request: Request): Promise<Response> {
  const response = await callApi("/admin/auth/login", { method: "POST", body: await request.text() });
  if (!response.ok) {
    return new Response(response.body, { status: response.status, headers: response.headers });
  }
  const { access_token, expires_in } = (await response.json()) as { access_token: string; expires_in: number };
  await saveAdminToken(access_token, expires_in);
  return Response.json({ ok: true });
}
