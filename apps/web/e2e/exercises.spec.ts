import { randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";

const exerciseId = "00000000-0000-4000-8000-000000000061";
const exerciseRevision = 2;

test("exercise keeps rubric private, labels the intentional error sample, and saves the attempt", async ({
  page,
}) => {
  const submissions: Array<{ key: string | undefined; body: unknown }> = [];
  let savedAttempt: Record<string, unknown> | null = null;
  await page.route(`**/api/v1/exercises/${exerciseId}`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: exerciseId,
        revision: exerciseRevision,
        kind: "find_error",
        prompt: "Укажите ошибку в примере.",
        options: [],
        sample: "Синтетический неверный пример для тестирования.",
        synthetic: true,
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
  await page.route(`**/api/v1/exercises/${exerciseId}/attempts/latest`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(savedAttempt),
    });
  });
  await page.route(`**/api/v1/exercises/${exerciseId}/attempts`, async (route) => {
    submissions.push({
      key: route.request().headers()["idempotency-key"],
      body: route.request().postDataJSON(),
    });
    savedAttempt = {
      id: "00000000-0000-4000-8000-000000000062",
      exercise_id: exerciseId,
      exercise_revision: exerciseRevision,
      status: "awaiting_review",
      submitted_answer: "Синтетическое объяснение.",
      shared_with_author: true,
      feedback: null,
    };
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify(savedAttempt),
    });
  });

  await page.goto(`/exercises/${exerciseId}`);
  await expect(page.getByRole("heading", { name: "Укажите ошибку в примере." })).toBeVisible();
  await expect(page.getByText("СИНТЕТИЧЕСКОЕ УПРАЖНЕНИЕ — НЕ ОЦЕНКА КОМПЕТЕНТНОСТИ")).toBeVisible();
  await expect(
    page.getByText(
      "Не вводите сюда данные реальных пациентов, имена или контакты, диагнозы и назначения. Используйте только вымышленные учебные примеры.",
    ),
  ).toBeVisible();
  await expect(page.getByText("Пример с намеренной ошибкой")).toBeVisible();
  await expect(page.getByText("Синтетический неверный пример для тестирования.")).toBeVisible();
  await expect(page.getByText(/rubric|answer key|эталонный ответ/i)).toHaveCount(0);
  await expect(page.getByLabel("Передать ответ автору на проверку")).not.toBeChecked();

  await page.getByLabel("Ваш ответ").fill("Синтетическое объяснение.");
  await page.getByLabel("Передать ответ автору на проверку").check();
  await page.getByRole("button", { name: "Отправить попытку" }).click();
  await expect(page.getByText("Ответ сохранён и ждёт человеческой проверки.")).toBeVisible();
  await expect.poll(() => submissions).toHaveLength(1);
  expect(submissions[0]?.body).toEqual({
    exercise_revision: exerciseRevision,
    answer: "Синтетическое объяснение.",
    share_with_author: true,
  });
  expect(submissions[0]?.key).toMatch(/^[0-9a-f-]{36}$/i);
  await expect(page.getByLabel("Передать ответ автору на проверку")).toBeChecked();

  await page.reload();
  await expect(page.getByLabel("Ваш ответ")).toHaveValue("Синтетическое объяснение.");
  await expect(page.getByLabel("Передать ответ автору на проверку")).toBeChecked();
  await expect(page.getByRole("button", { name: "Отправить попытку" })).toBeDisabled();

  const screenshotDirectory = resolve(
    process.cwd(),
    `../../.private/ui-review/t14-patient-warning-exercise-${randomUUID()}`,
  );
  await mkdir(screenshotDirectory, { recursive: true });
  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    const answerBox = await page.getByLabel("Ваш ответ").boundingBox();
    const formBox = await page.locator(".exercise-form").boundingBox();
    expect(answerBox?.width).toBeGreaterThan((formBox?.width ?? 0) * 0.9);
    await page.screenshot({
      path: resolve(screenshotDirectory, `exercise-${width}.png`),
      fullPage: true,
    });
  }
});
