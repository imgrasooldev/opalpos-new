import { NextResponse, type NextRequest } from "next/server";

import { ADMIN_COOKIE } from "@/lib/admin-backend";
import { storeFromHost } from "@/lib/store";

/**
 * On a store's own address (cloud-nine.opalpossystems.com) only the shop pages are served:
 * the home page and the sign-up and SaaS admin pages go to the store's login instead.
 *
 * On the main address, SaaS admin pages without an admin session go straight to the admin
 * login, so the dashboard never flashes before the redirect.
 */
export function proxy(request: NextRequest) {
  if (storeFromHost(request.headers.get("host"))) {
    return NextResponse.redirect(new URL("/login", request.url));
  }
  const { pathname } = request.nextUrl;
  const adminPage =
    (pathname === "/admin" || pathname.startsWith("/admin/")) &&
    ![
      "/admin/login",
      "/admin/forgot-password",
      "/admin/reset-password",
    ].includes(pathname);
  if (adminPage && !request.cookies.get(ADMIN_COOKIE)?.value) {
    return NextResponse.redirect(new URL("/admin/login", request.url));
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/", "/register", "/admin/:path*", "/api/admin/:path*"],
};
