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

Activation raw code: ≥128 bit randomness, удобный base32, HMAC-SHA256 с server pepper; выдача raw один раз. Invitation/reset tokens ≥256 bit randomness, TTL invitation7d/reset30min. Invite одноразовый; повторная выдача заменяет старый токен для того же subject. Перебор: login ≤5 неуспешных/15min на account+IP и дополнительный aggregate лимит ≤100 неуспешных/15min на source address; code/recovery ≤5/15min user+IP; shared PostgreSQL limiter, не память процесса. Просроченные login buckets очищаются при login. Лимит account+IP по принятому контракту можно распределить между адресами; до любого сетевого пилота ingress должен сохранять доверенный адрес клиента и иметь собственный предел на распределённый поток. Точный ingress policy остаётся внешним условием. Ответ code invalid не раскрывает владельца. Активация одного кода двумя аккаунтами: один успех, второй отказ без чужих данных.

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

Ограничения upload baseline: для T04 PDF≤100 MiB, TXT≤10 MiB, DOCX≤50 MiB compressed/≤200 MiB суммарно распаковано/≤1000 entries, общий multipart≤101 MiB; video≤500 MiB, audio≤100 MiB, VTT≤5 MiB относятся к будущим карточкам. MIME+magic+extension; generated UUID path только в private root; запрет HTML/SVG, macros/embedded active content, archive traversal, symlinks и remote URL. PDF parser запрещает шифрование и активные/внешние actions, ограничивает 1000 страниц, 100000 объектов и20M извлечённых символов; text на странице≤100000 chars. DOCX запрещает DTD/entities/external relationships, active objects и traversal. Parser process timeout300s. Для неизвестного формата — manual review, не silent fallback. `python-multipart==0.0.32` закреплён в uv lock; официальный advisory scan на T04 сверяет исправления до используемой версии. Продакшн upload qualification остаётся T14.

Markdown: raw HTML запрещён, link schemes только разрешённые https/relative, external images disabled, escape тексты модели. CSP запрещает unsafe-eval в production. Outbound HTTP продукта только фиксированный provider endpoint из owner config; пользователь не задаёт URL/model/provider. Логи без Authorization/cookies/body/query selection; исключить внешнюю аналитику по умолчанию.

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

Local modes: `disabled` — поиск/утверждённые объяснения/задания без генерации; `deterministic` — только synthetic test environment с явной маркировкой; `polza` — после gates. Browser speech/видео/голос не запускать автоматически. Никаких auto top-up, подписок, платных аватаров и обхода через Codex session.

## Хранение, инциденты и восстановление

ASSUMPTION retention пилота, подтвердить владельцем до реальных участников: учебные данные до90 дней после конца пилота, audit без контента180 дней, backup30 дней; минимизированный budget ledger365 дней и пока не закрыты unknown charges. Пользовательское удаление не удаляет анонимизированные финансовые доказательства. Экспорт/удаление вручную администратором по заявке с audit, без массового удаления по произвольному запросу модели. На стадии синтетики retention тестируется без личных данных.

Backup содержит БД+private objects+hash manifest, секреты восстанавливаются отдельно; ограниченный NTFS/серверный доступ, encryption at rest на согласованном deployment. При утечке/аномалии расхода: paid off, запрет публикации, сохранить минимальные evidence, сообщить владельцу. Ротация ключей/публичная история — отдельное действие владельца. После restore paid off до сверки ledger с провайдером: старая копия не может восстановить уже потраченный лимит.
