import type { components } from "./schema";

export type IdentityUser = components["schemas"]["UserView"];

export class IdentityRequestError extends Error {
  readonly code: string;

  constructor(code: string) {
    super(messageForCode(code));
    this.code = code;
    this.name = "IdentityRequestError";
  }
}

function messageForCode(code: string): string {
  switch (code) {
    case "AUTH_REQUIRED":
      return "Неверный логин или пароль.";
    case "CODE_INVALID":
      return "Приглашение недействительно или срок его действия истёк.";
    case "RATE_LIMITED":
      return "Слишком много попыток. Попробуйте позже.";
    case "VALIDATION_ERROR":
      return "Проверьте введённые данные.";
    case "ACCESS_DENIED":
      return "Это действие недоступно для вашей учётной записи.";
    default:
      return "Сервис временно недоступен. Попробуйте позже.";
  }
}

export async function identityPost<T>(
  path: string,
  payload: Record<string, string>,
): Promise<T | undefined> {
  let csrfResponse: Response;
  try {
    csrfResponse = await fetch("/api/v1/auth/csrf", {
      method: "GET",
      cache: "no-store",
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    });
  } catch {
    throw new IdentityRequestError("SERVICE_UNAVAILABLE");
  }
  if (!csrfResponse.ok) throw new IdentityRequestError("SERVICE_UNAVAILABLE");

  const csrf = (await csrfResponse.json()) as { token?: unknown };
  if (typeof csrf.token !== "string" || csrf.token.length < 16) {
    throw new IdentityRequestError("SERVICE_UNAVAILABLE");
  }

  let response: Response;
  try {
    response = await fetch(path, {
      method: "POST",
      cache: "no-store",
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-CSRF-Token": csrf.token,
      },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new IdentityRequestError("SERVICE_UNAVAILABLE");
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { error?: { code?: unknown } } | null;
    const code = typeof body?.error?.code === "string" ? body.error.code : "SERVICE_UNAVAILABLE";
    throw new IdentityRequestError(code);
  }
  if (response.status === 204) return undefined;
  return (await response.json()) as T;
}
