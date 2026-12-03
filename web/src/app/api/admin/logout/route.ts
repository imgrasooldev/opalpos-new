import { clearAdminToken } from "@/lib/admin-backend";

export async function POST(): Promise<Response> {
  await clearAdminToken();
  return new Response(null, { status: 204 });
}
