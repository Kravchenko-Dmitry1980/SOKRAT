import { randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";

const ownerId = "00000000-0000-4000-8000-000000000071";
const reviewerId = "00000000-0000-4000-8000-000000000072";
const publicationId = "00000000-0000-4000-8000-000000000073";
const courseId = "00000000-0000-4000-8000-000000000074";
const offerId = "00000000-0000-4000-8000-000000000075";

test("author review and publication are separate versioned actions; only explicit handoffs appear", async ({
  page,
}) => {
  let currentUserId = reviewerId;
  let publicationState: "draft" | "approved" = "draft";
  let approvalBody: unknown;
  let publishBody: unknown;
  let replyBody: unknown;
  let reviewBody: unknown;
  const conversationRequests: string[] = [];

  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route("**/api/v1/me", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: currentUserId,
        display_name: "Synthetic user",
        roles: ["author"],
      }),
    });
  });
  await page.route("**/api/v1/author/editions", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: [
          {
            id: "00000000-0000-4000-8000-000000000076",
            title: "Synthetic edition",
            is_published: false,
          },
        ],
      }),
    });
  });
  await page.route("**/api/v1/author/materials", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: [
          {
            id: courseId,
            publication_id: publicationId,
            resource_type: "course",
            revision: 3,
            title: "Synthetic review course",
            created_by: ownerId,
            state: publicationState,
            approved_by: publicationState === "approved" ? reviewerId : null,
            published_at: null,
          },
        ],
      }),
    });
  });
  await page.route("**/api/v1/author/publications/*", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        item: {
          id: courseId,
          publication_id: publicationId,
          resource_type: "course",
          revision: 3,
          title: "Synthetic review course",
          created_by: ownerId,
          state: publicationState,
          approved_by: publicationState === "approved" ? reviewerId : null,
          published_at: null,
        },
        content_snapshot: { title: "Synthetic review course", synthetic: true },
      }),
    });
  });
  await page.route("**/api/v1/teacher-questions", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: [
          {
            id: "00000000-0000-4000-8000-000000000077",
            course_id: courseId,
            question: "Синтетический вопрос, переданный автору.",
            approved_context: "Только выбранный фрагмент.",
            state: "open",
            created_at: "2026-10-10T09:00:00Z",
            replies: [],
          },
        ],
      }),
    });
  });
  await page.route("**/api/v1/author/attempts", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: [
          {
            id: "00000000-0000-4000-8000-000000000078",
            exercise_id: "00000000-0000-4000-8000-000000000079",
            exercise_revision: 2,
            review_version: 0,
            status: "awaiting_review",
            submitted_answer: "Синтетический ответ, которым поделился читатель.",
            shared_with_author: true,
            feedback: null,
          },
        ],
      }),
    });
  });
  await page.route("**/api/v1/author/publications/*/approve", async (route) => {
    approvalBody = route.request().postDataJSON();
    publicationState = "approved";
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: courseId,
        publication_id: publicationId,
        resource_type: "course",
        revision: 3,
        title: "Synthetic review course",
        created_by: ownerId,
        state: "approved",
        approved_by: reviewerId,
        published_at: null,
      }),
    });
  });
  await page.route("**/api/v1/author/publications/*/publish", async (route) => {
    publishBody = route.request().postDataJSON();
    await route.fulfill({ status: 200, contentType: "application/json", body: "{}" });
  });
  await page.route("**/api/v1/teacher-questions/*/replies", async (route) => {
    replyBody = route.request().postDataJSON();
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({ id: "00000000-0000-4000-8000-000000000080", text: "Ответ автора." }),
    });
  });
  await page.route("**/api/v1/author/attempts/*/reviews", async (route) => {
    reviewBody = route.request().postDataJSON();
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        text: "Проверено автором.",
        preliminary: false,
        reviewer_type: "human",
      }),
    });
  });
  await page.route("**/api/v1/conversations**", async (route) => {
    conversationRequests.push(route.request().url());
    await route.fulfill({ status: 404, body: "not found" });
  });

  await page.goto("/author");
  await mkdir("test-results", { recursive: true });
  await expect(page.getByRole("heading", { name: "Материалы и проверка" })).toBeVisible();
  await expect(page.getByText("Личные диалоги Сократа сюда не попадают.")).toBeVisible();
  await page.getByRole("button", { name: "Открыть содержание" }).click();
  await expect(page.getByRole("heading", { name: "Synthetic review course" })).toBeVisible();
  await page
    .getByLabel("Что вы лично проверили в этой редакции?")
    .fill("Проверил синтетический текст и структуру.");
  await page.getByRole("button", { name: "Зафиксировать человеческую проверку" }).click();
  await expect(
    page.getByText("Проверка зафиксирована. Публикация остаётся отдельным шагом."),
  ).toBeVisible();
  expect(approvalBody).toEqual({
    reviewer_attestation: "Проверил синтетический текст и структуру.",
    expected_version: 3,
  });
  await expect(page.getByRole("button", { name: "Опубликовать проверенную редакцию" })).toHaveCount(
    0,
  );

  await page.getByLabel("Ваш ответ").fill("Ответ автора.");
  await page.getByRole("button", { name: "Ответить на выбранный вопрос" }).click();
  await expect(
    page.getByText("Ответ сохранён в закрытой переписке по выбранному вопросу."),
  ).toBeVisible();
  expect(replyBody).toEqual({ text: "Ответ автора." });

  await page.getByLabel("Человеческая обратная связь").fill("Ответ помогает продолжить разбор.");
  await page.getByRole("button", { name: "Сохранить человеческую обратную связь" }).click();
  await expect(page.getByText("Человеческая обратная связь сохранена.")).toBeVisible();
  expect(reviewBody).toEqual({
    assessment: "Ответ помогает продолжить разбор.",
    expected_version: 0,
  });

  currentUserId = ownerId;
  await page.reload();
  await page.getByRole("button", { name: "Опубликовать проверенную редакцию" }).click();
  await expect(page.getByText("Утверждённая редакция опубликована.")).toBeVisible();
  expect(publishBody).toEqual({ expected_version: 3 });
  expect(conversationRequests).toEqual([]);

  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    const screenshotDirectory = resolve(process.cwd(), "test-results", `author-${randomUUID()}`);
    await mkdir(screenshotDirectory, { recursive: true });
    await page.screenshot({
      path: resolve(screenshotDirectory, `author-${width}.png`),
      fullPage: true,
    });
  }
});

