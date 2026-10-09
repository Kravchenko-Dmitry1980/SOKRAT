import { expect, test } from "@playwright/test";

test("local shell identifies the AI helper and empty data state", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Учиться вдумчиво" })).toBeVisible();
  await expect(page.getByLabel("ИИ-помощник Сократ")).toContainText("ИИ-помощник");
  await expect(page.getByRole("status")).toContainText("пока не подключены");
  await expect(page.getByRole("link", { name: "Перейти к содержимому" })).toBeAttached();

  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    const documentWidth = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(documentWidth).toBeLessThanOrEqual(width);
  }
});
