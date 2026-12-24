import {
  callAdminApi,
  saveAdminToken,
  type AdminLoginResult,
} from "@/lib/admin-backend";

/** The admin is working: a newer token for this browser, so the login doesn't end in the middle. */
export async function POST(): Promise<Response> {
  const response = await callAdminApi("/auth/renew", { method: "POST" });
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
