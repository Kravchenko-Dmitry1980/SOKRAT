"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import {
  type Citation,
  type ContextSelection,
  type ConversationView,
  createConversation,
  DialogueRequestError,
  getJob,
  getLatestConversation,
  getMessages,
  type MessageView,
  submitMessage,
} from "../lib/api/dialogue";
import { ContextActions } from "./ContextActions";
import { PatientDataWarning } from "./PatientDataWarning";
import { SocratesPortrait } from "./SocratesPortrait";

type Mode = "explain" | "discuss" | "check";
type SocratesPanelProps = {
  courseId: string;
  editionId: string;
  onOpenSource: (citation: Citation) => void;
  initialContext?: ContextSelection | null;
  currentPdfPage?: number | null;
};

type PendingSubmission = {
  conversationId: string;
  question: string;
  context?: ContextSelection;
  idempotencyKey: string;
};

const MODE_LABELS: Record<Mode, string> = {
  explain: "Объяснить",
  discuss: "Обсудить",
  check: "Проверить меня",
};

const STATUS_LABELS: Record<MessageView["status"], string> = {
  queued: "Вопрос в очереди",
  searching: "Ищем опору в опубликованных материалах",
  answering: "Готовим ответ",
  completed: "Готово",
  insufficient_sources: "Недостаточно источников",
  limited: "Режим пока недоступен",
  unavailable: "Ответ не сформирован",
  usage_unknown: "Статус обработки уточняется",
};

