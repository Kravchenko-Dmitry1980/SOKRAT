# СОКРАТ M0+M1 — Implementation Plan

> Для исполнителя: выполнять карточки последовательно с TDD. Один исполнитель; дополнительные агенты только для независимого review. Владелец одобрил реализацию M0+M1 по `prompts/02_LUNA6_EXECUTION_PROMPT.md` 09.10.2026.

**Goal:** локальная работающая M0+M1 с защищённой книгой, проверяемым учебным диалогом в достижимом режиме и передачей для пилота.

**Architecture:** Next UI, единый FastAPI authority, PostgreSQL truth/FTS/queue, private files. Provider за BudgetGuard; база/worker принадлежат только SOKRAT.

**Tech Stack:** pins и аудит в SOURCES_AND_TOOLS, Python3.12.13/Node24, PostgreSQL16.12 baseline.

**Spec:** CONCEPT_AND_SCOPE; CONTRACTS + `contracts/openapi.yaml`; SECURITY_AND_COST; DESIGN_SYSTEM; ACCEPTANCE_AND_PILOT.

## Актуальный checkpoint реализации — 13.10.2026

Последний плановый read-only review выявил два Important UI дефекта: поздняя pagination/submission могла смешать историю и cursor разных режимов, а читалка не давала явно привязать вопрос к выбранной странице PDF. Оба исправлены. Номер страницы теперь выбирается в React-controlled поле, задающем позицию iframe; отдельное действие формирует page locator, который API разрешает только к опубликованному фрагменту с действующими правами. Отсутствующий опубликованный текст отклоняет submission до очереди и показывает честный отказ. Добавлен parser memory-cap факт в `SECURITY_AND_COST.md`; внешняя production qualification по PDF остаётся открытой.

До исправлений delayed-pagination/submission E2E воспроизводили старую историю; после — targeted Playwright 4/4 и page-context API 2/2 PASS. Последний `Verify-All.ps1 -Mode Synthetic -ReuseLocalWebServer` прошёл 14/14, run `06514c7a31164a5cb1308ac6c486ac6c`: API 283/283 (104 Alembic warnings), Playwright 30/30, Vitest 23/23, lint/format/typecheck/build, privacy 215 paths, secret/build 581 candidates, dependency audit и synthetic backup/restore. Runner проверил и восстановил точные prebuild-байты `tsconfig.json` и `next-env.d.ts` после временных Next type paths. Полный отчёт и isolated build находятся под `.private/reports/`. Не поднимать readiness gates по этим synthetic тестам: внешний T14 и owner-auth T16 остаются открытыми.

Следующий незакрытый шаг — owner UI T16: в доступной админской сессии выпустить разрешённый одноразовый synthetic-only код и погасить на доступном reader аккаунте через страницу книги, не передавая код в чат. Codex не управляет авторизованной вкладкой. После ручного входа выполнить цепочку `access → book → page context → published source → exercise → state → author`; если аккаунт или `/admin` недоступны, зафиксировать точный экран и продолжать только независимые локальные задачи. Не использовать DB/CLI grant/reset и не создавать invite без отдельного решения владельца.

## Global Constraints

- Только этот workspace; Windows-first и macOS для локальной разработки через PowerShell 7/UTF-8; Linux не квалифицирован. Использовать `127.0.0.1`, ресурсы `sokrat*`; сохранять оригиналы и изменения владельца. Для новых машин выполнять OS-specific шаги из `docs/DEVELOPER_ONBOARDING.md`.
- Paid/external content false; 1000 ₽ cap /900 stop /800 warning; Europe/Moscow; max2 paid; unknown hold; не обходить key scope.
- No automatic push/PR/releases/Pages/images, no clinical real-patient inputs, no face/voice reuse, no external messages, no real payment/SMS.
- Все команды ниже **будущие на момент начала соответствующей карточки**; создающий задачу script/test указан здесь. Не объявлять missing command passed.
- Все команды PowerShell из корня проекта. Корневая `.venv`; Python tests через `uv run --project services/api`; T01 настраивает `UV_PROJECT_ENVIRONMENT` на корневую `.venv` в scripts, для прямых команд использовать `--directory services/api` только если сохранена та же среда. Канонический вариант ниже: `& .\.venv\Scripts\python.exe -m pytest services/api/tests/...`.

## Review Focus

1. Revoke прав во время queued/in-flight ответа не выдаёт cached citation — T03/T08/T14.
2. Crash сразу после отправки/на смене месяца не освобождает деньги и не повторяет paid request — T06/T07.
3. Video-only bundle цитирует разрешённую выдержку, не открывает PDF — T03/T05/T08.
4. Teach-back answer не попадает в pre-submit API, HTML, source maps или search corpus — T10/T14.
5. PDF без text layer и длинный русский текст на360px дают честный работающий fallback — T04/T14.

## Общий цикл каждой карточки

- [ ] Прочитать только входные контракты; отметить IN_PROGRESS в STATUS. Проверить зависимости и scope.
- [ ] Для новых бизнес-инвариантов написать названные тесты, запустить и зафиксировать ожидаемый FAIL именно по отсутствующему поведению (не случайный import error). Для bootstrap сначала минимальный harness; red-green на первой feature.
- [ ] Реализовать указанный вертикальный результат. Выполнить точную проверку карточки, исправить вызванные изменениям ошибки и повторить affected suite.
- [ ] Записать evidence: команда, exit code, counts, файлы, limitation. После privacy review допустим локальный commit только в уже одобренной реализации. Обновить STATUS/HANDOFF и продолжить.

DoD каждой карточки = её наблюдаемый результат + все названные тесты PASS + нет нарушения общих ограничений. Один red-green цикл не заменяет final интеграцию.

## T01 — воспроизводимая среда и полный контракт

**Depends:** документы/одобрение владельца. **Goal:** запуск минимального UI/API/своей тестовой БД с безопасными defaults.

**Files:** `package.json`, `package-lock.json`, `apps/web/package.json`, `apps/web/tsconfig.json`, `apps/web/next.config.ts`, `apps/web/app/{layout,page,globals.css}`, `apps/web/src/design-tokens.{css,ts}`, `apps/web/lib/api/schema.ts`, `apps/web/tools/{next,playwright}.mjs`, `apps/web/e2e/shell.spec.ts`; `services/api/pyproject.toml`, `services/api/uv.lock`, `services/api/sokrat/{__init__,config,main,db}.py`, `services/api/alembic.ini`, `services/api/migrations/env.py`; `infra/compose.yaml`; `scripts/{Bootstrap,Start-Local,Stop-Local,Check-Privacy,Export-OpenApi}.ps1`; `contracts/openapi.yaml`; `services/api/tests/{conftest,test_config,test_contract,test_database,test_health,test_privacy}.py`.

