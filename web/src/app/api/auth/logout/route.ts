import { cookies } from "next/headers";

import { callApi, clearTokens, REFRESH_COOKIE } from "@/lib/backend";

export async function POST(): Promise<Response> {
  const refresh = (await cookies()).get(REFRESH_COOKIE)?.value;
  if (refresh) {
    await callApi("/auth/logout", { method: "POST", body: JSON.stringify({ refresh_token: refresh }) });
  }
  await clearTokens();
  return new Response(null, { status: 204 });
}