export function SocratesPanel({
  courseId,
  editionId,
  onOpenSource,
  initialContext = null,
  currentPdfPage = null,
}: SocratesPanelProps) {
  const [mode, setMode] = useState<Mode>("explain");
  const [conversation, setConversation] = useState<ConversationView | null>(null);
  const [messages, setMessages] = useState<MessageView[]>([]);
  const [olderMessagesCursor, setOlderMessagesCursor] = useState<string | null>(null);
  const [loadingOlderMessages, setLoadingOlderMessages] = useState(false);
  const [question, setQuestion] = useState("");
  const [context, setContext] = useState<ContextSelection | undefined>();
  const [pending, setPending] = useState<PendingSubmission | null>(null);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const submissionInFlightRef = useRef(false);
  const viewGenerationRef = useRef(0);

  useEffect(() => {
    let cancelled = false;
    const generation = viewGenerationRef.current;
    void getLatestConversation(courseId, editionId, mode)
      .then(async (latest) => {
        if (!latest || cancelled || generation !== viewGenerationRef.current) return;
        setConversation(latest);
        const history = await getMessages(latest.id);
        if (!cancelled && generation === viewGenerationRef.current) {
          setMessages(history.items);
          setOlderMessagesCursor(history.next_cursor ?? null);
        }
      })
      .catch((cause: unknown) => {
        if (cancelled || generation !== viewGenerationRef.current) return;
        setError(
          cause instanceof DialogueRequestError
            ? cause.message
            : "Историю диалога загрузить не удалось.",
        );
      });
    return () => {
      cancelled = true;
    };
  }, [courseId, editionId, mode]);

  useEffect(() => {
    if (!initialContext) return;
    setContext(initialContext);
    setStatus("Следующий вопрос будет привязан к выбранному источнику и таймкоду.");
    inputRef.current?.focus();
  }, [initialContext]);

  const changeMode = (nextMode: Mode) => {
    if (nextMode === mode) return;
    viewGenerationRef.current += 1;
    setMode(nextMode);
    setConversation(null);
    setMessages([]);
    setOlderMessagesCursor(null);
    setLoadingOlderMessages(false);
    setPending(null);
    setBusy(false);
    setContext(undefined);
    setStatus("");
    setError("");
  };

  const processSubmission = useCallback(
    async (submission: PendingSubmission, generation = viewGenerationRef.current) => {
      const isCurrent = () => generation === viewGenerationRef.current;
      if (!isCurrent()) return;
      setBusy(true);
      setError("");
      setStatus("Отправляем вопрос в защищённую очередь…");
      setPending(submission);
      try {
        const accepted = await submitMessage(
          submission.conversationId,
          {
            question: submission.question,
            ...(submission.context ? { context: submission.context } : {}),
          },
          submission.idempotencyKey,
        );
        if (!isCurrent()) return;
        setStatus("Вопрос сохранён. Проверяем доступ и опубликованные источники…");
        let terminal = false;
        let lastJobState = "queued";
        for (let attempt = 0; attempt < 45; attempt += 1) {
          if (!isCurrent()) return;
          const job = await getJob(accepted.job_id);
          if (!isCurrent()) return;
          lastJobState = job.state;
          if (["succeeded", "failed", "usage_unknown"].includes(job.state)) {
            terminal = true;
            break;
          }
          setStatus(
            job.stage === "searching" ? "Ищем в доступных материалах…" : "Вопрос в очереди…",
          );
          await new Promise((resolve) => window.setTimeout(resolve, 1000));
        }
        if (!isCurrent()) return;
        const history = await getMessages(submission.conversationId);
        if (!isCurrent()) return;
        setMessages((current) => {
          if (!isCurrent()) return current;
          const latestIds = new Set(history.items.map((message) => message.id));
          return [...current.filter((message) => !latestIds.has(message.id)), ...history.items];
        });
        setPending(null);
        if (!terminal) {
          setStatus("Вопрос сохранён, обработка продолжается. Обновите историю через минуту.");
        } else if (lastJobState === "failed" || lastJobState === "usage_unknown") {
          setStatus("Вопрос сохранён. Ответ не сформирован; подробности показаны в истории.");
        } else {
          setStatus("Обработка завершена.");
        }
        setQuestion("");
        setContext(undefined);
      } catch (cause) {
        if (!isCurrent()) return;
        if (
          cause instanceof DialogueRequestError &&
          ["ACCESS_DENIED", "NOT_FOUND"].includes(cause.code) &&
          submission.context?.locator.kind === "pdf" &&
          !submission.context.fragment_id &&
          submission.context.locator.fragment_id === null
        ) {
          setPending(null);
          setError(
            `Сервер не подтвердил опубликованный обработанный текст для страницы PDF ${submission.context.locator.pdf_page_index + 1} или право на диалог. Вопрос не отправлен.`,
          );
        } else if (cause instanceof DialogueRequestError) {
          setError(cause.message);
        } else {
          setError("Соединение прервалось. Вопрос сохранён; безопасно повторите тот же запрос.");
        }
      } finally {
        if (isCurrent()) setBusy(false);
      }
    },
    [],
  );

  const loadOlderMessages = async () => {
    if (!conversation || !olderMessagesCursor || loadingOlderMessages) return;
    const generation = viewGenerationRef.current;
    const conversationId = conversation.id;
    setLoadingOlderMessages(true);
    setError("");
    try {
      const page = await getMessages(conversationId, olderMessagesCursor);
      if (generation !== viewGenerationRef.current) return;
      setMessages((current) =>
        generation === viewGenerationRef.current ? [...page.items, ...current] : current,
      );
      setOlderMessagesCursor((current) =>
        generation === viewGenerationRef.current ? (page.next_cursor ?? null) : current,
      );
    } catch (cause: unknown) {
      if (generation !== viewGenerationRef.current) return;
      setError(
        cause instanceof DialogueRequestError
          ? cause.message
          : "Предыдущие сообщения загрузить не удалось.",
      );
    } finally {
      if (generation === viewGenerationRef.current) setLoadingOlderMessages(false);
    }
  };

  const onSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!question.trim() || !courseId || submissionInFlightRef.current) return;
    submissionInFlightRef.current = true;
    const generation = viewGenerationRef.current;
    const active = conversation;
    const begin = async () => {
      setError("");
      try {
        const current =
          active?.mode === mode
            ? active
            : await createConversation({ course_id: courseId, edition_id: editionId, mode });
        if (generation !== viewGenerationRef.current) return;
        setConversation(current);
        await processSubmission(
          {
            conversationId: current.id,
            question: question.trim(),
            ...(context ? { context } : {}),
            idempotencyKey: crypto.randomUUID(),
          },
          generation,
        );
      } catch (cause) {
        if (generation !== viewGenerationRef.current) return;
        setError(
          cause instanceof DialogueRequestError
            ? cause.message
            : "Не удалось подготовить диалог. Вопрос остался в поле ввода.",
        );
      } finally {
        submissionInFlightRef.current = false;
      }
    };
    void begin();
  };

  const retryPending = () => {
    if (!pending || submissionInFlightRef.current) return;
    submissionInFlightRef.current = true;
    const generation = viewGenerationRef.current;
    void processSubmission(pending, generation).finally(() => {
      submissionInFlightRef.current = false;
    });
  };

  const chooseContext = (selected: ContextSelection) => {
    setContext(selected);
    setStatus(
      selected.locator.kind === "pdf" && !selected.fragment_id
        ? `Следующий вопрос будет привязан к странице PDF ${selected.locator.pdf_page_index + 1}. Сервер проверит наличие опубликованного обработанного текста.`
        : "Следующий вопрос будет привязан к выбранной опубликованной выдержке.",
    );
    inputRef.current?.focus();
  };

  return (
    <section className="socrates-panel" aria-labelledby="socrates-title">
      <header className="socrates-header">
        <SocratesPortrait busy={busy} />
        <div>
          <p className="eyebrow">Учебный диалог</p>
          <h2 id="socrates-title">Сократ</h2>
          <p className="socrates-disclosure">
            ИИ-помощник, не профессор. Ответы сверяются с источниками.
          </p>
        </div>
      </header>

      <fieldset className="socrates-modes">
        <legend>Режим диалога</legend>
        {(Object.keys(MODE_LABELS) as Mode[]).map((option) => (
          <button
            aria-pressed={mode === option}
            className={mode === option ? "mode-chip is-active" : "mode-chip"}
            key={option}
            onClick={() => changeMode(option)}
            type="button"
          >
            {MODE_LABELS[option]}
          </button>
        ))}
      </fieldset>

      {currentPdfPage !== null && currentPdfPage > 0 ? (
        <button
          className="button-secondary"
          onClick={() =>
            chooseContext({
              edition_id: editionId,
              locator: {
                kind: "pdf",
                pdf_page_index: currentPdfPage - 1,
                printed_page_label: null,
                fragment_id: null,
              },
            })
          }
          type="button"
        >
          Спросить по странице PDF {currentPdfPage}
        </button>
      ) : null}

      {mode === "check" ? (
        <p className="socrates-note" role="note">
          Если для курса опубликовано задание, оно появится в истории диалога. Рубрика и ключ ответа
          остаются закрыты до сохранения попытки.
        </p>
      ) : null}
      {mode === "discuss" ? (
        <p className="socrates-note" role="note">
          Можно задать до трёх вопросов, затем попросить краткую сводку.
        </p>
      ) : null}

      <div className="socrates-history" aria-live="polite" aria-relevant="additions text">
        {olderMessagesCursor ? (
          <button
            className="button-secondary"
            disabled={loadingOlderMessages}
            onClick={() => void loadOlderMessages()}
            type="button"
          >
            {loadingOlderMessages ? "Загружаем…" : "Загрузить более ранние сообщения"}
          </button>
        ) : null}
        {messages.length === 0 ? (
          <p className="socrates-empty">
            Задайте вопрос по этой книге. Сократ покажет только выдержки из доступных опубликованных
            источников.
          </p>
        ) : null}
        {messages.map((message) => (
          <article
            className={message.role === "user" ? "dialogue-message is-user" : "dialogue-message"}
            key={message.id}
          >
            <p className="message-speaker">{message.role === "user" ? "Вы" : "Сократ"}</p>
            <p className="message-body">{message.body}</p>
            {message.role === "assistant" ? (
              <>
                <p className="message-status">{STATUS_LABELS[message.status]}</p>
                {message.synthetic ? <p className="synthetic-label">SYNTHETIC TEST ONLY</p> : null}
                {message.citations.length > 0 ? (
                  <ul className="citation-list" aria-label="Цитаты из источников">
                    {message.citations.map((citation) => (
                      <li key={`${message.id}-${citation.fragment_id}`}>
                        <blockquote>{citation.quote}</blockquote>
                        <ContextActions
                          citation={citation}
                          onAskAbout={chooseContext}
                          onOpenSource={onOpenSource}
                        />
                      </li>
                    ))}
                  </ul>
                ) : null}
                {message.exercise ? (
                  <section className="exercise-prompt-card" aria-label="Задание для самопроверки">
                    <p className="eyebrow">Опубликованное задание</p>
                    {message.exercise.synthetic ? (
                      <p className="synthetic-label">СИНТЕТИЧЕСКАЯ ТЕХНИЧЕСКАЯ ФИКСТУРА</p>
                    ) : null}
                    <p>{message.exercise.prompt}</p>
                    <Link
                      className="button-secondary"
                      href={`/exercises/${encodeURIComponent(message.exercise.id)}`}
                    >
                      Открыть задание и отправить ответ
                    </Link>
                  </section>
                ) : null}
              </>
            ) : null}
          </article>
        ))}
      </div>

      {context ? (
        <div className="selected-context" role="status">
          {context.locator.kind === "pdf" && !context.fragment_id
            ? `Вопрос будет привязан к странице PDF ${context.locator.pdf_page_index + 1}.`
            : "Вопрос будет привязан к выбранному источнику."}
          <button onClick={() => setContext(undefined)} type="button">
            Убрать источник
          </button>
        </div>
      ) : null}

      <form className="socrates-form" onSubmit={onSubmit}>
        <label htmlFor="socrates-question">Ваш вопрос</label>
        <PatientDataWarning />
        <textarea
          id="socrates-question"
          maxLength={2000}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="Например: чем наблюдение отличается от вывода?"
          ref={inputRef}
          required
          rows={3}
          value={question}
        />
        <div className="socrates-submit-row">
          <span>{question.length}/2000</span>
          <button className="button-primary" disabled={busy || !question.trim()} type="submit">
            {busy ? "Обрабатываем…" : "Отправить вопрос"}
          </button>
        </div>
      </form>

      {pending && error ? (
        <button className="button-secondary retry-dialogue" onClick={retryPending} type="button">
          Повторить с тем же ключом
        </button>
      ) : null}
      {error ? (
        <p className="auth-error" role="alert">
          {error}
        </p>
      ) : null}
      {status ? (
        <p className="socrates-status" data-testid="dialogue-status" role="status">
          {status}
        </p>
      ) : null}
    </section>
  );
}
