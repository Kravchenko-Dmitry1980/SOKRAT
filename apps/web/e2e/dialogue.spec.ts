import { randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";

const editionId = "00000000-0000-4000-8000-000000000031";
const courseId = "00000000-0000-4000-8000-000000000036";
const fragmentId = "00000000-0000-4000-8000-000000000032";
const conversationId = "00000000-0000-4000-8000-000000000037";
const userMessageId = "00000000-0000-4000-8000-000000000038";
const assistantMessageId = "00000000-0000-4000-8000-000000000039";
const jobId = "00000000-0000-4000-8000-000000000040";

function syntheticPdf(
  content = "BT /F1 24 Tf 72 700 Td (Synthetic SOKRAT reader fixture) Tj ET",
): string {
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
  return `${output}trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF\n`;
}

test("Socrates stores questions, shows verified sources, and fits phone/tablet/desktop", async ({
  page,
}) => {
  let submitCount = 0;
  let submittedContext: unknown;
  let pageContextSubmitted: unknown;
  let olderCursorRequested: string | null = null;
  const locator = {
    kind: "pdf",
    pdf_page_index: 4,
    printed_page_label: "17",
    fragment_id: fragmentId,
  };
  const quote = "A verified source excerpt from the synthetic fixture.";

  await page.route("**/api/v1/editions/*/manifest", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        edition_id: editionId,
        book_id: "00000000-0000-4000-8000-000000000035",
        version: 1,
        title: "Synthetic reader preview",
        page_count: 8,
        chapters: [],
        can_download: false,
        dialogue_coverage: [
          { course_id: courseId, title: "Synthetic chapter", fragment_ids: [fragmentId] },
        ],
        last_locator: null,
      }),
    });
  });
  await page.route("**/api/v1/editions/*/file", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/pdf", body: syntheticPdf() });
  });
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: '{"courses":[]}' });
  });
  await page.route("**/api/v1/conversations**", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          items: [
            { id: conversationId, course_id: courseId, edition_id: editionId, mode: "explain" },
          ],
          next_cursor: null,
        }),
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
  await page.route("**/api/v1/conversations/*/messages**", async (route) => {
    if (route.request().method() === "GET") {
      const cursor = new URL(route.request().url()).searchParams.get("cursor");
      if (cursor) {
        olderCursorRequested = cursor;
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            items: [
              {
                id: "00000000-0000-4000-8000-000000000041",
                role: "user",
                body: "Synthetic earlier question",
                status: "completed",
                citations: [],
                synthetic: false,
                exercise: null,
              },
              {
                id: "00000000-0000-4000-8000-000000000042",
                role: "assistant",
                body: "Synthetic earlier answer",
                status: "completed",
                citations: [],
                synthetic: false,
                exercise: null,
              },
            ],
            next_cursor: null,
          }),
        });
        return;
      }
      const assistant = {
        id: assistantMessageId,
        role: "assistant",
        body: "Нашёл выдержки в опубликованном материале.",
        status: "completed",
        citations: [
          {
            fragment_id: fragmentId,
            edition_id: editionId,
            source_version: 1,
            content_hash: "a".repeat(64),
            locator,
            quote,
            source_url: `/api/v1/fragments/${fragmentId}`,
          },
        ],
        synthetic: false,
        exercise: null,
      };
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          items: [
            {
              id: userMessageId,
              role: "user",
              body: "Объясни источник",
              status: "completed",
              citations: [],
              synthetic: false,
              exercise: null,
            },
            assistant,
          ],
          next_cursor: "synthetic-older-message-cursor",
        }),
      });
      return;
    }
    submitCount += 1;
    const request = route.request();
    const body = request.postDataJSON() as { context?: unknown };
    if (submitCount === 2) submittedContext = body.context;
    if (submitCount === 3) pageContextSubmitted = body.context;
    expect(request.headers()["idempotency-key"]).toMatch(/^[0-9a-f-]{36}$/i);
    await route.fulfill({
      status: 202,
      contentType: "application/json",
      body: JSON.stringify({ user_message_id: userMessageId, job_id: jobId, status: "queued" }),
    });
  });
  await page.route(`**/api/v1/jobs/${jobId}`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: jobId,
        state: "succeeded",
        stage: "completed",
        result_id: assistantMessageId,
        error_code: null,
      }),
    });
  });
  await page.route(`**/api/v1/fragments/${fragmentId}`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: fragmentId,
        edition_id: editionId,
        text: `${quote} More synthetic source text for a protected reader preview.`,
        locator,
        source_title: "Synthetic source",
      }),
    });
  });

  await page.goto(`/read/${editionId}`);
  await expect(page.getByRole("heading", { name: "Synthetic reader preview" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Сократ" })).toBeVisible();
  await expect(page.getByText(quote)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Загрузить более ранние сообщения" }),
  ).toBeVisible();
  await expect(
    page.getByText(
      "Не вводите сюда данные реальных пациентов, имена или контакты, диагнозы и назначения. Используйте только вымышленные учебные примеры.",
    ),
  ).toBeVisible();
  await page.getByLabel("Ваш вопрос").fill("Объясни источник");
  await page.getByRole("button", { name: "Отправить вопрос" }).click();
  await expect(page.getByText(quote)).toBeVisible();
  await page.getByRole("button", { name: "Загрузить более ранние сообщения" }).click();
  await expect(page.getByText("Synthetic earlier question")).toBeVisible();
  expect(olderCursorRequested).toBe("synthetic-older-message-cursor");
  await page.getByRole("button", { name: "Показать источник" }).click();
  await expect(page.getByRole("heading", { name: "Synthetic source" })).toBeVisible();
  await expect(page.locator("iframe")).toHaveAttribute("src", /#page=5&view=FitH$/);

  await page.getByRole("button", { name: "Спросить об этом фрагменте" }).click();
  await page.getByLabel("Ваш вопрос").fill("Что важно в этом источнике?");
  await page.getByRole("button", { name: "Отправить вопрос" }).click();
  await expect
    .poll(() => submittedContext)
    .toEqual({
      edition_id: editionId,
      fragment_id: fragmentId,
      locator,
    });

  await page.getByLabel("Страница PDF").fill("3");
  await expect(page.locator("iframe")).toHaveAttribute("src", /#page=3&view=FitH$/);
  await page.getByRole("button", { name: "Спросить по странице PDF 3" }).click();
  await page.getByLabel("Ваш вопрос").fill("Объясни эту страницу.");
  await page.getByRole("button", { name: "Отправить вопрос" }).click();
  await expect
    .poll(() => pageContextSubmitted)
    .toEqual({
      edition_id: editionId,
      locator: {
        kind: "pdf",
        pdf_page_index: 2,
        printed_page_label: null,
        fragment_id: null,
      },
    });

  const screenshotDirectory = resolve(
    process.cwd(),
    `../../.private/ui-review/t14-patient-warning-dialogue-${randomUUID()}`,
  );
  await mkdir(screenshotDirectory, { recursive: true });
  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    await page.screenshot({
      path: resolve(screenshotDirectory, `dialogue-${width}.png`),
      fullPage: true,
    });
  }
});

test("Socrates ignores a second submission while creating the first conversation", async ({
  page,
}) => {
  let createCount = 0;
  let messageCount = 0;
  let markCreateStarted!: () => void;
  let releaseCreate!: () => void;
  const createStarted = new Promise<void>((resolve) => {
    markCreateStarted = resolve;
  });
  const createGate = new Promise<void>((resolve) => {
    releaseCreate = resolve;
  });

  await page.route("**/api/v1/editions/*/manifest", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        edition_id: editionId,
        book_id: "00000000-0000-4000-8000-000000000035",
        version: 1,
        title: "Synthetic double-submit preview",
        page_count: 8,
        chapters: [],
        can_download: false,
        dialogue_coverage: [{ course_id: courseId, title: "Synthetic chapter", fragment_ids: [] }],
        last_locator: null,
      }),
    });
  });
  await page.route("**/api/v1/editions/*/file", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/pdf", body: syntheticPdf() });
  });
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: '{"courses":[]}' });
  });
  await page.route("**/api/v1/conversations**", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({ status: 200, contentType: "application/json", body: '{"items":[]}' });
      return;
    }
    createCount += 1;
    markCreateStarted();
    await createGate;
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
  await page.route("**/api/v1/conversations/*/messages**", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({ status: 200, contentType: "application/json", body: '{"items":[]}' });
      return;
    }
    messageCount += 1;
    await route.fulfill({
      status: 202,
      contentType: "application/json",
      body: JSON.stringify({ user_message_id: userMessageId, job_id: jobId, status: "queued" }),
    });
  });
  await page.route(`**/api/v1/jobs/${jobId}`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: jobId,
        state: "succeeded",
        stage: "completed",
        result_id: assistantMessageId,
        error_code: null,
      }),
    });
  });

  await page.goto(`/read/${editionId}`);
  await page.getByLabel("Ваш вопрос").fill("Один синтетический вопрос.");
  await page.evaluate(() => {
    const form = document.querySelector(".socrates-form");
    if (!(form instanceof HTMLFormElement)) throw new Error("Dialogue form is unavailable.");
    form.requestSubmit();
    form.requestSubmit();
  });
  await createStarted;
  await page.waitForTimeout(75);
  const duplicateConversationCount = createCount;
  releaseCreate();
  await expect.poll(() => messageCount).toBeGreaterThan(0);

  expect(duplicateConversationCount).toBe(1);
  expect(messageCount).toBe(1);
});

