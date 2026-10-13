"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { type FormEvent, useCallback, useEffect, useState } from "react";

import {
  type BookLanding,
  ContentRequestError,
  getBookLanding,
  redeemAccessCode,
} from "../../../lib/api/content";

export default function BookPage() {
  const { slug } = useParams<{ slug: string }>();
  const loginHref = {
    pathname: "/login",
    query: { next: `/books/${encodeURIComponent(slug)}` },
  };
  const [book, setBook] = useState<BookLanding | null>(null);
  const [loadError, setLoadError] = useState("");
  const [code, setCode] = useState("");
  const [formError, setFormError] = useState("");
  const [notice, setNotice] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const result = await getBookLanding(slug);
      setBook(result);
      setLoadError("");
    } catch (error) {
      setLoadError(
        error instanceof ContentRequestError
          ? error.message
          : "Не удалось загрузить сведения о книге.",
      );
    }
  }, [slug]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  async function submitCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setFormError("");
    setNotice("");
    try {
      await redeemAccessCode(code);
      setCode("");
      setNotice("Доступ подтверждён. Теперь можно открыть книгу.");
      await refresh();
    } catch (error) {
      setFormError(
        error instanceof ContentRequestError
          ? error.message
          : "Не удалось проверить код. Попробуйте позже.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="page-shell content-shell">
      <a className="skip-link" href="#content">
        Перейти к содержимому
      </a>
      <header className="topbar">
        <Link className="brand" href="/" aria-label="Сократ — на главную">
          <span className="brand-mark" aria-hidden="true">
            Σ
          </span>
          <span>Сократ</span>
        </Link>
        <Link className="topbar-note" href={loginHref}>
          Войти
        </Link>
      </header>

      <section className="book-panel" id="content" aria-labelledby="book-title">
        <p className="eyebrow">Электронная книга · доступ по правам</p>
        {book ? (
          <>
            <h1 id="book-title">{book.title}</h1>
            <p className="book-author">{book.author_display_name}</p>
            <p className="book-description">{book.description}</p>
            {book.access_state === "open" && book.edition_id ? (
              <div className="access-card">
                <p className="access-status" role="status">
                  Доступ к чтению подтверждён.
                </p>
                <Link className="button-primary" href={`/read/${book.edition_id}`}>
                  Читать книгу
                </Link>
              </div>
            ) : book.access_state === "invite_required" ? (
              <div className="access-card">
                <p className="access-status" role="status">
                  Чтобы открыть книгу, войдите в кабинет и введите выданный код доступа.
                </p>
                {notice ? (
                  <p className="form-notice" role="status">
                    {notice}
                  </p>
                ) : null}
                <form className="reader-code-form" onSubmit={submitCode}>
                  <label htmlFor="access-code">Код доступа</label>
                  <input
                    autoComplete="off"
                    id="access-code"
                    maxLength={80}
                    minLength={20}
                    onChange={(event) => setCode(event.target.value)}
                    required
                    type="password"
                    value={code}
                  />
                  <p className="auth-hint">Код проверяется сервером и не сохраняется в браузере.</p>
                  <button className="button-primary" disabled={submitting} type="submit">
                    {submitting ? "Проверяем…" : "Активировать код"}
                  </button>
                  {formError ? (
                    <p className="auth-error" role="alert">
                      {formError}
                    </p>
                  ) : null}
                </form>
                <p className="auth-link">
                  Нет входа в кабинет? <Link href={loginHref}>Войти</Link>
                </p>
              </div>
            ) : (
              <p className="access-status" role="status">
                Эта книга пока недоступна.
              </p>
            )}
          </>
        ) : (
          <>
            <h1 id="book-title">Книга</h1>
            <p
              className={loadError ? "auth-error" : "access-status"}
              role={loadError ? "alert" : "status"}
            >
              {loadError || "Загружаем сведения о книге…"}
            </p>
          </>
        )}
      </section>
    </main>
  );
}
