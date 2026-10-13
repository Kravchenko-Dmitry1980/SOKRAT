import { randomBytes } from "node:crypto";
import { type NextRequest, NextResponse } from "next/server";
import { createContentSecurityPolicy } from "./lib/securityPolicy";

export function proxy(request: NextRequest) {
  const nonce = randomBytes(24).toString("base64");
  const contentSecurityPolicy = createContentSecurityPolicy(
    nonce,
    process.env.NODE_ENV === "development",
  );
  const requestHeaders = new Headers(request.headers);

  // Never trust or reflect a nonce supplied by the incoming browser request.
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", contentSecurityPolicy);

  const response = NextResponse.next({
    request: { headers: requestHeaders },
  });
  response.headers.set("Content-Security-Policy", contentSecurityPolicy);
  return response;
}

export const config = {
  matcher: ["/((?!api/|_next/static|_next/image|favicon.ico).*)"],
};
