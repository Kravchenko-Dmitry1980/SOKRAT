import { randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";

const courseId = "00000000-0000-4000-8000-000000000101";
const editionId = "00000000-0000-4000-8000-000000000401";
const noteId = "00000000-0000-4000-8000-000000000611";
const savedAt = "2026-10-10T09:00:00Z";

function learning(lastPage: number | null, version: number | null) {
  return {
    courses: [
      {
        course_id: courseId,
        edition_id: editionId,
        resume_lesson_id: null,
        title: "Синтетический курс Альфа",
        last_locator:
          lastPage === null
            ? null
            : {
                kind: "pdf",
                pdf_page_index: lastPage,
                printed_page_label: null,
                fragment_id: null,
              },
        progress_version: version,
        pending_attempts: 0,
      },
    ],
  };
}

function note(body: string, version: number) {
  return {
    id: noteId,
    body,
    edition_id: editionId,
    locator: {
      kind: "pdf",
      pdf_page_index: 1,
      printed_page_label: null,
      fragment_id: null,
    },
    version,
  };
}

test("resume and save a book position only after server acknowledgement", async ({ page }) => {
  let progressRequest: Record<string, unknown> | null = null;
  let progressCalls = 0;
  await page.route("**/api/v1/editions/*/manifest", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        edition_id: editionId,
        book_id: "00000000-0000-4000-8000-000000000402",
        version: 1,
        title: "Synthetic progress book",
        page_count: 4,
        chapters: [],
        can_download: false,
        dialogue_coverage: [],
        last_locator: null,
      }),
    });
  });
  await page.route("**/api/v1/editions/*/file", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/pdf", body: "%PDF-1.4" });
  });
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(learning(1, 1)),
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
    progressCalls += 1;
    if (progressCalls > 1) {
      await route.abort();
      return;
    }
    progressRequest = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        resource_id: courseId,
        locator: {
          kind: "pdf",
          pdf_page_index: 2,
          printed_page_label: null,
          fragment_id: null,
        },
        version: 2,
        saved_at: savedAt,
      }),
    });
  });

  await page.goto(`/read/${editionId}`);
  await expect(page.getByRole("heading", { name: "Synthetic progress book" })).toBeVisible();
  const pageInput = page.getByRole("spinbutton", { name: "Страница PDF" });
  await expect(pageInput).toHaveValue("2");
  await expect(page.locator("iframe")).toHaveAttribute("src", /#page=2&view=FitH$/);
  await pageInput.fill("3");
  await page.getByRole("button", { name: "Сохранить позицию" }).click();
  await expect(page.getByRole("status")).toContainText("Позиция сохранена на сервере: страница 3.");
  expect(progressRequest).toEqual({
    expected_version: 1,
    locator: {
      kind: "pdf",
      pdf_page_index: 2,
      printed_page_label: null,
      fragment_id: null,
    },
  });
  expect(await page.evaluate(() => Object.keys(localStorage))).toHaveLength(0);
  expect(await page.evaluate(() => Object.keys(sessionStorage))).toHaveLength(0);
  await pageInput.fill("4");
  await page.getByRole("button", { name: "Сохранить позицию" }).click();
  await expect(page.locator(".progress-panel .auth-error")).toContainText(
    "Позиция не подтверждена сервером",
  );
  await expect(page.locator(".progress-panel .form-notice")).toHaveCount(0);

  const screenshotDirectory = resolve(
    process.cwd(),
    `../../.private/ui-review/t11-reader-progress-${randomUUID()}`,
  );
  await mkdir(screenshotDirectory, { recursive: true });
  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    await page.screenshot({
      path: resolve(screenshotDirectory, `reader-progress-${width}.png`),
      fullPage: true,
    });
  }
});

test("create, version-update, and delete private notes through acknowledged API writes", async ({
  page,
}) => {
  let created = false;
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(learning(null, null)),
    });
  });
  await page.route("**/api/v1/me/notes**", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: created ? [note("Synthetic private note v1.", 1)] : [] }),
      });
      return;
    }
    expect(route.request().method()).toBe("POST");
    const request = route.request().postDataJSON() as { expected_version: number; body: string };
    expect(request.expected_version).toBe(0);
    expect(request.body).toBe("Synthetic private note v1.");
    created = true;
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify(note(request.body, 1)),
    });
  });
  await page.route(`**/api/v1/me/notes/${noteId}`, async (route) => {
    const method = route.request().method();
    if (method === "PATCH") {
      const request = route.request().postDataJSON() as { expected_version: number; body: string };
      expect(request.expected_version).toBe(1);
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(note(request.body, 2)),
      });
      return;
    }
    expect(method).toBe("DELETE");
    created = false;
    await route.fulfill({ status: 204 });
  });
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });

  await page.goto("/notes");
  await expect(page.getByRole("heading", { name: "Мои заметки" })).toBeVisible();
  await page.getByLabel("Страница PDF").fill("2");
  await page.getByLabel("Текст заметки").first().fill("Synthetic private note v1.");
  await page.getByRole("button", { name: "Сохранить заметку" }).click();
  await expect(page.getByRole("status")).toContainText("Заметка сохранена на сервере.");
  const noteEditor = page.getByLabel("Текст заметки").nth(1);
  await expect(noteEditor).toHaveValue("Synthetic private note v1.");
  await noteEditor.fill("Synthetic private note v2.");
  await page.getByRole("button", { name: "Сохранить изменения" }).click();
  await expect(page.getByRole("status")).toContainText("Изменения заметки сохранены на сервере.");
  page.on("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Удалить заметку" }).click();
  await expect(page.locator(".form-notice")).toContainText("Заметка удалена.");
  await expect(page.getByText("Сохранённых заметок пока нет.")).toBeVisible();
  expect(await page.evaluate(() => Object.keys(localStorage))).toHaveLength(0);
  expect(await page.evaluate(() => Object.keys(sessionStorage))).toHaveLength(0);
  const screenshotDirectory = resolve(
    process.cwd(),
    `../../.private/ui-review/t11-notes-${randomUUID()}`,
  );
  await mkdir(screenshotDirectory, { recursive: true });
  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    await page.screenshot({
      path: resolve(screenshotDirectory, `notes-${width}.png`),
      fullPage: true,
    });
  }
});