test("admin shows one-time credentials and updates an offer with optimistic versioning", async ({
  page,
}) => {
  let offerVersion = 1;
  let offerUpdateBody: unknown;
  let invitationBody: unknown;
  let codeBody: unknown;
  let grantBody: unknown;
  let revokeBody: unknown;
  let auditLimit: string | null = null;

  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route("**/api/v1/admin/resources", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: [
          {
            resource_type: "course",
            resource_id: "00000000-0000-4000-8000-000000000081",
            edition_id: null,
            label: "Synthetic reader course",
          },
        ],
      }),
    });
  });
  await page.route("**/api/v1/admin/offers", async (route) => {
    const response = {
      items: [
        {
          id: offerId,
          title: "Synthetic reader offer",
          version: offerVersion,
          resource_type: "course",
          resource_id: "00000000-0000-4000-8000-000000000081",
          edition_id: null,
          capabilities: ["corpus.read", "lesson.read"],
          access_duration_days: 30,
          terms_text: "Синтетические условия.",
          is_active: true,
        },
      ],
    };
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(response),
    });
  });
  await page.route("**/api/v1/admin/usage", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        period_start: "2026-10-01",
        spent_kop: 0,
        held_kop: 0,
        eval_spent_kop: 0,
        eval_held_kop: 0,
      }),
    });
  });
  await page.route(/\/api\/v1\/admin\/audit(?:\?.*)?$/, async (route) => {
    auditLimit = new URL(route.request().url()).searchParams.get("limit");
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ items: [] }),
    });
  });
  await page.route(`**/api/v1/admin/offers/${offerId}`, async (route) => {
    offerUpdateBody = route.request().postDataJSON();
    offerVersion += 1;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        ...(offerUpdateBody as Record<string, unknown>),
        id: offerId,
        version: offerVersion,
        resource_type: "course",
        resource_id: "00000000-0000-4000-8000-000000000081",
        edition_id: null,
      }),
    });
  });
  await page.route("**/api/v1/admin/invitations", async (route) => {
    invitationBody = route.request().postDataJSON();
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        id: "00000000-0000-4000-8000-000000000082",
        token: "synthetic-one-time-invitation-token-123456",
        expires_at: "2026-10-17T00:00:00Z",
      }),
    });
  });
  await page.route("**/api/v1/admin/activation-codes", async (route) => {
    codeBody = route.request().postDataJSON();
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        id: "00000000-0000-4000-8000-000000000083",
        code: "SYNTHETIC-ONLY-CODE",
        expires_at: null,
      }),
    });
  });
  await page.route("**/api/v1/admin/entitlements", async (route) => {
    grantBody = route.request().postDataJSON();
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        id: "00000000-0000-4000-8000-000000000084",
        subject_id: "00000000-0000-4000-8000-000000000085",
        version: 1,
      }),
    });
  });
  await page.route("**/api/v1/admin/entitlements/*/revoke", async (route) => {
    revokeBody = route.request().postDataJSON();
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ id: "00000000-0000-4000-8000-000000000084" }),
    });
  });

  await page.goto("/admin");
  await mkdir("test-results", { recursive: true });
  await expect(page.getByRole("heading", { name: "Доступ и предложения" })).toBeVisible();
  await page.getByLabel("Название предложения").fill("Updated synthetic offer");
  await page.getByRole("button", { name: "Сохранить как следующую версию" }).click();
  await expect(
    page.getByText(
      "Предложение обновлено новой версией; уже выданные права сохраняют свой снимок условий.",
    ),
  ).toBeVisible();
  expect(offerUpdateBody).toMatchObject({ title: "Updated synthetic offer", expected_version: 1 });
  expect(auditLimit).toBe("100");

  await page.getByRole("button", { name: "Создать одноразовое приглашение" }).click();
  await expect(page.getByLabel("Одноразовый токен")).toHaveValue(
    "synthetic-one-time-invitation-token-123456",
  );
  expect(invitationBody).toMatchObject({ role: "reader" });
  expect(invitationBody).toHaveProperty("subject_id");

  await page.getByRole("button", { name: "Выпустить код" }).click();
  await expect(page.getByLabel(/Код показан один раз/)).toHaveValue("SYNTHETIC-ONLY-CODE");
  expect(codeBody).toMatchObject({ offer_id: offerId, expires_at: null });

  await page.getByLabel("ID участника-читателя").fill("00000000-0000-4000-8000-000000000085");
  await page.getByRole("button", { name: "Выдать право" }).click();
  await expect(
    page.getByText("ID выданного права: 00000000-0000-4000-8000-000000000084"),
  ).toBeVisible();
  expect(grantBody).toMatchObject({
    subject_id: "00000000-0000-4000-8000-000000000085",
    offer_id: offerId,
  });

  await page.getByLabel("ID права доступа").fill("00000000-0000-4000-8000-000000000084");
  await page.getByLabel("Причина для аудита").fill("Синтетическая проверка процедуры отзыва.");
  await page.getByRole("button", { name: "Отозвать право доступа" }).click();
  await expect(page.getByText("Право доступа отозвано и записано в журнал аудита.")).toBeVisible();
  expect(revokeBody).toEqual({ reason: "Синтетическая проверка процедуры отзыва." });

  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    const screenshotDirectory = resolve(process.cwd(), "test-results", `admin-${randomUUID()}`);
    await mkdir(screenshotDirectory, { recursive: true });
    await page.screenshot({
      path: resolve(screenshotDirectory, `admin-${width}.png`),
      fullPage: true,
    });
  }
});

