import { randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { expect, type Page, test } from "@playwright/test";

async function mockSuccessfulLogin(page: Page) {
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route("**/api/v1/auth/login", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({}) });
  });
}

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
  const pageOrigin = new URL(page.url()).origin;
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
  expect(originHeader).toBe(pageOrigin);
  expect(await page.evaluate(() => Object.keys(localStorage))).toHaveLength(0);
  expect(await page.evaluate(() => Object.keys(sessionStorage))).toHaveLength(0);
  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
  }
});

test("successful login opens the learning cabinet instead of returning to the public landing page", async ({
  page,
}) => {
  await mockSuccessfulLogin(page);
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ courses: [] }),
    });
  });

  await page.goto("/login");
  await page.getByLabel("Логин").fill("synthetic-reader@example.test");
  await page.getByLabel("Пароль").fill("synthetic-password-42");
  await page.getByRole("button", { name: "Войти" }).click();

  await expect(page).toHaveURL(/\/learn$/);
  await expect(page.getByRole("heading", { name: "Продолжить обучение" })).toBeVisible();
  await expect(page.getByRole("status")).toHaveText("Сейчас нет курсов с активным доступом.");
});

test("successful login returns to a same-origin destination", async ({ page }) => {
  await mockSuccessfulLogin(page);
  await page.route("**/api/v1/books/ai-dentistry", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        slug: "ai-dentistry",
        title: "Synthetic learning book",
        description: "A clearly synthetic interface fixture.",
        author_display_name: "Synthetic author",
        access_state: "open",
        edition_id: "00000000-0000-4000-8000-000000000031",
      }),
    });
  });
  await page.goto("/login?next=%2Fbooks%2Fai-dentistry");
  await page.getByLabel("Логин").fill("synthetic-reader@example.test");
  await page.getByLabel("Пароль").fill("synthetic-password-42");
  await page.getByRole("button", { name: "Войти" }).click();

  await expect(page).toHaveURL(/\/books\/ai-dentistry$/);
  await expect(page.getByRole("heading", { name: "Synthetic learning book" })).toBeVisible();
});

test("successful login rejects an external destination and opens the cabinet", async ({ page }) => {
  await mockSuccessfulLogin(page);
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ courses: [] }),
    });
  });
  await page.goto("/login?next=https%3A%2F%2Fexample.test%2Foutside");
  await page.getByLabel("Логин").fill("synthetic-reader@example.test");
  await page.getByLabel("Пароль").fill("synthetic-password-42");
  await page.getByRole("button", { name: "Войти" }).click();

  await expect(page).toHaveURL(/\/learn$/);
  await expect(page.getByRole("heading", { name: "Продолжить обучение" })).toBeVisible();
});

test("activation form removes the one-time invitation from the address bar", async ({ page }) => {
  let documentRequestUrl = "";
  page.on("request", (request) => {
    if (request.resourceType() === "document") documentRequestUrl = request.url();
  });
  await page.goto("/activate#token=synthetic-invitation-token-0123456789");

  await expect(page.getByRole("heading", { name: "Активировать приглашение" })).toBeVisible();
  const expectedUrl = new URL("/activate", documentRequestUrl).href;
  await expect.poll(() => page.url()).toBe(expectedUrl);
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

test("successful invitation activation opens the learning cabinet", async ({ page }) => {
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route("**/api/v1/auth/accept-invite", async (route) => {
    await route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({}) });
  });
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ courses: [] }),
    });
  });

  await page.goto("/activate#token=synthetic-invitation-token-0123456789");
  await page.getByLabel("Логин").fill("synthetic-reader@example.test");
  await page.getByLabel("Пароль").fill("synthetic-password-42");
  await page.getByRole("button", { name: "Активировать" }).click();

  await expect(page).toHaveURL(/\/learn$/);
  await expect(page.getByRole("heading", { name: "Продолжить обучение" })).toBeVisible();
});

test("login and activation layouts fit desktop, tablet, and mobile", async ({ page }) => {
  const widths = [360, 768, 1440];
  const screenshotDirectory = resolve(
    process.cwd(),
    `../../.private/ui-review/t02-${randomUUID()}`,
  );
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
