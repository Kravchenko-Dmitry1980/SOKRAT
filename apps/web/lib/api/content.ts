import type { components } from "./schema";

export type BookLanding = components["schemas"]["BookLanding"];
export type EditionManifest = components["schemas"]["EditionManifest"];
export type EntitlementView = components["schemas"]["EntitlementView"];
export type FragmentView = components["schemas"]["FragmentView"];

export class ContentRequestError extends Error {
  readonly code: string;

  constructor(code: string) {
    super(messageForCode(code));
    this.code = code;
    this.name = "ContentRequestError";
  }
}

function messageForCode(code: string): string {
  switch (code) {
    case "AUTH_REQUIRED":
      return "Сначала войдите в учебный кабинет.";
    case "CODE_INVALID":
      return "Код доступа недействителен, уже использован или срок его действия истёк.";
    case "ACCESS_DENIED":
      return "Это действие недоступно для вашей учётной записи.";
    case "VALIDATION_ERROR":
      return "Проверьте код доступа и повторите попытку.";
    case "NOT_FOUND":
      return "Материал или право доступа недоступны.";
    default:
      return "Сервис временно недоступен. Попробуйте позже.";
  }
}

async function readError(response: Response): Promise<ContentRequestError> {
  const body = (await response.json().catch(() => null)) as { error?: { code?: unknown } } | null;
  const code = typeof body?.error?.code === "string" ? body.error.code : "SERVICE_UNAVAILABLE";
  return new ContentRequestError(code);
}

export async function getBookLanding(slug: string): Promise<BookLanding> {
  let response: Response;
  try {
    response = await fetch(`/api/v1/books/${encodeURIComponent(slug)}`, {
      method: "GET",
      cache: "no-store",
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    });
  } catch {
    throw new ContentRequestError("SERVICE_UNAVAILABLE");
  }
  if (!response.ok) throw await readError(response);
  return (await response.json()) as BookLanding;
}

export async function getEditionManifest(editionId: string): Promise<EditionManifest> {
  let response: Response;
  try {
    response = await fetch(`/api/v1/editions/${encodeURIComponent(editionId)}/manifest`, {
      method: "GET",
      cache: "no-store",
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    });
  } catch {
    throw new ContentRequestError("SERVICE_UNAVAILABLE");
  }
  if (!response.ok) throw await readError(response);
  return (await response.json()) as EditionManifest;
}

export async function getPermittedFragment(fragmentId: string): Promise<FragmentView> {
  let response: Response;
  try {
    response = await fetch(`/api/v1/fragments/${encodeURIComponent(fragmentId)}`, {
      method: "GET",
      cache: "no-store",
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    });
  } catch {
    throw new ContentRequestError("SERVICE_UNAVAILABLE");
  }
  if (!response.ok) throw await readError(response);
  return (await response.json()) as FragmentView;
}

export async function redeemAccessCode(rawCode: string): Promise<EntitlementView> {
  let csrfResponse: Response;
  try {
    csrfResponse = await fetch("/api/v1/auth/csrf", {
      method: "GET",
      cache: "no-store",
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    });
  } catch {
    throw new ContentRequestError("SERVICE_UNAVAILABLE");
  }
  if (!csrfResponse.ok) throw await readError(csrfResponse);
  const csrf = (await csrfResponse.json()) as { token?: unknown };
  if (typeof csrf.token !== "string" || csrf.token.length < 16) {
    throw new ContentRequestError("SERVICE_UNAVAILABLE");
  }

  let response: Response;
  try {
    response = await fetch("/api/v1/access/redeem", {
      method: "POST",
      cache: "no-store",
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-CSRF-Token": csrf.token,
        "Idempotency-Key": crypto.randomUUID(),
      },
      body: JSON.stringify({ code: rawCode.trim() }),
    });
  } catch {
    throw new ContentRequestError("SERVICE_UNAVAILABLE");
  }
  if (!response.ok) throw await readError(response);
  return (await response.json()) as EntitlementView;
}
