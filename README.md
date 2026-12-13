# СОКРАТ / SOKRAT

Интерактивное обучение по книгам и авторским курсам. Первый запланированный пилот — «Искусственный интеллект для стоматологов», научный руководитель А. В. Древаль. Нейросетевой Сократ — обозначенный ИИ-помощник, самостоятельный персонаж.

**Состояние на 13.10.2026: T01–T13 реализованы на локальных synthetic данных; T14 частично закрыта, T15 прошла synthetic structural evaluation, T16 частично пройдена.** Последний полный `Verify-All` `06514c7a31164a5cb1308ac6c486ac6c` прошёл 14/14: API 283/283 (104 предупреждения Alembic), Playwright 30/30, Vitest 23/23, lint/format/typecheck/build, privacy scan 215 путей, secret/build scan 581 кандидата, dependency audit и synthetic backup/restore. Synthetic load: 30/30 сессий, 180/180 HTTP 200 при concurrency 30, p95 473.39 ms. Владелец сообщил, что `/admin` открыта, и разрешил один новый код для synthetic-only `book.read` на 1 день без скачивания и его погашение; выпуск и погашение ещё не подтверждены. Следующий шаг — через обычную админку выбрать активное синтетическое предложение, выпустить код и погасить его под доступной учётной записью на `/books/synthetic-retrieval-00000101`; код не отправлять в чат и не записывать в проект. Авторизованный защищённый reader walkthrough и F01–F12 ещё не завершены. Это не CONTENT_READY и не PILOT_READY: права на реальные материалы, human review, live provider, hosting и production gates остаются незакрытыми.

## Локальный запуск

На Windows или macOS подготовьте инструменты и запустите проект по [инструкции для разработчика](docs/DEVELOPER_ONBOARDING.md). На Mac локальный запуск требует PowerShell 7 и оставляет окно терминала открытым, пока работают web и API:

```powershell
pwsh -NoProfile -File scripts/Start-Dev.ps1 -Setup
```

