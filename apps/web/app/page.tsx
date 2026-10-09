export default function HomePage() {
  return (
    <main className="page-shell">
      <a className="skip-link" href="#content">
        Перейти к содержимому
      </a>
      <header className="topbar">
        <a className="brand" href="#content" aria-label="Сократ — на главную">
          <span className="brand-mark" aria-hidden="true">
            Σ
          </span>
          <span>Сократ</span>
        </a>
        <a className="topbar-note" href="/login">
          Войти
        </a>
      </header>

      <section className="hero" id="content" aria-labelledby="page-title">
        <div className="hero-copy">
          <p className="eyebrow">Чтение · практика · диалог</p>
          <h1 id="page-title">Учиться вдумчиво</h1>
          <p className="lead">Пространство для чтения, занятий и вопросов по учебному материалу.</p>
          <p className="setup-state" role="status">
            Учебные материалы пока не подключены. Доступ в кабинет выдаётся по приглашению.
          </p>
        </div>

        <aside className="companion-card" aria-label="ИИ-помощник Сократ">
          <div className="companion-orbit" aria-hidden="true">
            <span className="orbit-dot" />
            <span className="orbit-core">Σ</span>
          </div>
          <p className="companion-name">Сократ</p>
          <p className="companion-caption">ИИ-помощник</p>
          <p className="companion-state">Обозначен как ИИ · не профессор</p>
        </aside>
      </section>

      <section className="foundation" aria-labelledby="foundation-title">
        <div>
          <p className="eyebrow">Основа кабинета</p>
          <h2 id="foundation-title">Материал, источник, ваш темп</h2>
        </div>
        <p className="foundation-copy">
          Доступ к каждому файлу и фрагменту будет проверяться сервером. Ответы заданий останутся
          закрытыми до отправки вашей попытки.
        </p>
      </section>
    </main>
  );
}
