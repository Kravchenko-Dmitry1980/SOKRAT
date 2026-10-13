"use client";

import Link from "next/link";
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  type AccessOffer,
  type AdminAuditEvent,
  type AdminResource,
  type AdminUsage,
  createAdminCode,
  createAdminInvitation,
  createAdminOffer,
  getAdminAudit,
  getAdminOffers,
  getAdminResources,
  getAdminUsage,
  grantAdminEntitlement,
  ManagementRequestError,
  revokeAdminEntitlement,
  updateAdminOffer,
} from "../../lib/api/management";

interface OfferEdit {
  title: string;
  capabilities: string;
  access_duration_days: string;
  terms_text: string;
  is_active: boolean;
}

function resourceKey(resource: AdminResource): string {
  return `${resource.resource_type}:${resource.resource_id}:${resource.edition_id ?? ""}`;
}

function errorMessage(error: unknown): string {
  return error instanceof ManagementRequestError
    ? error.message
    : "Не удалось выполнить действие. Проверьте соединение и повторите попытку.";
}

function localDateTimeToIso(value: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? null : date.toISOString();
}

function editFromOffer(offer: AccessOffer): OfferEdit {
  return {
    title: offer.title,
    capabilities: offer.capabilities.join(", "),
    access_duration_days: offer.access_duration_days?.toString() ?? "",
    terms_text: offer.terms_text,
    is_active: offer.is_active,
  };
}

