import { cookies } from "next/headers";

import { callApi, REGISTER_COOKIE } from "@/lib/backend";

/** Which register this browser is, for the PIN screen: { device: null } when it isn't one. */
export async function GET(): Promise<Response> {
  const jar = await cookies();
  const token = jar.get(REGISTER_COOKIE)?.value;
  if (!token) return Response.json({ device: null });
  const response = await callApi("/registers/device", {
    headers: { "X-Register-Token": token },
  });
  if (response.status === 409) {
    jar.delete(REGISTER_COOKIE); // unpaired or turned off since
  }
  return Response.json({ device: response.ok ? await response.json() : null });
}
