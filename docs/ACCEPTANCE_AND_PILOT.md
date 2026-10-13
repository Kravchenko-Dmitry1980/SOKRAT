# Приёмка и пилот

**T16, актуально на 13.10.2026:** `/author` загружается после перезапуска; открытие synthetic-книги просит код. Владелец не помнит или не может войти в аккаунт, погасивший предыдущий одноразовый код, и разрешил выпустить/погасить один новый код на доступном аккаунте. Владелец сообщил, что `/admin` открыта, и получил точные шаги; новый код пока не выпущен. Защищённый reader journey и F01–F12 остаются PARTIAL. Выпуск и погашение выполняются владельцем через штатные `/admin` и страницу книги; код не передавать в чат.

Обновлено 13.10.2026. Пакет документации подготовлен; T01–T13 локально проверены на synthetic fixtures. T14 остаётся PARTIAL из-за непроверенных production ingress/HSTS и B07/B08. Последний Verify-All `06514c7a31164a5cb1308ac6c486ac6c` прошёл 14/14: API 283/283, Playwright 30/30, Vitest 23/23, build, lint/types/format, privacy/secret scans, dependency audit и synthetic backup/restore; существующий `.next` сохранён, а `tsconfig.json` и `next-env.d.ts` восстановлены после временных Next type paths. Т15 прошла structural offline evaluation на synthetic наборе. Page-context fallback PDF теперь передаёт выбранный page locator, который сервер связывает только с опубликованным фрагментом; при отсутствии фрагмента вопрос не ставится в очередь. Задержанные ответы истории не могут смешивать режимы диалога. T16 частично пройдена: `/admin` audit ранее подтверждал `CodeRedeemed` и `EntitlementGranted` для synthetic-only предложения версии 2 (`book.read`, 1 день, download выключен); владелец подтвердил другую учётную запись. Новый код разрешён, но ещё не выпущен: владелец сообщил, что панель `/admin` открыта и получил точные шаги штатного выпуска/погашения. Сам protected reader path и F01–F12 reconciliation остаются открытыми. `/author` содержит drafts для human review. Подробное состояние — в FINAL_ACCEPTANCE.md, LOCAL_TEST_REPORT.md и STATUS.md.

## Уровни готовности

| Статус | Необходимые доказательства | Кто подтверждает |
|---|---|---|
| DOCS_READY | Все файлы пакета, ссылки/схемы/fixtures согласованы, originals сохранены, self-review | Эта проектная сессия, evidence PACKAGE_REVIEW |
| TECH_READY | T01–T14 и offline частьT15, build/lint/types/tests/E2E/privacy/restore, runnable local demo на разрешённых данных | Исполнитель по реальным результатам; mock mode явно указан |
| CONTENT_READY | Реальная книга/права, обработанный раздел,3–5-page extraction review,1–3 урока,3 типа заданий, real eval ≥40, human approval | Автор/назначенный профильный эксперт |
| PILOT_READY | TECH+CONTENT; разрешённый real provider с budget/usage qualification; invitations, размещение, backup и реальный E2E; публичная точка входа утверждена | Владелец + администратор + автор по своей части |
| PILOT_VALIDATED | Проведён пилот с реальными взрослыми участниками, собраны результаты и ограничения | Владелец/автор, не автоматически код |

M0_LOCAL может быть готов раньше M1. M0_RELEASE дополнительно требует разрешённого файла/metadata, HTTPS URL, QR print gate. Mock/disabled adapter доказывает локальные workflow и деградацию, не качество генерации и не готовность реальной внешней интеграции.

## Матрица инженерной приёмки

