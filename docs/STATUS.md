# STATUS — точка продолжения

Обновлено 09.10.2026, Europe/Moscow. Стадия: **T01 PASS; T02 PASS; T03 PASS; T04 PASS; T05 PASS**. T01–T05 закрыты на локальном synthetic контуре; подробные команды, ограничения и Git state фиксируются в `docs/IMPLEMENTATION_PROGRESS.md`.

## Факты

- Исходно: обложка и3 промпта, без книги/кода/Git. Все4 исходных файла сохраняются; исходные SHA256 перечислены в PACKAGE_REVIEW.
- Remote public/empty подтверждён read-only 09.10.2026. Работа находится в локальной ветке `codex/sokrat-m0-m1`; documentation baseline — `ebeb203`, реализация T01 — `8ad47f2`, evidence checkpoint — `874a436`, реализация T02 — `4619611`, реализация T03 — `b877651`, реализация T04 — `9a0e48e`. Коммиты локальные; push запрещён. `oblogka.png`, `.private`, `.env`, prompts, Playwright cache и test reports исключены.
- Node/npm и Python зависимости установлены только в проектный workspace/`.venv`; Playwright Chromium хранится в игнорируемом `.cache/playwright`. Docker использует только закреплённый `sokrat-local` PostgreSQL; последний Start/Stop smoke подтвердил остановленные процессы/container и сохранённый volume.
- Платных ИИ-вызовов и внешней передачи контента не было. Исходная обложка и 3 промпта сохраняются; их SHA256 перечислены в PACKAGE_REVIEW.
- Визуальный референс просмотрен. Он не равен исходнику целевой книги и не даёт права публиковать лицо/голос.
- Глобальный `om recall` доступен, но ответил об отсутствии MCP roots/identity; scoped память SOKRAT не получена. Решения основаны на текущем брифе/фактах. `.agent/manifest.yaml` нет.

## Реализация

| Карточки | Статус | Evidence |
|---|---|---|
| T01 | PASS | Bootstrap, empty migration,20 API tests, build/typecheck/Vitest/E2E, npm/pip audit, privacy and lifecycle smoke; details in IMPLEMENTATION_PROGRESS |
| T02 | PASS | 44 API tests (21 identity), auth E2E 3, build/lint/typecheck/privacy checks; details in IMPLEMENTATION_PROGRESS |
| T03 | PASS | 20-way activation race, scoped capabilities, revocation/HEAD/Range/cache checks, reader E2E at 360/768/1440; limitations recorded in IMPLEMENTATION_PROGRESS |
| T04 | PASS | 73 API tests, Ruff, OpenAPI/export, privacy and dependency audit; synthetic-only import; details in IMPLEMENTATION_PROGRESS |
| T05 | PASS | PostgreSQL FTS, scope-before-ranking, verified locator/hash, ID-only cache with expired-row cleanup and concurrent 100-entry subject cap, synthetic Hit@5 20/20; details in IMPLEMENTATION_PROGRESS |
| T06–T16 | NOT_STARTED | Выполнять после зависимостей из IMPLEMENTATION_PLAN |
| DOCS_READY | PASS |17/17 обязательных файлов,4/4 original hashes,27 local links,40 eval cases, структурная проверка контрактов; PACKAGE_REVIEW |
| TECH_READY | NOT_READY | По ACCEPTANCE требуется T01–T14, offline T15, restore/security/full user journeys; T01–T05 завершены, T06–T16 ещё не завершены |
| CONTENT_READY | BLOCKED_EXTERNAL | Нет книги/проверенных уроков/авторского утверждения |
| PILOT_READY | BLOCKED_EXTERNAL | Provider, content, hosting, live E2E не подтверждены |
| PILOT_VALIDATED | NOT_STARTED | Реальные участники/результаты отсутствуют |

40 synthetic eval cases и21 synthetic fragment (10 целевых,10 отвлекающих,1 adversarial) — только технические тестовые данные. Настоящие20 questions по книге ещё невозможно подготовить честно. OpenAPI T01 содержит54 paths и61 operation; T02 реализовала auth endpoints. Остальные бизнес-обработчики реализуются по карточкам.

## Принятые допущения

До30 приглашённых взрослых,1 книга/1 курс/1 раздел для диалога/1–3 урока. Next/FastAPI/PostgreSQL, FTS baseline, отдельные sokrat ресурсы; sessions same origin; без streaming частичного ответа, без voice/video-avatar/реальных платежей. Домен не выбран; `/books/ai-dentistry` — принятый stable path, QR пока technical sample. Runtime/price/resource/retention ограничения см. ADR и SECURITY_AND_COST; они ещё не проверены продуктовой нагрузкой.

## Внешние блокеры

| ID | Что отсутствует | Владелец условия | Что блокирует | Что делать пока |
|---|---|---|---|---|
| B01 | Локальная книга и разрешение использования | Владелец/правообладатель | Реальный импорт/M0_RELEASE/CONTENT_READY | Synthetic fixtures; принять файл в `.private/inputs/` |
| B02 | Утверждённый раздел, уроки, рубрики и human review | Профессор/назначенный эксперт | CONTENT_READY, научная оценка | Авторский workflow/шаблоны/40 synthetic cases |
| B03 | Подготовленные видео/audio, captions/права | Автор/владелец | Настоящие лекции | Явный технический пример, text first |
| B04 | Permanent HTTPS, server/администратор и поручение на размещение | Владелец/системный администратор | M0_RELEASE, print QR, PILOT_READY | Local route, admin template |
| B05 | Dedicated key/model/provider, свежая цена и usage/billing/key-cap qualification | Владелец | Live paid AI | Disabled/deterministic offline, adapter/fake transport |
| B06 | Права/политика внешней передачи фрагментов и данных читателя | Владелец/правообладатель | Любой real external content call | Local FTS, no external request |
| B07 | Подтверждённые сроки доступа, privacy/retention участников | Владелец | Открытие реальной группы | Synthetic accounts, configurable policies |
| B08 | Доверенная схема ingress: сохранение IP клиента и внешний distributed login rate limit | Системный администратор | Сетевой пилот/публичный auth endpoint | Локальная БД ограничивает 5 failures на login+peer IP и 100 failures на peer IP за 15 минут; forwarded headers не доверяются автоматически |

Доступность настоящих секретов не проверялась через хранилища: B05 означает отсутствие разрешённой конфигурации/qualification в этом проекте, не утверждение, что у владельца нет аккаунта/ключа.

## Точная следующая операция

T05 PASS: 15 retrieval tests и 88 full API tests прошли; frozen synthetic answerable cases Hit@5 20/20. Новые regression tests доказали удаление истёкших строк и лимит 100 записей при конкурентных запросах. Следующая карточка — T06 BudgetGuard: сначала сверить бюджетный контракт и архитектуру, затем red-тестировать reservation arithmetic, PostgreSQL concurrency, unknown/restart/month-crossing и paid-off fail-closed invariants. Первый test command: `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_budget.py -q`. B01–B08 остаются открыты; synthetic fixtures не превращать в content/pilot readiness. T05 local commit ожидает точного path review и privacy/secret scan.