export default function AdminPage() {
  const [offers, setOffers] = useState<AccessOffer[]>([]);
  const [resources, setResources] = useState<AdminResource[]>([]);
  const [usage, setUsage] = useState<AdminUsage | null>(null);
  const [audit, setAudit] = useState<AdminAuditEvent[]>([]);
  const [edits, setEdits] = useState<Record<string, OfferEdit>>({});
  const [selectedOffer, setSelectedOffer] = useState("");
  const [readerId, setReaderId] = useState("");
  const [grantExpiry, setGrantExpiry] = useState("");
  const [codeExpiry, setCodeExpiry] = useState("");
  const [entitlementId, setEntitlementId] = useState("");
  const [revokeReason, setRevokeReason] = useState("");
  const [newOfferResource, setNewOfferResource] = useState("");
  const [newOfferTitle, setNewOfferTitle] = useState("");
  const [newOfferCapabilities, setNewOfferCapabilities] = useState<string[]>([]);
  const [newOfferDuration, setNewOfferDuration] = useState("");
  const [newOfferTerms, setNewOfferTerms] = useState("");
  const [role, setRole] = useState<"reader" | "author">("reader");
  const [invitation, setInvitation] = useState<{ subjectId: string; token: string } | null>(null);
  const [activationCode, setActivationCode] = useState<string | null>(null);
  const [codeUnavailable, setCodeUnavailable] = useState(false);
  const [lastGrant, setLastGrant] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const pendingKeys = useRef({ activationCode: "", entitlementGrant: "" });
  const pendingOfferCreate = useRef<{ fingerprint: string; key: string } | null>(null);

  const reload = useCallback(async () => {
    const [offerList, resourceList, currentUsage, auditList] = await Promise.all([
      getAdminOffers(),
      getAdminResources(),
      getAdminUsage(),
      getAdminAudit(),
    ]);
    setOffers(offerList.items);
    setResources(resourceList.items);
    setUsage(currentUsage);
    setAudit(auditList.items);
    setEdits(Object.fromEntries(offerList.items.map((offer) => [offer.id, editFromOffer(offer)])));
    setNewOfferResource((current) =>
      resourceList.items.some((resource) => resourceKey(resource) === current)
        ? current
        : resourceList.items[0]
          ? resourceKey(resourceList.items[0])
          : "",
    );
    setSelectedOffer((current) => current || offerList.items[0]?.id || "");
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

  async function runAction(
    key: string,
    action: () => Promise<unknown>,
    message: string,
  ): Promise<boolean> {
    setBusy(key);
    setError("");
    setNotice("");
    try {
      await action();
      await reload();
      setNotice(message);
      return true;
    } catch (cause) {
      setError(errorMessage(cause));
      return false;
    } finally {
      setBusy("");
    }
  }

  async function saveOffer(offer: AccessOffer) {
    const edit = edits[offer.id];
    if (!edit) return;
    const duration = edit.access_duration_days.trim();
    await runAction(
      `offer-${offer.id}`,
      () =>
        updateAdminOffer(offer.id, {
          title: edit.title,
          capabilities: edit.capabilities
            .split(",")
            .map((capability) => capability.trim())
            .filter(Boolean),
          access_duration_days: duration ? Number(duration) : null,
          terms_text: edit.terms_text,
          is_active: edit.is_active,
          expected_version: offer.version,
        }),
      "Предложение обновлено новой версией; уже выданные права сохраняют свой снимок условий.",
    );
  }

  async function submitOffer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const resource = resources.find((item) => resourceKey(item) === newOfferResource);
    if (!resource) return;
    const capabilities =
      resource.resource_type === "book"
        ? ["book.read", ...newOfferCapabilities.filter((capability) => capability !== "book.read")]
        : newOfferCapabilities;
    const duration = newOfferDuration.trim();
    const payload = {
      title: newOfferTitle.trim(),
      resource_type: resource.resource_type,
      resource_id: resource.resource_id,
      edition_id: resource.edition_id,
      capabilities,
      access_duration_days: duration ? Number(duration) : null,
      terms_text: newOfferTerms.trim(),
    };
    const fingerprint = JSON.stringify(payload);
    if (pendingOfferCreate.current?.fingerprint !== fingerprint) {
      pendingOfferCreate.current = { fingerprint, key: crypto.randomUUID() };
    }
    const completed = await runAction(
      "offer-create",
      () => createAdminOffer(payload, pendingOfferCreate.current?.key ?? crypto.randomUUID()),
      "Предложение создано неактивным; проверьте права и условия перед выдачей.",
    );
    if (completed) {
      pendingOfferCreate.current = null;
      setNewOfferTitle("");
      setNewOfferCapabilities(resource.resource_type === "book" ? ["book.read"] : []);
      setNewOfferDuration("");
      setNewOfferTerms("");
    }
  }

  const selectedNewOfferResource = resources.find(
    (resource) => resourceKey(resource) === newOfferResource,
  );
  const availableCapabilities =
    selectedNewOfferResource?.resource_type === "book"
      ? [
          { id: "book.read", label: "Чтение книги" },
          { id: "book.download", label: "Скачивание книги" },
        ]
      : selectedNewOfferResource?.resource_type === "course"
        ? [
            { id: "lesson.read", label: "Чтение уроков" },
            { id: "media.read", label: "Просмотр медиа" },
            { id: "corpus.read", label: "Доступ к учебному корпусу" },
            { id: "assistant.use", label: "Использование помощника" },
          ]
        : [];

  async function submitInvitation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const subjectId = crypto.randomUUID();
    setInvitation(null);
    setActivationCode(null);
    await runAction(
      "invitation",
      async () => {
        const result = await createAdminInvitation({
          subject_id: subjectId,
          role,
          expires_at: new Date(Date.now() + 7 * 24 * 60 * 60 * 1000).toISOString(),
        });
        setInvitation({ subjectId, token: result.token });
      },
      "Приглашение создано. Токен показан один раз и не отправлялся по почте или в мессенджер.",
    );
  }

  async function submitCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedOffer) return;
    setActivationCode(null);
    setCodeUnavailable(false);
    const idempotencyKey = pendingKeys.current.activationCode || crypto.randomUUID();
    pendingKeys.current.activationCode = idempotencyKey;
    const completed = await runAction(
      "activation-code",
      async () => {
        const result = await createAdminCode(
          selectedOffer,
          localDateTimeToIso(codeExpiry),
          idempotencyKey,
        );
        setActivationCode(result.code);
        setCodeUnavailable(result.code === null);
      },
      "Код активации создан. Повторный запрос не раскроет его повторно.",
    );
    if (completed) pendingKeys.current.activationCode = "";
  }

  async function submitGrant(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedOffer) return;
    setLastGrant("");
    const idempotencyKey = pendingKeys.current.entitlementGrant || crypto.randomUUID();
    pendingKeys.current.entitlementGrant = idempotencyKey;
    const completed = await runAction(
      "entitlement-grant",
      async () => {
        const result = await grantAdminEntitlement(
          readerId.trim(),
          selectedOffer,
          localDateTimeToIso(grantExpiry),
          idempotencyKey,
        );
        setLastGrant(result.id);
      },
      "Право доступа выдано с зафиксированным снимком условий предложения.",
    );
    if (completed) pendingKeys.current.entitlementGrant = "";
  }

  async function submitRevocation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await runAction(
      "entitlement-revoke",
      () => revokeAdminEntitlement(entitlementId.trim(), revokeReason.trim()),
      "Право доступа отозвано и записано в журнал аудита.",
    );
    setRevokeReason("");
  }

  return (
    <main className="page-shell content-shell">
      <a className="skip-link" href="#admin-content">
        Перейти к администрированию
      </a>
      <header className="topbar">
        <Link className="brand" href="/learn" aria-label="К учебному кабинету">
          <span className="brand-mark" aria-hidden="true">
            Σ
          </span>
          <span>Сократ</span>
        </Link>
        <Link className="topbar-note" href="/author">
          Рабочая область автора
        </Link>
      </header>

      <section className="reader-content management-content" id="admin-content">
        <p className="eyebrow">Организационная область администратора</p>
        <h1>Доступ и предложения</h1>
        <p className="management-intro">
          Действия выполняются только в организации, где у вас есть роль администратора. Выдача
          доступа не запускает оплату и не рассылает коды автоматически.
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

        <section aria-labelledby="usage-title" className="management-section">
          <h2 id="usage-title">Расход бюджета</h2>
          {usage ? (
            <article className="access-card management-card" aria-label="Текущий бюджетный период">
              <p>Период с {usage.period_start}</p>
              <p>Зарезервировано и списано: {(usage.spent_kop + usage.held_kop) / 100} ₽</p>
              <p>Оценочные вызовы: {(usage.eval_spent_kop + usage.eval_held_kop) / 100} ₽</p>
            </article>
          ) : loading ? (
            <p className="auth-status" role="status">
              Загружаем бюджет…
            </p>
          ) : null}
        </section>

        <section aria-labelledby="offers-title" className="management-section">
          <h2 id="offers-title">Версионируемые предложения</h2>
          <article className="access-card management-card">
            <h3>Новое предложение</h3>
            {resources.length === 0 && !loading ? (
              <p>Опубликованных книг и курсов в этой организации пока нет.</p>
            ) : null}
            <form className="notes-form" onSubmit={(event) => void submitOffer(event)}>
              <label className="notes-field">
                Название нового предложения
                <input
                  maxLength={200}
                  onChange={(event) => setNewOfferTitle(event.target.value)}
                  required
                  value={newOfferTitle}
                />
              </label>
              <label className="notes-field">
                Опубликованный ресурс
                <select
                  onChange={(event) => {
                    const nextResource = resources.find(
                      (resource) => resourceKey(resource) === event.target.value,
                    );
                    setNewOfferResource(event.target.value);
                    setNewOfferCapabilities(
                      nextResource?.resource_type === "book" ? ["book.read"] : [],
                    );
                  }}
                  required
                  value={newOfferResource}
                >
                  <option disabled value="">
                    Выберите опубликованную книгу или курс
                  </option>
                  {resources.map((resource) => (
                    <option key={resourceKey(resource)} value={resourceKey(resource)}>
                      {resource.label}
                    </option>
                  ))}
                </select>
              </label>
              {availableCapabilities.length ? (
                <fieldset className="notes-form">
                  <legend>Права предложения</legend>
                  {availableCapabilities.map((capability) => {
                    const required = capability.id === "book.read";
                    return (
                      <label className="management-checkbox" key={capability.id}>
                        <input
                          checked={required || newOfferCapabilities.includes(capability.id)}
                          disabled={required}
                          onChange={(event) =>
                            setNewOfferCapabilities((current) =>
                              event.target.checked
                                ? [...current, capability.id]
                                : current.filter((item) => item !== capability.id),
                            )
                          }
                          type="checkbox"
                        />
                        {capability.label}
                      </label>
                    );
                  })}
                </fieldset>
              ) : null}
              <label className="notes-field">
                Срок доступа в днях; пусто — без срока
                <input
                  max={3650}
                  min={1}
                  onChange={(event) => setNewOfferDuration(event.target.value)}
                  type="number"
                  value={newOfferDuration}
                />
              </label>
              <label className="notes-field">
                Условия предложения
                <textarea
                  maxLength={2000}
                  onChange={(event) => setNewOfferTerms(event.target.value)}
                  rows={3}
                  value={newOfferTerms}
                />
              </label>
              <button
                className="button-primary"
                disabled={
                  busy !== "" ||
                  !selectedNewOfferResource ||
                  !newOfferTitle.trim() ||
                  (selectedNewOfferResource.resource_type === "course" &&
                    newOfferCapabilities.length === 0)
                }
                type="submit"
              >
                Создать предложение
              </button>
            </form>
          </article>
          {offers.length ? (
            <div className="learning-list">
              {offers.map((offer) => {
                const edit = edits[offer.id];
                if (!edit) return null;
                return (
                  <article className="access-card management-card" key={offer.id}>
                    <p className="reader-meta">
                      {offer.resource_type} · версия {offer.version} · {offer.resource_id}
                    </p>
                    <div className="notes-form">
                      <label className="notes-field">
                        Название предложения
                        <input
                          maxLength={200}
                          onChange={(event) =>
                            setEdits((current) => ({
                              ...current,
                              [offer.id]: { ...edit, title: event.target.value },
                            }))
                          }
                          value={edit.title}
                        />
                      </label>
                      <label className="notes-field">
                        Разрешённые capabilities через запятую
                        <input
                          onChange={(event) =>
                            setEdits((current) => ({
                              ...current,
                              [offer.id]: { ...edit, capabilities: event.target.value },
                            }))
                          }
                          value={edit.capabilities}
                        />
                      </label>
                      <label className="notes-field">
                        Срок доступа в днях; пусто — без срока
                        <input
                          max={3650}
                          min={1}
                          onChange={(event) =>
                            setEdits((current) => ({
                              ...current,
                              [offer.id]: { ...edit, access_duration_days: event.target.value },
                            }))
                          }
                          type="number"
                          value={edit.access_duration_days}
                        />
                      </label>
                      <label className="notes-field">
                        Условия
                        <textarea
                          maxLength={2000}
                          onChange={(event) =>
                            setEdits((current) => ({
                              ...current,
                              [offer.id]: { ...edit, terms_text: event.target.value },
                            }))
                          }
                          rows={3}
                          value={edit.terms_text}
                        />
                      </label>
                      <label className="management-checkbox">
                        <input
                          checked={edit.is_active}
                          onChange={(event) =>
                            setEdits((current) => ({
                              ...current,
                              [offer.id]: { ...edit, is_active: event.target.checked },
                            }))
                          }
                          type="checkbox"
                        />
                        Предложение активно
                      </label>
                      <button
                        className="button-primary"
                        disabled={busy !== ""}
                        onClick={() => void saveOffer(offer)}
                        type="button"
                      >
                        Сохранить как следующую версию
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          ) : loading ? (
            <p className="auth-status">Загружаем предложения…</p>
          ) : (
            <p className="auth-status">В этой организации пока нет предложений.</p>
          )}
        </section>

        <section aria-labelledby="invite-title" className="management-section management-grid">
          <form
            className="access-card notes-form"
            onSubmit={(event) => void submitInvitation(event)}
          >
            <h2 id="invite-title">Пригласить участника</h2>
            <label className="notes-field">
              Роль в организации
              <select
                onChange={(event) => setRole(event.target.value as "reader" | "author")}
                value={role}
              >
                <option value="reader">Читатель</option>
                <option value="author">Автор</option>
              </select>
            </label>
            <button className="button-primary" disabled={busy !== ""} type="submit">
              Создать одноразовое приглашение
            </button>
            <p className="auth-hint">
              Письмо не отправляется. Передайте токен участнику только доверенным способом.
            </p>
            {invitation ? (
              <div className="form-notice" role="status">
                <p>Учётная запись: {invitation.subjectId}</p>
                <label className="notes-field">
                  Одноразовый токен
                  <textarea readOnly rows={3} value={invitation.token} />
                </label>
              </div>
            ) : null}
          </form>

          <form className="access-card notes-form" onSubmit={(event) => void submitCode(event)}>
            <h2>Создать код доступа</h2>
            <label className="notes-field">
              Предложение
              <select
                onChange={(event) => setSelectedOffer(event.target.value)}
                required
                value={selectedOffer}
              >
                <option disabled value="">
                  Выберите предложение
                </option>
                {offers.map((offer) => (
                  <option disabled={!offer.is_active} key={offer.id} value={offer.id}>
                    {offer.title} · версия {offer.version}
                  </option>
                ))}
              </select>
            </label>
            <label className="notes-field">
              Срок кода (необязательно)
              <input
                onChange={(event) => setCodeExpiry(event.target.value)}
                type="datetime-local"
                value={codeExpiry}
              />
            </label>
            <button
              className="button-primary"
              disabled={busy !== "" || !selectedOffer}
              type="submit"
            >
              Выпустить код
            </button>
            {activationCode ? (
              <label className="notes-field form-notice">
                Код показан один раз; повторный запрос его не восстановит.
                <textarea readOnly rows={2} value={activationCode} />
              </label>
            ) : null}
            {codeUnavailable ? (
              <p className="auth-error" role="status">
                Сервер подтвердил повтор ранее созданного кода, но одноразовый код уже нельзя
                прочитать. Создайте новый код отдельным действием, если предыдущий не сохранили.
              </p>
            ) : null}
          </form>
        </section>

        <section aria-labelledby="grant-title" className="management-section management-grid">
          <form className="access-card notes-form" onSubmit={(event) => void submitGrant(event)}>
            <h2 id="grant-title">Выдать право доступа</h2>
            <label className="notes-field">
              ID участника-читателя
              <input
                onChange={(event) => setReaderId(event.target.value)}
                required
                value={readerId}
              />
            </label>
            <label className="notes-field">
              Предложение
              <select
                onChange={(event) => setSelectedOffer(event.target.value)}
                required
                value={selectedOffer}
              >
                <option disabled value="">
                  Выберите предложение
                </option>
                {offers.map((offer) => (
                  <option disabled={!offer.is_active} key={offer.id} value={offer.id}>
                    {offer.title} · версия {offer.version}
                  </option>
                ))}
              </select>
            </label>
            <label className="notes-field">
              Истечение права (необязательно)
              <input
                onChange={(event) => setGrantExpiry(event.target.value)}
                type="datetime-local"
                value={grantExpiry}
              />
            </label>
            <button
              className="button-primary"
              disabled={busy !== "" || !selectedOffer}
              type="submit"
            >
              Выдать право
            </button>
            {lastGrant ? <p className="form-notice">ID выданного права: {lastGrant}</p> : null}
          </form>

          <form
            className="access-card notes-form"
            onSubmit={(event) => void submitRevocation(event)}
          >
            <h2>Отозвать право</h2>
            <label className="notes-field">
              ID права доступа
              <input
                onChange={(event) => setEntitlementId(event.target.value)}
                required
                value={entitlementId}
              />
            </label>
            <label className="notes-field">
              Причина для аудита
              <textarea
                maxLength={500}
                onChange={(event) => setRevokeReason(event.target.value)}
                required
                rows={3}
                value={revokeReason}
              />
            </label>
            <button className="button-secondary" disabled={busy !== ""} type="submit">
              Отозвать право доступа
            </button>
          </form>
        </section>

        <section aria-labelledby="audit-title" className="management-section">
          <h2 id="audit-title">Журнал аудита</h2>
          {audit.length ? (
            <div className="learning-list">
              {audit.map((event) => (
                <article className="access-card management-audit-row" key={event.id}>
                  <strong>{event.event_type}</strong>
                  <span>
                    {event.resource_type} · {event.resource_id}
                  </span>
                  <span>{new Date(event.occurred_at).toLocaleString("ru-RU")}</span>
                </article>
              ))}
            </div>
          ) : loading ? (
            <p className="auth-status">Загружаем журнал…</p>
          ) : (
            <p className="auth-status">Событий пока нет.</p>
          )}
        </section>
      </section>
    </main>
  );
}