test("admin creates an inactive offer from an organization resource", async ({ page }) => {
  const resourceId = "00000000-0000-4000-8000-000000000091";
  const offerId = "00000000-0000-4000-8000-000000000092";
  let createBody: unknown;
  let storedOffer: Record<string, unknown> | null = null;

  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ token: "synthetic-csrf-token-0123456789" }),
    });
  });
  await page.route("**/api/v1/admin/resources", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: [
          {
            resource_type: "course",
            resource_id: resourceId,
            edition_id: null,
            label: "Synthetic published course",
          },
        ],
      }),
    });
  });
  await page.route("**/api/v1/admin/offers", async (route) => {
    if (route.request().method() === "POST") {
      createBody = route.request().postDataJSON();
      storedOffer = {
        ...(createBody as Record<string, unknown>),
        id: offerId,
        version: 1,
        is_active: false,
      };
      await route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify(storedOffer),
      });
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ items: storedOffer ? [storedOffer] : [] }),
    });
  });
  await page.route("**/api/v1/admin/usage", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        period_start: "2026-10-01",
        spent_kop: 0,
        held_kop: 0,
        eval_spent_kop: 0,
        eval_held_kop: 0,
      }),
    });
  });
  await page.route(/\/api\/v1\/admin\/audit(?:\?.*)?$/, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ items: [] }),
    });
  });

  await page.goto("/admin");
  await expect(page.getByRole("heading", { name: "Доступ и предложения" })).toBeVisible();
  await page.getByLabel("Название нового предложения").fill("Synthetic lesson offer");
  await page.getByLabel("Опубликованный ресурс").selectOption(`course:${resourceId}:`);
  await page.getByLabel("Чтение уроков").check();
  await page.getByLabel("Срок доступа в днях").fill("30");
  await page.getByLabel("Условия предложения").fill("Synthetic test terms only.");
  await page.getByRole("button", { name: "Создать предложение" }).click();

  await expect(
    page.getByText("Предложение создано неактивным; проверьте права и условия перед выдачей."),
  ).toBeVisible();
  expect(createBody).toEqual({
    title: "Synthetic lesson offer",
    resource_type: "course",
    resource_id: resourceId,
    edition_id: null,
    capabilities: ["lesson.read"],
    access_duration_days: 30,
    terms_text: "Synthetic test terms only.",
  });

  for (const width of [360, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
  }
});
