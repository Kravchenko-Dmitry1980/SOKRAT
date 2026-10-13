# Архитектура

Принято: модульный монолит, один репозиторий, две исполняемые части приложения и worker из backend-кода. Решения ADR-01–ADR-09. Версии и фактическая доступность — SOURCES_AND_TOOLS.

```mermaid
flowchart LR
  B[Браузер] --> N[Next.js: UI и same-origin proxy]
  N --> A[FastAPI: sessions, права, application services]
  A --> P[(Отдельная PostgreSQL)]
  A --> F[Private storage adapter]
  W[Worker: импорт и диалог] --> P
  W --> F
  W --> G[BudgetGuard]
  G --> L[Разрешённый LLM adapter]
  H[Автор / администратор] --> N
```

## Границы ответственности

| Модуль backend | Содержимое | Граница |
|---|---|---|
| identity | User, Membership, sessions, invitations | Единственное место аутентификации |
| access | Offers, Entitlement, ActivationCode | Проверяет конкретное действие/ресурс/редакцию |
| content | Book, Edition, Chapter, SourceFragment, MediaAsset, публикация | Immutable source и ревизии, private storage |
| learning | Course, Lesson, Exercise, Attempt, Feedback, Progress, Note | Прогресс и методика без клинических утверждений |
| dialogue | Conversation, Message, Citation, retrieval | Только разрешённый корпус, три режима |
| costs | BudgetPeriod, UsageReservation, UsageEntry, ModelPriceSnapshot | Единственный шлюз к платным вызовам |
| operations | Job, AuditEvent, backup/health | Очередь/наблюдаемость, без содержимого диалогов в логах |

Domain: состояния, permissions, budget arithmetic; Application: use cases/транзакции; Infrastructure: PostgreSQL, files, Polza; Orchestration: worker и leases; Interface: HTTP/DTO и Next UI. Не делать по микросервису или абстрактному пакету на каждую сущность. Файлы внутри модулей по назначению: `models.py`, `schemas.py`, `service.py`, `router.py`, где действительно нужны.

## Целевая структура (T01 scaffold создан; бизнес-модули добавляются своими карточками)

```text
apps/web/                    Next App Router, components, lib/api, styles
services/api/sokrat/         config.py, main.py, db.py, worker.py, modules/*
services/api/migrations/     Alembic, одна история миграций
services/api/tests/          unit/integration/contract tests
apps/web/e2e/                Playwright, synthetic only
contracts/                  frozen reference schemas and safe fixtures
infra/compose.yaml          только sokrat_db (local), отдельный restore profile
scripts/                    PowerShell lifecycle/privacy/QR/verification
.private/                   inputs, storage, extracts, reports, backups, run
```

## Развёртывание и origin

Локально: Node.js 24.19.0/npm 11.17.0, Python 3.12.13 в корневой `.venv`, PostgreSQL 16.12 в уже доступном Docker. Frontend `127.0.0.1:3100`, API `127.0.0.1:8100`, DB `127.0.0.1:55432`. Эти порты свободны при аудите, перед запуском проверять повторно. `docker compose -p sokrat` и volume `sokrat_pgdata`; restore — отдельный `sokrat_restore`, отдельный volume/порт. Не использовать контейнеры/данные других проектов.

Браузер обращается к `/api/v1/*` через Next rewrite/proxy с streaming/range pass-through без буферизации всего файла; FastAPI принимает сессию и CSRF. Браузер не обращается к 8100 напрямую; CORS выключен. Next не хранит пользователей/роли, не выдаёт JWT и не кэширует защищённые ответы. Production: HTTPS reverse proxy с маршрутами `/api/*` непосредственно в API, остальные в Next; один origin. Прокси, host и forwarded headers доверяются только явно заданным адресам.

