"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";
import {
  createNote,
  deleteNote,
  getLearning,
  getNotes,
  LearningRequestError,
  type LearningView,
  type NoteView,
  updateNote,
} from "../../lib/api/learning";

export default function NotesPage() {
  const [learning, setLearning] = useState<LearningView | null>(null);
  const [notes, setNotes] = useState<NoteView[]>([]);
  const [notesNextCursor, setNotesNextCursor] = useState<string | null>(null);
  const [loadingMoreNotes, setLoadingMoreNotes] = useState(false);
  const [selectedEdition, setSelectedEdition] = useState("");
  const [body, setBody] = useState("");
  const [page, setPage] = useState(1);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    void Promise.all([getLearning(), getNotes()])
      .then(([overview, result]) => {
        if (!active) return;
        setLearning(overview);
        setNotes(result.items);
        setNotesNextCursor(result.next_cursor ?? null);
        setSelectedEdition(overview.courses[0]?.edition_id ?? "");
        setDrafts(Object.fromEntries(result.items.map((note) => [note.id, note.body])));
      })
      .catch((cause: unknown) => {
        if (active) {
          setError(
            cause instanceof LearningRequestError ? cause.message : "Не удалось загрузить заметки.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function onLoadMoreNotes() {
    if (!notesNextCursor || loadingMoreNotes) return;
    setLoadingMoreNotes(true);
    setError("");
    try {
      const result = await getNotes(notesNextCursor);
      setNotes((current) => [...current, ...result.items]);
      setDrafts((current) => ({
        ...current,
        ...Object.fromEntries(result.items.map((note) => [note.id, note.body])),
      }));
      setNotesNextCursor(result.next_cursor ?? null);
    } catch (cause: unknown) {
      setError(
        cause instanceof LearningRequestError
          ? cause.message
          : "Следующую страницу заметок загрузить не удалось.",
      );
    } finally {
      setLoadingMoreNotes(false);
    }
  }

  async function onCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedEdition || !body.trim()) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const created = await createNote({
        body,
        edition_id: selectedEdition,
        expected_version: 0,
        locator: {
          kind: "pdf",
          pdf_page_index: page - 1,
          printed_page_label: null,
          fragment_id: null,
        },
      });
      setNotes((current) => [created, ...current]);
      setDrafts((current) => ({ ...current, [created.id]: created.body }));
      setBody("");
      setNotice("Заметка сохранена на сервере.");
    } catch (cause) {
      setError(
        cause instanceof LearningRequestError
          ? `Заметка не подтверждена сервером: ${cause.message}`
          : "Заметка не сохранена. Проверьте соединение и повторите попытку.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function onUpdate(note: NoteView) {
    const nextBody = drafts[note.id] ?? note.body;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const updated = await updateNote(note.id, {
        body: nextBody,
        edition_id: note.edition_id,
        expected_version: note.version,
        locator: note.locator,
      });
      setNotes((current) => current.map((item) => (item.id === note.id ? updated : item)));
      setDrafts((current) => ({ ...current, [updated.id]: updated.body }));
      setNotice("Изменения заметки сохранены на сервере.");
    } catch (cause) {
      setError(
        cause instanceof LearningRequestError
          ? `Изменения заметки не подтверждены сервером: ${cause.message}`
          : "Изменения не сохранены. Проверьте соединение и повторите попытку.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(note: NoteView) {
    if (!window.confirm("Удалить эту личную заметку?")) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await deleteNote(note.id);
      setNotes((current) => current.filter((item) => item.id !== note.id));
      setDrafts((current) => {
        const next = { ...current };
        delete next[note.id];
        return next;
      });
      setNotice("Заметка удалена.");
    } catch (cause) {
      setError(
        cause instanceof LearningRequestError
          ? `Удаление заметки не подтверждено сервером: ${cause.message}`
          : "Заметка не удалена. Проверьте соединение и повторите попытку.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="page-shell content-shell">
      <a className="skip-link" href="#notes-content">
        Перейти к заметкам
      </a>
      <header className="topbar">
        <Link className="brand" href="/learn" aria-label="К учебному кабинету">
          <span className="brand-mark" aria-hidden="true">
            Σ
          </span>
          <span>Сократ</span>
        </Link>
        <Link className="topbar-note" href="/learn">
          Мои курсы
        </Link>
      </header>

      <section className="reader-content" id="notes-content" aria-labelledby="notes-title">
        <p className="eyebrow">Личное пространство</p>
        <h1 id="notes-title">Мои заметки</h1>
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

        {learning?.courses.length ? (
          <form className="access-card notes-form" onSubmit={onCreate}>
            <h2>Новая заметка</h2>
            <label className="notes-field">
              Редакция курса
              <select
                onChange={(event) => setSelectedEdition(event.target.value)}
                value={selectedEdition}
              >
                {learning.courses.map((course) => (
                  <option key={course.edition_id} value={course.edition_id}>
                    {course.title}
                  </option>
                ))}
              </select>
            </label>
            <label className="notes-field">
              Страница PDF
              <input
                max={100_000}
                min={1}
                onChange={(event) => setPage(Math.max(1, Number(event.target.value) || 1))}
                type="number"
                value={page}
              />
            </label>
            <label className="notes-field">
              Текст заметки
              <textarea
                maxLength={10_000}
                onChange={(event) => setBody(event.target.value)}
                required
                rows={4}
                value={body}
              />
            </label>
            <button className="button-primary" disabled={busy || loading} type="submit">
              Сохранить заметку
            </button>
            <p className="auth-hint">Заметки видны только вам и привязаны к редакции книги.</p>
          </form>
        ) : null}

        {loading ? (
          <p className="auth-status" role="status">
            Загружаем сохранённые заметки…
          </p>
        ) : notes.length ? (
          <div className="learning-list">
            {notes.map((note) => (
              <article className="access-card note-card" key={note.id}>
                <p className="reader-meta">
                  Редакция {note.edition_id} ·{" "}
                  {note.locator.kind === "pdf"
                    ? `страница ${note.locator.pdf_page_index + 1}`
                    : `позиция ${note.locator.kind}`}
                </p>
                <label className="notes-field">
                  Текст заметки
                  <textarea
                    maxLength={10_000}
                    onChange={(event) =>
                      setDrafts((current) => ({ ...current, [note.id]: event.target.value }))
                    }
                    rows={4}
                    value={drafts[note.id] ?? note.body}
                  />
                </label>
                <div className="notes-actions">
                  <button
                    className="button-primary"
                    disabled={busy || (drafts[note.id] ?? note.body) === note.body}
                    onClick={() => void onUpdate(note)}
                    type="button"
                  >
                    Сохранить изменения
                  </button>
                  <button
                    className="button-secondary"
                    disabled={busy}
                    onClick={() => void onDelete(note)}
                    type="button"
                  >
                    Удалить заметку
                  </button>
                </div>
              </article>
            ))}
          </div>
        ) : (
          <p className="auth-status" role="status">
            {learning?.courses.length
              ? "Сохранённых заметок пока нет."
              : "Для заметок нужен доступ к редакции книги."}
          </p>
        )}
        {notesNextCursor ? (
          <button
            className="button-secondary"
            disabled={loadingMoreNotes}
            onClick={() => void onLoadMoreNotes()}
            type="button"
          >
            {loadingMoreNotes ? "Загружаем…" : "Загрузить более ранние заметки"}
          </button>
        ) : null}
      </section>
    </main>
  );
}