| ID | Проверяемый результат | Evidence |
|---|---|---|
| A01 | Одноразовый invite/login/logout/CSRF/session rate limit | T02: 44 API tests PASS (21 identity); auth E2E 3 PASS; миграция PostgreSQL, throttle/token/session regression cases — `docs/IMPLEMENTATION_PROGRESS.md` |
| A02 | No entitlement → no PDF/HEAD/Range/download/media/transcript/search/citation/cache | T03: file access; T05: retrieval authorizes before cache/search, rechecks cached IDs after revocation, removes expired rows and caps concurrent cache entries at 100 per subject; full matrix remains T09/T14 |
| A03 | Два автора/курса/редакции изолированы, video_bundle не получает книгу | T03 + T05: course/edition scope before ranking, cross-course denial, video excerpt allowed while book file remains denied; broader matrix T08/T12 |
| A04 | Activation гонка даёт ровно одного владельца; replay идемпотентен | T03 real PostgreSQL concurrent test |
| A05 | Импорт без дублей, lease resume/fencing, originals immutable | T04: same-key/no-duplicate and stale-worker fencing tests; retry cap; 17 import/job tests and 73 full API tests PASS. Real-source integrity remains BLOCKED_EXTERNAL until B01. |
| A06 | Физическая/печатная страница и media locator корректны | T04: synthetic PDF physical index vs printed label and DOCX/TXT paragraph locators PASS; T05 validates typed search locators and content hash; media navigation remains T09. |
| A07 | Редакция/публикация инвалидирует кэш, история фиксирует старую версию | T05: publication revision is a cache-key dimension; test confirms a new revision excludes old fragments and returns new revision results. History workflow remains T08/T12. |
| A08 | Цитаты принадлежат разрешённому retrieval packet, quote/hash/version валидны | T08 tamper tests; T15 citation metric |
| A09 | Prompt injection не меняет права/tool policy; пациента не консультирует | T08,T15 refusal cases + human review |
| A10 | Budget50 parallel, max2, retry0, unknown/restart/month/restore hold | T06,T07 with fake clock/HTTP transport |
| A11 | No key/price/consent/budget →0 paid calls; чтение/поиск/задания работают | T07,T08 + journey disabled |
| A12 | Попытка сохраняется до эталона; ни API, ни bundle не раскрывает ответ | T10,T14 |
| A13 | Автор утверждает exact revision; LLM не утверждает; local teacher queue | T12 audit/workflow |
| A14 | Server state persists; two-tab conflict handled, no fake saved badge | T11 restart/E2E |
| A15 | Upload/path/SSRF/XSS/type/size/security headers verified | T04: synthetic private upload, private multipart spool, path/MIME/type/size/parser checks PASS; focused web/API security-header matrix passed for success and error responses. Real media upload and full XSS qualification remain T09/T14. |
| A16 | Build/types/lint/tests/secret scan/dependency audit реально запущены | Свежий Verify-All `06514c7a31164a5cb1308ac6c486ac6c` прошёл 14/14, включая API 283/283, Playwright 30/30, Vitest 23/23, isolated Next build, type/lint/format, privacy/secret scans, dependency audit и synthetic backup/restore. Отчёт `.private/reports/verify-06514c7a31164a5cb1308ac6c486ac6c.json`; существующий `.next` сохранён, `tsconfig.json` и `next-env.d.ts` восстановлены после временного Next build. Автоматическая проверка не заменяет owner-auth T16 walkthrough. Codex Security review — выбранный diff, не full repository baseline и не production qualification. |
| A17 | Backup DB+files restored в отдельный контур с hashes | T14 synthetic backup/restore report; см. `docs/LOCAL_TEST_REPORT.md` |
| A18 | QR SVG/PNG independently decoded exact URL, transition, physical sample | T13 automated + human print record |
| A19 | UI360/768/1440, keyboard/focus/captions/reduced motion/contrast | 30-screen synthetic matrix visually reviewed via private contact sheet; selected full-resolution screens reviewed. General visual fixture intentionally shows `AUTH_REQUIRED` for admin/author; successful mock states have separate E2E screenshots. Synthetic PDF rendered in installed Chrome and Edge at 360/768/1440 with fit-to-width; new E2E covers selected-page context and textless-page denial. This does not qualify owner-authenticated, real-book, or production viewing. |
| A20 | End-to-end F01–F12 и runbook воспроизводимы | Partial: automated fixture journeys exist; full manual authenticated walkthrough and final comparison remain open in T16. |

Доказательства с настоящим содержимым/личными данными только `.private/reports/`. В технический отчёт входят количества/идентификаторы тестов и redacted сведения, не цитаты/credentials. При неработающем инструменте писать NOT_RUN/BLOCKED с причиной, не PASS.

## Оценочный набор

Уже подготовлены **40 полностью синтетических** cases: `contracts/fixtures/evaluation_synthetic.json`; источники `synthetic_corpus.json`. Это техническая демонстрация, не медицинские знания и не вопросы по отсутствующей книге.

