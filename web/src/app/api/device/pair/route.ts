import { cookies } from "next/headers";

import { callApiAsUser, REGISTER_COOKIE } from "@/lib/backend";

/** Make this browser a register with the code from Settings → Registers; its secret goes in an httpOnly cookie. */
export async function POST(request: Request): Promise<Response> {
  const body = (await request.json().catch(() => ({}))) as {
    code?: unknown;
    device_name?: unknown;
  };
  const response = await callApiAsUser("/registers/pair", {
    method: "POST",
    body: JSON.stringify({ code: body.code, device_name: body.device_name }),
  });
  const json = await response.json().catch(() => null);
  if (!response.ok) {
    return Response.json(json, { status: response.status });
  }
  (await cookies()).set(REGISTER_COOKIE, json.device_token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60 * 24 * 365 * 5,
  });
  return Response.json({ device: json.device });
}
