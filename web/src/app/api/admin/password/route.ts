import {
  callAdminApi,
  saveAdminToken,
  type AdminLoginResult,
} from "@/lib/admin-backend";

/** Change own password. Other sessions end; this browser gets the new token. */
export async function POST(request: Request): Promise<Response> {
  const response = await callAdminApi("/auth/password", {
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
  await saveAdminToken(result.access_token!, result.expires_in!);
  return new Response(null, { status: 204 });
}
