import { callApi, clearTokens, saveRegister } from "@/lib/backend";
import { storeFromHost } from "@/lib/store";

/** Make this browser a register with its activation code alone: nobody has to log in first. */
export async function POST(request: Request): Promise<Response> {
  const body = (await request.json().catch(() => ({}))) as { code?: unknown };
  const response = await callApi("/registers/activate", {
    method: "POST",
    body: JSON.stringify({
      code: body.code,
      store: storeFromHost(request.headers.get("host")),
    }),
  });
  const json = await response.json().catch(() => null);
  if (!response.ok) {
    return Response.json(json, { status: response.status });
  }
  await saveRegister(json.device_token);
  // Whoever was logged in here before is out: the PIN screen comes next.
  await clearTokens();
  return Response.json({ register_name: json.register_name });
}
