import { callApi } from "@/lib/backend";

/** Public: are sign-ups open, and the maintenance banner (if an admin turned it on). */
export async function GET(): Promise<Response> {
  try {
    const response = await callApi("/platform/status");
    if (response.ok) {
      return Response.json(await response.json());
    }
  } catch {
    // API down: say nothing rather than block the page.
  }
  return Response.json({ signups_open: true, banner: null });
}
