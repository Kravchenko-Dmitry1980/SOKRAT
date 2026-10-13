export type PublicationState = "draft" | "approved" | "published" | "archived";

export interface AuthorMaterial {
  id: string;
  publication_id: string;
  resource_type: "course" | "lesson" | "exercise";
  revision: number;
  title: string;
  created_by: string;
  state: PublicationState;
  approved_by: string | null;
  published_at: string | null;
}

export interface CurrentUser {
  id: string;
  display_name: string;
  roles: string[];
}

export interface AuthorEdition {
  id: string;
  title: string;
  is_published: boolean;
}

export interface AuthorPublicationDetail {
  item: AuthorMaterial;
  content_snapshot: Record<string, unknown> | null;
}

export interface TeacherQuestion {
  id: string;
  course_id: string;
  question: string;
  approved_context: string | null;
  state: "open" | "answered" | "closed";
  created_at: string;
  replies: Array<{ id: string; text: string; created_at: string }>;
}

export interface SharedAttempt {
  id: string;
  exercise_id: string;
  exercise_revision: number;
  review_version: number;
  status: "submitted" | "evaluated" | "awaiting_review" | "reviewed";
  submitted_answer: string;
  shared_with_author: boolean;
  feedback: { text: string; preliminary: boolean; reviewer_type: string } | null;
}

export interface AccessOffer {
  id: string;
  title: string;
  version: number;
  resource_type: "book" | "course";
  resource_id: string;
  edition_id: string | null;
  capabilities: string[];
  access_duration_days: number | null;
  terms_text: string;
  is_active: boolean;
}

export interface AdminResource {
  resource_type: "book" | "course";
  resource_id: string;
  edition_id: string | null;
  label: string;
}

export interface AdminUsage {
  period_start: string;
  spent_kop: number;
  held_kop: number;
  eval_spent_kop: number;
  eval_held_kop: number;
}

export interface AdminAuditEvent {
  id: string;
  actor_id: string | null;
  event_type: string;
  resource_type: string;
  resource_id: string;
  aggregate_version: number;
  result: "success" | "denied";
  occurred_at: string;
}

export class ManagementRequestError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = "ManagementRequestError";
  }
}

async function csrfToken(): Promise<string> {
  const response = await fetch("/api/v1/auth/csrf", {
    method: "GET",
    cache: "no-store",
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new ManagementRequestError(response.status, "Проверьте вход в кабинет.");
  const body = (await response.json()) as { token?: unknown };
  if (typeof body.token !== "string" || body.token.length < 16) {
    throw new ManagementRequestError(503, "Не удалось проверить запрос.");
  }
  return body.token;
}

async function requestJson<T>(
  path: string,
  options: { method?: string; body?: unknown; idempotencyKey?: string } = {},
): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") headers["X-CSRF-Token"] = await csrfToken();
  if (options.idempotencyKey) headers["Idempotency-Key"] = options.idempotencyKey;
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      cache: "no-store",
      credentials: "same-origin",
      headers,
      ...(options.body === undefined ? {} : { body: JSON.stringify(options.body) }),
    });
  } catch {
    throw new ManagementRequestError(503, "Сервис временно недоступен.");
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      detail?: unknown;
      error?: { message?: unknown };
    } | null;
    const message =
      typeof body?.detail === "string"
        ? body.detail
        : typeof body?.error?.message === "string"
          ? body.error.message
          : response.status === 403 || response.status === 404
            ? "Действие недоступно для вашей учётной записи."
            : "Запрос не выполнен. Обновите страницу и проверьте данные.";
    throw new ManagementRequestError(response.status, message);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function getAuthorEditions(): Promise<{ items: AuthorEdition[] }> {
  return requestJson("/api/v1/author/editions");
}

export function getCurrentUser(): Promise<CurrentUser> {
  return requestJson("/api/v1/me");
}

export function getAuthorMaterials(): Promise<{ items: AuthorMaterial[] }> {
  return requestJson("/api/v1/author/materials");
}

export function getAuthorPublication(id: string): Promise<AuthorPublicationDetail> {
  return requestJson(`/api/v1/author/publications/${encodeURIComponent(id)}`);
}

export function getTeacherQuestions(): Promise<{ items: TeacherQuestion[] }> {
  return requestJson("/api/v1/teacher-questions");
}

export function getSharedAttempts(): Promise<{ items: SharedAttempt[] }> {
  return requestJson("/api/v1/author/attempts");
}

