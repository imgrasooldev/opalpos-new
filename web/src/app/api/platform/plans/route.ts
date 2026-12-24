import { callApi } from "@/lib/backend";

/** Public: the plans to choose from on the sign-up page, and how long the free trial is. */
export async function GET(): Promise<Response> {
  try {
    const response = await callApi("/platform/plans");
    if (response.ok) {
      return Response.json(await response.json());
    }
  } catch {
    // API down: the sign-up page says so when the form is sent.
  }
  return Response.json({ trial_days: null, trial_plan_id: null, plans: [] });
}
