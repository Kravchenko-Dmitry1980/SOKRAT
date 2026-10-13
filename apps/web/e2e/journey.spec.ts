import { expect, test } from "@playwright/test";

const editionId = "00000000-0000-4000-8000-000000000831";
const courseId = "00000000-0000-4000-8000-000000000832";
const fragmentId = "00000000-0000-4000-8000-000000000833";
const conversationId = "00000000-0000-4000-8000-000000000834";
const exerciseId = "00000000-0000-4000-8000-000000000835";
const jobId = "00000000-0000-4000-8000-000000000836";

function syntheticPdf(): string {
  const content = "BT /F1 18 Tf 72 700 Td (Synthetic SOKRAT journey) Tj ET";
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

test("synthetic reader journey keeps access, source, exercise, and saved state connected", async ({
  page,
}) => {
  let hasAccess = false;
  const exerciseAttempt: { current: Record<string, unknown> | null } = { current: null };
  let submittedContext: unknown;
  let conversationMode = "";
  const quote = "A verified excerpt from the synthetic journey fixture.";
  const locator = {
    kind: "pdf",
    pdf_page_index: 4,
    printed_page_label: "17",
    fragment_id: fragmentId,
  };

  await page.route("**/api/v1/books/ai-dentistry", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        slug: "ai-dentistry",
        title: "Synthetic journey book",
        description: "Synthetic test fixture only.",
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
    const body = route.request().postDataJSON() as { code?: string };
    expect(body.code).toBe("SKR-synthetic-journey-code-0000000001");
    hasAccess = true;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: "00000000-0000-4000-8000-000000000837",
        resource_id: courseId,
        capabilities: ["book.read"],
        expires_at: null,
      }),
    });
  });
  await page.route(`**/api/v1/editions/${editionId}/manifest`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        edition_id: editionId,
        book_id: "00000000-0000-4000-8000-000000000838",
        version: 1,
        title: "Synthetic journey book",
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
  await page.route(`**/api/v1/editions/${editionId}/file`, async (route) => {
    await route.fulfill({ status: 200, contentType: "application/pdf", body: syntheticPdf() });
  });
  await page.route("**/api/v1/me/learning", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: '{"courses":[]}' });
  });
  await page.route("**/api/v1/conversations**", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({ status: 200, contentType: "application/json", body: '{"items":[]}' });
      return;
    }
    const body = route.request().postDataJSON() as { mode?: string };
    conversationMode = body.mode ?? "";
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        id: conversationId,
        course_id: courseId,
        edition_id: editionId,
        mode: conversationMode,
      }),
    });
  });
  await page.route(`**/api/v1/conversations/${conversationId}/messages**`, async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          items: [
            {
              id: "00000000-0000-4000-8000-000000000839",
              role: "user",
              body: "Проверь моё понимание источника.",
              status: "completed",
              citations: [],
              synthetic: true,
              exercise: null,
            },
            {
              id: "00000000-0000-4000-8000-000000000840",
              role: "assistant",
              body: "Сначала проверьте вывод по опубликованному фрагменту.",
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
              synthetic: true,
              exercise: {
                id: exerciseId,
                revision: 1,
                kind: "find_error",
                prompt: "Укажите ошибку в синтетическом примере.",
                options: [],
                sample: "Намеренно неверный synthetic fixture.",
                synthetic: true,
              },
            },
          ],
        }),
      });
      return;
    }
    submittedContext = (route.request().postDataJSON() as { context?: unknown }).context;
    await route.fulfill({
      status: 202,
      contentType: "application/json",
      body: JSON.stringify({
        user_message_id: "00000000-0000-4000-8000-000000000839",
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
        stage: "completed",
        result_id: "00000000-0000-4000-8000-000000000840",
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
        text: `${quote} Additional synthetic source text.`,
        locator,
        source_title: "Synthetic verified source",
      }),
    });
  });
  await page.route(`**/api/v1/exercises/${exerciseId}`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: exerciseId,
        revision: 1,
        kind: "find_error",
        prompt: "Укажите ошибку в синтетическом примере.",
        options: [],
        sample: "Намеренно неверный synthetic fixture.",
        synthetic: true,
      }),
    });
  });
  await page.route(`**/api/v1/exercises/${exerciseId}/attempts/latest`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(exerciseAttempt.current),
    });
  });
  await page.route(`**/api/v1/exercises/${exerciseId}/attempts`, async (route) => {
    exerciseAttempt.current = {
      id: "00000000-0000-4000-8000-000000000841",
      exercise_id: exerciseId,
      exercise_revision: 1,
      status: "awaiting_review",
      submitted_answer: "Synthetic saved answer.",
      shared_with_author: false,
      feedback: null,
    };
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify(exerciseAttempt.current),
    });
  });

  await page.goto("/books/ai-dentistry");
  await expect(page.getByRole("heading", { name: "Synthetic journey book" })).toBeVisible();
  await page.getByLabel("Код доступа").fill("SKR-synthetic-journey-code-0000000001");
  await page.getByRole("button", { name: "Активировать код" }).click();
  await expect(page.getByRole("link", { name: "Читать книгу" })).toBeVisible();
  await page.getByRole("link", { name: "Читать книгу" }).click();
  await expect(page.getByRole("heading", { name: "Synthetic journey book" })).toBeVisible();

  await page.getByRole("button", { name: "Проверить меня" }).click();
  await page.getByLabel("Ваш вопрос").fill("Проверь моё понимание источника.");
  await page.getByRole("button", { name: "Отправить вопрос" }).click();
  await expect(page.getByText("Укажите ошибку в синтетическом примере.")).toBeVisible();
  await expect(page.getByTestId("dialogue-status")).toHaveText("Обработка завершена.");
  expect(conversationMode).toBe("check");

  await page.getByRole("button", { name: "Показать источник" }).click();
  await expect(page.getByRole("heading", { name: "Synthetic verified source" })).toBeVisible();
  await page.getByRole("button", { name: "Спросить об этом фрагменте" }).click();
  await page.getByLabel("Ваш вопрос").fill("Что важно в выбранном источнике?");
  await page.getByRole("button", { name: "Отправить вопрос" }).click();
  await expect(page.getByTestId("dialogue-status")).toHaveText("Обработка завершена.");
  expect(submittedContext).toEqual({ edition_id: editionId, fragment_id: fragmentId, locator });
  await page.getByRole("link", { name: "Открыть задание и отправить ответ" }).click();
  await expect(page).toHaveURL(new RegExp(`/exercises/${exerciseId}$`));
  await expect(page.getByText("СИНТЕТИЧЕСКОЕ УПРАЖНЕНИЕ — НЕ ОЦЕНКА КОМПЕТЕНТНОСТИ")).toBeVisible();
  await page.getByLabel("Ваш ответ").fill("Synthetic saved answer.");
  await page.getByRole("button", { name: "Отправить попытку" }).click();
  await expect(page.getByText("Ответ сохранён и ждёт человеческой проверки.")).toBeVisible();
  expect(exerciseAttempt.current).toMatchObject({ shared_with_author: false });
  await page.reload();
  await expect(page.getByLabel("Ваш ответ")).toHaveValue("Synthetic saved answer.");
  await expect(page.getByRole("button", { name: "Отправить попытку" })).toBeDisabled();
});