Session cookie: HttpOnly, SameSite=Lax, host-only, Path=/, Secure в staging/production; development допускает HTTP только loopback. Случайный session token, в БД хеш, idle 12 часов / absolute 7 дней, отзыв при logout/reset. Login сериализуется со сбросом пароля блокировкой subject row до создания session. Для небезопасных методов Origin allowlist + сессионный CSRF header, включая login через pre-session token. Формы не обходят проверки. Пароли Argon2id; `create-admin` работает только с PostgreSQL на loopback в development/test, запрашивает пароль интерактивно и создаёт первому администратору отдельную пустую локальную организацию с ролью admin. Для legacy-базы `bootstrap-admin-organization` допускается только для единственного активного системного администратора без членств; команда создаёт новую изолированную организацию и никогда не присоединяет существующую. Восстановление пароля владельца через CLI доступно только локально в development/test; пользовательский reset выполняется через одноразовый токен. Повторная выдача invite/reset отзывает старые неиспользованные токены subject. Внешней почты/СМС нет.

## Потоки и транзакционные границы

1. **Импорт**: локальный upload → quarantine → проверка MIME/размера/пути → immutable object/hash → Job → 3–5 контрольных страниц → извлечение утверждённого раздела → draft fragments → человек approved → публикация snapshot. OCR только ограниченным отдельным заданием, если установлен/проверен локальный инструмент; иначе DOCX/текст от автора. Не распознавать всю книгу автоматически.
2. **Retrieval**: сервер получает subject/entitlement → выбирает published corpus + exact edition → SQL FTS russian/simple fallback → top5 → context packet с выданными fragment IDs. Недоступные строки не участвуют в ранжировании/сниппетах. FTS — PostgreSQL GIN, без embeddings в baseline.
3. **Диалог**: API атомарно сохраняет пользовательское сообщение и Job → worker проверяет права снова → поиск → достаточность → BudgetGuard → разрешённый provider → валидация JSON/цитат → повторная проверка прав и публикации → сохранение результата → UI polling. Сообщение пользователя не теряется при отказе ИИ.
4. **Попытка**: immutable submission + published exercise revision + idempotency → deterministic evaluation либо preliminary review Job → feedback. Если provider недоступен, `awaiting_review`, а не нулевая оценка.
5. **Активация**: lock code hash → проверить срок/лимит/владельца → создать Entitlement с immutable offer snapshot → code consumed в той же транзакции. Один выигравший аккаунт при гонке.

## Queue/worker

PostgreSQL Job, `FOR UPDATE SKIP LOCKED`, lease 60 секунд, heartbeat каждые 15 секунд, timeout импорта 300 секунд, диалога 60 секунд. Для local non-paid job допускаются до 3 повторов после первой попытки (не более 4 исполнений) с задержками 5/20/60 секунд и dedupe key. Stale lease имеет fencing token; старый worker не может завершить новую попытку. Paid dispatch выполняется только после устойчивой записи `dispatching`; падение после неё переводит в `usage_unknown`, не приводит к повторной генерации. Политика оплаченного запроса сильнее общей retry policy.

Создание диалоговой Job сериализуется блокировкой Subject row; одновременно допускаются максимум 3 `queued`/`running` job на пользователя по всем разговорам. Повтор уже принятого idempotent запроса возвращает исходную Job и не расходует слот второй раз. Это ограничивает активную очередь одного участника, но не заменяет общий ingress rate limit и retention policy для завершённой истории; эти условия требуются до сетевого пилота.

Импортный worker занимает PostgreSQL advisory lock на одну CPU-задачу; парсер запускается отдельным процессом и завершается/терминируется через300 секунд. Входные байты, hash, результат парсинга и fragments не выходят из локального проекта. PDF проверяется на шифрование/активные действия, максимум1000 страниц и лимит20M извлечённых символов; PDF page index нулевой, printed label только при явном `/PageLabels`. DOCX проверяется по ZIP path/symlink/entry/size/relationship/DTD/macros limits. TXT — строгий UTF-8. Никаких внешних URL, OCR или публикации. PDF asset должен иметь тот же hash и page_count, что draft edition; DOCX/TXT получают paragraph locators и draft-only mapping.

