# СОКРАТ / SOKRAT

Интерактивное обучение по книгам и авторским курсам. Первый запланированный пилот — «Искусственный интеллект для стоматологов», научный руководитель А. В. Древаль. Нейросетевой Сократ — обозначенный ИИ-помощник, самостоятельный персонаж.

**Состояние на 09.10.2026: проектный пакет готов, T01 локальный каркас реализован и проверен.** Сейчас доступны только минимальная UI-страница, `GET /api/v1/health`, полный OpenAPI и synthetic локальная PostgreSQL. Вход, книга, уроки, диалог, авторский кабинет и реальные пилотные сценарии ещё не реализованы; доступ реальным участникам не открывать.

## Локальный запуск

```powershell
Set-Location -LiteralPath 'D:\AI\Projects\Active\SOKRAT'
pwsh -NoProfile -File scripts/Bootstrap.ps1 -Mode Synthetic
pwsh -NoProfile -File scripts/Start-Local.ps1
```

Открыть `http://127.0.0.1:3100/`. Health доступен на `http://127.0.0.1:8100/api/v1/health` и через same-origin proxy `http://127.0.0.1:3100/api/v1/health`. Остановить локальные процессы и базу командой `pwsh -NoProfile -File scripts/Stop-Local.ps1`; Docker volume сохраняется. Для браузерного E2E выполнить `npm run e2e`. При отсутствии локального Chromium один раз выполнить `npm --prefix apps/web run e2e:install`.

Продолжение реализации идёт последовательно по [T01–T16](docs/IMPLEMENTATION_PLAN.md). Перед изменением прочитать [AGENTS.md](AGENTS.md), [STATUS](docs/STATUS.md) и текущую запись [IMPLEMENTATION_PROGRESS](docs/IMPLEMENTATION_PROGRESS.md). Текущая следующая карточка — T02.

## Навигация по пакету

| Документ | Назначение |
|---|---|
| [CONCEPT_AND_SCOPE](docs/CONCEPT_AND_SCOPE.md) | Пользователи, M0/M1, сценарии, коммерческие комплекты, исключения |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Модули, хранение, потоки, доверие, ресурсы |
| [CONTRACTS](docs/CONTRACTS.md) | Данные, сервисы, HTTP, состояния и инварианты |
| [OpenAPI](contracts/openapi.yaml) | Машиночитаемый контракт: 54 пути, все запланированные HTTP операции |
| [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) | Токены, экраны, русский UX, доступность |
| [SECURITY_AND_COST](docs/SECURITY_AND_COST.md) | Права, приватность, BudgetGuard, угрозы |
| [IMPLEMENTATION_PLAN](docs/IMPLEMENTATION_PLAN.md) | Конечные карточки T01–T16 и команды проверок |
| [ACCEPTANCE_AND_PILOT](docs/ACCEPTANCE_AND_PILOT.md) | Проверки, 40 примеров, человеческие ворота готовности |
| [DEPLOYMENT_AND_HANDOFF](docs/DEPLOYMENT_AND_HANDOFF.md) | Локальный запуск, передача системному администратору |
| [ADR](docs/ADR.md) | Принятые технические решения |
| [SOURCES_AND_TOOLS](docs/SOURCES_AND_TOOLS.md) | Проверенный аудит, версии, источники и ограничения |
| [STATUS](docs/STATUS.md) | Фактический прогресс и внешние блокеры |
| [HANDOFF_LUNA](docs/HANDOFF_LUNA.md) | Порядок продолжения |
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
