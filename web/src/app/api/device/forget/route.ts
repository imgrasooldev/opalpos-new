import { cookies } from "next/headers";

import { REGISTER_COOKIE } from "@/lib/backend";

/** This browser stops being a register (the register itself stays; pair it again with a new code). */
export async function POST(): Promise<Response> {
  (await cookies()).delete(REGISTER_COOKIE);
  return Response.json({ ok: true });
}
