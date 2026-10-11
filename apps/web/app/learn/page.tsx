"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { getLearning, LearningRequestError, type LearningView } from "../../lib/api/learning";

function locatorLabel(locator: LearningView["courses"][number]["last_locator"]): string {
  if (!locator) return "Позиция ещё не сохранена";
  if (locator.kind === "pdf") return `Страница ${locator.pdf_page_index + 1}`;
  if (locator.kind === "text") return `Текст, абзац ${locator.paragraph_index + 1}`;
  return `Медиа, ${Math.floor(locator.start_ms / 1000)} сек.`;
}

export default function LearningDashboardPage() {
  const [learning, setLearning] = useState<LearningView | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    void getLearning()
      .then((result) => {
        if (active) setLearning(result);
      })
      .catch((cause: unknown) => {
        if (!active) return;
        setError(
          cause instanceof LearningRequestError
            ? cause.message
            : "Не удалось загрузить учебный кабинет.",
        );
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <main className="page-shell content-shell">
      <a className="skip-link" href="#learning-content">
        Перейти к курсам
      </a>
      <header className="topbar">
        <Link className="brand" href="/" aria-label="Сократ — на главную">
          <span className="brand-mark" aria-hidden="true">
            Σ
          </span>
          <span>Сократ</span>
        </Link>
        <Link className="topbar-note" href="/notes">
          Мои заметки
        </Link>
      </header>

      <section className="reader-content" id="learning-content" aria-labelledby="learning-title">
        <p className="eyebrow">Ваш учебный кабинет</p>
        <h1 id="learning-title">Продолжить обучение</h1>
        {error ? (
          <p className="auth-error" role="alert">
            {error}
          </p>
        ) : learning ? (
          learning.courses.length ? (
            <div className="learning-list">
              {learning.courses.map((course) => (
                <article className="access-card learning-card" key={course.course_id}>
                  <div>
                    <h2>{course.title}</h2>
                    <p className="reader-meta">{locatorLabel(course.last_locator)}</p>
                    {course.pending_attempts > 0 ? (
                      <p className="auth-hint">
                        {course.pending_attempts} ответ(а) ожидают продолжения или проверки.
                      </p>
                    ) : null}
                  </div>
                  <Link
                    className="button-primary"
                    href={
                      course.last_locator?.kind === "media" && course.resume_lesson_id
                        ? `/lessons/${course.resume_lesson_id}`
                        : `/read/${course.edition_id}`
                    }
                  >
                    {course.last_locator?.kind === "media" && course.resume_lesson_id
                      ? "Продолжить урок"
                      : "Продолжить обучение"}
                  </Link>
                </article>
              ))}
            </div>
          ) : (
            <p className="auth-status" role="status">
              Сейчас нет курсов с активным доступом.
            </p>
          )
        ) : (
          <p className="auth-status" role="status">
            Загружаем курсы и сохранённую позицию…
          </p>
        )}
      </section>
    </main>
  );
}
