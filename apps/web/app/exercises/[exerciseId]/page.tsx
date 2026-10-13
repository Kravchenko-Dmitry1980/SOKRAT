"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { PatientDataWarning } from "../../../components/PatientDataWarning";
import {
  type AttemptInput,
  type AttemptView,
  type ExercisePublic,
  getExercise,
  getLatestAttempt,
  LearningRequestError,
  submitAttempt,
} from "../../../lib/api/learning";

export default function ExercisePage() {
  const { exerciseId } = useParams<{ exerciseId: string }>();
  const [exercise, setExercise] = useState<ExercisePublic | null>(null);
  const [answer, setAnswer] = useState("");
  const [shareWithAuthor, setShareWithAuthor] = useState(false);
  const [attempt, setAttempt] = useState<AttemptView | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [pending, setPending] = useState<{ key: string; input: AttemptInput } | null>(null);
  const [attemptChecked, setAttemptChecked] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function loadExerciseAndAttempt() {
      setLoading(true);
      setAttemptChecked(false);
      setError("");
      try {
        const [value, latest] = await Promise.all([
          getExercise(exerciseId),
          getLatestAttempt(exerciseId),
        ]);
        if (cancelled) return;
        setExercise(value);
        setAttempt(latest);
        if (latest) {
          setAnswer(latest.submitted_answer);
          setShareWithAuthor(latest.shared_with_author);
          setStatus(
            latest.status === "awaiting_review"
              ? "Ответ сохранён и ждёт человеческой проверки."
              : "Вы уже отправили ответ для этой версии задания.",
          );
        }
        setAttemptChecked(true);
      } catch (cause: unknown) {
        if (cancelled) return;
        setError(
          cause instanceof LearningRequestError
            ? cause.message
            : "Задание и сохранённая попытка временно недоступны.",
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void loadExerciseAndAttempt();
    return () => {
      cancelled = true;
    };
  }, [exerciseId]);

  const sendAttempt = useCallback(
    async (submission: { key: string; input: AttemptInput }) => {
      setBusy(true);
      setError("");
      setStatus("Сохраняем попытку до обратной связи…");
      setPending(submission);
      try {
        const result = await submitAttempt(exerciseId, submission.input, submission.key);
        setAttempt(result);
        setPending(null);
        setStatus(
          result.status === "awaiting_review"
            ? "Ответ сохранён и ждёт человеческой проверки."
            : "Ответ сохранён. Это учебная обратная связь, не оценка компетентности.",
        );
      } catch (cause: unknown) {
        setError(
          cause instanceof LearningRequestError
            ? cause.message
            : "Связь прервалась. Повторите отправку с тем же ключом.",
        );
        setStatus("");
      } finally {
        setBusy(false);
      }
    },
    [exerciseId],
  );

  const onSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!exercise || !attemptChecked || !answer.trim() || attempt) return;
    const submission = {
      key: crypto.randomUUID(),
      input: {
        exercise_revision: exercise.revision,
        answer: answer.trim(),
        share_with_author: shareWithAuthor,
      },
    } satisfies { key: string; input: AttemptInput };
    void sendAttempt(submission);
  };

  const retry = () => {
    if (pending) void sendAttempt(pending);
  };

  return (
    <main className="page-shell content-shell exercise-shell">
      <a className="skip-link" href="#exercise-content">
        Перейти к заданию
      </a>
      <header className="topbar">
        <Link className="brand" href="/books/ai-dentistry" aria-label="К странице книги">
          <span className="brand-mark" aria-hidden="true">
            Σ
          </span>
          <span>Сократ</span>
        </Link>
        <Link className="topbar-note" href="/">
          Кабинет
        </Link>
      </header>

      <section className="exercise-content" id="exercise-content" aria-labelledby="exercise-title">
        <p className="eyebrow">Практика · попытка сохраняется до обратной связи</p>
        {loading ? <p role="status">Проверяем доступ к заданию…</p> : null}
        {error && !exercise ? (
          <div>
            <p className="auth-error" role="alert">
              {error}
            </p>
            <button
              className="button-secondary"
              onClick={() => window.location.reload()}
              type="button"
            >
              Повторить загрузку
            </button>
          </div>
        ) : null}
        {exercise ? (
          <>
            {exercise.synthetic ? (
              <p className="synthetic-lesson-banner" role="note">
                СИНТЕТИЧЕСКОЕ УПРАЖНЕНИЕ — НЕ ОЦЕНКА КОМПЕТЕНТНОСТИ
              </p>
            ) : null}
            <h1 id="exercise-title">{exercise.prompt}</h1>
            {exercise.kind === "find_error" && exercise.sample ? (
              <aside className="exercise-sample" aria-label="Пример с намеренной ошибкой">
                <p className="eyebrow">Пример с намеренной ошибкой</p>
                <p>{exercise.sample}</p>
              </aside>
            ) : null}
            <form className="exercise-form" onSubmit={onSubmit}>
              {exercise.options.length > 0 ? (
                <fieldset className="exercise-options">
                  <legend>Выберите ответ</legend>
                  {exercise.options.map((option) => (
                    <label className="exercise-option" key={option.id}>
                      <input
                        checked={answer === option.id}
                        disabled={busy || attempt !== null}
                        name="exercise-answer"
                        onChange={() => setAnswer(option.id)}
                        type="radio"
                        value={option.id}
                      />
                      <span>{option.text}</span>
                    </label>
                  ))}
                </fieldset>
              ) : (
                <>
                  <PatientDataWarning />
                  <label className="exercise-answer-label" htmlFor="exercise-answer">
                    Ваш ответ
                    <textarea
                      id="exercise-answer"
                      disabled={busy || attempt !== null}
                      maxLength={10000}
                      onChange={(event) => setAnswer(event.target.value)}
                      required
                      rows={6}
                      value={answer}
                    />
                  </label>
                </>
              )}
              <label className="exercise-share-option">
                <input
                  checked={shareWithAuthor}
                  disabled={busy || attempt !== null}
                  onChange={(event) => setShareWithAuthor(event.target.checked)}
                  type="checkbox"
                />
                <span>Передать ответ автору на проверку</span>
              </label>
              <div className="exercise-submit-row">
                <button
                  className="button-primary"
                  disabled={busy || !attemptChecked || !answer.trim() || attempt !== null}
                  type="submit"
                >
                  {busy ? "Сохраняем…" : "Отправить попытку"}
                </button>
              </div>
            </form>
            {pending && error ? (
              <button className="button-secondary" onClick={retry} type="button">
                Повторить с тем же ключом
              </button>
            ) : null}
            {error ? (
              <p className="auth-error" role="alert">
                {error}
              </p>
            ) : null}
            {status ? (
              <p className="exercise-status" role="status">
                {status}
              </p>
            ) : null}
            {attempt?.feedback ? (
              <section className="exercise-feedback" aria-labelledby="feedback-title">
                <h2 id="feedback-title">Обратная связь</h2>
                {attempt.feedback.preliminary ? <p>Предварительная оценка ИИ</p> : null}
                <p>{attempt.feedback.text}</p>
              </section>
            ) : null}
          </>
        ) : null}
      </section>
    </main>
  );
}
