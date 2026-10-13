"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { SocratesPanel } from "../../../components/SocratesPanel";
import {
  ContentRequestError,
  type EditionManifest,
  type FragmentView,
  getEditionManifest,
  getPermittedFragment,
} from "../../../lib/api/content";
import type { Citation } from "../../../lib/api/dialogue";
import {
  getLearning,
  LearningRequestError,
  type LearningView,
  putProgress,
} from "../../../lib/api/learning";

export default function ReadEditionPage() {
  const { editionId } = useParams<{ editionId: string }>();
  const [manifest, setManifest] = useState<EditionManifest | null>(null);
  const [error, setError] = useState("");
  const [pdfPage, setPdfPage] = useState<number | null>(null);
  const [resumeCourse, setResumeCourse] = useState<LearningView["courses"][number] | null>(null);
  const [progressVersion, setProgressVersion] = useState<number | null>(null);
  const [progressNotice, setProgressNotice] = useState("");
  const [progressError, setProgressError] = useState("");
  const [savingProgress, setSavingProgress] = useState(false);
  const [source, setSource] = useState<FragmentView | null>(null);
  const [sourceError, setSourceError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const result = await getEditionManifest(editionId);
      setManifest(result);
      setError("");
      setPdfPage(1);
      try {
        const learning = await getLearning();
        const course = learning.courses.find((item) => item.edition_id === result.edition_id);
        if (course) {
          setResumeCourse(course);
          setProgressVersion(course.progress_version ?? 0);
          setProgressError("");
          const locator = course.last_locator;
          if (locator?.kind === "pdf") {
            setPdfPage(locator.pdf_page_index + 1);
          } else if (locator?.kind === "text") {
            const chapter = result.chapters.find((item) => item.id === locator.chapter_id);
            if (chapter) setPdfPage(chapter.first_page_index + 1);
          }
          setProgressNotice(
            course.last_locator ? "Сохранённая позиция восстановлена с сервера." : "",
          );
        } else {
          setResumeCourse(null);
          setProgressVersion(null);
          setProgressError("Для этого курса нет доступа к сохранению учебного прогресса.");
        }
      } catch (cause) {
        setResumeCourse(null);
        setProgressVersion(null);
        setProgressError(
          cause instanceof LearningRequestError
            ? cause.message
            : "Не удалось проверить сохранённую позицию.",
        );
      }
    } catch (cause) {
      setError(
        cause instanceof ContentRequestError
          ? cause.message
          : "Не удалось проверить доступ к книге.",
      );
    }
  }, [editionId]);

  const saveProgress = useCallback(async () => {
    if (!resumeCourse || progressVersion === null || !manifest) return;
    const pageIndex = Math.max(0, Math.min(manifest.page_count - 1, (pdfPage ?? 1) - 1));
    setSavingProgress(true);
    setProgressError("");
    setProgressNotice("Сохраняем позицию…");
    try {
      const saved = await putProgress(resumeCourse.course_id, {
        expected_version: progressVersion,
        locator: {
          kind: "pdf",
          pdf_page_index: pageIndex,
          printed_page_label: null,
          fragment_id: null,
        },
      });
      setProgressVersion(saved.version);
      setPdfPage(pageIndex + 1);
      setProgressNotice(`Позиция сохранена на сервере: страница ${pageIndex + 1}.`);
    } catch (cause) {
      setProgressNotice("");
      setProgressError(
        cause instanceof LearningRequestError
          ? `Позиция не подтверждена сервером: ${cause.message}`
          : "Позиция не сохранена. Проверьте соединение и повторите попытку.",
      );
    } finally {
      setSavingProgress(false);
    }
  }, [manifest, pdfPage, progressVersion, resumeCourse]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (source) document.getElementById("source-focus")?.scrollIntoView({ behavior: "smooth" });
  }, [source]);

  const openCitation = useCallback(async (citation: Citation) => {
    setSourceError("");
    try {
      const result = await getPermittedFragment(citation.fragment_id);
      setSource(result);
      if (citation.locator.kind === "pdf") setPdfPage(citation.locator.pdf_page_index + 1);
    } catch (cause) {
      setSourceError(
        cause instanceof ContentRequestError
          ? cause.message
          : "Источник больше недоступен. Проверьте право доступа и текущую редакцию.",
      );
      setSource(null);
    }
  }, []);

  return (
    <main className="page-shell content-shell reader-shell">
      <a className="skip-link" href="#reader-content">
        Перейти к книге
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

      <section className="reader-content" id="reader-content" aria-labelledby="reader-title">
        <p className="eyebrow">Защищённая читалка · доступ проверяется сервером</p>
        {manifest ? (
          <>
            <div className="reader-heading">
              <div>
                <h1 id="reader-title">{manifest.title}</h1>
                <p className="reader-meta">
                  Редакция {manifest.version} · {manifest.page_count} стр.
                </p>
              </div>
              {manifest.can_download ? (
                <a
                  className="button-secondary"
                  href={`/api/v1/editions/${manifest.edition_id}/download`}
                >
                  Скачать PDF
                </a>
              ) : null}
            </div>
            {manifest.chapters.length > 0 ? (
              <nav className="chapter-nav" aria-label="Содержание книги">
                <span>Содержание</span>
                <ul>
                  {manifest.chapters.map((chapter) => (
                    <li key={chapter.id}>
                      <span>{chapter.title}</span>
                      <span>стр. {chapter.first_page_index + 1}</span>
                    </li>
                  ))}
                </ul>
              </nav>
            ) : null}
            <section className="progress-panel" aria-label="Позиция чтения">
              <label className="notes-field" htmlFor="reader-progress-page">
                Страница PDF
                <input
                  id="reader-progress-page"
                  max={manifest.page_count}
                  min={1}
                  onChange={(event) => {
                    const value = Number(event.target.value) || 1;
                    setPdfPage(Math.max(1, Math.min(manifest.page_count, value)));
                    setProgressNotice("");
                  }}
                  type="number"
                  value={pdfPage ?? 1}
                />
              </label>
              <p className="auth-hint">
                Выберите страницу здесь, чтобы синхронизировать читалку и вопрос помощнику.
              </p>
              {resumeCourse ? (
                <button
                  className="button-primary"
                  disabled={savingProgress || progressVersion === null}
                  onClick={() => void saveProgress()}
                  type="button"
                >
                  {savingProgress ? "Сохраняем…" : "Сохранить позицию"}
                </button>
              ) : null}
              {progressNotice ? (
                <p className="form-notice" role="status">
                  {progressNotice}
                </p>
              ) : null}
              {progressError ? (
                <p
                  className={resumeCourse ? "auth-error" : "auth-status"}
                  role={resumeCourse ? "alert" : "status"}
                >
                  {progressError}
                </p>
              ) : null}
            </section>
            <div className="reader-frame-wrap">
              <iframe
                className="reader-frame"
                src={`/api/v1/editions/${manifest.edition_id}/file#page=${pdfPage ?? 1}&view=FitH`}
                title={`Книга: ${manifest.title}`}
              />
            </div>
            {sourceError ? (
              <p className="auth-error" role="alert">
                {sourceError}
              </p>
            ) : null}
            {source ? (
              <section
                className="source-focus"
                id="source-focus"
                aria-labelledby="source-focus-title"
              >
                <div className="source-focus-heading">
                  <div>
                    <p className="eyebrow">Проверяемый источник</p>
                    <h2 id="source-focus-title">{source.source_title}</h2>
                  </div>
                  <button
                    className="button-secondary"
                    onClick={() => setSource(null)}
                    type="button"
                  >
                    Скрыть выдержку
                  </button>
                </div>
                {source.locator.kind === "pdf" ? (
                  <p className="reader-meta">
                    Страница PDF {source.locator.pdf_page_index + 1}
                    {source.locator.printed_page_label
                      ? ` · печатная страница ${source.locator.printed_page_label}`
                      : ""}
                  </p>
                ) : null}
                <p className="source-focus-text">{source.text}</p>
              </section>
            ) : null}
            {manifest.dialogue_coverage[0]?.course_id ? (
              <SocratesPanel
                courseId={manifest.dialogue_coverage[0].course_id}
                editionId={manifest.edition_id}
                onOpenSource={openCitation}
                currentPdfPage={pdfPage}
              />
            ) : (
              <p className="socrates-note" role="note">
                Для этой редакции пока нет подключённого опубликованного учебного раздела.
              </p>
            )}
            <p className="reader-footnote">
              Скачивание доступно отдельно и только если оно разрешено для вашей учётной записи.
            </p>
          </>
        ) : (
          <div className={error ? "auth-error" : "access-status"} role={error ? "alert" : "status"}>
            {error || "Проверяем право доступа…"}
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