test("learning dashboard resumes the published lesson for saved media progress", async ({
  page,
}) => {
  const lessonId = "00000000-0000-4000-8000-000000000671";
  const mediaId = "00000000-0000-4000-8000-000000000672";
  const lessonCourseId = "00000000-0000-4000-8000-000000000673";
  const lessonEditionId = "00000000-0000-4000-8000-000000000674";
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        courses: [
          {
            course_id: courseId,
            edition_id: editionId,
            resume_lesson_id: null,
            title: "Синтетический курс Альфа",
            last_locator: {
              kind: "pdf",
              pdf_page_index: 2,
              printed_page_label: null,
              fragment_id: null,
            },
            progress_version: 3,
            pending_attempts: 1,
          },
          {
            course_id: lessonCourseId,
            edition_id: lessonEditionId,
            resume_lesson_id: lessonId,
            title: "Синтетический аудиокурс",
            last_locator: { kind: "media", media_id: mediaId, start_ms: 900, end_ms: 1900 },
            progress_version: 2,
            pending_attempts: 0,
          },
        ],
      }),
    });
  });

  await page.goto("/learn");
  await expect(page.getByRole("heading", { name: "Продолжить обучение" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Продолжить обучение" })).toHaveAttribute(
    "href",
    `/read/${editionId}`,
  );
  await expect(page.getByRole("link", { name: "Продолжить урок" })).toHaveAttribute(
    "href",
    `/lessons/${lessonId}`,
  );
  await expect(page.getByText("1 ответ(а) ожидают продолжения или проверки.")).toBeVisible();
  const screenshotDirectory = resolve(
    process.cwd(),
    `../../.private/ui-review/t11-learning-dashboard-${randomUUID()}`,
  );
  await mkdir(screenshotDirectory, { recursive: true });
  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    await page.screenshot({
      path: resolve(screenshotDirectory, `learning-dashboard-${width}.png`),
      fullPage: true,
    });
  }
});

test("loads earlier private notes by cursor and stops at the final page", async ({ page }) => {
  const earlierNoteId = "00000000-0000-4000-8000-000000000612";
  const cursor = "synthetic-older-notes-cursor";
  const requestedCursors: (string | null)[] = [];
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(learning(null, null)),
    });
  });
  await page.route("**/api/v1/me/notes**", async (route) => {
    expect(route.request().method()).toBe("GET");
    const pageCursor = new URL(route.request().url()).searchParams.get("cursor");
    requestedCursors.push(pageCursor);
    const item = pageCursor
      ? { ...note("Synthetic earlier private note.", 1), id: earlierNoteId }
      : note("Synthetic recent private note.", 2);
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ items: [item], next_cursor: pageCursor ? null : cursor }),
    });
  });

  await page.goto("/notes");
  await expect(page.getByRole("heading", { name: "Мои заметки" })).toBeVisible();
  await expect(page.getByLabel("Текст заметки").nth(1)).toHaveValue(
    "Synthetic recent private note.",
  );
  const loadMore = page.getByRole("button", { name: "Загрузить более ранние заметки" });
  await expect(loadMore).toBeVisible();
  await loadMore.click();
  await expect(page.getByLabel("Текст заметки").nth(2)).toHaveValue(
    "Synthetic earlier private note.",
  );
  await expect(loadMore).toHaveCount(0);
  expect(requestedCursors).toContain(null);
  expect(requestedCursors.filter((requestedCursor) => requestedCursor === cursor)).toEqual([
    cursor,
  ]);

  const screenshotDirectory = resolve(
    process.cwd(),
    `../../.private/ui-review/t11-note-pagination-${randomUUID()}`,
  );
  await mkdir(screenshotDirectory, { recursive: true });
  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    await page.screenshot({
      path: resolve(screenshotDirectory, `notes-pagination-${width}.png`),
      fullPage: true,
    });
  }
});