test("Socrates retries an accepted message with the same idempotency key after a job poll failure", async ({
  page,
}) => {
  const idempotencyKeys: string[] = [];
  let jobPollCount = 0;

  await page.route("**/api/v1/editions/*/manifest", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        edition_id: editionId,
        book_id: "00000000-0000-4000-8000-000000000035",
        version: 1,
        title: "Synthetic recovery preview",
        page_count: 8,
        chapters: [],
        can_download: false,
        dialogue_coverage: [{ course_id: courseId, title: "Synthetic chapter", fragment_ids: [] }],
        last_locator: null,
      }),
    });
  });
  await page.route("**/api/v1/editions/*/file", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/pdf", body: syntheticPdf() });
  });
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route("**/api/v1/conversations**", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({ status: 200, contentType: "application/json", body: '{"items":[]}' });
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
  await page.route("**/api/v1/conversations/*/messages**", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({ status: 200, contentType: "application/json", body: '{"items":[]}' });
      return;
    }
    idempotencyKeys.push(route.request().headers()["idempotency-key"] ?? "");
    await route.fulfill({
      status: 202,
      contentType: "application/json",
      body: JSON.stringify({ user_message_id: userMessageId, job_id: jobId, status: "queued" }),
    });
  });
  await page.route("**/api/v1/jobs/*", async (route) => {
    jobPollCount += 1;
    if (jobPollCount === 1) {
      await route.abort("failed");
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: jobId,
        state: "succeeded",
        stage: "completed",
        result_id: assistantMessageId,
        error_code: null,
      }),
    });
  });

  await page.goto(`/read/${editionId}`);
  await page.getByLabel("Ваш вопрос").fill("Объясни источник после сбоя");
  await page.getByRole("button", { name: "Отправить вопрос" }).click();
  await expect(page.locator(".auth-error")).toContainText(
    "Не удалось определить, сохранился ли вопрос",
  );
  const retry = page.getByRole("button", { name: "Повторить с тем же ключом" });
  await expect(retry).toBeVisible();

  await retry.click();
  await expect.poll(() => idempotencyKeys.length).toBe(2);
  expect(idempotencyKeys[1]).toBe(idempotencyKeys[0]);
  await expect(page.getByTestId("dialogue-status")).toHaveText("Обработка завершена.");
  await expect(retry).toHaveCount(0);
});