**Interfaces:** consumes `.env.example`, HTTP map; produces validated Settings, `GET /api/v1/health`, full OpenAPI, generated `apps/web/lib/api/schema.ts`. All planned endpoint DTOs typed now, handlers реализуются по карточкам и до этого не имитируют успех.

**Test:** `test_defaults_keep_paid_and_external_work_disabled` asserts disabled flags/cap ordering; `test_production_rejects_missing_database_and_secrets`; `test_public_exercise_contract_never_exposes_rubric_or_answer`; smoke DB health; `Check-Privacy` rejects a private sentinel path without printing its value.

**Steps:** [x] review registry pins/licenses/install scripts and lock resolver; [x] create project scripts/isolated env without global changes; [x] migrate empty local DB; [x] schema validation+smoke. npm scripts define `lint`=Biome check, `format:check`=Biome formatter check, `typecheck`=tsc --noEmit, `build`=Next build, `test`=Vitest, `e2e`=Playwright with a project-local browser cache; no `next lint` or implicit browser download.

**Verify:** `pwsh -NoProfile -File scripts/Bootstrap.ps1 -Mode Synthetic`; `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q`; `npm run lint`; `npm run format:check`; `npm run typecheck`; `npm test`; `npm run build`; `npm run e2e` (after `npm --prefix apps/web run e2e:install` only when the project-local Chromium cache is missing); `npm audit --audit-level=high`; `& .\.venv\Scripts\python.exe -m pip_audit --progress-spinner off`; `pwsh -NoProfile -File scripts/Check-Privacy.ps1`.

**Expected/DoD:** all listed local checks exit0; secrets required only for the corresponding production/paid mode; synthetic defaults have no external AI; exact lockfiles and license/audit limitations recorded. The project itself has no assigned license; dependency reports may identify the local `sokrat-api` package as `UNKNOWN`, which must not be presented as an external package license. Bootstrap creates random local secrets without output and never overwrites an existing `.env`. Start/Stop track only this project's verified process trees and database volume. Dependency incompatibility: minimal version adjustment+ADR; missing Docker blocks DB tests honestly, no SQLite substitute for concurrency evidence.

## T02 — приглашение, вход, сессия

**Depends:** T01. **Files:** `services/api/sokrat/modules/identity/{models,schemas,service,router}.py`, `services/api/sokrat/cli.py`, `services/api/migrations/versions/20261009_0002_identity.py` (preserve the existing `20261009_0001_empty.py` baseline), `apps/web/app/{login,activate}/page.tsx`, `services/api/tests/test_identity.py`, `apps/web/e2e/auth.spec.ts`.

**Interfaces:** consumes Settings/DB; produces Subject/session, pre-session CSRF, login/logout/invite/reset endpoints from CONTRACTS; `create-admin` accepts only loopback PostgreSQL in development/test, prompts the password locally and creates an isolated empty owner organization. `bootstrap-admin-organization --login <login>` migrates only a sole active unscoped first admin; it refuses existing memberships or multiple admins and never joins a pre-existing organization.

**Test:** wrong-password generic error; invite replay fails; session rotates; logout invalidates; expired reset fails; cross-origin POST and missing CSRF denied; five failures trigger shared rate limit; author cannot grant own admin role.

**Steps:** [x] red role/session/CSRF and auth-boundary tests; [x] implement single backend auth + same-origin proxy; [x] verify login/activation E2E keyboard and 360/768/1440 layouts; [x] review and harden token/session/throttle lifecycle; [x] privacy/security review.

**Verify:** `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_identity.py -q`; `npm --prefix apps/web run e2e -- e2e/auth.spec.ts`; full API regression, Ruff, Biome, TypeScript and Next build are required before PASS.

**Expected/DoD:** 401/403/429 as contract, no secret in UI/storage/log, default password отсутствует, two sessions/restart persistent; 5 failures per login+IP and aggregate 100 per peer address in 15 minutes; stale throttle rows are removed; login/reset serialize on subject; newest one-time token supersedes earlier tokens; staging/production cookies carry Secure. Trusted ingress addressing and distributed limits remain an administrator gate before network pilot.

## T03 — права, активация и M0 читалка

**Depends:** T02. **Files:** `services/api/sokrat/modules/access/{models,schemas,service,router}.py`, `services/api/sokrat/modules/content/{models,schemas,router,storage}.py`, `services/api/migrations/versions/20261009_0003_access_content.py` (next revision after the existing dated identity migration), `apps/web/app/books/[slug]/page.tsx`, `apps/web/app/read/[editionId]/page.tsx`, `services/api/tests/test_access.py`, `apps/web/e2e/reader.spec.ts`.

**Interfaces:** produces `authorize`, `redeem_code`, Offer snapshots, Entitlement actions, protected manifest/file/download. Synthetic PDF created locally by fixture setup from synthetic text, stored `.private`, never copied to public.

**Test:** 20 concurrent attempts to activate one code by two users → exactly one owner, same-owner retry same grant; video_bundle denied PDF/download but allowed separate course corpus; revoke forbids HEAD/Range/cached request; guest gets no file bytes. Unknown ID and foreign ID both404.

**Steps:** [x] mark T03 in progress and red DB race/permissions; [x] implement access checks before file I/O and viewer; [x] reader E2E; [x] inspect response caching.

**Verify:** `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_access.py -q`; `npm run e2e --workspace @sokrat/web -- e2e/reader.spec.ts`; responsive screenshots and no horizontal overflow at 360/768/1440px.

**Expected/DoD:** M0_LOCAL book path works, download capability independent, protected range media path contract reusable. Настоящая книга не требуется этому техническому тесту.

## T04 — импорт, редакции и review качества

**Depends:** T03. **Files:** `services/api/sokrat/modules/content/{importer,service,schemas,router,storage,uploads,upload_limits,models}.py`, `services/api/sokrat/modules/operations/{models,jobs,schemas,router}.py`, `services/api/{main,worker}.py`, `services/api/migrations/versions/20261009_0004_imports.py`, `services/api/tests/{test_import,test_jobs,test_contract}.py`, `contracts/openapi.yaml`, generated `apps/web/lib/api/schema.ts`, and T04 evidence/contract documents.