Первый запуск на новой базе создаёт пользователя `admin` и просит ввести пароль разработки. После запуска откройте [страницу входа](http://127.0.0.1:3100/login). Приглашение для этой учётной записи не нужно. При следующих запусках достаточно `pwsh -NoProfile -File scripts/Start-Dev.ps1`. Если у вас уже есть локальный администратор, войдите под прежним логином и паролем.

Для остановки выполните `pwsh -NoProfile -File scripts/Stop-Local.ps1`. Данные PostgreSQL сохраняются. Для браузерного E2E выполните `npm run e2e`. Если Chromium ещё не установлен, один раз выполните `npm --prefix apps/web run e2e:install`.

Для локальной synthetic читалки команда запускается только после создания admin-учётки и миграций; она не создаёт приглашение или право доступа:

```powershell
Set-Location -LiteralPath 'D:\AI\Projects\Active\SOKRAT\services\api'
& '..\..\.venv\Scripts\python.exe' -m sokrat.cli seed-synthetic-demo --login admin-login
```

Команда принимает только development/test PostgreSQL на loopback и хранилище внутри `.private`. PDF создаётся из явно синтетического текста; книга/редакция доступны для локальной проверки, а курс, урок и задание остаются черновиками. Доступ оформляется отдельно через обычную админку.

Продолжение идёт по [T01–T16](docs/IMPLEMENTATION_PLAN.md). Перед изменением прочитать [AGENTS.md](AGENTS.md), [STATUS](docs/STATUS.md), [HANDOFF_LUNA](docs/HANDOFF_LUNA.md) и текущую карточку. Полный отчёт текущей проверки и синтетической нагрузки находится в [LOCAL_TEST_REPORT](docs/LOCAL_TEST_REPORT.md); прежняя `apps/web/.next` сохранена, изолированный build и отчёт лежат под `.private/reports/`. Codex Security diff scan покрывал только выбранный diff и не является полным repository baseline или production audit. Остаются owner-operated защищённый reader walkthrough T16 и внешние gates B01–B08.

## Навигация по пакету

| Документ | Назначение |
|---|---|
| [DEVELOPER_ONBOARDING](docs/DEVELOPER_ONBOARDING.md) | Быстрый вход коллеги: состояние, расположение кода, локальный запуск и безопасное получение доступа |
| [CONCEPT_AND_SCOPE](docs/CONCEPT_AND_SCOPE.md) | Пользователи, M0/M1, сценарии, коммерческие комплекты, исключения |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Модули, хранение, потоки, доверие, ресурсы |
| [CONTRACTS](docs/CONTRACTS.md) | Данные, сервисы, HTTP, состояния и инварианты |
| [OpenAPI](contracts/openapi.yaml) | Машиночитаемый контракт: 58 путей |
| [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) | Токены, экраны, русский UX, доступность |
| [SECURITY_AND_COST](docs/SECURITY_AND_COST.md) | Права, приватность, BudgetGuard, угрозы |
| [IMPLEMENTATION_PLAN](docs/IMPLEMENTATION_PLAN.md) | Конечные карточки T01–T16 и команды проверок |
| [ACCEPTANCE_AND_PILOT](docs/ACCEPTANCE_AND_PILOT.md) | Проверки, 40 примеров, человеческие ворота готовности |
| [DEPLOYMENT_AND_HANDOFF](docs/DEPLOYMENT_AND_HANDOFF.md) | Локальный запуск, передача системному администратору |
| [ADMIN_HANDOFF_PACKET](docs/ADMIN_HANDOFF_PACKET.md) | Фактический локальный handoff и блокеры размещения |
| [Local synthetic deployment manifest](docs/DEPLOYMENT_MANIFEST.local-synthetic.v1.json) | Версионированный срез localhost; не production-конфигурация |
| [ADR](docs/ADR.md) | Принятые технические решения |
| [SOURCES_AND_TOOLS](docs/SOURCES_AND_TOOLS.md) | Проверенный аудит, версии, источники и ограничения |
| [STATUS](docs/STATUS.md) | Фактический прогресс и внешние блокеры |
| [HANDOFF_LUNA](docs/HANDOFF_LUNA.md) | Порядок продолжения |
| [LOCAL_TEST_REPORT](docs/LOCAL_TEST_REPORT.md) | Точная запись последнего synthetic integration run и ограничений |
| [FINAL_ACCEPTANCE](docs/FINAL_ACCEPTANCE.md) | Матрица фактической приёмки и незакрытых пунктов |
| [PACKAGE_REVIEW](docs/PACKAGE_REVIEW.md) | Результат первоначальной проверки документационного пакета |
| [LECTURE_TEMPLATE](docs/templates/LECTURE_TEMPLATE.md) | Сценарий и согласование записи автора |
| [ADMIN_HANDOFF](docs/templates/ADMIN_HANDOFF.md) | Шаблон приёмки размещения |
| [READER_TEXT](docs/templates/READER_TEXT.md) | Текст страницы книги и QR-вкладыша |
| [Синтетический корпус](contracts/fixtures/synthetic_corpus.json) | Безопасные технические источники, не содержание книги |
| [40 оценочных примеров](contracts/fixtures/evaluation_synthetic.json) | Настройка и отложенная проверка, без реальных пациентов |

При конфликте: прямая инструкция владельца → исходный мастер-бриф → AGENTS → принятый ADR → контракт → карточка плана. Противоречия исправлять с записью причины; не ослаблять права или бюджет ради теста.

## Приватность

Публичный remote не является разрешением на публикацию. Push, PR, Pages, releases и публикация образов запрещены без отдельного разрешения. Книга, обложка и её производные, записи, ключи, БД и скриншоты настоящих материалов остаются в локальном закрытом контуре. `.gitignore` и `.dockerignore` — только часть защиты; состав коммита/сборки проверяется отдельно. Открытая лицензия проекту не назначена.

M0 — постоянная страница книги и управляемый доступ; M1 — закрытый пилот одной книги/курса с проверенным разделом, 1–3 уроками и плановой группой до 30 человек. Платный ИИ выключен по умолчанию. Общий предел — 1 000 ₽/календарный месяц, рабочая остановка — 900 ₽, предупреждение — 800 ₽, Europe/Moscow.