test("Socrates ignores a delayed older page after switching conversation mode", async ({
  page,
}) => {
  const explainConversationId = "00000000-0000-4000-8000-000000000071";
  const discussConversationId = "00000000-0000-4000-8000-000000000072";
  let markOlderStarted!: () => void;
  let releaseOlder!: () => void;
  const olderStarted = new Promise<void>((resolve) => {
    markOlderStarted = resolve;
  });
  const olderGate = new Promise<void>((resolve) => {
    releaseOlder = resolve;
  });

  await page.route("**/api/v1/editions/*/manifest", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        edition_id: editionId,
        book_id: "00000000-0000-4000-8000-000000000035",
        version: 1,
        title: "Synthetic mode-race preview",
        page_count: 2,
        chapters: [],
        can_download: false,
        dialogue_coverage: [{ course_id: courseId, title: "Synthetic chapter", fragment_ids: [] }],
        last_locator: null,
      }),
    });
  });
  await page.route("**/api/v1/editions/*/file", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/pdf", body: syntheticPdf() });
  });
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: '{"courses":[]}' });
  });
  await page.route("**/api/v1/conversations**", async (route) => {
    const mode = new URL(route.request().url()).searchParams.get("mode");
    const id = mode === "discuss" ? discussConversationId : explainConversationId;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: [{ id, course_id: courseId, edition_id: editionId, mode }],
        next_cursor: null,
      }),
    });
  });
  await page.route("**/api/v1/conversations/*/messages**", async (route) => {
    if (route.request().method() !== "GET") {
      await route.fulfill({ status: 500, body: "Unexpected message submission" });
      return;
    }
    const segments = new URL(route.request().url()).pathname.split("/");
    const requestedConversationId = segments.at(-2);
    const cursor = new URL(route.request().url()).searchParams.get("cursor");
    if (requestedConversationId === explainConversationId && cursor) {
      markOlderStarted();
      await olderGate;
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          items: [
            {
              id: "00000000-0000-4000-8000-000000000073",
              role: "assistant",
              body: "STALE EXPLAIN HISTORY",
              status: "completed",
              citations: [],
              synthetic: false,
              exercise: null,
            },
          ],
          next_cursor: "stale-explain-cursor",
        }),
      });
      return;
    }
    const discuss = requestedConversationId === discussConversationId;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: [
          {
            id: discuss
              ? "00000000-0000-4000-8000-000000000074"
              : "00000000-0000-4000-8000-000000000075",
            role: "assistant",
            body: discuss ? "CURRENT DISCUSS HISTORY" : "CURRENT EXPLAIN HISTORY",
            status: "completed",
            citations: [],
            synthetic: false,
            exercise: null,
          },
        ],
        next_cursor: discuss ? null : "older-explain-cursor",
      }),
    });
  });

  await page.goto(`/read/${editionId}`);
  await expect(page.getByText("CURRENT EXPLAIN HISTORY")).toBeVisible();
  await page.getByRole("button", { name: "Загрузить более ранние сообщения" }).click();
  await olderStarted;
  await page.getByRole("button", { name: "Обсудить" }).click();
  await expect(page.getByText("CURRENT DISCUSS HISTORY")).toBeVisible();
  releaseOlder();

  await expect(page.getByText("STALE EXPLAIN HISTORY")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Загрузить более ранние сообщения" })).toHaveCount(
    0,
  );
});