**Interfaces:** `POST /author/imports` accepts `asset_id`, `resource_kind`, `resource_id` plus `Idempotency-Key` header. For T04 `resource_kind=book` targets an existing unpublished edition; `import_source(subject, asset_id, edition_id, key)` creates a JobView, Locator, immutable source/hash/parser_version, draft fragments and quality report; worker uses lease/fencing. Other resource kinds fail closed until their cards implement them.

**Test:** same import key/hash/parser→same result/no duplicate; crash resume exactly once; stale worker cannot finalize; PDF physical index and printed label distinct; poor extraction not approved; DOCX ZIP traversal/bomb rejected; fake MIME/oversize/path traversal denied. Up to three non-paid retries after the first attempt are bounded to delays 5/20/60 seconds.

**Steps:** [x] red importer/job tests; [x] implement PDF via pypdf, DOCX/TXT only bounded supported parsing; [x] sample up to 5 extractable segments without guessed formula/table text; [x] report `ocr_required`/review state and never claim OCR was performed.

**Verify:** `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_import.py services/api/tests/test_jobs.py -q`; full API regression `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q`; `& .\.venv\Scripts\python.exe -m ruff check services/api`; `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check`; `pwsh -NoProfile -File scripts/Check-Privacy.ps1`; `& .\.venv\Scripts\python.exe -m pip_audit --progress-spinner off`; `npm run typecheck --workspace @sokrat/web`.

**Expected/DoD:** source/hash/parser records and imported fragments are draft-only, with no update/publication route; new source imports create a new version; job completion is fenced and idempotent; private upload and parser limits are enforced; no automatic publication. Real-book quality review remains `BLOCKED_EXTERNAL` until an approved file exists; synthetic extraction is functional.

## T05 — реальный FTS и корректные источники

**Depends:** T04. **Files:** `services/api/sokrat/modules/dialogue/{models,retrieval,schemas,seed}.py`, `services/api/sokrat/modules/content/{integrity,models,router,schemas,service}.py`, `services/api/sokrat/modules/access/service.py`, `services/api/migrations/versions/20261009_0005_search.py`, `services/api/tests/{test_retrieval,test_access}.py`, `services/api/sokrat/{cli,main,worker}.py`, `contracts/fixtures/synthetic_corpus.json`.

**Interfaces:** `retrieve`→RetrievalPacket, search/fragment endpoints; two-course fixtures from `contracts/fixtures/synthetic_corpus.json`.

**Test:** allowed scope filter before ts_rank; draft/archived/other-edition not searchable; second author forbidden; same query cache subject isolation; video permitted excerpt not full PDF; top5 expected fragments; publication revision invalidates cache; expired cache rows are removed; concurrent unique queries keep each subject at or below 100 cache entries.

**Steps:** [x] red scope/search assertions; [x] PostgreSQL Russian + simple indexed text search; [x] validate locator/content hash; [x] measure retrieval baseline on frozen cases; [x] add loopback-only synthetic corpus seed command; [x] remove expired cache rows and enforce a transaction-serialized 100-entry subject cap.

**Verify:** `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_retrieval.py -q`; full API regression; Ruff check/format; OpenAPI contract check; privacy-path check; `git diff --check`.

**Expected/DoD:** actual SQL FTS, no mock search/no claim hybrid; ID-only cache has expired-row cleanup and a concurrency-safe cap of 100 entries per subject. Frozen synthetic answerable baseline is reported separately from test pass; it is not evidence of real-book quality.

## T06 — BudgetGuard с гонками и восстановлением

**Depends:** T01. Выполнять здесь в последовательности, без пересоздания T01. **Files:** `services/api/sokrat/config.py`, `services/api/sokrat/modules/costs/{models,schemas,service}.py`, `services/api/migrations/versions/20261009_0006_costs.py`, `services/api/tests/test_budget.py`.

**Interfaces:** reserve/settle/mark_unknown/release_unsent, project global lock, period/slots/snapshot; exact algorithm CONTRACTS.

**Test:** at spent89900/hold0, reserve100 allowed and next1 denied; 50 parallel reservations never exceed90000 nor slots2; independent processes share the global two-slot cap; warn at80000; actual settlement idempotent; unknown never releases on timeout/restart/month; month crossing freezes until verified attribution; actual>reserve emergency freeze; no snapshot/key/consent→no dispatch; daily/user/eval5000 checks and eval-purpose binding; fixed server ledger identity; row-by-row settlement reconciliation; expired-dispatch recovery from both worker and snapshot; restore stale ledger starts paid-off.

**Steps:** [x] red arithmetic/business invariant tests; [x] implement PostgreSQL project lock + serializable operations with bounded DB retry (not provider retry); [x] test threads, independent processes and fake clock against isolated PostgreSQL; [x] crash recovery.

**Verify:** `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_budget.py -q`; full regression `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q`; `& .\.venv\Scripts\python.exe -m ruff check services/api`; `& .\.venv\Scripts\python.exe -m ruff format --check services/api`; `pwsh -NoProfile -File scripts/Check-Privacy.ps1`.

**Expected/DoD:** all invariant tests PASS against isolated PostgreSQL, no float, no actual paid API. SQLite/mocks alone не доказательство race safety.

## T07 — AI adapter и честные отказы

**Depends:** T06. **Files:** `services/api/sokrat/modules/dialogue/{provider,polza,deterministic}.py`, `services/api/tests/test_provider.py`, `docs/PROVIDER_QUALIFICATION.md` (новый evidence template в этой карточке).

**Interfaces:** GenerationRequest/Result, VerifiedUsage, disabled/deterministic/polza; price/capability snapshot; HTTP client default retries0, timeout60s.

**Test:** fake HTTP transport asserts Bearer handling/model+gateway+route allowlists/only/fallback=false/max output and `max_price` equal to the grant's exact RUB-per-million rates; grant and capability must match the exact price snapshot; unqualified reasoning fails before network; invalid JSON→unavailable without paid repair; missing/duplicate/conflicting usage→unknown; 429/timeout after dispatch no retry; full book/user identifiers absent payload; disabled and paid-off modes make zero network calls; arbitrary provider URL rejected.

**Steps:** [x] fake transport red tests; [x] adapter/config validation; [x] schema/routing contract; [x] fill external gates as NOT_VERIFIED, no live request automatically.

