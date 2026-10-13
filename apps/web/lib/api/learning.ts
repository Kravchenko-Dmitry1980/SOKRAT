import type { components } from "./schema";

export type LessonView = components["schemas"]["LessonView"];
export type MediaAssetView = components["schemas"]["MediaAssetView"];
export type TranscriptView = components["schemas"]["TranscriptView"];
export type TranscriptSegment = TranscriptView["segments"][number];
export type ExercisePublic = components["schemas"]["ExercisePublic"];
export type AttemptInput = components["schemas"]["AttemptInput"];
export type AttemptView = components["schemas"]["AttemptView"];
export type Locator = components["schemas"]["Locator"];
export type LearningView = components["schemas"]["LearningView"];
export type ProgressInput = components["schemas"]["ProgressInput"];
export type ProgressView = components["schemas"]["ProgressView"];
export type NoteInput = components["schemas"]["NoteInput"];
export type NoteView = components["schemas"]["NoteView"];
export type NoteList = components["schemas"]["NoteList"];

export class LearningRequestError extends Error {
  readonly status: number;

  constructor(status: number) {
    super(
      status === 401
        ? "Войдите в учебный кабинет, чтобы открыть учебный материал."
        : status === 404
          ? "Учебный материал больше недоступен."
          : status === 409
            ? "Сохранённые данные изменились в другой вкладке. Обновите страницу и проверьте их."
            : "Учебный материал временно недоступен.",
    );
    this.status = status;
    this.name = "LearningRequestError";
  }
}

async function getJson<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method: "GET",
      cache: "no-store",
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    });
  } catch {
    throw new LearningRequestError(503);
  }
  if (!response.ok) throw new LearningRequestError(response.status);
  return (await response.json()) as T;
}

export function getLesson(lessonId: string): Promise<LessonView> {
  return getJson<LessonView>(`/api/v1/lessons/${encodeURIComponent(lessonId)}`);
}

export function getTranscript(mediaId: string): Promise<TranscriptView> {
  return getJson<TranscriptView>(`/api/v1/media/${encodeURIComponent(mediaId)}/transcript`);
}

export function getExercise(exerciseId: string): Promise<ExercisePublic> {
  return getJson<ExercisePublic>(`/api/v1/exercises/${encodeURIComponent(exerciseId)}`);
}

export function getLatestAttempt(exerciseId: string): Promise<AttemptView | null> {
  return getJson<AttemptView | null>(
    `/api/v1/exercises/${encodeURIComponent(exerciseId)}/attempts/latest`,
  );
}

export function getLearning(): Promise<LearningView> {
  return getJson<LearningView>("/api/v1/me/learning");
}

export function getNotes(cursor?: string): Promise<NoteList> {
  const query = new URLSearchParams();
  if (cursor) query.set("cursor", cursor);
  const suffix = query.size ? `?${query.toString()}` : "";
  return getJson<NoteList>(`/api/v1/me/notes${suffix}`);
}

async function csrfToken(): Promise<string> {
  const response = await fetch("/api/v1/auth/csrf", {
    method: "GET",
    cache: "no-store",
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new LearningRequestError(response.status);
  const body = (await response.json()) as { token?: unknown };
  if (typeof body.token !== "string" || body.token.length < 16) {
    throw new LearningRequestError(503);
  }
  return body.token;
}

async function mutateJson<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      cache: "no-store",
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-CSRF-Token": await csrfToken(),
      },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
  } catch {
    throw new LearningRequestError(503);
  }
  if (!response.ok) throw new LearningRequestError(response.status);
  return (await response.json()) as T;
}

export function putProgress(courseId: string, input: ProgressInput): Promise<ProgressView> {
  return mutateJson<ProgressView>(
    "PUT",
    `/api/v1/me/progress/${encodeURIComponent(courseId)}`,
    input,
  );
}

export function createNote(input: NoteInput): Promise<NoteView> {
  return mutateJson<NoteView>("POST", "/api/v1/me/notes", input);
}

export function updateNote(noteId: string, input: NoteInput): Promise<NoteView> {
  return mutateJson<NoteView>("PATCH", `/api/v1/me/notes/${encodeURIComponent(noteId)}`, input);
}

export async function deleteNote(noteId: string): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`/api/v1/me/notes/${encodeURIComponent(noteId)}`, {
      method: "DELETE",
      cache: "no-store",
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        "X-CSRF-Token": await csrfToken(),
      },
    });
  } catch {
    throw new LearningRequestError(503);
  }
  if (!response.ok) throw new LearningRequestError(response.status);
}

export async function submitAttempt(
  exerciseId: string,
  input: AttemptInput,
  idempotencyKey: string,
): Promise<AttemptView> {
  let response: Response;
  try {
    response = await fetch(`/api/v1/exercises/${encodeURIComponent(exerciseId)}/attempts`, {
      method: "POST",
      cache: "no-store",
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-CSRF-Token": await csrfToken(),
        "Idempotency-Key": idempotencyKey,
      },
      body: JSON.stringify(input),
    });
  } catch {
    throw new LearningRequestError(503);
  }
  if (!response.ok) throw new LearningRequestError(response.status);
  return (await response.json()) as AttemptView;
}
