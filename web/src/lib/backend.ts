import { cookies, headers } from "next/headers";

/** Where the Next.js server reaches the API: http://api:8000 inside Docker. */
const API_URL = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

export const ACCESS_COOKIE = "opalpos_access";
export const REFRESH_COOKIE = "opalpos_refresh";
/** Set on a shop device paired as a register (see app/api/device). */
export const REGISTER_COOKIE = "opalpos_register";

export type TokenResponse = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
};

export type ApiError = {
  error: { code: string; message: string; details?: unknown };
};

export async function callApi(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  const response = await fetch(`${API_URL}/api/v1${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(await visitorAddress()),
      ...init.headers,
    },
    cache: "no-store",
  });
  return unwrapped(response);
}

/**
 * The API answers { success: true, data, meta? }; the pages get the data itself, and a list with
 * pages as { items, ...meta }. Errors ({ success: false, error }), files and empty answers pass as they are.
 */
async function unwrapped(response: Response): Promise<Response> {
  if (
    response.status === 204 ||
    !response.headers.get("content-type")?.startsWith("application/json") ||
    response.headers.has("content-disposition")
  ) {
    return response;
  }
  const body: unknown = await response.json();
  return Response.json(isEnvelope(body) ? dataOf(body) : body, {
    status: response.status,
  });
}

type Envelope = {
  success: true;
  data: unknown;
  meta?: Record<string, unknown>;
};

function isEnvelope(body: unknown): body is Envelope {
  return (
    typeof body === "object" &&
    body !== null &&
    "success" in body &&
    body.success === true &&
    "data" in body
  );
}

function dataOf({ data, meta }: Envelope): unknown {
  return meta ? { items: data, ...meta } : data;
}

/**
 * The visitor's IP address and browser, so the API's per-address limits (log-in, sign-up, reset emails)
 * count each visitor, not this server. Caddy replaces any X-Forwarded-For the browser sent.
 */
async function visitorAddress(): Promise<Record<string, string>> {
  try {
    const incoming = await headers();
    const address =
      incoming.get("x-forwarded-for")?.split(",")[0]?.trim() ||
      incoming.get("x-real-ip") ||
      "";
    // The browser's User-Agent, for the login history ("Chrome on Windows").
    const agent = incoming.get("user-agent")?.slice(0, 300) ?? "";
    // The app build the browser tab has loaded, for Admin → Registers.
    const version = incoming.get("x-app-version") ?? "";
    return {
      ...(address ? { "X-Forwarded-For": address } : {}),
      ...(agent ? { "User-Agent": agent } : {}),
      ...(/^[\w.-]{1,40}$/.test(version) ? { "X-App-Version": version } : {}),
    };
  } catch {
    return {}; // not inside a request (build time)
  }
}

/** Tokens live only in httpOnly cookies, so browser JavaScript never sees them. */
export async function saveTokens(tokens: TokenResponse): Promise<void> {
  const jar = await cookies();
  const secure = process.env.NODE_ENV === "production";
  jar.set(ACCESS_COOKIE, tokens.access_token, {
    httpOnly: true,
    secure,
    sameSite: "lax",
    path: "/",
    maxAge: tokens.expires_in,
  });
  jar.set(REFRESH_COOKIE, tokens.refresh_token, {
    httpOnly: true,
    secure,
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60 * 24 * 30,
  });
}

/** This browser is a register from now on; its secret stays in an httpOnly cookie. */
export async function saveRegister(deviceToken: string): Promise<void> {
  (await cookies()).set(REGISTER_COOKIE, deviceToken, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60 * 24 * 365 * 5,
  });
}

export async function clearTokens(): Promise<void> {
  const jar = await cookies();
  jar.delete(ACCESS_COOKIE);
  jar.delete(REFRESH_COOKIE);
}

/** Call the API as the logged-in user; refresh the access token once if it has expired. */
export async function callApiAsUser(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  const jar = await cookies();
  const access = jar.get(ACCESS_COOKIE)?.value;
  if (access) {
    const response = await callApi(path, {
      ...init,
      headers: { ...init.headers, Authorization: `Bearer ${access}` },
    });
    if (response.status !== 401) {
      return response;
    }
  }

  const refresh = jar.get(REFRESH_COOKIE)?.value;
  if (!refresh) {
    return Response.json(
      { error: { code: "not_authenticated", message: "Please log in." } },
      { status: 401 },
    );
  }
  const refreshed = await callApi("/auth/refresh", {
    method: "POST",
    body: JSON.stringify({ refresh_token: refresh }),
  });
  if (!refreshed.ok) {
    // Only when the API refuses the session: a server error or a restart must not log the shop out.
    if (refreshed.status === 401 || refreshed.status === 403) {
      await clearTokens();
    }
    return refreshed;
  }
  const tokens = (await refreshed.json()) as TokenResponse;
  await saveTokens(tokens);
  return callApi(path, {
    ...init,
    headers: {
      ...init.headers,
      Authorization: `Bearer ${tokens.access_token}`,
    },
  });
}
