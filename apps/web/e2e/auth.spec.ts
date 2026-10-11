import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";

test("login form is keyboard operable and presents the generic sign-in error", async ({ page }) => {
  let csrfHeader = "";
  let originHeader = "";
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route("**/api/v1/auth/login", async (route) => {
    const headers = route.request().headers();
    csrfHeader = headers["x-csrf-token"] ?? "";
    originHeader = headers.origin ?? "";
    await route.fulfill({
      status: 401,
      contentType: "application/json",
      body: JSON.stringify({
        error: {
          code: "AUTH_REQUIRED",
          message: "Неверный логин или пароль.",
          request_id: "00000000-0000-4000-8000-000000000001",
          retryable: false,
        },
      }),
    });
  });

  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Войти в учебный кабинет" })).toBeVisible();
  await expect(page.getByLabel("Пароль")).toHaveAttribute("minlength", "8");
  await page.getByLabel("Логин").fill("synthetic-reader@example.test");
  await page.getByLabel("Пароль").fill("synthetic-password-42");
  await page.getByLabel("Логин").focus();
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Пароль")).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Войти" })).toBeFocused();
  await page.keyboard.press("Enter");

  await expect(page.locator(".auth-error")).toHaveText("Неверный логин или пароль.");
  expect(csrfHeader).toBe("synthetic-csrf-token-0123456789");
  expect(originHeader).toBe("http://127.0.0.1:3100");
  expect(await page.evaluate(() => Object.keys(localStorage))).toHaveLength(0);
  expect(await page.evaluate(() => Object.keys(sessionStorage))).toHaveLength(0);
  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
  }
});

test("activation form removes the one-time invitation from the address bar", async ({ page }) => {
  let documentRequestUrl = "";
  page.on("request", (request) => {
    if (request.resourceType() === "document") documentRequestUrl = request.url();
  });
  await page.goto("/activate#token=synthetic-invitation-token-0123456789");

  await expect(page.getByRole("heading", { name: "Активировать приглашение" })).toBeVisible();
  await expect.poll(() => page.url()).toBe("http://127.0.0.1:3100/activate");
  expect(documentRequestUrl).not.toContain("synthetic-invitation-token");
  await expect(page.getByLabel("Логин")).toBeVisible();
  await expect(page.getByLabel("Пароль")).toBeVisible();
  await expect(page.getByLabel("Пароль")).toHaveAttribute("minlength", "8");
  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
  }
});

test("login and activation layouts fit desktop, tablet, and mobile", async ({ page }) => {
  const widths = [360, 768, 1440];
  const screenshotDirectory = resolve(process.cwd(), "../../.private/ui-review/t02");
  await mkdir(screenshotDirectory, { recursive: true });

  await page.goto("/login");
  await expect(page.getByLabel("Логин")).toBeVisible();
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    await page.screenshot({ path: resolve(screenshotDirectory, `login-${width}.png`) });
  }

  await page.goto("/activate#token=synthetic-invitation-token-0123456789");
  await expect(page.getByLabel("Логин")).toBeVisible();
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    await page.screenshot({ path: resolve(screenshotDirectory, `activate-${width}.png`) });
  }
});
