"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import {
  type Citation,
  type ContextSelection,
  type ConversationView,
  createConversation,
  DialogueRequestError,
  getConversations,
  getJob,
  getMessages,
  type MessageView,
  submitMessage,
} from "../lib/api/dialogue";
import { ContextActions } from "./ContextActions";
import { SocratesPortrait } from "./SocratesPortrait";

type Mode = "explain" | "discuss" | "check";
type SocratesPanelProps = {
  courseId: string;
  editionId: string;
  onOpenSource: (citation: Citation) => void;
  initialContext?: ContextSelection | null;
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
}: SocratesPanelProps) {
  const [mode, setMode] = useState<Mode>("explain");
  const [conversation, setConversation] = useState<ConversationView | null>(null);
  const [messages, setMessages] = useState<MessageView[]>([]);
  const [question, setQuestion] = useState("");
  const [context, setContext] = useState<ContextSelection | undefined>();
  const [pending, setPending] = useState<PendingSubmission | null>(null);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const submissionInFlightRef = useRef(false);

  useEffect(() => {
    let cancelled = false;
    void getConversations()
      .then(async (items) => {
        const latest = items.find(
          (item) =>
            item.course_id === courseId && item.edition_id === editionId && item.mode === mode,
        );
        if (!latest || cancelled) return;
        setConversation(latest);
        const history = await getMessages(latest.id);
        if (!cancelled) setMessages(history);
      })
      .catch((cause: unknown) => {
        if (cancelled) return;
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
    setMode(nextMode);
    setConversation(null);
    setMessages([]);
    setPending(null);
    setContext(undefined);
    setStatus("");
    setError("");
  };

  const processSubmission = useCallback(async (submission: PendingSubmission) => {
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
      setStatus("Вопрос сохранён. Проверяем доступ и опубликованные источники…");
      let terminal = false;
      let lastJobState = "queued";
      for (let attempt = 0; attempt < 45; attempt += 1) {
        const job = await getJob(accepted.job_id);
        lastJobState = job.state;
        if (["succeeded", "failed", "usage_unknown"].includes(job.state)) {
          terminal = true;
          break;
        }
        setStatus(job.stage === "searching" ? "Ищем в доступных материалах…" : "Вопрос в очереди…");
        await new Promise((resolve) => window.setTimeout(resolve, 1000));
      }
      const history = await getMessages(submission.conversationId);
      setMessages(history);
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
      if (cause instanceof DialogueRequestError) {
        setError(cause.message);
      } else {
        setError("Соединение прервалось. Вопрос сохранён; безопасно повторите тот же запрос.");
      }
    } finally {
      setBusy(false);
    }
  }, []);

  const onSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!question.trim() || !courseId || submissionInFlightRef.current) return;
    submissionInFlightRef.current = true;
    const active = conversation;
    const begin = async () => {
      setError("");
      try {
        const current =
          active?.mode === mode
            ? active
            : await createConversation({ course_id: courseId, edition_id: editionId, mode });
        setConversation(current);
        await processSubmission({
          conversationId: current.id,
          question: question.trim(),
          ...(context ? { context } : {}),
          idempotencyKey: crypto.randomUUID(),
        });
      } catch (cause) {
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
    void processSubmission(pending).finally(() => {
      submissionInFlightRef.current = false;
    });
  };

  const chooseContext = (selected: ContextSelection) => {
    setContext(selected);
    setStatus("Следующий вопрос будет привязан к выбранной опубликованной выдержке.");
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
          Вопрос будет привязан к выбранному источнику.
          <button onClick={() => setContext(undefined)} type="button">
            Убрать источник
          </button>
        </div>
      ) : null}

      <form className="socrates-form" onSubmit={onSubmit}>
        <label htmlFor="socrates-question">Ваш вопрос</label>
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