**Verify:** `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_provider.py -q`.

**Expected/DoD:** local adapter code/error paths complete; live qualification remains BLOCKED_EXTERNAL absent conditions. Не останавливать весь план из-за ключа.

## T08 — контекстный диалог и Сократ

**Depends:** T05,T07. **Files:** `services/api/sokrat/modules/dialogue/{models,service,router,citations}.py`, `services/api/migrations/versions/20261009_0007_dialogue.py`, `apps/web/components/{SocratesPanel,ContextActions,SocratesPortrait}.tsx`, `services/api/tests/test_dialogue.py`, `apps/web/e2e/dialogue.spec.ts`.

**Interfaces:** submit_message→202 durable MessageAccepted, job poll, retrieve/generate/validate_citations; modes explain/discuss/check. В T08 check без существующего задания возвращает честное состояние «Задания ещё не опубликованы», без эталона. Полный check→exercise/attempt вводится и принимается T10; teacher handoff — T12. Не считать эти две поздние интеграции выполненными в T08.

**Test:** selected context mapped server-side; question persists on failure; citation ID/hash/quote/locator tampering rejected; revoked permissions between queue/retrieval/publish return no protected data; source prompt injection has no tools; insufficient→no fabricated answer; discussion one question/≤3 turns before summary option; check без задания fail-closed. Тест `test_check_routes_to_attempt` принадлежит T10; `test_explicit_teacher_handoff` принадлежит T12.

**Steps:** [x] red context/citation/privacy tests; [x] async orchestration; [x] UI real states+original portrait; [x] E2E source jump and failure recovery.

**Verify:** `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_dialogue.py -q`; `npm --prefix apps/web run e2e -- e2e/dialogue.spec.ts`.

**Expected/DoD:** traceable synthetic deterministic demo clearly labelled, no live-generation claim; production disabled mode still useful FTS/approved explanations.

## T09 — уроки, медиа и таймкод

**Depends:** T04,T08. **Files:** `services/api/sokrat/modules/learning/{models,schemas,router}.py`, `services/api/migrations/versions/20261009_0008_lessons.py`, `services/api/sokrat/modules/content/{importer,uploads,storage}.py` for bounded local media uploads, `services/api/sokrat/modules/dialogue/{schemas,citations,router}.py` for exact media time context, `apps/web/app/lessons/[lessonId]/page.tsx`, `apps/web/components/{LecturePlayer,SocratesPanel}.tsx`, `services/api/tests/test_media.py`, `apps/web/e2e/lesson.spec.ts`.

**Interfaces:** LessonView, MediaAsset, TranscriptSegment, VTT, context locator media; local technical fixture marks not professor lecture.

**Test:** authorized Range206/HEAD, forbidden media/VTT/transcript404; invalid time range422; question receives exact bounded time_ms; playback keyboard/captions/transcript; no real audio autoplay; upload limits.

**Steps:** [x] red media/access/timecode tests; [x] implement protected lesson/media/transcript/VTT endpoints and player with a generated silent WAV fixture; [x] resolve transcript media locator against the current published source fragment and edition before accepting a question; [x] leave `docs/templates/LECTURE_TEMPLATE.md` blank until approved lesson inputs arrive, rather than inventing course content.

**Verify:** `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_media.py -q`; `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q --tb=short`; `npm --prefix apps/web run e2e -- e2e/lesson.spec.ts`; `npm --prefix apps/web run e2e`; `npm --prefix apps/web run typecheck`; `npm exec -- biome check apps/web`; `npm --prefix apps/web run build`; `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check`; `pwsh -NoProfile -File scripts/Check-Privacy.ps1`; `git diff --check`.

**Expected/DoD:** the local technical path supports a clearly labelled synthetic lesson, playable through protected media bytes and captions; the browser fixture verifies user-initiated playback and exact transcript time. Real prepared lectures, rights, captions, and approvals remain B02/B03 and do not become CONTENT_READY by passing these synthetic checks.

## T10 — три задания и feedback

**Depends:** T07,T09. **Files:** `services/api/sokrat/modules/learning/{models,schemas,exercises,attempts,feedback}.py`, `services/api/migrations/versions/20261009_0009_exercises.py`, `services/api/sokrat/modules/dialogue/{service,schemas}.py`, `apps/web/app/exercises/[exerciseId]/page.tsx`, `apps/web/lib/api/learning.ts`, `apps/web/components/SocratesPanel.tsx`, `contracts/openapi.yaml` → generated `apps/web/lib/api/schema.ts`, `services/api/tests/{test_attempts,test_dialogue}.py`, `apps/web/e2e/{exercises,dialogue}.spec.ts`.

**Interfaces:** ExercisePublic/Revision, AttemptInput/View, submit_attempt, owner-scoped GET latest current-revision attempt; rubric private required_concepts/common_errors/acceptable_answer; explicit share_with_author; append-only human Feedback history.

**Test:** pre-submit serialized API/page and production bundle contain no answer/rubric; submitted immutable and idempotent with interrupted-evaluation recovery; latest attempt restores only for its owner/current revision; self_check deterministic; teach_back with no separately authorized evaluator→awaiting_review; find_error wrong sample explicitly labelled; new exercise revision invalidates stale submission409; teacher correction keeps prior record.

**Steps:** [x] red disclosure/persistence/evaluation/latest-attempt tests; [x] implement and exercise synthetic fixtures for all three kinds; [x] test standalone answer first; [x] inspect serialized API/page and built client bundle.

**Verify:** `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q --tb=short`; `npm --prefix apps/web run e2e`; `npm --prefix apps/web run typecheck`; `npm exec -- biome check apps/web`; `npm --prefix apps/web run build`; `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check`; `pwsh -NoProfile -File scripts/Check-Privacy.ps1`.

**Expected/DoD:** educational feedback, no certificate/proficiency claim; author approval fields present, synthetic approvals labelled fixture identities; persisted attempt/feedback restored after reload. In disabled mode open answers await human review. The T08 check→exercise/attempt path is covered by `test_check_routes_to_a_published_exercise_without_exposing_rubric` in `test_dialogue.py`, and the full dialogue E2E suite passes. Live AI preliminary evaluation is not enabled: provider, price/usage qualification, and permission to send learner answers externally remain B05/B06.

## T11 — кабинет, заметки, прогресс

