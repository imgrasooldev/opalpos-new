import { cookies } from "next/headers";

import { callAdminApi } from "@/lib/admin-backend";
import { ACCESS_COOKIE, REFRESH_COOKIE } from "@/lib/backend";

type Context = { params: Promise<{ id: string }> };

type OwnerSession = {
  access_token: string;
  expires_in: number;
  temp_data_hours: number;
};

/**
 * SaaS admin opens a shop as its owner. The short owner token goes into the shop cookie
 * (never to browser JavaScript). There is no refresh token, so the session simply ends.
 * ?setup=1: to fill the shop for its owner; what is added stays.
 */
export async function POST(
  request: Request,
  { params }: Context,
): Promise<Response> {
  const { id } = await params;
  if (!/^[0-9a-f-]{36}$/.test(id)) {
    return Response.json(
      { error: { code: "not_found", message: "Not found." } },
      { status: 404 },
    );
  }
  const setup = new URL(request.url).searchParams.get("setup") === "1";
  const response = await callAdminApi(
    `/businesses/${id}/open-as-owner${setup ? "?setup_mode=true" : ""}`,
    { method: "POST" },
  );
  if (!response.ok) {
    return new Response(response.body, {
      status: response.status,
      headers: { "Content-Type": "application/json" },
    });
  }
  const session = (await response.json()) as OwnerSession;
  const jar = await cookies();
  jar.delete(REFRESH_COOKIE);
  jar.set(ACCESS_COOKIE, session.access_token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: session.expires_in,
  });
  return Response.json({
    ok: true,
    expires_in: session.expires_in,
    temp_data_hours: session.temp_data_hours,
  });
}
