import { callApi } from "@/lib/backend";

/** The public sign-up page talks to the API through here (no login). */
type Context = { params: Promise<{ slug: string }> };
const SLUG = /^[a-z0-9-]{3,40}$/;

async function forward(
  request: Request,
  { params }: Context,
): Promise<Response> {
  const { slug } = await params;
  if (!SLUG.test(slug)) {
    return Response.json(
      {
        error: {
          code: "store_not_found",
          message: "There is no store at this address.",
        },
      },
      { status: 404 },
    );
  }
  const response = await callApi(`/stores/${slug}/join`, {
    method: request.method,
    body: request.method === "GET" ? undefined : await request.text(),
  });
  if (response.status === 204) return new Response(null, { status: 204 });
  return new Response(response.body, {
    status: response.status,
    headers: { "Content-Type": "application/json" },
  });
}

export const GET = forward;
export const POST = forward;