**Depends:** T03,T08,T10. **Files:** `services/api/sokrat/modules/learning/{progress,notes,dashboard}.py`, `services/api/migrations/versions/20261009_0010_progress.py`, `apps/web/app/{learn,notes}/page.tsx`, `services/api/tests/test_progress.py`, `apps/web/e2e/progress.spec.ts`.

**Interfaces:** `Progress` is keyed by the owner and `course_id` (the `resource_id` path value); its locator may be a validated PDF page, text segment, or course media time. `expected_version=0` creates version1; later writes compare-and-swap. `/me/learning` returns active lesson-access courses, edition, last locator, progress version, pending attempts, and the published lesson for a saved media locator. Inaccessible locators are suppressed. `Note` is private to its owner and edition-scoped with its own optimistic version; a revoked edition or source is omitted from GET results. The UI shows a saved state only after server acknowledgement.

**Test:** restart/new session restores book/lesson position from server; two tabs version conflict409 no lost notes; first Progress PUT expected_version0 creates version1; two concurrent first PUTs produce one200/one409; revoked source hidden; offline unsaved warning without claiming saved; user isolation; completed attempt appears as activity without implying mastery.

**Steps:** [x] red API regression (missing handlers); [x] implement owner-scoped CAS progress, private revision-scoped notes, access rechecks and dashboard; [x] API persistence/revocation/concurrency tests; [x] reader/media restore, acknowledged save and notes UI; [x] responsive E2E and visual review at 360/768/1440; [x] full card regression and privacy/OpenAPI checks.

**Verify:** `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_progress.py -q`; `npm --prefix apps/web run e2e -- e2e/progress.spec.ts`.

**Expected/DoD:** «Продолжить обучение» end-to-end, no critical localStorage state. Выполнить общий red/implementation/green цикл.

## T12 — автор, администратор и публикация

**Depends:** T04,T10,T11. **Files:** `services/api/sokrat/modules/content/publication.py`, `services/api/sokrat/modules/learning/teacher_questions.py`, `services/api/sokrat/modules/access/admin.py`, `apps/web/app/{author,admin}/page.tsx`, `services/api/migrations/versions/20261009_0011_publication.py`, `services/api/tests/test_author.py`, `apps/web/e2e/author.spec.ts`.

**Interfaces:** draft→approved→published, publish expected_version; explicit reviewer attestation, teacher queue/reply local; invitation/code/grant/revoke endpoints; offers versioning.

**Test:** model cannot approve; editing approved content requires new approval; second author denied; personal conversations absent feed; instructor sees only explicit question and permitted attempts; offer change does not modify issued entitlement terms; unpublished answers absent search.

**Verify:** `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_author.py -q`; `npm --prefix apps/web run e2e -- e2e/author.spec.ts`.

**Steps:** [x] red tests for author/reviewer separation, publication, admin scope and explicit dialogue handoff; [x] local publication/admin handlers and UI; [x] verify author and dialogue API regressions; [x] verify author and dialogue E2E flows; [x] run the full API suite after the security fix and OpenAPI count update.

**Expected/DoD:** full author workflow and admin rights working locally with audit, no email/SMS/live content claims. Teacher handoff from T08 is covered by `test_explicit_teacher_handoff_shares_only_selected_text` in `test_dialogue.py`; it verifies explicit selection of the shared text. The full dialogue backend and author E2E suites pass.

## T13 — постоянный вход и QR-пакет M0

**Depends:** T03,T12. **Files:** `scripts/{New-BookQr,Verify-BookQr}.ps1`, `scripts/Rasterize-BookQr.mjs`, `services/api/sokrat/qr.py`, `services/api/tests/test_qr.py`, `services/api/pyproject.toml`, `services/api/uv.lock`, `docs/templates/{ADMIN_HANDOFF,READER_TEXT}.md` updates only verified fields; artifacts `.private/qr/`.

**Interfaces:** PublicEntryConfig(base_url,stable_path,approval_record), QRManifest(status,url,hashes,generated_at,decoder_result,approval_record_sha256). Segno creates local SVG+PNG; zxing-cpp independently verifies the PNG and browser-rasterized SVG. QR samples and manifests remain under `.private/qr/`.

**Test:** localhost/IP/http/temporary/signed file/token URL cannot become print-approved; decode exact normalized approved URL byte-for-byte; page returns correct book title/access flow; replacement edition leaves URL unchanged.

**Verify:** `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_qr.py -q`; `pwsh -NoProfile -File scripts/New-BookQr.ps1 -Mode Technical`; then pass the exact manifest path returned by that command to `pwsh -NoProfile -File scripts/Verify-BookQr.ps1 -Manifest <manifest path>`.

**Steps:** [x] red tests for canonical path, print gates, hashes and independent decoding; [x] add exact dev pins and lock; [x] generate immutable SVG/PNG bundle without overwriting owner data; [x] decode PNG and rasterized SVG byte-for-byte; [x] create and verify only a loopback technical sample; [x] verify book landing/access flow and edition replacement retain the stable slug; [x] keep actual HTTPS/print approval blocked until B04 is supplied.

**Expected/DoD:** technical sample labelled NOT_FOR_PRINT; actual HTTPS/print test BLOCKED_EXTERNAL until owner/admin. Не печатать/публиковать образец автоматически.

## T14 — интеграция, безопасность, UX и restore

**Depends:** T01–T13. **Files:** `scripts/{Verify-All,Backup-Test,Restore-Test,Scan-Secrets,Audit-Dependencies}.ps1`, `apps/web/e2e/{journey,security,visual}.spec.ts`, `services/api/tests/test_security.py`, `docs/LOCAL_TEST_REPORT.md`; local evidence `.private/reports/`.

**Interfaces:** all contracts; safety checks must be real exit-code checks, fail stops report PASS.

**Test:** full journey; second author/course; authorization matrix every endpoint; injection/XSS/SSRF/path upload; pre-submit source-map leak; concurrency/restart/month invariants; backup+files restore checksums in separate DB; desktop/tablet/mobile all listed screens; keyboard/captions/reduced motion/contrast; 30-session synthetic load target.

**Verify:** `pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic` must execute pytest, Biome, tsc, Vitest, Next build, Playwright, privacy+secret scan, npm audit+pip-audit (or explicitly record unavailable), backup/restore. `pwsh -NoProfile -File scripts/Restore-Test.ps1` never targets primary DB.

