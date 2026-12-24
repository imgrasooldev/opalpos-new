import { callApiAsUser, saveRegister } from "@/lib/backend";

/** Make this browser a register with its activation code, while someone is logged in on it. */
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
  await saveRegister(json.device_token);
  return Response.json({ device: json.device });
}
