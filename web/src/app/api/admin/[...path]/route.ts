import { callAdminApi } from "@/lib/admin-backend";

type Context = { params: Promise<{ path: string[] }> };

/** Only these admin API paths can be reached from the browser. */
const ALLOWED = [/^auth\/me$/, /^stats$/, /^businesses$/, /^businesses\/[0-9a-f-]{36}$/];

async function forward(request: Request, { params }: Context): Promise<Response> {
  const path = (await params).path.join("/");
  if (!ALLOWED.some((pattern) => pattern.test(path))) {
    return Response.json({ error: { code: "not_found", message: "Not found." } }, { status: 404 });
  }
  const search = new URL(request.url).search;
  const body = request.method === "GET" ? undefined : await request.text();
  const response = await callAdminApi(`/${path}${search}`, { method: request.method, body });
  return new Response(response.body, {
    status: response.status,
    headers: { "Content-Type": "application/json" },
  });
}

export const GET = forward;
export const PATCH = forward;