test("Socrates ignores a completed old-mode submission after its history request is delayed", async ({
  page,
}) => {
  const oldConversationId = "00000000-0000-4000-8000-000000000081";
  let markHistoryStarted!: () => void;
  let releaseHistory!: () => void;
  const historyStarted = new Promise<void>((resolve) => {
    markHistoryStarted = resolve;
  });
  const historyGate = new Promise<void>((resolve) => {
    releaseHistory = resolve;
  });

  await page.route("**/api/v1/editions/*/manifest", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        edition_id: editionId,
        book_id: "00000000-0000-4000-8000-000000000035",
        version: 1,
        title: "Synthetic submission-race preview",
        page_count: 2,
        chapters: [],
        can_download: false,
        dialogue_coverage: [{ course_id: courseId, title: "Synthetic chapter", fragment_ids: [] }],
        last_locator: null,
      }),
    });
  });
  await page.route("**/api/v1/editions/*/file", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/pdf", body: syntheticPdf() });
  });
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: '{"courses":[]}' });
  });
  await page.route("**/api/v1/conversations**", async (route) => {
    if (route.request().method() === "POST") {
      const body = route.request().postDataJSON() as { mode: string };
      await route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify({
          id: oldConversationId,
          course_id: courseId,
          edition_id: editionId,
          mode: body.mode,
        }),
      });
      return;
    }
    await route.fulfill({ status: 200, contentType: "application/json", body: '{"items":[]}' });
  });
  await page.route("**/api/v1/conversations/*/messages**", async (route) => {
    if (route.request().method() === "POST") {
      await route.fulfill({
        status: 202,
        contentType: "application/json",
        body: JSON.stringify({ user_message_id: userMessageId, job_id: jobId, status: "queued" }),
      });
      return;
    }
    markHistoryStarted();
    await historyGate;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: [
          {
            id: assistantMessageId,
            role: "assistant",
            body: "STALE SUBMISSION ANSWER",
            status: "completed",
            citations: [],
            synthetic: false,
            exercise: null,
          },
        ],
        next_cursor: null,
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
        stage: "completed",
        result_id: assistantMessageId,
        error_code: null,
      }),
    });
  });

  await page.goto(`/read/${editionId}`);
  await page.getByLabel("Ваш вопрос").fill("Синтетический вопрос в старом режиме.");
  await page.getByRole("button", { name: "Отправить вопрос" }).click();
  await historyStarted;
  await page.getByRole("button", { name: "Обсудить" }).click();
  await expect(page.getByRole("button", { name: "Обсудить" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  releaseHistory();

  await expect(page.getByText("STALE SUBMISSION ANSWER")).toHaveCount(0);
  await expect(page.getByText("Задайте вопрос по этой книге.")).toBeVisible();
});

test("textless PDF page context fails closed with a clear page-specific message", async ({
  page,
}) => {
  let submittedContext: unknown;
  const textlessPdf = syntheticPdf("");

  await page.route("**/api/v1/editions/*/manifest", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        edition_id: editionId,
        book_id: "00000000-0000-4000-8000-000000000035",
        version: 1,
        title: "Synthetic textless page preview",
        page_count: 2,
        chapters: [],
        can_download: false,
        dialogue_coverage: [{ course_id: courseId, title: "Synthetic chapter", fragment_ids: [] }],
        last_locator: null,
      }),
    });
  });
  await page.route("**/api/v1/editions/*/file", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/pdf", body: textlessPdf });
  });
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: '{"courses":[]}' });
  });
  await page.route("**/api/v1/conversations**", async (route) => {
    if (route.request().method() === "POST") {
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
      return;
    }
    await route.fulfill({ status: 200, contentType: "application/json", body: '{"items":[]}' });
  });
  await page.route("**/api/v1/conversations/*/messages**", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({ status: 200, contentType: "application/json", body: '{"items":[]}' });
      return;
    }
    submittedContext = (route.request().postDataJSON() as { context?: unknown }).context;
    await route.fulfill({
      status: 404,
      contentType: "application/json",
      body: JSON.stringify({ error: { code: "NOT_FOUND" } }),
    });
  });

  await page.setViewportSize({ width: 360, height: 900 });
  await page.goto(`/read/${editionId}`);
  await page.getByRole("button", { name: "Спросить по странице PDF 1" }).click();
  await page.getByLabel("Ваш вопрос").fill("Объясни содержание этой страницы.");
  await page.getByRole("button", { name: "Отправить вопрос" }).click();
  await expect
    .poll(() => submittedContext)
    .toEqual({
      edition_id: editionId,
      locator: {
        kind: "pdf",
        pdf_page_index: 0,
        printed_page_label: null,
        fragment_id: null,
      },
    });
  await expect(page.locator(".socrates-panel .auth-error")).toHaveText(
    "Сервер не подтвердил опубликованный обработанный текст для страницы PDF 1 или право на диалог. Вопрос не отправлен.",
  );
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});
