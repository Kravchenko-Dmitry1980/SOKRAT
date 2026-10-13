"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";
import { IdentityRequestError, type IdentityUser, identityPost } from "@/lib/api/identity";
import { resolveLoginDestination } from "@/lib/loginDestination";

export default function LoginPage() {
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setPending(true);
    try {
      await identityPost<IdentityUser>("/api/v1/auth/login", { login, password });
      const destination = resolveLoginDestination(window.location.search, window.location.origin);
      window.location.assign(destination);
    } catch (cause) {
      setError(
        cause instanceof IdentityRequestError
          ? cause.message
          : "Не удалось выполнить вход. Попробуйте позже.",
      );
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="auth-shell">
      <a className="skip-link auth-skip" href="#auth-content">
        Перейти к форме входа
      </a>
      <header className="auth-brand">
        <span className="brand-mark" aria-hidden="true">
          Σ
        </span>
        <span>Сократ</span>
      </header>
      <div className="auth-layout" id="auth-content">
        <section className="auth-card" aria-labelledby="login-title">
          <p className="auth-eyebrow">Учебный кабинет</p>
          <h1 id="login-title">Войти в учебный кабинет</h1>
          <p className="auth-intro">Войдите с учётной записью, полученной по приглашению.</p>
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
                autoComplete="current-password"
                minLength={8}
                maxLength={128}
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </div>
            {error ? (
              <p className="auth-error" role="alert">
                {error}
              </p>
            ) : null}
            <button className="auth-submit" type="submit" disabled={pending}>
              {pending ? "Входим…" : "Войти"}
            </button>
          </form>
          <p className="auth-link">
            Есть приглашение? <Link href="/activate">Активировать</Link>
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
