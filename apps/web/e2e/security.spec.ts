import { expect, test } from "@playwright/test";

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
