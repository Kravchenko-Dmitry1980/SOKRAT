"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import {
  ContentRequestError,
  type EditionManifest,
  getEditionManifest,
} from "../../../lib/api/content";

export default function ReadEditionPage() {
  const { editionId } = useParams<{ editionId: string }>();
  const [manifest, setManifest] = useState<EditionManifest | null>(null);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const result = await getEditionManifest(editionId);
      setManifest(result);
      setError("");
    } catch (cause) {
      setError(
        cause instanceof ContentRequestError
          ? cause.message
          : "Не удалось проверить доступ к книге.",
      );
    }
  }, [editionId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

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
            <div className="reader-frame-wrap">
              <iframe
                className="reader-frame"
                src={`/api/v1/editions/${manifest.edition_id}/file`}
                title={`Книга: ${manifest.title}`}
              />
            </div>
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
