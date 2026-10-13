"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { IdentityRequestError, type IdentityUser, identityPost } from "@/lib/api/identity";

export default function ActivatePage() {
  const [inviteToken, setInviteToken] = useState("");
  const [ready, setReady] = useState(false);
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const invitationProcessed = useRef(false);

  useEffect(() => {
    if (invitationProcessed.current) return;
    invitationProcessed.current = true;
    const fragment = new URLSearchParams(window.location.hash.slice(1));
    const token = fragment.get("token") ?? "";
    window.history.replaceState(null, "", window.location.pathname);
    setInviteToken(token);
    setReady(true);
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setPending(true);
    try {
      await identityPost<IdentityUser>("/api/v1/auth/accept-invite", {
        token: inviteToken,
        login,
        password,
      });
      window.location.assign("/learn");
    } catch (cause) {
      setError(
        cause instanceof IdentityRequestError
          ? cause.message
          : "Не удалось активировать учётную запись. Попробуйте позже.",
      );
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="auth-shell">
      <a className="skip-link auth-skip" href="#auth-content">
        Перейти к активации
      </a>
      <header className="auth-brand">
        <span className="brand-mark" aria-hidden="true">
          Σ
        </span>
        <span>Сократ</span>
      </header>
      <div className="auth-layout" id="auth-content">
        <section className="auth-card" aria-labelledby="activate-title">
          <p className="auth-eyebrow">Первый вход</p>
          <h1 id="activate-title">Активировать приглашение</h1>
          <p className="auth-intro">Создайте логин и пароль для учебного кабинета.</p>
          {!ready ? (
            <p className="auth-status" role="status">
              Проверяем приглашение…
            </p>
          ) : inviteToken ? (
            <form className="auth-form" onSubmit={submit} aria-busy={pending}>
              <div className="auth-field">
                <label htmlFor="login">Логин</label>
                <input
                  id="login"
                  name="login"
                  type="text"
                  autoComplete="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  minLength={3}
                  maxLength={120}
                  required
                  value={login}
                  onChange={(event) => setLogin(event.target.value)}
                />
              </div>
              <div className="auth-field">
                <label htmlFor="password">Пароль</label>
                <input
                  id="password"
                  name="password"
                  type="password"
                  autoComplete="new-password"
                  minLength={8}
                  maxLength={128}
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
                <span className="auth-hint">От 8 до 128 символов.</span>
              </div>
              {error ? (
                <p className="auth-error" role="alert">
                  {error}
                </p>
              ) : null}
              <button className="auth-submit" type="submit" disabled={pending}>
                {pending ? "Активируем…" : "Активировать"}
              </button>
            </form>
          ) : (
            <p className="auth-error" role="alert">
              Ссылка-приглашение не найдена. Откройте адрес из сообщения администратора.
            </p>
          )}
          <p className="auth-link">
            Уже есть учётная запись? <Link href="/login">Войти</Link>
          </p>
        </section>
        <aside className="auth-companion" aria-label="ИИ-помощник Сократ">
          <div className="auth-sigil" aria-hidden="true">
            Σ
          </div>
          <p className="auth-companion-name">Сократ</p>
          <p>ИИ-помощник · не профессор</p>
        </aside>
      </div>
    </main>
  );
}
