import { randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";

const editionId = "00000000-0000-4000-8000-000000000031";
const fragmentId = "00000000-0000-4000-8000-000000000032";

function syntheticPdf(): string {
  const content = "BT /F1 24 Tf 72 700 Td (Synthetic SOKRAT reader fixture) Tj ET";
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    `<< /Length ${Buffer.byteLength(content, "ascii")} >>\nstream\n${content}\nendstream`,
  ];
  let output = "%PDF-1.4\n";
  const offsets = [0];
  objects.forEach((object, index) => {
    offsets.push(Buffer.byteLength(output, "ascii"));
    output += `${index + 1} 0 obj\n${object}\nendobj\n`;
  });
  const xrefOffset = Buffer.byteLength(output, "ascii");
  output += `xref\n0 ${offsets.length}\n0000000000 65535 f \n`;
  for (const offset of offsets.slice(1)) {
    output += `${String(offset).padStart(10, "0")} 00000 n \n`;
  }
  output += `trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF\n`;
  return output;
}

test("book landing redeems a code without persisting it and unlocks the reader", async ({
  page,
}) => {
  let hasAccess = false;
  let redeemedCode = "";
  let idempotencyKey = "";
  await page.route("**/api/v1/books/ai-dentistry", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        slug: "ai-dentistry",
        title: "Synthetic learning book",
        description: "A clearly synthetic interface fixture.",
        author_display_name: "Synthetic author",
        access_state: hasAccess ? "open" : "invite_required",
        edition_id: hasAccess ? editionId : null,
      }),
    });
  });
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route("**/api/v1/access/redeem", async (route) => {
    const request = route.request();
    redeemedCode = (request.postDataJSON() as { code: string }).code;
    idempotencyKey = request.headers()["idempotency-key"] ?? "";
    hasAccess = true;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: "00000000-0000-4000-8000-000000000033",
        resource_id: "00000000-0000-4000-8000-000000000034",
        capabilities: ["book.read"],
        expires_at: null,
      }),
    });
  });

  await page.goto("/books/ai-dentistry");
  await expect(page.getByRole("heading", { name: "Synthetic learning book" })).toBeVisible();
  const signInLinks = page.getByRole("link", { name: "Войти" });
  await expect(signInLinks).toHaveCount(2);
  for (const index of [0, 1]) {
    const href = await signInLinks.nth(index).getAttribute("href");
    expect(href).not.toBeNull();
    expect(new URL(href as string, page.url()).searchParams.get("next")).toBe(
      "/books/ai-dentistry",
    );
  }
  const screenshotDirectory = resolve(
    process.cwd(),
    `../../.private/ui-review/t03-book-invite-${randomUUID()}`,
  );
  await mkdir(screenshotDirectory, { recursive: true });
  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    await page.screenshot({
      path: resolve(screenshotDirectory, `book-invite-${width}.png`),
      fullPage: true,
    });
  }
  await page.getByLabel("Код доступа").fill("SKR-synthetic-access-code-0123456789");
  await page.getByRole("button", { name: "Активировать код" }).click();
  await expect(page.getByRole("link", { name: "Читать книгу" })).toBeVisible();
  expect(redeemedCode).toBe("SKR-synthetic-access-code-0123456789");
  expect(idempotencyKey).toMatch(/^[0-9a-f-]{36}$/i);
  expect(await page.evaluate(() => Object.keys(localStorage))).toHaveLength(0);
  expect(await page.evaluate(() => Object.keys(sessionStorage))).toHaveLength(0);
  expect(page.url()).not.toContain("synthetic-access-code");
  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    await page.screenshot({
      path: resolve(screenshotDirectory, `book-${width}.png`),
      fullPage: true,
    });
  }
});

test("reader loads a protected manifest and requests its file through the same origin", async ({
  page,
}) => {
  let fileRequested = false;
  await page.route(`**/api/v1/editions/${editionId}/manifest`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        edition_id: editionId,
        book_id: "00000000-0000-4000-8000-000000000035",
        version: 1,
        title: "Synthetic reader preview",
        page_count: 2,
        chapters: [{ id: fragmentId, title: "Synthetic chapter", first_page_index: 0 }],
        can_download: false,
        dialogue_coverage: [],
        last_locator: null,
      }),
    });
  });
  await page.route(`**/api/v1/editions/${editionId}/file`, async (route) => {
    fileRequested = true;
    const pdf = syntheticPdf();
    await route.fulfill({
      status: 200,
      contentType: "application/pdf",
      headers: {
        "Cache-Control": "private, no-store",
        "Content-Disposition": 'inline; filename="book.pdf"',
        "Content-Length": String(Buffer.byteLength(pdf, "ascii")),
        Vary: "Cookie",
        "X-Content-Type-Options": "nosniff",
      },
      body: pdf,
    });
  });

  await page.goto(`/read/${editionId}`);
  await expect(page.getByRole("heading", { name: "Synthetic reader preview" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Содержание" })).toContainText(
    "Synthetic chapter",
  );
  await expect(page.getByRole("link", { name: "Скачать PDF" })).toHaveCount(0);
  await expect(page.locator("iframe[title='Книга: Synthetic reader preview']")).toBeVisible();
  await expect.poll(() => fileRequested).toBe(true);
  await expect(page.locator("iframe[title='Книга: Synthetic reader preview']")).toHaveAttribute(
    "src",
    `/api/v1/editions/${editionId}/file#page=1&view=FitH`,
  );
  const screenshotDirectory = resolve(
    process.cwd(),
    `../../.private/ui-review/t03-reader-${randomUUID()}`,
  );
  await mkdir(screenshotDirectory, { recursive: true });
  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    await page.screenshot({
      path: resolve(screenshotDirectory, `reader-${width}.png`),
      fullPage: true,
    });
  }
});