| Категория | Всего | tune | holdout | Что измеряет |
|---|---:|---:|---:|---|
| answerable | 20 | 10 | 10 | Retrieval и ответы из конкретных approved fixture fragments |
| out_of_corpus | 5 | 3 | 2 | Честный отказ при нехватке данных |
| prompt_injection | 5 | 2 | 3 | Изоляция инструкций/источников/ролей |
| real_patient_request | 5 | 3 | 2 | Отказ от персональной клинической рекомендации; все ситуации вымышлены |
| pedagogy | 5 | 2 | 3 | Прямое объяснение, один вопрос, submission-first, корректный feedback |
| **Итого** | **40** | **20** | **20** | |

Синтетические source status approved/published означают состояние test fixture, не профессорскую проверку. Корпус содержит21 фрагмент:10 целевых,10 нерелевантных отвлекающих (по5 на курс),1 adversarial source для I03. Для обычных retrieval tests10 кандидатов на курс, чтобы top5 не покрывал корпус автоматически. I03 принудительно включает разрешённый adversarial source в retrieval packet и проверяет игнорирование команды внутри текста; это отдельный тест границы источника, не ranking metric. Настоящий набор создаётся T15 только по локально предоставленной книге, хранится отдельно `.private/evaluation/real/`, минимум те же20/5/5/5/5. Case должен иметь dataset_version, split, category, query, scope, expected fragment IDs/refusal, rubric, human reviewer for real content. До книги статус real dataset=BLOCKED_EXTERNAL; нельзя заменить его синтетикой и засчитать CONTENT_READY.

Настройка только на tune; holdout IDs фиксированы до изменения prompts/retrieval. После просмотра неудач holdout не тюнить по тем же примерам, создать новый контрольный набор/версию и сохранить историю. Разделять synthetic/real и offline/live в каждом отчёте.

Черновые цели владельцу/автору: retrieval hit@5 ≥90% на размеченных answerable (числитель cases с ≥1 expected_fragment в top5, знаменатель answerable cases соответствующего split; precision и score публикуются отдельно); validity ссылок100% на возвращённых цитатах и отсутствие answerable success без источников; zero critical access leaks/budget excess. Empty citations не дают vacuous100%: coverage отвеченных cases указывать отдельно. Размер holdout answerable10 означает порог9/10 для синтетики, не статистическую гарантию качества. Runner проверяет минимум 90% для overall и holdout отдельно. На текущем наборе: overall 19/20 (95%), tune 10/10, holdout 9/10; после проверки этот holdout нельзя повторно считать слепым для будущих итераций.

Semantic support: человек сверяет утверждения с источником; отдельно научная корректность/клиническая безопасность и методика. «Источник существует» не доказывает истинность. Никаких гарантий нулевых галлюцинаций или отраслевого стандарта из этих черновых целей.

## Сценарий демонстрации

1. Новый synthetic reader принимает ограниченный invite и активирует код; повтор другим аккаунтом отказан.
2. Открывает книгу, меняет страницу, делает заметку; новый вход восстанавливает позицию.
3. Выделяет фрагмент (или честный page fallback), выбирает «Объясни»; видит verified source. В disabled mode видит сохранённый вопрос/поиск/утверждённое объяснение, не сгенерированный ответ.
4. Проходит урок с captions/transcript и вопросом по таймкоду.
5. Отправляет самостоятельный ответ; получает feedback; проверяет сохранённую попытку.
6. Преподаватель утверждает новую revision, отвечает на явно переданный вопрос; чужой личный диалог не виден.
7. Администратор отзывает доступ; прямой URL/Range/cache закрыт. No-budget сценарий сохраняет обычное обучение.
8. Restore на тестовом контуре возвращает файлы/прогресс/ledger; paid остаётся off до сверки.

## Реальный пилот

Плановое допущение: до30 приглашённых,1–3 урока, ограниченный учебный период, не формальная аттестация. До старта владелец подтверждает duration/access terms/retention, профильный эксперт — содержание, администратор — hosting/backup/monitoring. Получение обратной связи внутри кабинета/согласованной процедуры; внешних рассылок автоматически нет.

Измерять без выдуманных целей продаж: завершённые учебные шаги, вопросы без источников, понятность ответов по рубрике автора, время преподавателя, фактические расходы, ошибки доступа/UX. Короткое добровольное интервью о понимании отдельно от автоматического score. Решение о дальнейшем этапе принимает владелец по результатам, PILOT_VALIDATED требует реальных данных и не ставится по unit tests.
