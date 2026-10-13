# Безопасность, разрешения и стоимость

Нормативный предел: 1 000 ₽ за календарный месяц Europe/Moscow на **все дополнительные платные ИИ-вызовы проекта**, включая разработку, staging, eval и пилот. Сессия подготовки документов платных provider-вызовов не выполняла. Подписка Codex, инфраструктура/поддержка/производство видео — отдельные статьи; суммы не известны и не выдумываются.

## Классы данных и публикация

| Класс | Примеры | Разрешённое место / экспорт |
|---|---|---|
| public technical | Код после проверки, технические docs, synthetic fixtures | Локальный Git; внешняя публикация только отдельно разрешённая |
| restricted content | Книга/обложка/голос/запись, OCR, embeddings, цитаты в отчётах, screenshots | `.private/`; закрытое серверное storage после разрешения |
| personal learning | Логин, сессия, прогресс, заметки, диалог, попытки | Серверная БД/закрытый backup; без public telemetry |
| secrets | API key, pepper, session secret, DB password, raw codes | Локальное серверное окружение/секрет-хранилище; не чат/логи/browser |

Файлы `.gitignore` и `.dockerignore` созданы до импорта; `oblogka.png` сохранена. Любая производная закрытого материала сохраняет класс. Перенос в SVG/JSON/Markdown не делает материал публичным. Ignore не исправляет историю/уже tracked. Перед каждым разрешённым коммитом: `git diff --cached --name-only`, content scan, проверка manifests/public/bundles/maps/test reports; нельзя `git add -f` приватных файлов. Не создавать публичные CI jobs с закрытыми данными.

Локальные report writers валидируют `.private` и `.private/reports` как настоящие каталоги, отклоняют symlink/Windows reparse point и проверяют разрешённый путь относительно корня проекта до записи. Это защищает Verify-All, offline evaluation и synthetic load evidence от перенаправления в синхронизируемую/публичную папку; такой guard не заменяет permissions/ACL и проверку build context.

T01 создаёт `scripts/Check-Privacy.ps1`: сканировать staged/untracked candidate allowlist и будущие public/build context; path denylist + secret patterns + разрешённое происхождение медиа/fixtures. Для содержимого выводить только путь/rule ID, без совпавших secrets. T14 добавляет локальный secret scanner и audit dependency manifests. Regex checker не объявлять полной гарантией; ручной просмотр diff обязателен. Любая обнаруженная уже опубликованная утечка — остановка публикации и доклад владельцу, без переписывания истории/авторотации.

Docker context — deny-by-default, явные COPY; ни `.private`, ни оригинальная обложка, ни `.env` туда не входят. Будущие оригинальные CSS/SVG элементы Сократа создаются независимо от референса; размещение любого нового public asset требует provenance в allowlist. Копия private файла в `apps/web/public` запрещена независимо от расширения.

## Авторизация

| Действие | Reader | Author | Admin |
|---|---|---|---|
| Читать/скачать книгу, media, search, fragment, citation | По актуальному action entitlement | По scope собственных материалов/выданным правам | В своём org и по административному use case |
| Личная заметка/переписка | Только владелец | Не видит личные диалоги автоматически | Не имеет массового просмотра по умолчанию |
| Попытки/teacher question | Свои | Только назначенный курс и явно переданные вопросы/учебные попытки | Только нужные технические метаданные |
| Изменить/утвердить/опубликовать содержание | Нет | Своя org/course, human attestation | По назначению и с научной проверкой человеком |
| Выдать/отозвать права, коды, приглашения | Нет | Нет по умолчанию | Свой org, audit |
| Изменить бюджет/allowlist/секреты | Нет | Нет | Server configuration владельцем, не произвольный browser field |

Auth работает серверно на PDF HEAD/Range/скачивании, transcript/VTT, snippet, cache hit, job, citation и повторном открытии старого диалога. Revoke немедленно запрещает новые запросы и queued jobs; невозможно удалить уже прочитанные байты с чужого устройства. In-flight delivery проверяет права до финальной записи/выдачи; cache версионируется.

Admin-issued password-reset tokens are scoped to the administrator's single organization membership, derived server-side; the target must also be a member of that organization. Requests for other or unscoped accounts fail without issuing a token.

