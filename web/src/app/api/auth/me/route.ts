import { callApiAsUser } from "@/lib/backend";

export async function GET(): Promise<Response> {
  const response = await callApiAsUser("/auth/me");
  return new Response(response.body, {
    status: response.status,
    headers: { "Content-Type": "application/json" },
  });
}
