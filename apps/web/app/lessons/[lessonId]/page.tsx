"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { LecturePlayer } from "../../../components/LecturePlayer";
import { SocratesPanel } from "../../../components/SocratesPanel";
import {
  ContentRequestError,
  type FragmentView,
  getPermittedFragment,
} from "../../../lib/api/content";
import type { Citation, ContextSelection } from "../../../lib/api/dialogue";
import {
  getLearning,
  getLesson,
  getTranscript,
  LearningRequestError,
  type LessonView,
  type Locator,
  putProgress,
  type TranscriptView,
} from "../../../lib/api/learning";

export default function LessonPage() {
  const { lessonId } = useParams<{ lessonId: string }>();
  const [lesson, setLesson] = useState<LessonView | null>(null);
  const [transcripts, setTranscripts] = useState<Record<string, TranscriptView>>({});
  const [error, setError] = useState("");
  const [mediaContext, setMediaContext] = useState<ContextSelection | null>(null);
  const [source, setSource] = useState<FragmentView | null>(null);
  const [sourceError, setSourceError] = useState("");
  const [progressVersion, setProgressVersion] = useState<number | null>(null);
  const [resumeLocator, setResumeLocator] = useState<Locator | null>(null);
  const [progressStatus, setProgressStatus] = useState("");
  const [progressError, setProgressError] = useState("");
  const [savingProgress, setSavingProgress] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void getLesson(lessonId)
      .then(async (value) => {
        const transcriptEntries = await Promise.all(
          value.transcript_refs.map(
            async (mediaId) => [mediaId, await getTranscript(mediaId)] as const,
          ),
        );
        if (cancelled) return;
        setLesson(value);
        setTranscripts(Object.fromEntries(transcriptEntries));
        setError("");
        try {
          const learning = await getLearning();
          if (cancelled) return;
          const course = learning.courses.find((item) => item.course_id === value.course_id);
          if (!course) {
            setProgressVersion(null);
            setProgressError("Прогресс этого курса сейчас недоступен.");
            return;
          }
          setProgressVersion(course.progress_version ?? 0);
          const locator = course.last_locator;
          const belongsToLesson =
            locator?.kind === "media" && value.media_refs.includes(locator.media_id);
          setResumeLocator(belongsToLesson ? locator : null);
          setProgressStatus(belongsToLesson ? "Сохранённая позиция восстановлена с сервера." : "");
          setProgressError("");
        } catch (cause) {
          if (cancelled) return;
          setProgressVersion(null);
          setProgressError(
            cause instanceof LearningRequestError
              ? cause.message
              : "Не удалось проверить сохранённую позицию.",
          );
        }
      })
      .catch((cause: unknown) => {
        if (cancelled) return;
        setError(
          cause instanceof LearningRequestError || cause instanceof ContentRequestError
            ? cause.message
            : "Урок и доступные медиа загрузить не удалось.",
        );
      });
    return () => {
      cancelled = true;
    };
  }, [lessonId]);

  const saveMediaPosition = useCallback(
    async (mediaId: string, timeMs: number) => {
      if (!lesson || progressVersion === null) return;
      const media = lesson.media_assets.find((asset) => asset.id === mediaId);
      if (!media) return;
      const startMs = Math.max(0, Math.min(media.duration_ms - 1, Math.floor(timeMs)));
      const endMs = Math.min(media.duration_ms, startMs + 1000);
      setSavingProgress(true);
      setProgressError("");
      setProgressStatus("Сохраняем позицию…");
      try {
        const saved = await putProgress(lesson.course_id, {
          expected_version: progressVersion,
          locator: { kind: "media", media_id: mediaId, start_ms: startMs, end_ms: endMs },
        });
        setProgressVersion(saved.version);
        setResumeLocator(saved.locator);
        setProgressStatus("Позиция лекции сохранена на сервере.");
      } catch (cause) {
        setProgressStatus("");
        setProgressError(
          cause instanceof LearningRequestError
            ? `Позиция не подтверждена сервером: ${cause.message}`
            : "Позиция не сохранена. Проверьте соединение и повторите попытку.",
        );
      } finally {
        setSavingProgress(false);
      }
    },
    [lesson, progressVersion],
  );

  const openCitation = useCallback(async (citation: Citation) => {
    setSourceError("");
    try {
      const result = await getPermittedFragment(citation.fragment_id);
      setSource(result);
    } catch (cause) {
      setSourceError(
        cause instanceof ContentRequestError
          ? cause.message
          : "Источник больше недоступен. Проверьте доступ и текущую редакцию.",
      );
      setSource(null);
    }
  }, []);

  return (
    <main className="page-shell content-shell lesson-shell">
      <a className="skip-link" href="#lesson-content">
        Перейти к уроку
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

      <section className="lesson-content" id="lesson-content" aria-labelledby="lesson-title">
        <p className="eyebrow">Урок · доступ к материалам проверяется сервером</p>
        {lesson ? (
          <>
            {lesson.synthetic ? (
              <p className="synthetic-lesson-banner" role="note">
                СИНТЕТИЧЕСКАЯ ТЕХНИЧЕСКАЯ ДЕМОНСТРАЦИЯ — НЕ ЛЕКЦИЯ ПРОФЕССОРА
              </p>
            ) : null}
            <h1 id="lesson-title">{lesson.title}</h1>
            <p className="lesson-body">{lesson.text}</p>
            {lesson.media_assets.map((media) => (
              <LecturePlayer
                editionId={lesson.edition_id}
                key={media.id}
                media={media}
                onAskAbout={setMediaContext}
                onSavePosition={progressVersion === null ? undefined : saveMediaPosition}
                progressStatus={progressStatus}
                resumeTimeMs={
                  resumeLocator?.kind === "media" && resumeLocator.media_id === media.id
                    ? resumeLocator.start_ms
                    : undefined
                }
                savingProgress={savingProgress}
                segments={transcripts[media.id]?.segments ?? []}
              />
            ))}
            {progressError ? (
              <p className="auth-error" role="alert">
                {progressError}
              </p>
            ) : null}
            {sourceError ? (
              <p className="auth-error" role="alert">
                {sourceError}
              </p>
            ) : null}
            {source ? (
              <section className="source-focus" aria-labelledby="lesson-source-title">
                <div className="source-focus-heading">
                  <div>
                    <p className="eyebrow">Проверяемый источник</p>
                    <h2 id="lesson-source-title">{source.source_title}</h2>
                  </div>
                  <button
                    className="button-secondary"
                    onClick={() => setSource(null)}
                    type="button"
                  >
                    Скрыть выдержку
                  </button>
                </div>
                <p className="source-focus-text">{source.text}</p>
              </section>
            ) : null}
            <SocratesPanel
              courseId={lesson.course_id}
              editionId={lesson.edition_id}
              initialContext={mediaContext}
              onOpenSource={openCitation}
            />
          </>
        ) : (
          <div className={error ? "auth-error" : "access-status"} role={error ? "alert" : "status"}>
            {error || "Проверяем право доступа к уроку…"}
            {error ? (
              <p className="auth-link">
                <Link href="/books/ai-dentistry">Вернуться к странице книги</Link>
              </p>
            ) : null}
          </div>
        )}
      </section>
    </main>
  );
}
