import { callApi } from "@/lib/backend";
import { storeFromHost } from "@/lib/store";

/** Which store this address belongs to: { store: null } on the main app address. */
export async function GET(request: Request): Promise<Response> {
  const slug = storeFromHost(request.headers.get("host"));
  if (!slug) {
    return Response.json({ store: null });
  }
  const response = await callApi(`/stores/${slug}`);
  if (!response.ok) {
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
  return Response.json({ store: await response.json() });
}
