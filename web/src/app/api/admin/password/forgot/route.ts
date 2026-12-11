import { callApi } from "@/lib/backend";

/** SaaS admin password forgot (no admin session needed). */
export async function POST(request: Request): Promise<Response> {
  const response = await callApi("/admin/auth/password/forgot", {
    method: "POST",
    body: await request.text(),
  });
  if (response.status === 204) {
    return new Response(null, { status: 204 });
  }
  return new Response(response.body, {
    status: response.status,
    headers: { "Content-Type": "application/json" },
  });
}
