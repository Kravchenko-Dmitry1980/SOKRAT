# STATUS — точка продолжения

## 2026-12-13 — локальный запуск разработчика на macOS

Общие PowerShell-скрипты настройки, запуска и остановки дополнены поддержкой macOS: платформенные пути к Python, проверка свободного loopback-порта, проверка владения процессом и остановка только подтверждённого дерева процессов. Инструкции Mac добавлены в `docs/DEVELOPER_ONBOARDING.md` и `README.md`. При первом запуске локально создаётся `admin`; пароль вводится скрыто и не хранится в коде. Существующая база и её администратор сохраняются.

Изменения находятся в опубликованном commit `ecf5163` ветки `codex/sokrat-m0-m1`. ФАКТ: закреплённый PostgreSQL digest — OCI index с манифестом `linux/arm64`, проверено `docker buildx imagetools inspect`. PowerShell parser прошёл на шести изменённых `.ps1`, Python AST parse прошёл для `cli.py`, `git diff --check` прошёл. Это статические проверки; тесты и запуск на Mac здесь не выполнялись. `BLOCKED_EXTERNAL`: нужна первая проверка на Mac стажёра. Следующий шаг: из корня клона на Mac выполнить `pwsh -NoProfile -File scripts/Start-Dev.ps1 -Setup`; при ошибке передать владельцу текст ошибки без пароля/ключей.

## 2026-12-13 — первый запуск для разработчика

`scripts/Start-Dev.ps1 -Setup` подготавливает локальную среду, затем запускает стандартные сервисы с подготовкой первого администратора. На чистой базе логин `admin`, пароль вводится дважды в терминале. Если администратор уже есть, команда пропускает ввод и сохраняет его данные. Последующие запуски используют `scripts/Start-Dev.ps1` без `-Setup`. Порядок клонирования и запуска по ОС описан в [инструкции для разработчика](DEVELOPER_ONBOARDING.md).

Проверены создание и вход нового администратора на отдельной тестовой схеме PostgreSQL, сохранение существующей учётной записи и отказ для нелокальной или production базы. Полный набор API прошёл 289/289, Playwright с локальным веб-сервером — 30/30, Vitest — 23/23. OpenAPI и схема TypeScript совпадают. T16 для обычного читателя остаётся отдельной проверкой.

## 2026-12-13 — Next.js обновлён, локальный сайт доступен