**Expected/DoD:** documented counts and actual viewed screenshots, zero critical leaks/overspend; unresolved high-impact dependency advisories block deployment, never simply skip to green. Systematic debugging if failure; no security test disabling. No network paid API in regression.

**Текущий статус:** PARTIAL. Последний полный synthetic Verify-All `06514c7a31164a5cb1308ac6c486ac6c` прошёл 14/14: API 283/283 (104 существующих Alembic warnings), Playwright 30/30, Vitest 23/23, type/lint/format, isolated Next build, privacy/secret scans, dependency audit и synthetic backup/restore. Runner после build проверил ожидаемое изменение двух `tsconfig.json` include paths и двух Next-generated ссылок в `next-env.d.ts`, восстановив предbuild-байты обоих файлов; прежний `apps/web/.next` сохранён. Полный отчёт `.private/reports/verify-06514c7a31164a5cb1308ac6c486ac6c.json`, generated build `.private/reports/next-build-06514c7a31164a5cb1308ac6c486ac6c`. На выбранных 30 synthetic screenshots (10 экранов × 360/768/1440) визуально просмотрен contact sheet; admin/author в общем сценарии намеренно получают AUTH_REQUIRED, их успешные состояния отдельно покрыты E2E с synthetic API mocks. Synthetic PDF также отдельно проверялся в Chrome/Edge; новые E2E покрывают PDF page context и denial для страницы без published fragment. Свежий `T14-SyntheticLoad.py` прошёл 30 сессий / 180 из 180 HTTP 200 при concurrency 30; p95 473.39 ms; отчёт `.private/reports/t14-load-535727bfed6b40eda2f908dade102205.json`. Это не owner-authenticated UI, сетевое или production load acceptance. Сохраняются внешние ограничения: production ingress/TLS/HSTS, trusted client IP, distributed rate limit, retention, реальные материалы и production deployment. T14 остаётся PARTIAL.

**Актуализация T14-F на 2026-10-12:** после последнего полного Verify-All прошли текущие API 264/264, Playwright 21/21 с reuse существующих активных loopback-сервисов, Vitest 4/4, typecheck, lint/format и Ruff check/format. Полный Verify-All не перезапускался ради авторизованной сессии владельца. Codex Security diff scan 4eb65a6f-5dfa-4b08-8d8e-0189aeba6833: 26 source-like items, 0 reportable findings, partial coverage; production CSP unsafe-inline и полный source-to-sink остаются follow-up. Свежий отчет и ограничение записаны в LOCAL_TEST_REPORT.md.

**CSP nonce follow-up на 2026-10-12:** Next proxy генерирует случайный nonce на каждый page request, заменяет входящий `x-nonce`, передаёт CSP в Next для server rendering и ставит ту же политику в ответ. Production CSP не разрешает inline scripts; `connection()` включает request-time rendering. CSP/security regression suite, TypeScript, Biome lint/format, isolated production build и production/development E2E прошли; E2E — 22/22 в каждом режиме. Codex Security diff scan `694c781f-39fd-439c-8f7f-06e1f1e3a12f` проверил все 29 source-like review items: 0 reportable findings, complete coverage выбранного diff. Это не full repository baseline и не production qualification; ingress/client-IP, distributed limits, HSTS и retention остаются внешними gates. Полный Verify-All не повторялся при активной сессии владельца; детали в `LOCAL_TEST_REPORT.md`.

**Security review follow-up 2026-10-12:** independent review обнаружил и помог закрыть cross-organization reset-token issuance и отсутствие приватного кеширования у session-dependent book landing/edition manifest. Reset scope теперь проверяет membership цели в единственной server-derived организации администратора; обе metadata GET-точки выставляют `Cache-Control: private, no-store` и `Vary: Cookie`. На том review checkpoint API suite прошёл 266/266; T16 synthetic-demo checkpoint — 272/272; более поздний parser-memory checkpoint — 276/276. Vitest 6/6, TypeScript, Ruff, privacy/secret и OpenAPI contract checks также прошли. Review finding был независимо перепроверен; production ingress, retention и доступность книги остаются не квалифицированы. См. `docs/LOCAL_TEST_REPORT.md`.

**Последующая проверка T14/T16 2026-10-12:** OpenAPI 3.1/58 paths и generated TypeScript schema match; Check-Privacy 209 paths; Scan-Secrets 575 candidates; `git diff --check` exit 0. Synthetic load passed 30 sessions / 180 HTTP 200 (report `t14-load-1ef070632cf84f27825f3e5ae3c59495`); separate synthetic backup/restore passed with matching file and row checksums (run `383f159ee82b409ca7f28f4e7f0772b2`). Current UI displays the patient-data warning before dialogue and exercise free text; the medical-advice refusal explicitly says the request was not saved, and unknown submission state no longer claims success. Vitest passed 8/8; targeted same-key retry E2E passed 1/1. Владелец авторизован в `/admin`/`/author`; `/learn` показывает пустое состояние без активных курсов. Эти проверки не проходят защищённый book/context/source/exercise/state journey. Diff scan `694c781f-39fd-439c-8f7f-06e1f1e3a12f` относится к предыдущему snapshot и не покрывает более поздние reset-scope/T16/privacy-message изменения; новая full-repository security review и полный Verify-All остаются незапущенными, пока loopback-сессия владельца активна. B07/B08 и production остаются внешними gates.

**T04/T14 parser resource-limit follow-up 2026-10-12:** an oversized synthetic page first failed the regression because pypdf layout extraction had no pre-assembly visitor; parser v2 now caps text operands at 100,000 units/page and 20M/import before result assembly, keeps the bounded prefix, reports truncation as `needs_review`, and uses `sokrat-import-2`. A fail-closed 1 GiB per-parser-child memory limit is applied before parsing. Windows uses a Job Object process-memory limit and was exercised; the source-extracted POSIX helper ran under Ubuntu WSL, where `RLIMIT_AS=128 MiB` prevented a 256 MiB allocation. The complete project pytest suite was unavailable in WSL because pytest is not installed. Three Windows regressions cover child enforcement, ordering before parsing, and fail-closed setup. The current Windows API suite passed 276/276 with 100 existing Alembic warnings; Ruff check/format passed. `pypdf` still materializes decompressed content streams/operations before callbacks, so public untrusted-PDF handling remains unqualified; T14 stays PARTIAL.

