# STATUS — точка продолжения

Обновлено 09.10.2026, Europe/Moscow. Стадия: **реализация одобрена; T01 IN_PROGRESS**. Созданы и проверены24 файла документационного пакета. В текущей реализации-сеансе подтверждена исходная чистая база без commits; originals сохранены. Точный прогресс T01 фиксируется в `docs/IMPLEMENTATION_PROGRESS.md`.

## Факты

- Исходно: обложка и3 промпта, без книги/кода/Git. Все4 исходных файла сохраняются; исходные SHA256 перечислены в PACKAGE_REVIEW.
- Remote public/empty подтверждён read-only09.10.2026. Создан локальный Git main/origin без staging/коммитов/push. `oblogka.png`, `.private`, `.env`, prompts исключены.
- Windows/инструменты/реальный Docker доступны; версии и ограниченная инвентаризация SOURCES_AND_TOOLS. Никаких глобальных установок/настроек, запуска контейнеров или платных ИИ-вызовов не было.
- Визуальный референс просмотрен. Он не равен исходнику целевой книги и не даёт права публиковать лицо/голос.
- Глобальный `om recall` доступен, но ответил об отсутствии MCP roots/identity; scoped память SOKRAT не получена. Решения основаны на текущем брифе/фактах. `.agent/manifest.yaml` нет.

## Реализация

| Карточки | Статус | Evidence |
|---|---|---|
| T01 | IN_PROGRESS | Baseline integrity checked; executable harness and config tests next |
| T02–T16 | NOT_STARTED | Зависимости указаны в IMPLEMENTATION_PLAN; не начаты |
| DOCS_READY | PASS |17/17 обязательных файлов,4/4 original hashes,27 local links,40 eval cases, структурная проверка контрактов; PACKAGE_REVIEW |
| TECH_READY | NOT_READY | Нет сборки/тестов приложения |
| CONTENT_READY | BLOCKED_EXTERNAL | Нет книги/проверенных уроков/авторского утверждения |
| PILOT_READY | BLOCKED_EXTERNAL | Provider, content, hosting, live E2E не подтверждены |
| PILOT_VALIDATED | NOT_STARTED | Реальные участники/результаты отсутствуют |

40 synthetic eval cases и21 synthetic fragment (10 целевых,10 отвлекающих,1 adversarial) — данные технического тестирования. Настоящие20 questions по книге ещё невозможно подготовить честно. OpenAPI12 critical paths — стартовый контракт; T01 обязан расширить его по полной HTTP карте до генерации клиента.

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

Доступность настоящих секретов не проверялась через хранилища: B05 означает отсутствие разрешённой конфигурации/qualification в этом проекте, не утверждение, что у владельца нет аккаунта/ключа.

## Точная следующая операция

Исполнитель выполняет T01. Текущий substep/results/next command: `docs/IMPLEMENTATION_PROGRESS.md`. Пользователь явно одобрил локальную реализацию по execution prompt02. Локальный commit фиксирует работу только после TDD/evidence/privacy scan. Push запрещён. Product processes: none; provider calls: none.
