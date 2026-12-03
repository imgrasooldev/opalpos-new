import { cookies } from "next/headers";

import { callApi } from "@/lib/backend";

/** SaaS admin token cookie. Separate from the shop login cookies. */
export const ADMIN_COOKIE = "opalpos_admin";

export async function saveAdminToken(token: string, expiresIn: number): Promise<void> {
  (await cookies()).set(ADMIN_COOKIE, token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "strict",
    path: "/",
    maxAge: expiresIn,
  });
}

export async function clearAdminToken(): Promise<void> {
  (await cookies()).delete(ADMIN_COOKIE);
}

/** Call /api/v1/admin/... with the admin token from the cookie. */
export async function callAdminApi(path: string, init: RequestInit = {}): Promise<Response> {
  const token = (await cookies()).get(ADMIN_COOKIE)?.value;
  if (!token) {
    return Response.json({ error: { code: "not_authenticated", message: "Please log in." } }, { status: 401 });
  }
  const response = await callApi(`/admin${path}`, {
    ...init,
    headers: { ...init.headers, Authorization: `Bearer ${token}` },
  });
  if (response.status === 401) {
    await clearAdminToken();
  }
  return response;
}