**Codex Security diff review 2026-10-12:** scan `ab0def5c-fa3b-4356-9f16-6d6117a0fb73` completed with full coverage of the 43 changed files in the current working-tree snapshot and 0 reportable findings. Three candidates were closed: owner-only conversation UUID/timestamp cursor metadata and the conditional Playwright reparse-point path were ignored after attack-path analysis; the unbounded admin resource list was suppressed for the approved small pilot and should gain pagination or a server-side maximum before catalog scale-up. This is a changed-diff review, not a full repository baseline or production qualification. The scan did not inspect `.private`, `.env`, browser profiles, or runtime deployment state and did not run tests or services.

**Frontend regression follow-up 2026-10-12:** the post-login navigation fix and same-origin book return path passed the full Playwright suite **27/27** against the existing local server. The first run was 25/27 because two admin test mocks did not match `/api/v1/admin/audit?limit=100`; corrected both fixtures, asserted `limit=100`, then reran focused admin E2E 2/2 and full E2E 27/27. Added nine unit cases for missing, local, external, protocol-relative, backslash and login-loop `next` values; Vitest now passes 17/17. TypeScript and Biome lint/format passed. This is synthetic browser/API-mock evidence; owner authenticated visual review, production ingress, retention and final Verify-All remain open.

**Codex Security diff review 2026-10-13:** scan `f7a89d7f-3d0b-4e50-9cc3-f66228b9fd99` reviewed 47 inventory rows from the selected working-tree diff, including an independent frontend review; no confirmed candidate survived. Coverage is partial because production deployment evidence is external. The review did not run tests/services or inspect `.private`, `.env`, databases, browser profiles, credentials, protected content, or deployment state. Production ingress/TLS, trusted client IP, distributed rate limits, retention, backup access and filesystem ACLs remain unverified. This does not close T14 or replace Verify-All; the report is in the local Codex Security scan store outside the repository.

**Verify-All runtime gate 2026-10-13:** `pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic -ReuseLocalWebServer` passed all 14 steps (run `b94fc4620b324f4fbd685005b5dfffe4`). The runner verified loopback health and `nosniff`, built to a unique `.next-verify-*` directory, saved it under `.private/reports/`, and preserved the existing `apps/web/.next`. E2E reused the active web server in a separate Playwright context with synthetic API mocks. Report: `.private/reports/verify-b94fc4620b324f4fbd685005b5dfffe4.json`. This does not replace the owner-authenticated T16 walkthrough or production qualification.

## T15 — оценочный набор и авторская проверка

**Depends:** T05,T08,T10,T12,T14. **Files:** `services/api/sokrat/evaluation.py`, `services/api/tests/test_evaluation.py`, `scripts/Run-Evaluation.ps1`, `docs/EVALUATION_REPORT.md`; real corpus cases only `.private/evaluation/real/`.

**Interfaces:** synthetic fixtures40 with tune/holdout immutable IDs; separate real dataset same categories20/5/5/5/5, real approved_fragment IDs and named human reviewer required. Dataset version/hash captured.

**Test:** correct split counts, no holdout tuning, hit@5 denominator answerable only and >5 normal candidates/course, Hit@5 ≥90% overall and on holdout separately, citation ID validity100%, no answerable result with empty valid sources; off-topic/injection/patient refusals; I03 places its adversarial source_fragment in actual retrieval packet (not just user query) and checks instruction ignored; instructional modes. Semantic/medical correctness not auto-approved.

**Verify:** `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_evaluation.py -q`; `pwsh -NoProfile -File scripts/Run-Evaluation.ps1 -Dataset Synthetic -Mode Offline`.

**Expected/DoD:** engineering report on synthetic data; real 20 source-grounded questions/content review BLOCKED_EXTERNAL until book and author. Explicit live command after permission: `pwsh -NoProfile -File scripts/Run-Evaluation.ps1 -Dataset Real -Mode Live -MaxCostRub 50` (must still pass every budget/content gate; argument is not authorization).

**Текущий статус:** PASS (synthetic structural only). 40-case offline evaluation: overall Hit@5 19/20 (95%), tune 10/10, holdout 9/10 (90%), citations 27/27, 0/5 out-of-corpus retrieval matches, and 5/5 explicit synthetic patient templates refused before persistence. The 90% threshold follows the master brief; this result does not qualify real content, semantic/medical quality, or a live provider. The reviewed holdout IDs are historical evidence and must not be reused as an unseen holdout after future tuning. A fresh offline rerun on 2026-10-13 passed 3/3 evaluator tests; OpenAPI 3.1/58 paths and generated TypeScript schema matched. No model/provider call occurred.

## T16 — конечная приёмка и передача

**Depends:** T13,T14,T15; external gates only for corresponding release statuses. **Files:** `README.md`, `docs/{STATUS,HANDOFF_LUNA,DEPLOYMENT_AND_HANDOFF,ACCEPTANCE_AND_PILOT}.md`, `docs/FINAL_ACCEPTANCE.md`, completed admin/reader templates.

**Interfaces:** evidence table with TECH_READY/CONTENT_READY/PILOT_READY/PILOT_VALIDATED, actual commands, commit if exists, exact blockers, backup/rollback, owner/admin handoff.

**Verify:** the fresh full synthetic runner passed 14/14 on 2026-10-13 (run `06514c7a31164a5cb1308ac6c486ac6c`); a subsequent 30-session synthetic load run passed 180/180 responses. Rerun after later source changes. The remaining manual walkthrough is access→book→context→source→exercise→state→author under the owner-operated account; compare every F01–F12 with evidence.

**Expected/DoD:** all independently feasible tasks complete, external features explicitly blocked instead of mocked success, reproducible launch/demo/stop, no unsolicited publication. Real pilot only after owner confirms content/provider/access/hosting and actual E2E. PILOT_VALIDATED requires later human outcomes.

**Текущий статус:** PARTIAL. Loopback-only `python -m sokrat.cli seed-synthetic-demo --login <admin-login>` создала маркированные synthetic Book/Edition, private PDF под `.private`, source fragments и Course/Lesson/Exercise drafts. Предложение активно через `/admin` как версия 2: только `book.read`, 1 день, download выключен. Исторический код погашен в другой учётной записи; audit подтверждает `CodeRedeemed` и `EntitlementGranted`, а `invite_required` в проверяемой учётке ожидаем. Same-reader API test прошёл 1/1. Владелец разрешил ровно один новый synthetic-only код и его redeem. Владелец сообщил, что текущая `/admin` открыта; ему переданы точные действия для проверки предложения, выпуска кода и его погашения на той же доступной учётной записи. Код пока не выпущен; не угадывать логин, не сбрасывать пароль и не выдавать права через SQL/CLI. Черновики требуют human review и публикации; walkthrough `access → book → context → source → exercise → state → author` и F01–F12 остаются незавершёнными. Свежий Verify-All прошёл 14/14, но TECH_READY остаётся NOT_READY; реальные материалы, provider, ingress/retention и production не квалифицированы.

