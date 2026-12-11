import { announceFieldErrors, cleanMessage } from "@/lib/field-errors";

/** Post a form's fields as JSON to one of our /api routes and return a readable error, if any. */
export async function postForm(
  url: string,
  fields: Record<string, unknown>,
): Promise<string | null> {
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(fields),
    });
    if (response.ok) {
      return null;
    }
    const body = (await response.json().catch(() => null)) as {
      error?: {
        message?: string;
        details?: { field: string; message: string }[];
      };
    } | null;
    const detail = body?.error?.details?.[0];
    if (detail) {
      announceFieldErrors(body?.error?.details);
      return cleanMessage(detail.message);
    }
    return body?.error?.message ?? "Something went wrong. Please try again.";
  } catch {
    return "Cannot reach the server. Check your connection.";
  }
}
