import { expect, test } from "@playwright/test";

test("web pages and same-origin API responses expose the security header matrix", async ({
  page,
}) => {
  const expectedHeaders: Record<string, string> = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "SAMEORIGIN",
    "referrer-policy": "strict-origin-when-cross-origin",
    "permissions-policy": "camera=(), microphone=(), geolocation=()",
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
  };
  const routes = ["/", "/login", "/books/ai-dentistry"];

  for (const route of routes) {
    const response = await page.goto(route);
    if (!response) throw new Error(`Expected an HTTP response for ${route}`);
    const headers = await response.allHeaders();
    for (const [name, value] of Object.entries(expectedHeaders)) {
      expect(headers[name], `${name} on ${route}`).toBe(value);
    }
    const policy = headers["content-security-policy"];
    expect(policy, `Content-Security-Policy on ${route}`).toContain("default-src 'self'");
    expect(policy).toContain("object-src 'none'");
    expect(policy).toContain("frame-ancestors 'self'");
    expect(headers["x-powered-by"]).toBeUndefined();
    expect(headers["strict-transport-security"]).toBeUndefined();
  }

  const health = await page.request.get("/api/v1/health");
  const healthHeaders = await health.headers();
  for (const [name, value] of Object.entries(expectedHeaders)) {
    expect(healthHeaders[name], `${name} on /api/v1/health`).toBe(value);
  }
  expect(healthHeaders["x-powered-by"]).toBeUndefined();
  expect(healthHeaders["strict-transport-security"]).toBeUndefined();
});

test("page scripts require a fresh CSP nonce and reject unnonced inline code", async ({ page }) => {
  const response = await page.goto("/");
  if (!response) throw new Error("Expected an HTTP response for /");

  const headers = await response.allHeaders();
  const policy = headers["content-security-policy"] ?? "";
  const scriptSource = policy.match(/(?:^|;)\s*script-src\s+([^;]+)/i)?.[1] ?? "";
  expect(scriptSource).not.toContain("'unsafe-inline'");
  const nonce = scriptSource.match(/'nonce-([^']+)'/)?.[1];
  expect(nonce).toBeTruthy();

  const inlineScripts = await page.locator("script:not([src])").evaluateAll(
    (scripts, policyNonce) =>
      scripts.map((script) => {
        const element = script as HTMLScriptElement;
        const scriptNonce = element.nonce ?? "";
        return {
          id: element.id,
          type: element.type,
          className: element.className,
          parent: element.parentElement?.tagName ?? "",
          hasNonce: scriptNonce.length > 0,
          nonceMatchesPolicy: scriptNonce === policyNonce,
          textLength: element.textContent?.length ?? 0,
        };
      }),
    nonce,
  );
  const executableInlineScripts = inlineScripts.filter((script) => script.textLength > 0);
  expect(executableInlineScripts.length).toBeGreaterThan(0);
  expect(
    executableInlineScripts.every((script) => script.nonceMatchesPolicy),
    JSON.stringify(inlineScripts),
  ).toBe(true);

  await page.route("**/__sokrat_csp_probe", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "text/html",
      headers: { "content-security-policy": policy },
      body: "<!doctype html><html><body><script>window.__sokratUnauthorizedScriptRan = true</script></body></html>",
    });
  });
  const probeResponse = await page.goto("/__sokrat_csp_probe");
  if (!probeResponse) throw new Error("Expected an HTTP response for the CSP probe");
  expect((await probeResponse.allHeaders())["content-security-policy"]).toBe(policy);
  expect(
    await page.evaluate(
      () =>
        (window as Window & { __sokratUnauthorizedScriptRan?: boolean })
          .__sokratUnauthorizedScriptRan,
    ),
  ).toBeUndefined();

  const secondResponse = await page.goto("/login");
  if (!secondResponse) throw new Error("Expected an HTTP response for /login");
  const secondPolicy = (await secondResponse.allHeaders())["content-security-policy"] ?? "";
  const secondNonce = secondPolicy.match(/(?:^|;)\s*script-src\s+[^;]*'nonce-([^']+)'/i)?.[1] ?? "";
  expect(secondNonce).toBeTruthy();
  expect(secondNonce).not.toBe(nonce);
});

test("book metadata is rendered as text and cannot execute an injected HTML payload", async ({
  page,
}) => {
  const payload = '<img src=x onerror="window.__sokratXssRuns += 1">';
  const externalRequests: string[] = [];
  await page.addInitScript(() => {
    Object.defineProperty(window, "__sokratXssRuns", { value: 0, writable: true });
  });
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (!["127.0.0.1", "localhost"].includes(url.hostname)) externalRequests.push(url.origin);
  });
  await page.route("**/api/v1/books/ai-dentistry", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        slug: "ai-dentistry",
        title: payload,
        description: payload,
        author_display_name: "Synthetic security fixture",
        access_state: "invite_required",
        edition_id: null,
      }),
    });
  });

  await page.goto("/books/ai-dentistry");
  await expect(page.locator("h1")).toHaveText(payload);
  await expect(page.locator("img")).toHaveCount(0);
  expect(
    await page.evaluate(
      () => (window as unknown as Window & { __sokratXssRuns: number }).__sokratXssRuns,
    ),
  ).toBe(0);
  expect(externalRequests).toEqual([]);
});
