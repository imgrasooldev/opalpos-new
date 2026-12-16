import { callAdminApi, clearAdminToken } from "@/lib/admin-backend";

/** Ends this browser's admin session on the server too, then clears the cookie. */
export async function POST(): Promise<Response> {
  await callAdminApi("/admin/auth/logout", { method: "POST" }).catch(
    () => null,
  );
  await clearAdminToken();
  return new Response(null, { status: 204 });
}
