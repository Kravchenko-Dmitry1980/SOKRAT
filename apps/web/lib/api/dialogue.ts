import type { components } from "./schema";

export type ConversationInput = components["schemas"]["ConversationInput"];
export type ConversationList = components["schemas"]["ConversationList"];
export type ConversationView = components["schemas"]["ConversationView"];
export type ContextSelection = components["schemas"]["ContextSelection"];
export type MessageAccepted = components["schemas"]["MessageAccepted"];
export type MessageInput = components["schemas"]["MessageInput"];
export type MessageList = components["schemas"]["MessageList"];
export type MessageView = components["schemas"]["MessageView"];
export type Citation = components["schemas"]["Citation"];
export type JobView = components["schemas"]["JobView"];

export class DialogueRequestError extends Error {
  readonly code: string;

  constructor(code: string) {
    super(messageForCode(code));
    this.code = code;
    this.name = "DialogueRequestError";
  }
}

function messageForCode(code: string): string {
  switch (code) {
    case "AUTH_REQUIRED":
      return "Войдите в учебный кабинет, чтобы открыть диалог.";
    case "ACCESS_DENIED":
    case "NOT_FOUND":
      return "Диалог или материал больше недоступен.";
    case "IDEMPOTENCY_CONFLICT":
      return "Этот запрос уже отправлен с другим содержимым.";
    case "DISCUSSION_LIMIT_REACHED":
      return "Можно задать не более трёх вопросов. Отправьте «Подведи итог».";
    case "PERSONAL_MEDICAL_ADVICE_BLOCKED":
      return "Запрос не сохранён. Используйте вымышленный учебный пример без данных пациента, диагнозов и назначений.";
    case "VALIDATION_ERROR":
      return "Проверьте вопрос и повторите отправку.";
    default:
      return "Диалог временно недоступен. Не удалось определить, сохранился ли вопрос; обновите историю перед повторной отправкой.";
  }
}

async function readError(response: Response): Promise<DialogueRequestError> {
  const body = (await response.json().catch(() => null)) as { error?: { code?: unknown } } | null;
  const code = typeof body?.error?.code === "string" ? body.error.code : "SERVICE_UNAVAILABLE";
  return new DialogueRequestError(code);
}

async function csrfToken(): Promise<string> {
  let response: Response;
  try {
    response = await fetch("/api/v1/auth/csrf", {
      method: "GET",
      cache: "no-store",
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    });
  } catch {
    throw new DialogueRequestError("SERVICE_UNAVAILABLE");
  }
  if (!response.ok) throw await readError(response);
  const body = (await response.json()) as { token?: unknown };
  if (typeof body.token !== "string" || body.token.length < 16) {
    throw new DialogueRequestError("SERVICE_UNAVAILABLE");
  }
  return body.token;
}

async function send<T>(path: string, init: RequestInit = {}, csrf = false): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (csrf) {
    headers.set("X-CSRF-Token", await csrfToken());
  }
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      headers,
      cache: "no-store",
      credentials: "same-origin",
    });
  } catch {
    throw new DialogueRequestError("SERVICE_UNAVAILABLE");
  }
  if (!response.ok) throw await readError(response);
  return (await response.json()) as T;
}

export function createConversation(input: ConversationInput): Promise<ConversationView> {
  return send<ConversationView>(
    "/api/v1/conversations",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function submitMessage(
  conversationId: string,
  input: MessageInput,
  idempotencyKey: string,
): Promise<MessageAccepted> {
  return send<MessageAccepted>(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      },
      body: JSON.stringify(input),
    },
    true,
  );
}

export async function getLatestConversation(
  courseId: string,
  editionId: string,
  mode: ConversationInput["mode"],
): Promise<ConversationView | null> {
  const query = new URLSearchParams({
    course_id: courseId,
    edition_id: editionId,
    mode,
    limit: "1",
  });
  const result = await send<ConversationList>(`/api/v1/conversations?${query.toString()}`);
  return result.items[0] ?? null;
}

export function getJob(jobId: string): Promise<JobView> {
  return send<JobView>(`/api/v1/jobs/${encodeURIComponent(jobId)}`);
}

export async function getMessages(conversationId: string, cursor?: string): Promise<MessageList> {
  const query = new URLSearchParams();
  if (cursor) query.set("cursor", cursor);
  const suffix = query.size ? `?${query.toString()}` : "";
  return send<MessageList>(
    `/api/v1/conversations/${encodeURIComponent(conversationId)}/messages${suffix}`,
  );
}
