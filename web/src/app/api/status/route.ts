import { callApi } from "@/lib/backend";

/** Public status JSON (no sign-in). 503 during an outage, so an uptime monitor can watch this URL. */
export async function GET(): Promise<Response> {
  try {
    const response = await callApi("/status");
    return new Response(response.body, {
      status: response.status,
      headers: {
        "Content-Type": "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return Response.json(
      {
        error: { code: "unavailable", message: "The server is not answering." },
      },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
}