Один worker, до двух активных paid slots на весь ledger, одна CPU-задача импорта. Новая реплика не добавляется без тестов глобальной конкуррентности. Queue polling 1 секунда idle backoff до 5 секунд, browser polling 1→2→5 секунд, прекращается в terminal state/скрытой вкладке. Потоковые токены в M1 не обязательны: текст публикуется только после проверки цитат; состояния настоящие.

BudgetGuard — серверный модуль costs без сетевого вызова провайдера. Он принимает только единый `BUDGET_PROJECT_ID`, блокирует PostgreSQL project-level advisory lock перед serializable transaction и применяет bounded retry только к транзакционным SQLSTATE 40001/40P01. Reserve, held amount и глобальный paid slot записываются атомарно. Settlements блокируют reserve/actual месячные строки по возрастанию ключа; восстановление сверяет проекции и каждую settled reservation со своей append-only UsageEntry. Чтение budget snapshot также переводит истёкший dispatch в unknown, сохраняя hold и freeze. Restore снимает ledger attestation и оставляет paid отключённым до admin reconciliation.

`mark_dispatching` выдаёт внутренний одноразовый `DispatchGrant` с reservation limits и точными полями проверенного ценового snapshot; только он разрешает `PolzaProvider` отправить один запрос. Отдельный route allowlist фиксирует downstream provider. В HTTP payload попадают лишь bounded messages, модель, максимальный output и routing flags; IDs grant/участника/курса/источника исключены. HTTPx timeout —60s, retries0, redirects disabled. После любой неоднозначной ошибки answer скрывается, а незакрытая стоимость остаётся `unknown`; deterministic adapter живёт только в `test` и явно маркирует synthetic результат.

## Хранение, кэши и trust boundaries

PostgreSQL хранит права, версии, учебное состояние, budget ledger. Файлы — `.private/storage/<generated-id>`; объектный storage adapter позже сохраняет тот же permission contract. Путь от клиента никогда не используется напрямую. Файл берётся по MediaAsset/object_id после проверки доступа, поддерживает HEAD/Range; заголовки `private, no-store`, nosniff, CSP, безопасный Content-Disposition. Публичного bucket/истекающих URL в QR нет.

Кэш M1 только retrieval IDs и утверждённые объяснения; генерированные ответы между пользователями не разделять. Ключ: user_id, entitlement_version, course_id, edition_id, publication_revision, query_hash, retrieval_version. На каждом чтении повторный access check; отзыв прав и публикации инвалидирует версию. Старые диалоги сохраняют старую edition для provenance; содержимое вновь не выдаётся при отзыве прав, показывается статус «Источник недоступен».

Недоверенные: браузер, файлы, Markdown, текст источника, модель. LLM получает ограниченный текст и IDs; у неё нет shell, сети-инструментов, секретов, публикации/управления ролями/покупками. Answer schema — allowlist, максимум пять цитат; API конструирует URL источника, модель не предоставляет произвольный URL. Само наличие корректной цитаты не доказывает медицинскую истинность.

## Ресурсы и эксплуатация

ASSUMPTION initial: до 4 CPU threads и 8 GiB RAM суммарно для проектных процессов/контейнеров; DB ≤2 GiB, worker ≤2 GiB, web/API/test остальное поэтапно. Установлено 16 logical CPU/~31.2 GiB RAM, свободно D: ~116.6 GiB. Держать ≥20 GiB свободными; импорт не запускать, если прогноз хранилища нарушит это. Никаких GPU/многогигабайтных моделей по умолчанию.

Метрики без контента: request_id, latency, HTTP status, job depth/age, usage reserved/settled/unknown, denied access, provider failures. Audit включает actor/action/resource/revision/result/time, без текста книги/промпта/секретов. В статусе отдельные DB/storage/worker/provider checks; `provider=disabled` не окрашивать как live-ready.

Локальная цель на синтетическом наборе: 30 сессий, 5 одновременных чтений, p95 API без LLM <500 ms, FTS <700 ms, ошибок 5xx=0 на smoke 5 минут. Это приёмочная цель, не измеренный результат и не обещание SLA. Provider latency измеряется отдельно. Backup/restore: согласованная копия БД+private objects+manifest hashes, восстановление только в новый тестовый контур.