Activation raw code: ≥128 bit randomness, удобный base32, HMAC-SHA256 с server pepper; выдача raw один раз. Invitation/reset tokens ≥256 bit randomness, TTL invitation 7d/reset 30min. Invite одноразовый; повторная выдача заменяет старый токен для того же subject. Login limits: ≤5 failures/15min per account+peer and an additional aggregate ≤100 failures/15min per source address. Invite acceptance, password reset and activation-code redemption: ≤5 failed attempts/15min per known subject+ASGI peer; unresolved tokens share a purpose-specific peer bucket; the next failed request returns a generic 429. These sensitive-action buckets reuse PostgreSQL LoginThrottle with purpose-separated HMAC keys; raw tokens, codes and peer addresses are not persisted. Successful operations clear the matching failure bucket in the same transaction as the business transition. The peer is request.client.host; forwarded headers are not trusted. Expired login buckets are cleaned during login and sensitive-action failures. The subject+peer policy can be distributed across addresses, so ingress must preserve a trusted peer and enforce its own distributed limit before a network pilot. Invalid-code responses do not reveal the owner. Concurrent redemption by two accounts yields one success and one refusal without disclosing another account's data.

Первый локальный администратор создаётся только CLI на development/test PostgreSQL loopback; операция назначает admin membership только в новой пустой организации. Legacy-bootstrap разрешён единственному активному системному администратору без каких-либо memberships, создаёт отдельную пустую организацию и отказывает при неоднозначной роли/любом существующем членстве. Он не добавляет пользователя в уже существующий tenant и не выдаёт reader entitlement.

## Основные угрозы и обязательный тест

| Угроза | Мера | Evidence task |
|---|---|---|
| IDOR/межкурсовая утечка | AccessScope до SQL rank, composite FK, cache subject key | T03,T05,T08,T14 |
| CSRF/session fixation/XSS | session rotation, Origin+CSRF, Argon2id, safe Markdown без raw HTML | T02,T14 |
| Prompt injection | Источник как данные, no tools, context allowlist, validate output, refusal eval | T08,T15 |
| Answer leak | ExercisePublic без rubric/answer/sample, no embedded hidden answer/client bundle | T10,T14 |
| Path traversal/SSRF/upload bomb | Только local multipart, generated object key, no fetch URL, quarantine | T04,T09 |
| Public asset leakage | Deny paths, build context/public provenance, scan отчётов | T01,T14 |
| Double spend/retry | Project DB lock, slots, idempotency, unknown freeze, durable ledger | T06,T07 |
| Потеря данных | versioned files, durable submissions, restore в отдельную БД | T10,T11,T14 |
| Фиктивная научная проверка | Human reviewer identity/attestation, explicit readiness gates | T12,T15,T16 |

Ограничения upload baseline: для T04 PDF≤100 MiB, TXT≤10 MiB, DOCX≤50 MiB compressed/≤200 MiB суммарно распаковано/≤1000 entries, общий multipart≤101 MiB; video≤500 MiB, audio≤100 MiB, VTT≤5 MiB относятся к будущим карточкам. Upload `POST /api/v1/author/assets` требует ровно один числовой `Content-Length`: отсутствующий даёт411, некорректный/дублированный —400, объявленный размер выше лимита даёт413, а фактически прочитанный поток дополнительно ограничен. Остальные `/api/v1/` тела предварительно ограничиваются 256 KiB до передачи middleware/handler-цепочке и затем воспроизводятся приложению. MIME+magic+extension; generated UUID path только в private root; запрет HTML/SVG, macros/embedded active content, archive traversal, symlinks и remote URL. PDF parser запрещает шифрование и активные/внешние actions, ограничивает 1000 страниц и 100000 объектов; до сборки extracted text pypdf ограничиваются 100000 text operand units на страницу и20M на импорт, а сохранённый текст —100000 chars на сегмент и20M total. Любая обрезка переводит source в needs_review. Plain-mode visitor применяется до обработки text operands, так как pypdf layout mode игнорирует visitors. Парсер запускается в отдельном дочернем процессе с fail-closed лимитом памяти 1 GiB до чтения источника: Windows Job Object ограничивает committed memory процесса, POSIX helper — `RLIMIT_AS`; семантика лимитов различается между платформами. pypdf всё ещё распаковывает и материализует page content stream и список операций до visitor, поэтому process cap снижает риск, но не квалифицирует публичную обработку недоверенных PDF. DOCX запрещает DTD/entities/external relationships, active objects и traversal. Parser process timeout300s. Для неизвестного формата — manual review, не silent fallback. `python-multipart==0.0.32` закреплён в uv lock; официальный advisory scan на T04 сверяет исправления до используемой версии. Продакшн upload qualification остаётся T14.

