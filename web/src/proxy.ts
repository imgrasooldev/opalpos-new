import { NextResponse, type NextRequest } from "next/server";

import { storeFromHost } from "@/lib/store";

/**
 * On a store's own address (cloud-nine.opalpossystems.com) only the shop pages are served:
 * the home page and the sign-up and SaaS admin pages go to the store's login instead.
 */
export function proxy(request: NextRequest) {
  if (!storeFromHost(request.headers.get("host"))) {
    return NextResponse.next();
  }
  return NextResponse.redirect(new URL("/login", request.url));
}

export const config = {
  matcher: ["/", "/register", "/admin/:path*", "/api/admin/:path*"],
};