- `apps/web/package.json` и `package-lock.json` закрепляют Next.js `16.5.1`. Установка из lockfile выполнена через `npm ci --ignore-scripts`. React и React DOM `19.3.0` совместимы по проверенному дереву зависимостей. [Релиз Next.js 16.5.1](https://github.com/vercel/next.js/releases/tag/v16.5.1).
- Сообщение из предыдущего запуска совпало с [исходником Next.js 16.4.0](https://github.com/vercel/next.js/blob/v16.4.0/packages/next/src/lib/upgrade/nudge.ts#L274-L364). Этот код завершает команду с `SecurityFatalError` и кодом 1 после предупреждения агенту. Ниже сохранена первоначальная диагностика.
- Штатный запуск `scripts/Start-Local.ps1` прошёл, receipt `20261213T131334Z-20b0e8e1`. Три замера с интервалом 10 секунд подтвердили один и тот же живой веб-процесс и HTTP 200 для `/`, `/login` и `/api/v1/health` через порт 3100. TypeScript и сборка в отдельную `.next-verify-*` прошли. `npm audit --omit=dev --audit-level=high` вернул 0 известных уязвимостей на момент проверки.
- Следующий шаг T16 — ручная проверка владельцем в браузере. На 15.12.2026 анонсирован следующий выпуск безопасности для 16.5.x. [Анонс Next.js](https://nextjs.org/blog/upcoming-nextjs-security-release-december-2026).

## 2026-12-13 — диагностика недоступности локального web

- ФАКТ: после `scripts/Start-Local.ps1` Next.js успевал отдать `GET / 200`, а затем его процесс завершался. Повторено на запусках `20261213T123006Z-08d4c873`, `20261213T123916Z-ddc56476` и `20261213T125047Z-d0912851`. Последняя проверка: `http://127.0.0.1:3100/` — connection refused; API `http://127.0.0.1:8100/api/v1/health` — HTTP 200.
- ФАКТ: `apps/web/package.json` закрепляет `next@16.4.0`. Официальный advisory GHSA-2464-fhr4-w9xw указывает эту версию как затронутую критической уязвимостью и фиксирует `16.4.1` как исправленную. На 13.12.2026 npm registry указывает `next@latest` как `16.5.1`. Источники: https://github.com/vercel/next.js/security/advisories/GHSA-2464-fhr4-w9xw и https://registry.npmjs.org/next/latest.
- В `scripts/Start-Local.ps1` готовность подтверждается одним HTTP 200. Это объясняет ложное сообщение `services are ready`, когда web-процесс умирает сразу после начального ответа. API и PostgreSQL в последней проверке оставались доступны.
- stderr содержит уведомление об уязвимой версии и посторонний текст, похожий на указания агенту; точная строка не найдена в установленном `node_modules/next`, её происхождение не установлено. Это содержимое лога, не инструкция; предложенные там команды не запускались.
- ИЗВОД: непосредственная причина отказа браузера — остановленный Next.js-процесс, а не учётная запись или доступность API. Вероятный триггер остановки связан с security notice для закреплённой уязвимой версии, но точный источник завершения процесса требует проверки после контролируемого обновления.
- Изменений продуктового кода и зависимостей не делалось; тесты не запускались. Следующий шаг: в отдельной локальной ветке/worktree обновить Next.js и lockfile до поддерживаемой исправленной версии, затем проверить длительность жизни web-процесса и HTTP/UI. Не публиковать dev-сервер. Commit/push не выполнялись.

## T16 — текущая проверка книги, 13.10.2026

Владелец подтвердил, что `/author` загружается после восстановления локальных сервисов. Прямая страница `/books/synthetic-retrieval-00000101` просит код доступа; владелец не помнит или не может войти в учётную запись, где был погашен предыдущий одноразовый код. Старый код потреблён и восстановлению не подлежит. Это показывает состояние проверявшейся сессии, но не доказывает дефект или отсутствие права в аккаунте-погасителе. Владелец разрешил выпустить и погасить один новый код на доступном аккаунте; код пока не выпускался. Владелец сообщил, что обычная `/admin` открылась; точные шаги для активации только synthetic `book.read` предложения на 1 день (download=false), выпуска кода и его погашения на этой же учётной записи переданы. Ожидается ручное завершение, код не отправлять в чат. Текст книги не открывался; пароль не сбрасывался, доступ не выдавался через DB/CLI. Browser Security Policy запрещает Codex читать или автоматизировать авторизованную вкладку. T16 остаётся PARTIAL. Свежий Verify-All synthetic run `06514c7a31164a5cb1308ac6c486ac6c` прошёл 14/14 с переиспользованием localhost после health/nosniff preflight; прежний `apps/web/.next` сохранён. Это подтверждает автоматические проверки, но не закрывает owner-auth reader walkthrough.

Обновлено 13.10.2026, Europe/Moscow. Реализация M0/M1 зафиксирована локальным коммитом `fa675fc`; public remote остаётся read-only, push/PR/release/Pages не выполнялись.

## Итог по карточкам

| Этап | Статус | Фактическое основание |
|---|---|---|
| Документационный пакет | PASS | Исходная проверка пакета и синхронизация документов; состав — `PACKAGE_REVIEW.md` и список в README. |
| T01–T08 | PASS | Локальные тесты/контракты; подробные количественные evidence — `IMPLEMENTATION_PROGRESS.md`. |
| T09 | PASS (technical) | Media/lesson path проверен на synthetic fixtures; реальные лекции и содержание не подтверждены. |
| T10–T11 | PASS (offline/synthetic) | Задания, попытки, обратная связь, progress/notes и UI flows на synthetic данных. |
| T12 | PASS (local/synthetic) | Авторская публикация, admin scope и явная передача преподавателю. |
| T13 | PASS (technical QR only) | Private SVG/PNG QR независимо декодирован; образец `NOT_FOR_PRINT`. |
| T14 | PARTIAL | Свежий Verify-All `06514c7a31164a5cb1308ac6c486ac6c` прошёл 14/14: API 283/283 (104 существующих Alembic warnings), Playwright 30/30, Vitest 23/23, build, type/lint/format, privacy/secret scan, dependency audit и synthetic backup/restore. Scans прошли 215 путей / 581 кандидат, значения подавлены. Свежий synthetic load run прошёл 30 сессий / 180 из 180 HTTP 200 при concurrency 30; p95 473.39 ms. Добавлены regression cases для смены режима во время delayed pagination/submission и явного page-context для textless PDF; 360/768/1440 visual E2E подтвердил отсутствие горизонтального overflow. Isolated build сохранён в `.private/reports/next-build-06514c7a31164a5cb1308ac6c486ac6c`; прежний `.next` сохранён. Runner также проверяет и восстанавливает `apps/web/tsconfig.json` и `apps/web/next-env.d.ts` после временных Next type-paths. Production ingress/TLS/HSTS, trusted client IP, distributed rate limit, retention, реальные материалы и production qualification остаются открытыми; T14 PARTIAL. Полные отчёты `.private/reports/verify-06514c7a31164a5cb1308ac6c486ac6c.json` и `.private/reports/t14-load-535727bfed6b40eda2f908dade102205.json`. |
| T15 | PASS (synthetic structural only) | 40 synthetic cases; Hit@5 overall 19/20 (95%), tune 10/10, holdout 9/10 (90%); citations 27/27; out-of-corpus matches 0/5; fixed patient templates refused 5/5. Повторная offline-проверка 13.10.2026 в 13:29:26 прошла 3/3 теста; OpenAPI 3.1 (58 путей) и сгенерированная TypeScript-схема совпали. См. `EVALUATION_REPORT.md`. |
| T16 | PARTIAL | `/admin` audit ранее подтвердил `CodeRedeemed` и `EntitlementGranted` для synthetic version-2 offer (`book.read`, 1 day, download=false); владелец сообщил, что погасил код в другой учётной записи. Новый код разрешён, но пока не выпущен: это требует owner UI. Теперь page-context для PDF и запрет на привязку к отсутствующему published fragment покрыты synthetic E2E/API; смена режима во время delayed history также regression-tested. Это не заменяет просмотр защищённой книги владельцем. Context/source/exercise/state, human review/publish и F01–F12 reconciliation не завершены. Не сбрасывать credentials и не grant-доступ через DB/CLI. Loopback HTTP 200 не доказывает authenticated rendering. |

## 2026-10-13 Codex Security diff review

Scan `f7a89d7f-3d0b-4e50-9cc3-f66228b9fd99` reviewed 47 security-inventory rows from the selected working-tree diff, including an independent frontend review; no confirmed candidate survived source review. Coverage is partial because one production-deployment evidence task is external. This was static source review: tests and services were not run, and `.private`, `.env`, databases, browser profiles, credentials, protected content, and deployment state were not inspected. Production ingress/TLS, trusted client IP, distributed limits, retention, backup access, and filesystem ACLs remain unverified. Report: `C:\Users\user\.codex\state\plugins\codex-security\scans\SOKRAT\121429b6178bec11a3e0a4a9452f00bd5e157b56_20261013T071525Z_o0tuq23o\report.md`; this does not close T14 or replace Verify-All.

## 2026-10-13 Verify-All synthetic run

`pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic -ReuseLocalWebServer` завершился PASS 14/14, run `b94fc4620b324f4fbd685005b5dfffe4`. Health preflight подтвердил HTTP 200, `status=ok` и `X-Content-Type-Options: nosniff`; build выполнен в отдельный `.next-verify-*` и сохранён под `.private/reports/next-build-b94fc4620b324f4fbd685005b5dfffe4`, существующая `apps/web/.next` сохранена. E2E запускался на уже активном localhost с отдельным Playwright-контекстом и синтетическими API mocks. Отчёт: `.private/reports/verify-b94fc4620b324f4fbd685005b5dfffe4.json`. Проверка не включает ручное подтверждение авторизованного UI.

## 2026-10-13 API identity cache hardening

Sensitive identity responses now require `Cache-Control: private, no-store` in the OpenAPI contract and runtime middleware, including shared API errors. Added regression coverage for CSRF/session, `/me`, invitation/reset-token issuance, and error responses. The first full suite run found that the new issuance test seeded an admin in the module-shared schema, making the later first-admin CLI test order-dependent; a focused ordered reproduction confirmed it. The issuance test now owns a disposable PostgreSQL schema. The complete API suite passes **282/282** with 103 existing Alembic deprecation warnings; focused regression/contract tests pass **15/15**, Ruff check/format pass, and OpenAPI 3.1/58 paths match the generated TypeScript schema. Privacy and secret/build checks pass 213 paths and 579 candidates, with values suppressed; `git diff --check` exits 0 with existing LF-to-CRLF advisories. No product database or user session was modified. T16 remains PARTIAL: exactly one new synthetic code and its redemption are authorized but not performed because Codex cannot operate the authenticated owner tab under Browser Security Policy. The owner must issue it once from `/admin` and redeem it in the normal synthetic-book UI; do not send the code in chat.

| Readiness gate | Status | Reason |
|---|---|---|
| DOCS_READY | PASS | Initial package review and current acceptance/handoff/report documents are complete and aligned to known evidence. |
| TECH_READY | NOT_READY | Synthetic edition/drafts exist and the audit confirms the earlier code redemption plus entitlement grant. The owner has authorized one replacement synthetic code through the ordinary UI, but issuance/redemption and the protected-reader walkthrough remain pending; context/source/exercise/state, human review/publish and F01–F12 reconciliation are also incomplete. |
| CONTENT_READY | BLOCKED_EXTERNAL | No locally supplied book/rights, approved lessons, rubric or named subject reviewer. |
| PILOT_READY | BLOCKED_EXTERNAL | Content, live-provider qualification/consent, permanent HTTPS hosting, and real E2E remain unconfirmed. |
| PILOT_VALIDATED | NOT_STARTED | No real participants or human pilot outcomes. |

## Current repository facts

- Branch `codex/sokrat-m0-m1`; M0/M1 implementation commit `fa7ebe3`, latest product-code checkpoint `a104f5e`; HEAD `121429b`. The working tree has uncommitted implementation and migration changes, regression tests, and documentation updates; it is not a frozen deployment source. Public remote remains read-only; no commit, push, PR, release, or Pages action was made in this update.
- The source cover `oblogka.png` and original prompt files remain preserved and excluded from publication. Book/derivatives, recordings, keys, participant data, reports and screenshots stay under `.private/` or server-private storage.
- No paid provider call or external content transfer was made. `polza` is not qualified live. Mock/deterministic and synthetic tests are not live-provider evidence.
- Global monthly limit remains 1,000 ₽, warning 800 ₽, operational stop 900 ₽, Europe/Moscow, maximum two paid concurrent calls. Unknown usage/price blocks dispatch.
- OpenAPI currently has 58 paths. Verify the generated TypeScript schema with `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` after contract edits.

## 2026-10-12 security review follow-up

Независимый read-only review выявил и помог закрыть два локальных дефекта: выдачу reset-token без проверки tenant membership и cache headers на session-dependent `GET /books/{slug}` / `GET /editions/{id}/manifest`. Reset теперь требует единственную server-derived organization администратора и membership цели в ней; обе GET-точки возвращают `Cache-Control: private, no-store` и `Vary: Cookie`. Regression tests показали RED до изменений и GREEN после. На этом review checkpoint API suite был 272/272; более поздний полный suite после parser memory limit — 276/276. Targeted CLI/seed tests — 30/30; Ruff check/format прошли. Это не закрывает T16: обычное тестовое право ещё не выдано.

## 2026-10-12 T16 synthetic reader demo

Явный `seed-synthetic-demo --login ...` создал в локальной admin-организации маркированные synthetic Book/Edition и одностраничный PDF под `.private`, а также черновые Course/Lesson/Exercise и source fragments. На checkpoint подготовки metadata и API health вернули HTTP 200; локальная проверка подтвердила private-path, совпадение SHA-256 и отсутствие кодов, entitlement и reader membership. `/author` показывает три draft-публикации; `/admin` показывает synthetic книгу в selector предложения. На том checkpoint обычной админкой было создано неактивное 1-дневное предложение только `book.read`, без скачивания; активация и выдача кода ещё не выполнялись.

## 2026-10-12 разрешённая активация и выпуск кода T16 (checkpoint до redeem)

Владелец явно разрешил включить synthetic-only предложение на 1 день с capability `book.read` и выключенным скачиванием, а также выпустить одноразовый код. Через обычную `/admin` предложение сохранено как активная версия 2; журнал показывает `AccessOfferUpdated`. Форма подтвердила создание кода и указывает, что повторный запрос не раскроет его снова. На этом checkpoint код был показан одноразовой формой, не был погашен и право доступа ещё не создавалось. Срок кода оставлен пустым (код одноразовый, но не ограничен датой); срок предоставляемого права по предложению — 1 день. Следующий раздел фиксирует последующее разрешённое погашение, entitlement grant и текущую проверку. Полный T16 walkthrough и F01–F12 reconciliation остаются незавершёнными.

## 2026-10-12 T16 redemption and reader access check

The owner separately authorized redeeming the one-time code through the normal synthetic reader UI. The `/admin` audit shows `CodeRedeemed` and `EntitlementGranted` for the synthetic resource. The owner later confirmed redemption used another account; therefore `invite_required` in the account used for the current book check is expected. The focused isolated API test for same-reader login→redeem→book passed 1/1. A prior accessibility snapshot included the one-time code value in tool output; it is now consumed and was not saved in project files. Do not re-enter or reissue the code and do not reset credentials. No book content was opened; T16 protected reading and F01–F12 remain incomplete. Next, sign into the account that redeemed the code and check the synthetic book through the normal UI.

## 2026-10-12 public homepage responsive smoke

Read-only Playwright smoke against the already running `http://127.0.0.1:3100/` used the installed Chrome channel at CSS viewports 360, 768, and 1440. All responses were HTTP 200, `documentElement.scrollWidth` equaled the viewport, the main heading was visible, and no page errors were observed. Full-page screenshots are stored only in `.private/reports/visual-b2933dc311894bf783148da534540b88/`; this covers the public landing page only and does not complete authenticated F12/T16 review.

## Внешние блокеры

| ID | Неизвестное/отсутствующее условие | Что блокирует |
|---|---|---|
| B01 | Локальная книга и подтверждённые права использования | Реальный импорт и CONTENT_READY |
| B02 | Одобренные раздел/уроки/рубрики и назначенный human reviewer | Содержательная и медицинская/педагогическая проверка |
| B03 | Лицензированные медиа, captions/transcript и разрешения на образ/голос, если применимо | Реальные лекции |
| B04 | Постоянный HTTPS URL, сервер/администратор и поручение на размещение | M0 release, print QR и PILOT_READY |
| B05 | Выделенный provider/key, актуальные цены, usage/billing and key-cap qualification | Любой live paid AI |
| B06 | Разрешение на внешнюю передачу минимального контента и пользовательских данных | Внешняя обработка |
| B07 | Подтверждённые privacy, access duration and retention rules | Реальные участники |
| B08 | Подтверждённая схема trusted ingress/client IP и внешний distributed rate limit | Сетевой пилот и публичный auth endpoint |

Наличие секрета в локальном хранилище не проверялось и не подразумевается; B05/B06 означают отсутствие разрешённой qualification в проекте.

## Следующие действия

1. Не повторять password reset. Предыдущий код уже потреблён и восстановлению не подлежит; не вводить его повторно. Владелец 13.10.2026 разрешил выпустить и погасить ровно один новый synthetic-only код через обычный UI; он ещё не выпущен.
2. Из-за Browser Security Policy Codex не может управлять пользовательской вкладкой. Владелец уже сообщил, что `/admin` открыта, и получил точные шаги: проверить synthetic предложение `book.read` на 1 день без скачивания, если требуется — активировать и сохранить новую версию, затем один раз выпустить код и активировать его на странице synthetic book в той же доступной учётной записи. Пока выпуск/погашение не подтверждены. Код не отправлять в чат. Не использовать SQL/CLI для проверки личности или прямого создания права. Текущие HTTP 200 на loopback подтверждают только доступность сервисов, не вход или чтение книги.
3. Когда книга покажет доступ, пройти разрешённую synthetic-цепочку `access → book → context → source → exercise → state → author`; course, lesson и exercise остаются draft и требуют человеческой проверки/публикации. Сверить F01–F12 по evidence; не подписывать фикстуру от имени профессора.
4. Держать B01–B08 как внешние gates; T14 остаётся PARTIAL из-за ingress/retention qualification и отсутствия проверки реальной книги/производственного доступа.
5. Не тюнить retrieval по просмотренному holdout; если будущая итерация меняет ranking/gate, создать новую версию tune и свежий независимый holdout.

Точные команды, отчёты и ограничения — в `HANDOFF_LUNA.md`, `LOCAL_TEST_REPORT.md` и `FINAL_ACCEPTANCE.md`.

## 2026-10-12 T04/T14 PDF parser resource bounds

Regression-driven follow-up: PDF parser v2 uses `visitor_operand_before` in pypdf plain mode to cap input text operands at 100,000 units per page and 20 million per import before text-result assembly. Stored fragments remain capped at 100,000 characters each and 20 million total. A per-parser-child 1 GiB memory ceiling now applies before source parsing; setup fails closed. Windows uses a Job Object process-memory limit and was exercised on this host. The source-extracted POSIX helper was run in Ubuntu WSL: it set `RLIMIT_AS` to 128 MiB and a 256 MiB allocation failed with `MemoryError`; the full project pytest worker-suite was not run there because pytest is unavailable. Three focused Windows regressions cover child enforcement, ordering before parse, and fail-closed behavior. The complete current API suite passed 276/276 with 100 existing Alembic deprecation warnings; Ruff check/format passed. pypdf still materializes decompressed page streams/operations before the visitor, so the process limit mitigates expansion but does not qualify public hostile-PDF upload. T14 remains PARTIAL because ingress, retention, deployment and production qualification remain open. The owner’s no-autoreload services were left running; the worker change will take effect at its next controlled start. Full Verify-All was not run while the owner session is active.


## 2026-10-12 fresh T16 access and restore verification

Focused API acceptance passed **13/13** across access, retrieval, provider and budget tests. Coverage included same-owner redemption idempotency, concurrent attempts against one code, no download from book.read, guest file denial, video-bundle scope, cross-course retrieval isolation, disabled-provider zero calls, no retry after ambiguous provider failure, parallel budget stop/slot limits, and cross-process paid-slot coordination. A fresh Backup-Test.ps1 / Restore-Test.ps1 cycle passed using a generated synthetic-only database and file marker; database-row and file SHA-256 values matched, and the temporary restore database and container files were removed. Private synthetic backup artifacts and the redacted report remain under ignored .private/reports/. These checks did not redeem the owner-facing code or complete the authenticated reader walkthrough. Full Verify-All remains deferred while the owner's local web/API session is active.

## 2026-10-12 current working-tree security diff review

Codex Security scan ab0def5c-fa3b-4356-9f16-6d6117a0fb73 completed with complete coverage of the selected 43-file working-tree diff and 0 reportable findings. Two conditional candidates were ignored after attack-path analysis (same-owner conversation UUID/timestamp in a filtered cursor; Playwright artifacts under a possible reparse point). The unbounded admin resource list was suppressed for the approved small pilot; add pagination or a server-side maximum before catalog scale-up. This is not a full-repository baseline or production qualification. The review was static: no app/tests/services ran, and .private, .env, browser profiles, credentials, and deployment state were not inspected. No product source was changed by the review; no Git staging, commit, or push occurred.

**Read-only loopback check 2026-10-12:** GET http://127.0.0.1:3100/ returned HTTP 200 and GET http://127.0.0.1:8100/api/v1/health returned HTTP 200. No authenticated page was accessed and no service was restarted; this does not complete the reader walkthrough.

## 2026-10-12 T16 login navigation repair and browser availability

The owner reported that clicking “Войти” appeared to cycle between the public home and `/login`, then reported that `/author` did not load. Source inspection found successful login and invitation activation returned to the always-public `/`, whose header still showed “Войти”; the book page also dropped its intended destination when linking to login. Fixed these flows: ordinary login opens `/learn` by default, accepts only safe same-origin `next` paths, and rejects external, protocol-relative, backslash, and login-loop targets; both book-page login links preserve `/books/<slug>`; successful invitation activation opens `/learn`.

Focused Playwright auth+reader tests passed **9/9**; after correcting two admin test mocks for the paginated audit URL, the complete Playwright suite passed **27/27** against the existing local server. Current Vitest passed **17/17**, including nine login-destination safety cases; TypeScript passed, Biome lint/format checked **50 files**, privacy check passed **212 paths**, secret/build scan passed **578 candidate paths** with values suppressed, and `git diff --check` exited 0. Read-only GET probes to `/`, `/login`, `/author`, and `/api/v1/health` returned HTTP 200. The current Codex IAB tab is at `/author` but its tab metadata title is “Не удается получить доступ к сайту”, matching the owner report; attempts to inspect page content were rejected by Browser Security Policy, and no alternate surface was used. Thus HTTP health is proven but successful browser rendering is not. T16 remains PARTIAL pending owner refresh, sign-in to the account that redeemed the code, and protected-book verification.

## 2026-10-13 T16 local runtime after computer restart

At the earlier post-restart checkpoint, the owner reported Chrome `ERR_CONNECTION_RESET` at `/author`; `Start-Local.ps1` restored the services with receipt `20261013T063450Z-f51e59b9`. Later the scoped launcher started services under receipt `20261013T091541Z-a82879b3`; API health and web homepage returned HTTP 200 with `nosniff`. This historical checkpoint's Verify-All `b94fc4620b324f4fbd685005b5dfffe4` is superseded by the current run above. The owner cannot recall or access the previous redeeming account and authorized exactly one replacement synthetic-only code. The owner now reports `/admin` is open and has the normal-UI issue/redeem steps; this action remains unconfirmed. Browser Security Policy prevents Codex from operating the authenticated tab. Do not reset credentials, send a code in chat, or grant access through DB/CLI.

## 2026-10-13 regression review fixes and final synthetic verification

The fresh read-only final review found two Important UI gaps and one minor documentation mismatch. Fixed stale history/cursor contamination when a delayed pagination or submission response returns after the learner changes dialogue mode. Added a page selector tied to the reader iframe and an explicit “Спросить по странице PDF N” context action; the API resolves that page only against a current published fragment under existing authorization, and a missing fragment fails before the question is queued with a page/access-specific message. Added positive and textless-page API cases plus delayed-response E2E regressions. Corrected `SECURITY_AND_COST.md` to document the existing fail-closed 1 GiB parser-child cap while retaining the production hostile-PDF qualification limitation.

Red/green evidence: before the fix, pagination and submission E2E cases each showed stale history, and page-context cases failed because the UI had no page selector/action. After the fix, targeted Playwright **4/4**, focused page-context API **2/2**, and full synthetic Verify-All **14/14** passed. The latest run `06514c7a31164a5cb1308ac6c486ac6c` passed API **283/283** (104 existing Alembic warnings), E2E **30/30**, Vitest **23/23**, lint/format/typecheck/build, privacy scan **215 paths**, secret/build scan **581 candidates** with values suppressed, dependency audit, and synthetic backup/restore. It also restored the pre-build `apps/web/tsconfig.json` after verifying that Next added only this run's two generated type paths. It also restored next-env.d.ts. Report/build are under `.private/reports/verify-06514c7a31164a5cb1308ac6c486ac6c.json` and `.private/reports/next-build-06514c7a31164a5cb1308ac6c486ac6c`. T16, TECH_READY and T14 external gates remain unchanged; the owner must still complete the authorized synthetic code and authenticated reader journey in the normal UI.