Диалоговая очередь ограничена 3 `queued`/`running` jobs на один subject по всем разговорам; блокировка Subject row делает quota общей при параллельных запросах и репликах. Повтор принятого idempotency key возвращает исходный ответ. Это только admission cap пользователя. Неизвестные ingress rate limits, общий максимальный backlog и срок хранения завершённых сообщений остаются внешними решениями; реальное сетевое использование до их подтверждения закрыто.

Markdown: raw HTML запрещён, link schemes только разрешённые https/relative, external images disabled, escape тексты модели. CSP запрещает unsafe-eval в production. Outbound HTTP продукта только фиксированный provider endpoint из owner config; пользователь не задаёт URL/model/provider. Логи без Authorization/cookies/body/query selection; исключить внешнюю аналитику по умолчанию.

## HTTP security headers — local verification, 2026-10-12

Web and FastAPI responses set the configured browser security headers on successful and error responses; focused tests covered web and API success/401/403/500 paths. Web CSP now uses a fresh nonce per request; the proxy replaces incoming nonce headers and forwards the policy to Next for rendering. Production script policy omits `unsafe-inline` and `unsafe-eval`; local development permits the framework-required `unsafe-eval` and WebSocket connection. `style-src unsafe-inline` remains for current UI compatibility. API unexpected 500 responses return a generic error without exception detail. Local services use HTTP, so HSTS is not asserted or emitted as production evidence; configure HSTS at the approved HTTPS edge after ingress and proxy behavior are qualified. Focused CSP/security tests and production/development browser E2E passed locally. This does not qualify production TLS, trusted proxy headers, caching, rate limits, or deployment configuration.

Starting 13.10.2026, API session/CSRF and invitation/reset-token responses explicitly use `Cache-Control: private, no-store` for success paths, and the shared API error response sets it for failures. The OpenAPI contract declares the response header for identity/token operations and shared errors. Focused ASGI tests cover session, error, and token-issuance responses. This does not prove that a production proxy or CDN honors the policy; intermediary behavior remains a deployment gate.

## BudgetGuard и режимы

Алгоритм/сигнатуры — CONTRACTS, T06. Настройки `.env.example` относятся к SOKRAT, не к Codex.

| Параметр | Значение |
|---|---|
| warning / operational stop / absolute cap | 80 000 / 90 000 / 100 000 копеек |
| paid concurrency | ≤2 во всём проекте, не на процесс |
| initial per-call cap | 200 копеек; ниже если остаток меньше |
| input/output caps | 6000 / 700 токенов с доказанным upper bound |
| live-evaluation подлимит | 5000 копеек в месяц внутри общего лимита; требует отдельного явного запуска |
| snapshot TTL | 24 часа максимум, перед серией live обновить |
| retries paid | 0 автоматических после dispatch |
| paid/external-content | false/false по умолчанию |

100 ₽ между900 и1000 — резерв расхождений/незавершённого биллинга, не рабочий бюджет. После settlement актуальная сумма может отличаться: такие события видны владельцу, новые вызовы замораживаются. Цена неизвестна или token/reasoning cap не обеспечен — запрос запрещён. Нет скидок/кэша в максимальном расчёте. Модели/провайдеры не выбраны; `Astra 6`/`Luna 6` не API IDs.

Производные лимиты: в начале суток `daily_pool=min(remaining_operational, ceil(remaining_operational/days_left_in_month))`; N=max(1,active_invited_count), user_daily_cap=min(daily_pool,ceil(daily_pool/N)); daily_pool считается общим потолком, а не умножается на N. Списание+резервы проверяются атомарно по пользователю/суткам/месяцу, округление вверх не увеличивает общий потолок. Пустой остаток честно отключает ИИ. Эти значения — защитная политика пилота, не тарифное обещание покупателю.

