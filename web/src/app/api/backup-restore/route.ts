import { callAdminApi } from "@/lib/admin-backend";

/**
 * Upload of a one-shop backup ZIP (Admin → Backups → Restore a shop). Its own route, outside
 * /api/admin, so the request proxy's small body limit doesn't apply; the API caps it at 200 MB.
 * ?step=check only reads the file; ?step=restore&confirm=<web address> restores.
 */
export async function POST(request: Request): Promise<Response> {
  const url = new URL(request.url);
  const step = url.searchParams.get("step");
  if (step !== "check" && step !== "restore") {
    return Response.json(
      { error: { code: "not_found", message: "Not found." } },
      { status: 404 },
    );
  }
  const path =
    step === "check"
      ? "/backups/restore/check"
      : `/backups/restore?${new URLSearchParams({ confirm: url.searchParams.get("confirm") ?? "" })}`;
  const response = await callAdminApi(path, {
    method: "POST",
    body: await request.arrayBuffer(),
    headers: { "Content-Type": "application/zip" },
  });
  return new Response(response.body, {
    status: response.status,
    headers: { "Content-Type": "application/json" },
  });
}
