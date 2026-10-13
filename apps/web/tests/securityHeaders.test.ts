import { NextRequest } from "next/server";
import { expect, test } from "vitest";
import { createContentSecurityPolicy } from "../lib/securityPolicy";
import nextConfig from "../next.config";
import { proxy } from "../proxy";

async function securityHeadersForMode(mode: "development" | "production") {
  const originalMode = process.env.NODE_ENV;
  Reflect.set(process.env, "NODE_ENV", mode);
  try {
    const rules = await nextConfig.headers?.();
    expect(rules).toBeDefined();

    const globalRule = rules?.find((rule) => rule.source === "/:path*");
    expect(globalRule).toBeDefined();
    return new Map(globalRule?.headers.map(({ key, value }) => [key.toLowerCase(), value]) ?? []);
  } finally {
    if (originalMode === undefined) Reflect.deleteProperty(process.env, "NODE_ENV");
    else Reflect.set(process.env, "NODE_ENV", originalMode);
  }
}

test("static security headers remain configured without a reusable CSP", async () => {
  const headers = await securityHeadersForMode("production");
  expect(headers.has("content-security-policy")).toBe(false);
  expect(headers.get("x-content-type-options")).toBe("nosniff");
  expect(headers.get("x-frame-options")).toBe("SAMEORIGIN");
  expect(headers.get("referrer-policy")).toBe("strict-origin-when-cross-origin");
  expect(headers.get("permissions-policy")).toBe("camera=(), microphone=(), geolocation=()");
  expect(headers.get("cross-origin-opener-policy")).toBe("same-origin");
  expect(headers.get("cross-origin-resource-policy")).toBe("same-origin");
  expect(headers.has("strict-transport-security")).toBe(false);
  expect(nextConfig.poweredByHeader).toBe(false);
});

test("production page policy binds scripts to a nonce and blocks inline script fallback", () => {
  const policy = createContentSecurityPolicy("dGVzdC1ub25jZS0wMTIzNDU2Nzg5YWJjZGVm", false);
  const scriptSource = policy.match(/(?:^|;)\s*script-src\s+([^;]+)/i)?.[1] ?? "";
  expect(scriptSource).toContain("'nonce-dGVzdC1ub25jZS0wMTIzNDU2Nzg5YWJjZGVm'");
  expect(scriptSource).toContain("'strict-dynamic'");
  expect(scriptSource).not.toContain("'unsafe-inline'");
  expect(scriptSource).not.toContain("'unsafe-eval'");
});

test("development page policy keeps dev runtime access but not inline-script fallback", () => {
  const policy = createContentSecurityPolicy("dGVzdC1ub25jZS0wMTIzNDU2Nzg5YWJjZGVm", true);
  const scriptSource = policy.match(/(?:^|;)\s*script-src\s+([^;]+)/i)?.[1] ?? "";
  expect(scriptSource).toContain("'nonce-dGVzdC1ub25jZS0wMTIzNDU2Nzg5YWJjZGVm'");
  expect(scriptSource).toContain("'unsafe-eval'");
  expect(scriptSource).not.toContain("'unsafe-inline'");
  expect(policy).toContain("connect-src 'self' ws: wss:");
  expect(policy).toContain("style-src 'self' 'unsafe-inline'");
});

test("proxy generates distinct per-request nonces without reflecting a browser nonce", () => {
  const first = proxy(
    new NextRequest("http://127.0.0.1:3100/", { headers: { "x-nonce": "attacker-controlled" } }),
  );
  const second = proxy(new NextRequest("http://127.0.0.1:3100/login"));
  const firstPolicy = first.headers.get("content-security-policy") ?? "";
  const secondPolicy = second.headers.get("content-security-policy") ?? "";
  const firstNonce = firstPolicy.match(/'nonce-([^']+)'/)?.[1] ?? "";
  const secondNonce = secondPolicy.match(/'nonce-([^']+)'/)?.[1] ?? "";

  expect(firstNonce).toMatch(/^[A-Za-z0-9+/]{32}={0,2}$/);
  expect(firstNonce).not.toBe("attacker-controlled");
  expect(secondNonce).toMatch(/^[A-Za-z0-9+/]{32}={0,2}$/);
  expect(secondNonce).not.toBe(firstNonce);
  expect(first.headers.get("x-nonce")).toBeNull();
});