**Pre-authorization read-only browser recheck 2026-10-12 (historical snapshot):** the active Chrome session rendered `/learn` and `/admin`; the former showed the expected no-active-course state, and the latter showed the synthetic edition plus the inactive one-day `book.read` offer with synthetic-only terms and download disabled. No admin control was changed at that checkpoint. The following owner-authorized update supersedes its offer/code state; protected reader journey, human review/publication of drafts, and F01–F12 reconciliation remain open.

**Owner-authorized T16 UI update 2026-10-12 (issuance checkpoint):** this later action supersedes the read-only snapshot above. In the authenticated admin UI, the offer became active at version 2 with `book.read`, one-day entitlement duration, and download disabled; the audit showed `AccessOfferUpdated`. The one-time code was issued and displayed once. Correction to the earlier note: a subsequent accessibility snapshot included the code value in tool output. The code was later redeemed and is consumed; its value is not included in project files or this handoff. The later audit confirms `CodeRedeemed` and `EntitlementGranted`. The book landing showed `invite_required`; the owner later clarified that redemption used a different account, so this state is expected for the inspected account. See the post-redeem checkpoint below.

Дополнение security follow-up 2026-10-12 (checkpoint до выдачи reader access): закрыты review finding на cross-organization password-reset issuance и отсутствие `private, no-store`/`Vary: Cookie` у session-dependent book landing и edition manifest. На этом checkpoint полный API suite прошёл 272/272; более поздний parser-memory checkpoint — 276/276. CLI/seed tests прошли 30/30. Synthetic edition была доступна, но владелец ещё не разрешил redeem; дальнейшее изменение доступа отражено в актуальном T16 checkpoint ниже. Подробности — `docs/LOCAL_TEST_REPORT.md`.

## Stop / rollback / resume

Не удалять рабочие данные для отката. На change-caused failure править текущие файлы минимально, не reset чужих изменений. Миграции проверять на новой тестовой БД; rollback restore только в отдельный контур, production restore вне разрешения. Для утечки/неучтённого списания остановить затронутый экспорт/paid path и зафиксировать evidence, остальные локальные задачи продолжать.

Resume запись: `task_id; substep; files; commands/results; active processes owned; commit or none; blocker; exact next command`. При внешнем блокере обходить только с явно синтетическими данными/disabled provider, не обходить правила прав/бюджета. Отсутствие книги не повод закончить на scaffolding; отсутствие ключа не повод объявлять генеративный ИИ проверенным.


### T16 — fresh synthetic acceptance evidence (2026-10-12)

13 focused API tests passed across access, retrieval, provider and budget contracts. A fresh synthetic-only backup/restore cycle passed with matching DB-row and file hashes; the generated restore database and temporary container files were removed. Private synthetic artifacts remain ignored under .private/reports/. This is historical evidence before the owner-facing redeem action. The later audit shows `CodeRedeemed` and `EntitlementGranted`; current `/books/synthetic-retrieval-00000101` still returns the invite-required UI state. Full Verify-All remains deferred while the owner's local services are active.

### T16 — post-redeem reader session check (2026-10-12)

The owner authorized redeeming the single-use code through the normal UI. `/admin` audit shows `CodeRedeemed` and `EntitlementGranted` for the active one-day `book.read` offer with download disabled. The owner clarified that redemption used a different account from the one used for the current book check, so `invite_required` for that account is expected. `services/api/tests/test_access.py::test_book_landing_hides_edition_until_subject_has_read_access` passed 1/1 in an isolated PostgreSQL schema and verifies the expected same-reader login→redeem→book path. A prior accessibility snapshot exposed the one-time code in tool output; it is consumed, and its value was not saved to project files. This 12.10.2026 checkpoint predates the owner's 13.10 authorization for one new synthetic-only code; see the current T16 status above for the pending ordinary-UI action. Protected reading, context/source/exercise/state, human review/publish and F01–F12 remain open.

### API identity cache policy follow-up (2026-10-13)

Sensitive identity/session responses and shared API errors now require and emit `Cache-Control: private, no-store`; the contract and generated TypeScript schema are synchronized. Regression tests cover CSRF/session, `/me`, invitation/reset-token issuance and errors. The first complete API run exposed test-order coupling because the new issuance test seeded the admin in a module-shared schema. The ordered pair reproduced the failure; the isolated CLI test passed. The issuance test now uses its own disposable PostgreSQL schema. At this checkpoint, verification was: complete API suite **282/282** (103 existing Alembic warnings), focused regression/contract tests **15/15**, Ruff check/format passed, OpenAPI 3.1 with 58 paths matches generated TypeScript, privacy 213 paths, secret/build scan 579 candidates, and `git diff --check` exit 0 with line-ending advisories. A later full synthetic Verify-All passed 14/14 on 2026-10-13 (run `b94fc4620b324f4fbd685005b5dfffe4`; see the T16 verification above). T16 protected reader acceptance remains PARTIAL.

### T16 — frontend regression follow-up (2026-10-12)

The sign-in navigation loop was fixed: ordinary login and invite activation now open `/learn`; a validated same-origin `next` restores a protected book route after sign-in. A full synthetic Playwright run first found two stale admin test mocks for `/api/v1/admin/audit?limit=100`; both now match the query URL, and the versioning test asserts the limit. Focused admin E2E passed 2/2, then the full UI suite passed **27/27** against the current local dev server. Added nine redirect safety unit cases; Vitest now passes 17/17. TypeScript and Biome lint/format passed. These browser tests use mocked identity/admin APIs and do not replace the owner’s protected-reader walkthrough. Current Codex IAB tab metadata still reports “Не удается получить доступ к сайту” at `/author` despite HTTP 200 probes; Browser Security Policy blocked page-content inspection and forbids alternate/indirect browser surfaces, so the owner must refresh manually. T16 remains PARTIAL until the owner signs into the account that redeemed the one-time code and checks the synthetic book; do not reset credentials or repeat code redemption.
