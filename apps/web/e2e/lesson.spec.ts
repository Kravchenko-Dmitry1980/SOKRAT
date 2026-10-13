import { randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";

const lessonId = "00000000-0000-4000-8000-000000000041";
const courseId = "00000000-0000-4000-8000-000000000042";
const editionId = "00000000-0000-4000-8000-000000000043";
const mediaId = "00000000-0000-4000-8000-000000000044";
const conversationId = "00000000-0000-4000-8000-000000000045";
const jobId = "00000000-0000-4000-8000-000000000046";

function silentWav(): Buffer {
  const data = Buffer.alloc(8000 * 2 * 3);
  const header = Buffer.alloc(44);
  header.write("RIFF", 0, "ascii");
  header.writeUInt32LE(36 + data.length, 4);
  header.write("WAVE", 8, "ascii");
  header.write("fmt ", 12, "ascii");
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20);
  header.writeUInt16LE(1, 22);
  header.writeUInt32LE(8000, 24);
  header.writeUInt32LE(16000, 28);
  header.writeUInt16LE(2, 32);
  header.writeUInt16LE(16, 34);
  header.write("data", 36, "ascii");
  header.writeUInt32LE(data.length, 40);
  return Buffer.concat([header, data]);
}

test("lesson player keeps synthetic media private and sends its exact transcript time", async ({
  page,
}) => {
  let submittedContext: unknown;
  let savedProgress: unknown;
  await page.route(`**/api/v1/lessons/${lessonId}`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: lessonId,
        course_id: courseId,
        edition_id: editionId,
        revision: 1,
        title: "Synthetic sound and observation",
        text: "Техническая демонстрация, не лекция профессора.",
        media_refs: [mediaId],
        media_assets: [
          { id: mediaId, media_type: "audio/wav", duration_ms: 3000, synthetic: true },
        ],
        transcript_refs: [mediaId],
        exercise_ids: [],
        synthetic: true,
      }),
    });
  });
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        courses: [
          {
            course_id: courseId,
            edition_id: editionId,
            resume_lesson_id: lessonId,
            title: "Synthetic course",
            last_locator: { kind: "media", media_id: mediaId, start_ms: 1200, end_ms: 2200 },
            progress_version: 1,
            pending_attempts: 0,
          },
        ],
      }),
    });
  });
  await page.route(`**/api/v1/media/${mediaId}/transcript`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        media_id: mediaId,
        segments: [
          {
            start_ms: 1000,
            end_ms: 2500,
            text: "Синтетический технический фрагмент для проверки таймкода.",
          },
        ],
      }),
    });
  });
  await page.route(`**/api/v1/media/${mediaId}/file`, async (route) => {
    await route.fulfill({
      status: 200,
      headers: { "Accept-Ranges": "bytes", "Cache-Control": "private, no-store" },
      contentType: "audio/wav",
      body: silentWav(),
    });
  });
  await page.route(`**/api/v1/media/${mediaId}/captions`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "text/vtt",
      body: "WEBVTT\n\n00:00:01.000 --> 00:00:02.500\nСинтетический фрагмент.\n",
    });
  });
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route(`**/api/v1/me/progress/${courseId}`, async (route) => {
    savedProgress = route.request().postDataJSON();
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        resource_id: courseId,
        locator: { kind: "media", media_id: mediaId, start_ms: 1800, end_ms: 2800 },
        version: 2,
        saved_at: "2026-10-10T09:00:00Z",
      }),
    });
  });
  await page.route("**/api/v1/conversations**", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: [] }),
      });
      return;
    }
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        id: conversationId,
        course_id: courseId,
        edition_id: editionId,
        mode: "explain",
      }),
    });
  });
  await page.route(`**/api/v1/conversations/${conversationId}/messages**`, async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: [] }),
      });
      return;
    }
    submittedContext = (route.request().postDataJSON() as { context?: unknown }).context;
    await route.fulfill({
      status: 202,
      contentType: "application/json",
      body: JSON.stringify({
        user_message_id: "00000000-0000-4000-8000-000000000047",
        job_id: jobId,
        status: "queued",
      }),
    });
  });
  await page.route(`**/api/v1/jobs/${jobId}`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: jobId,
        state: "succeeded",
        stage: "complete",
        result_id: null,
        error_code: null,
      }),
    });
  });

  await page.goto(`/lessons/${lessonId}`);
  await expect(
    page.getByRole("heading", { name: "Synthetic sound and observation" }),
  ).toBeVisible();
  await expect(
    page.getByText("СИНТЕТИЧЕСКАЯ ТЕХНИЧЕСКАЯ ДЕМОНСТРАЦИЯ — НЕ ЛЕКЦИЯ ПРОФЕССОРА"),
  ).toBeVisible();
  await expect(
    page.getByText("Синтетический технический фрагмент для проверки таймкода."),
  ).toBeVisible();

  const audio = page.locator("audio");
  await expect(audio).toHaveAttribute("controls", "");
  await expect(audio).toHaveAttribute("preload", "none");
  expect(await audio.evaluate((element: HTMLAudioElement) => element.autoplay)).toBe(false);
  await expect(page.getByRole("button", { name: "Сохранить позицию лекции" })).toBeVisible();
  await expect
    .poll(() => audio.evaluate((element: HTMLAudioElement) => element.currentTime))
    .toBeCloseTo(1.2, 0);
  await page.getByRole("button", { name: "Вернуться к сохранённой позиции" }).click();
  const expectedStartMs = await audio.evaluate((element: HTMLAudioElement) =>
    Math.floor(element.currentTime * 1000),
  );
  expect(expectedStartMs).toBe(1200);
  await page.getByRole("button", { name: "Сохранить позицию лекции" }).click();
  await expect(page.locator(".media-progress-actions [role='status']")).toContainText(
    "Позиция лекции сохранена на сервере.",
  );
  expect(savedProgress).toEqual({
    expected_version: 1,
    locator: {
      kind: "media",
      media_id: mediaId,
      start_ms: expectedStartMs,
      end_ms: Math.min(3000, expectedStartMs + 1000),
    },
  });
  await expect(audio.locator("track[kind='captions']")).toHaveAttribute(
    "src",
    `/api/v1/media/${mediaId}/captions`,
  );
  await audio.evaluate((element: HTMLAudioElement) => element.play());
  await expect
    .poll(() => audio.evaluate((element: HTMLAudioElement) => element.paused))
    .toBe(false);
  await audio.evaluate((element: HTMLAudioElement) => element.pause());
  await page.getByRole("button", { name: "Спросить по фрагменту 00:01" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.locator(".selected-context")).toContainText("выбранному источнику");
  await page.getByLabel("Ваш вопрос").fill("Что здесь наблюдается?");
  await page.getByRole("button", { name: "Отправить вопрос" }).click();
  await expect
    .poll(() => submittedContext)
    .toEqual({
      edition_id: editionId,
      locator: { kind: "media", media_id: mediaId, start_ms: 1000, end_ms: 2500 },
      time_ms: 1000,
    });

  const screenshotDirectory = resolve(
    process.cwd(),
    `../../.private/ui-review/t09-${randomUUID()}`,
  );
  await mkdir(screenshotDirectory, { recursive: true });
  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    await page.screenshot({
      path: resolve(screenshotDirectory, `lesson-${width}.png`),
      fullPage: true,
    });
  }
});
