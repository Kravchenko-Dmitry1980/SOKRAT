"use client";

import Link from "next/link";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import {
  type AuthorEdition,
  type AuthorMaterial,
  type AuthorPublicationDetail,
  approvePublication,
  type CurrentUser,
  createCourseDraft,
  createLessonDraft,
  getAuthorEditions,
  getAuthorMaterials,
  getAuthorPublication,
  getCurrentUser,
  getSharedAttempts,
  getTeacherQuestions,
  ManagementRequestError,
  publishPublication,
  replyToTeacherQuestion,
  reviewSharedAttempt,
  type SharedAttempt,
  type TeacherQuestion,
} from "../../lib/api/management";

function errorMessage(error: unknown): string {
  return error instanceof ManagementRequestError
    ? error.message
    : "Не удалось выполнить действие. Проверьте соединение и повторите попытку.";
}

function stateLabel(state: AuthorMaterial["state"]): string {
  return {
    draft: "Черновик",
    approved: "Проверено человеком",
    published: "Опубликовано",
    archived: "В архиве",
  }[state];
}

export default function AuthorPage() {
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [editions, setEditions] = useState<AuthorEdition[]>([]);
  const [materials, setMaterials] = useState<AuthorMaterial[]>([]);
  const [questions, setQuestions] = useState<TeacherQuestion[]>([]);
  const [attempts, setAttempts] = useState<SharedAttempt[]>([]);
  const [details, setDetails] = useState<Record<string, AuthorPublicationDetail>>({});
  const [courseTitle, setCourseTitle] = useState("");
  const [editionId, setEditionId] = useState("");
  const [lessonCourseId, setLessonCourseId] = useState("");
  const [lessonTitle, setLessonTitle] = useState("");
  const [lessonBody, setLessonBody] = useState("");
  const [attestations, setAttestations] = useState<Record<string, string>>({});
  const [questionReplies, setQuestionReplies] = useState<Record<string, string>>({});
  const [attemptReviews, setAttemptReviews] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    const [currentUser, editionList, materialList, questionList, attemptList] = await Promise.all([
      getCurrentUser(),
      getAuthorEditions(),
      getAuthorMaterials(),
      getTeacherQuestions(),
      getSharedAttempts(),
    ]);
    setUser(currentUser);
    setEditions(editionList.items);
    setMaterials(materialList.items);
    setQuestions(questionList.items);
    setAttempts(attemptList.items.filter((attempt) => attempt.shared_with_author));
    setEditionId((current) => current || editionList.items[0]?.id || "");
    setLessonCourseId((current) => {
      if (current) return current;
      return materialList.items.find((item) => item.resource_type === "course")?.id ?? "";
    });
  }, []);

  useEffect(() => {
    let active = true;
    void reload()
      .catch((cause: unknown) => {
        if (active) setError(errorMessage(cause));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [reload]);

  async function runAction(key: string, action: () => Promise<unknown>, message: string) {
    setBusy(key);
    setError("");
    setNotice("");
    try {
      await action();
      await reload();
      setNotice(message);
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy("");
    }
  }

  async function submitCourse(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editionId) return;
    await runAction(
      "new-course",
      () => createCourseDraft({ title: courseTitle, edition_id: editionId, expected_version: 0 }),
      "Черновик курса сохранён. Для публикации нужна отдельная проверка человеком.",
    );
    setCourseTitle("");
  }

  async function submitLesson(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!lessonCourseId) return;
    await runAction(
      "new-lesson",
      () =>
        createLessonDraft({
          course_id: lessonCourseId,
          title: lessonTitle,
          body_markdown: lessonBody,
          order_index: 0,
          expected_version: 0,
        }),
      "Черновик урока сохранён.",
    );
    setLessonTitle("");
    setLessonBody("");
  }

  async function toggleDetails(material: AuthorMaterial) {
    if (details[material.publication_id]) {
      setDetails((current) => {
        const next = { ...current };
        delete next[material.publication_id];
        return next;
      });
      return;
    }
    setBusy(`detail-${material.publication_id}`);
    setError("");
    try {
      const detail = await getAuthorPublication(material.publication_id);
      setDetails((current) => ({ ...current, [material.publication_id]: detail }));
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy("");
    }
  }

  async function submitQuestionReply(event: FormEvent<HTMLFormElement>, questionId: string) {
    event.preventDefault();
    const text = questionReplies[questionId]?.trim();
    if (!text) return;
    await runAction(
      `reply-${questionId}`,
      () => replyToTeacherQuestion(questionId, text),
      "Ответ сохранён в закрытой переписке по выбранному вопросу.",
    );
    setQuestionReplies((current) => ({ ...current, [questionId]: "" }));
  }

  async function submitAttemptReview(event: FormEvent<HTMLFormElement>, attempt: SharedAttempt) {
    event.preventDefault();
    const assessment = attemptReviews[attempt.id]?.trim();
    if (!assessment) return;
    await runAction(
      `review-${attempt.id}`,
      () => reviewSharedAttempt(attempt.id, assessment, attempt.review_version),
      "Человеческая обратная связь сохранена.",
    );
    setAttemptReviews((current) => ({ ...current, [attempt.id]: "" }));
  }

  const canPublish = (material: AuthorMaterial) =>
    material.created_by === user?.id || user?.roles.includes("admin") === true;

  return (
    <main className="page-shell content-shell">
      <a className="skip-link" href="#author-content">
        Перейти к авторской рабочей области
      </a>
      <header className="topbar">
        <Link className="brand" href="/learn" aria-label="К учебному кабинету">
          <span className="brand-mark" aria-hidden="true">
            Σ
          </span>
          <span>Сократ</span>
        </Link>
        <Link className="topbar-note" href="/admin">
          Администрирование
        </Link>
      </header>

      <section className="reader-content management-content" id="author-content">
        <p className="eyebrow">Рабочая область автора</p>
        <h1>Материалы и проверка</h1>
        <p className="management-intro">
          Черновик, человеческая проверка и публикация — отдельные действия. Модель Сократа не
          утверждает учебные материалы.
        </p>
        {error ? (
          <p className="auth-error" role="alert">
            {error}
          </p>
        ) : null}
        {notice ? (
          <p className="form-notice" role="status">
            {notice}
          </p>
        ) : null}

        <div className="management-grid">
          <form className="access-card notes-form" onSubmit={(event) => void submitCourse(event)}>
            <h2>Новый курс</h2>
            <label className="notes-field">
              Название курса
              <input
                maxLength={300}
                onChange={(event) => setCourseTitle(event.target.value)}
                required
                value={courseTitle}
              />
            </label>
            <label className="notes-field">
              Редакция книги
              <select
                onChange={(event) => setEditionId(event.target.value)}
                required
                value={editionId}
              >
                <option disabled value="">
                  Выберите редакцию
                </option>
                {editions.map((edition) => (
                  <option key={edition.id} value={edition.id}>
                    {edition.title}
                    {edition.is_published ? " · опубликована" : " · черновик"}
                  </option>
                ))}
              </select>
            </label>
            <button className="button-primary" disabled={busy !== "" || !editionId} type="submit">
              Сохранить черновик курса
            </button>
          </form>

          <form className="access-card notes-form" onSubmit={(event) => void submitLesson(event)}>
            <h2>Новый урок</h2>
            <label className="notes-field">
              Курс
              <select
                onChange={(event) => setLessonCourseId(event.target.value)}
                required
                value={lessonCourseId}
              >
                <option disabled value="">
                  Выберите курс
                </option>
                {materials
                  .filter((material) => material.resource_type === "course")
                  .map((material) => (
                    <option key={material.id} value={material.id}>
                      {material.title} · {stateLabel(material.state)}
                    </option>
                  ))}
              </select>
            </label>
            <label className="notes-field">
              Название урока
              <input
                maxLength={300}
                onChange={(event) => setLessonTitle(event.target.value)}
                required
                value={lessonTitle}
              />
            </label>
            <label className="notes-field">
              Текст черновика
              <textarea
                maxLength={50_000}
                onChange={(event) => setLessonBody(event.target.value)}
                rows={5}
                value={lessonBody}
              />
            </label>
            <button
              className="button-primary"
              disabled={busy !== "" || !lessonCourseId}
              type="submit"
            >
              Сохранить черновик урока
            </button>
          </form>
        </div>

        <section aria-labelledby="materials-title" className="management-section">
          <h2 id="materials-title">Публикации</h2>
          {loading ? (
            <p className="auth-status" role="status">
              Загружаем рабочую область…
            </p>
          ) : materials.length ? (
            <div className="learning-list">
              {materials.map((material) => {
                const detail = details[material.publication_id];
                const canReview = material.state === "draft" && material.created_by !== user?.id;
                return (
                  <article className="access-card management-card" key={material.publication_id}>
                    <div className="management-card-heading">
                      <div>
                        <p className="reader-meta">
                          {material.resource_type} · редакция {material.revision} ·{" "}
                          {stateLabel(material.state)}
                        </p>
                        <h3>{material.title}</h3>
                      </div>
                      <button
                        className="button-secondary"
                        disabled={busy === `detail-${material.publication_id}`}
                        onClick={() => void toggleDetails(material)}
                        type="button"
                      >
                        {detail ? "Скрыть содержание" : "Открыть содержание"}
                      </button>
                    </div>
                    {detail ? (
                      <pre className="management-snapshot">
                        {JSON.stringify(detail.content_snapshot, null, 2)}
                      </pre>
                    ) : null}
                    {canReview ? (
                      <form
                        className="notes-form"
                        onSubmit={(event) => {
                          event.preventDefault();
                          const attestation = attestations[material.publication_id]?.trim();
                          if (!attestation) return;
                          void runAction(
                            `approve-${material.publication_id}`,
                            () =>
                              approvePublication(material.publication_id, {
                                reviewer_attestation: attestation,
                                expected_version: material.revision,
                              }),
                            "Проверка зафиксирована. Публикация остаётся отдельным шагом.",
                          );
                        }}
                      >
                        <label className="notes-field">
                          Что вы лично проверили в этой редакции?
                          <textarea
                            maxLength={2000}
                            minLength={12}
                            onChange={(event) =>
                              setAttestations((current) => ({
                                ...current,
                                [material.publication_id]: event.target.value,
                              }))
                            }
                            required
                            rows={3}
                            value={attestations[material.publication_id] ?? ""}
                          />
                        </label>
                        <button className="button-primary" disabled={busy !== ""} type="submit">
                          Зафиксировать человеческую проверку
                        </button>
                      </form>
                    ) : null}
                    {material.state === "approved" && canPublish(material) ? (
                      <button
                        className="button-primary"
                        disabled={busy !== ""}
                        onClick={() =>
                          void runAction(
                            `publish-${material.publication_id}`,
                            () => publishPublication(material.publication_id, material.revision),
                            "Утверждённая редакция опубликована.",
                          )
                        }
                        type="button"
                      >
                        Опубликовать проверенную редакцию
                      </button>
                    ) : null}
                  </article>
                );
              })}
            </div>
          ) : (
            <p className="auth-status" role="status">
              Материалов пока нет.
            </p>
          )}
        </section>

        <section aria-labelledby="questions-title" className="management-section">
          <h2 id="questions-title">Переданные вопросы</h2>
          <p className="auth-hint">
            Здесь отображаются только вопросы, которые читатель явно отправил автору, и выбранный им
            текстовый контекст. Личные диалоги Сократа сюда не попадают.
          </p>
          {questions.length ? (
            <div className="learning-list">
              {questions.map((question) => (
                <article className="access-card management-card" key={question.id}>
                  <p className="reader-meta">
                    Вопрос по курсу {question.course_id} · {question.state}
                  </p>
                  <p className="management-message">{question.question}</p>
                  {question.approved_context ? (
                    <blockquote className="management-context">
                      {question.approved_context}
                    </blockquote>
                  ) : null}
                  {question.replies.map((reply) => (
                    <p className="form-notice" key={reply.id}>
                      Ответ: {reply.text}
                    </p>
                  ))}
                  {question.state !== "closed" ? (
                    <form
                      className="notes-form"
                      onSubmit={(event) => void submitQuestionReply(event, question.id)}
                    >
                      <label className="notes-field">
                        Ваш ответ
                        <textarea
                          maxLength={10_000}
                          onChange={(event) =>
                            setQuestionReplies((current) => ({
                              ...current,
                              [question.id]: event.target.value,
                            }))
                          }
                          required
                          rows={3}
                          value={questionReplies[question.id] ?? ""}
                        />
                      </label>
                      <button className="button-primary" disabled={busy !== ""} type="submit">
                        Ответить на выбранный вопрос
                      </button>
                    </form>
                  ) : null}
                </article>
              ))}
            </div>
          ) : (
            <p className="auth-status">Нет вопросов, явно переданных автору.</p>
          )}
        </section>

        <section aria-labelledby="attempts-title" className="management-section">
          <h2 id="attempts-title">Ответы, переданные на проверку</h2>
          <p className="auth-hint">
            Показываются только ответы, которыми читатель поделился с автором.
          </p>
          {attempts.length ? (
            <div className="learning-list">
              {attempts.map((attempt) => (
                <article className="access-card management-card" key={attempt.id}>
                  <p className="reader-meta">
                    Задание {attempt.exercise_id} · версия {attempt.exercise_revision} ·{" "}
                    {attempt.status}
                  </p>
                  <p className="management-message">{attempt.submitted_answer}</p>
                  {attempt.feedback ? <p className="form-notice">{attempt.feedback.text}</p> : null}
                  {attempt.status !== "reviewed" ? (
                    <form
                      className="notes-form"
                      onSubmit={(event) => void submitAttemptReview(event, attempt)}
                    >
                      <label className="notes-field">
                        Человеческая обратная связь
                        <textarea
                          maxLength={10_000}
                          onChange={(event) =>
                            setAttemptReviews((current) => ({
                              ...current,
                              [attempt.id]: event.target.value,
                            }))
                          }
                          required
                          rows={3}
                          value={attemptReviews[attempt.id] ?? ""}
                        />
                      </label>
                      <button className="button-primary" disabled={busy !== ""} type="submit">
                        Сохранить человеческую обратную связь
                      </button>
                    </form>
                  ) : null}
                </article>
              ))}
            </div>
          ) : (
            <p className="auth-status">Нет ответов, которыми читатели поделились.</p>
          )}
        </section>
      </section>
    </main>
  );
}