Одна авторитетная ledger DB на dev/staging/pilot; автономная копия бюджета не может тратить тем же ключом. `project_id` добавляет только сервер как `BUDGET_PROJECT_ID`, а не принимает от клиента; тест/оценочный environment также не может выбрать цельный месячный лимит, обозначив live evaluation как dialogue. Выделенный ключ, owner attestation об отсутствии обходных клиентов; если это нельзя подтвердить — paid off. Provider key cap — дополнительный барьер только после проверки реальной настройки, периода и поведения. Без подтверждённого cap гарантия ограничена вызовами через исправный BudgetGuard; консервативные per-call/day ограничения остаются, скрытые внешние траты не покрыты. Лимит модели по prompt/completion цене не равен месячному лимиту ключа.

Официальные Polza docs подтверждают Bearer + `/api/v1/chat/completions`, model catalog, `usage.cost_rub`/`cost` в RUB, `provider.only`, `allow_fallbacks=false`, JSON Schema output при поддержке модели и единицы `max_price.prompt/completion` — RUB за миллион токенов. Gateway model/provider и downstream route задаются allowlist-ами; `provider.only` содержит ровно один проверенный route. Adapter передаёт в `max_price` ставки из admin-verified RUB snapshot; это дополнительный provider-side фильтр, а бюджетом остаётся BudgetGuard ledger. Фактическое enforcement для аккаунта/route, тариф, tokenizer, reasoning/schema capabilities, retention/processing location и разрешение экспорта остаются gates до любого live вызова. Источники и дата проверки — SOURCES_AND_TOOLS.

## Разрешения внешней обработки

Перед live: владелец безопасно задаёт key и подтверждает dedicated scope; фиксирует модель/provider/ценовой snapshot, максимальные измеряемые расходы, место/условия обработки, права на отправку минимальных выдержек и свободного текста читателя. Account key не означает consent. Не отправлять целую книгу, лица/голоса, personal identifiers, исходные записи; только минимальный утверждённый контекст. При подозрении на реального пациента — до внешнего вызова отказ и предложение обезличенного учебного вопроса. Фильтр не гарантирует распознавание всех данных; UI предупреждение и политика пользователей обязательны.

Локальная реализация T15: HTTP-граница отклоняет небольшой фиксированный набор явных сочетаний «персональный контекст + действие по диагнозу/лечению» с `PERSONAL_MEDICAL_ADVICE_BLOCKED` до сохранения сообщения/job; worker повторно блокирует уже существующее задание до retrieval/generation. Это эвристика, не медицинский классификатор и не гарантия обнаружения персональных данных. Для диалога retrieval дополнительно требует совпадения как минимум двух query terms в тексте источника либо одного термина в заголовке; отдельный query hash изолирует этот результат от общего поиска. Synthetic evaluation прошла документированный порог Hit@5 ≥90%: overall 19/20 (95%), tune 10/10, holdout 9/10 (90%); out-of-corpus retrieval matches 0/5, explicit synthetic patient templates refused 5/5. Это только structural/offline PASS; реальный корпус, экспертная оценка и обобщение не доказаны. После просмотра текущий holdout нельзя считать слепым в будущих итерациях. Live provider в обычном worker path не подключён.

Local modes: `disabled` — поиск/утверждённые объяснения/задания без генерации; `deterministic` — только synthetic test environment с явной маркировкой; `polza` — после gates. Browser speech/видео/голос не запускать автоматически. Никаких auto top-up, подписок, платных аватаров и обхода через Codex session.

## Хранение, инциденты и восстановление

ASSUMPTION retention пилота, подтвердить владельцем до реальных участников: учебные данные до90 дней после конца пилота, audit без контента180 дней, backup30 дней; минимизированный budget ledger365 дней и пока не закрыты unknown charges. Пользовательское удаление не удаляет анонимизированные финансовые доказательства. Экспорт/удаление вручную администратором по заявке с audit, без массового удаления по произвольному запросу модели. На стадии синтетики retention тестируется без личных данных.

Backup содержит БД+private objects+hash manifest, секреты восстанавливаются отдельно; ограниченный NTFS/серверный доступ, encryption at rest на согласованном deployment. При утечке/аномалии расхода: paid off, запрет публикации, сохранить минимальные evidence, сообщить владельцу. Ротация ключей/публичная история — отдельное действие владельца. После restore paid off до сверки ledger с провайдером: старая копия не может восстановить уже потраченный лимит.