export function createCourseDraft(input: {
  title: string;
  edition_id: string;
  expected_version: 0;
}): Promise<AuthorMaterial> {
  return requestJson("/api/v1/author/courses", { method: "POST", body: input });
}

export function createLessonDraft(input: {
  course_id: string;
  title: string;
  body_markdown: string;
  order_index: number;
  expected_version: 0;
}): Promise<AuthorMaterial> {
  return requestJson("/api/v1/author/lessons", { method: "POST", body: input });
}

export function approvePublication(
  id: string,
  input: { reviewer_attestation: string; expected_version: number },
): Promise<AuthorMaterial> {
  return requestJson(`/api/v1/author/publications/${encodeURIComponent(id)}/approve`, {
    method: "POST",
    body: input,
  });
}

export function publishPublication(id: string, expectedVersion: number): Promise<AuthorMaterial> {
  return requestJson(`/api/v1/author/publications/${encodeURIComponent(id)}/publish`, {
    method: "POST",
    body: { expected_version: expectedVersion },
  });
}

export function archivePublication(id: string, expectedVersion: number): Promise<AuthorMaterial> {
  return requestJson(`/api/v1/author/publications/${encodeURIComponent(id)}/archive`, {
    method: "POST",
    body: { expected_version: expectedVersion },
  });
}

export function replyToTeacherQuestion(
  id: string,
  text: string,
): Promise<{ id: string; text: string }> {
  return requestJson(`/api/v1/teacher-questions/${encodeURIComponent(id)}/replies`, {
    method: "POST",
    body: { text },
  });
}

export function reviewSharedAttempt(
  id: string,
  assessment: string,
  expectedVersion: number,
): Promise<{ text: string; reviewer_type: string }> {
  return requestJson(`/api/v1/author/attempts/${encodeURIComponent(id)}/reviews`, {
    method: "POST",
    body: { assessment, expected_version: expectedVersion },
  });
}

export function getAdminOffers(): Promise<{ items: AccessOffer[] }> {
  return requestJson("/api/v1/admin/offers");
}

export function getAdminResources(): Promise<{ items: AdminResource[] }> {
  return requestJson("/api/v1/admin/resources");
}

export function getAdminUsage(): Promise<AdminUsage> {
  return requestJson("/api/v1/admin/usage");
}

export function getAdminAudit(): Promise<{ items: AdminAuditEvent[] }> {
  return requestJson("/api/v1/admin/audit?limit=100");
}

export function updateAdminOffer(
  id: string,
  input: {
    title: string;
    capabilities: string[];
    access_duration_days: number | null;
    terms_text: string;
    is_active: boolean;
    expected_version: number;
  },
): Promise<AccessOffer> {
  return requestJson(`/api/v1/admin/offers/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: input,
  });
}

export function createAdminOffer(
  input: {
    title: string;
    resource_type: "book" | "course";
    resource_id: string;
    edition_id: string | null;
    capabilities: string[];
    access_duration_days: number | null;
    terms_text: string;
  },
  idempotencyKey: string,
): Promise<AccessOffer> {
  return requestJson("/api/v1/admin/offers", {
    method: "POST",
    body: input,
    idempotencyKey,
  });
}

export function createAdminInvitation(input: {
  subject_id: string;
  role: "reader" | "author";
  expires_at: string;
}): Promise<{ id: string; token: string; expires_at: string }> {
  return requestJson("/api/v1/admin/invitations", { method: "POST", body: input });
}

export function createAdminCode(
  offerId: string,
  expiresAt: string | null,
  idempotencyKey: string,
): Promise<{
  id: string;
  code: string | null;
  expires_at: string | null;
}> {
  return requestJson("/api/v1/admin/activation-codes", {
    method: "POST",
    body: { offer_id: offerId, expires_at: expiresAt },
    idempotencyKey,
  });
}

export function grantAdminEntitlement(
  subjectId: string,
  offerId: string,
  expiresAt: string | null,
  idempotencyKey: string,
): Promise<{ id: string; subject_id: string; version: number }> {
  return requestJson("/api/v1/admin/entitlements", {
    method: "POST",
    body: { subject_id: subjectId, offer_id: offerId, expires_at: expiresAt },
    idempotencyKey,
  });
}

export function revokeAdminEntitlement(id: string, reason: string): Promise<{ id: string }> {
  return requestJson(`/api/v1/admin/entitlements/${encodeURIComponent(id)}/revoke`, {
    method: "POST",
    body: { reason },
  });
}
