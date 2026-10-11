# Implementation ledger — SOKRAT M0+M1

Goal: последовательно реализовать все независимо доступные карточки M0+M1 из `docs/IMPLEMENTATION_PLAN.md` по owner-approved `prompts/02_LUNA6_EXECUTION_PROMPT.md`. Workspace `D:\AI\Projects\Active\SOKRAT`; локальная реализация разрешена, public remote read-only, push запрещён. Исполнитель работает в Codex/PowerShell; реальные книга, записи, secrets и derived content не попадают в Git.

## Preflight

- Исходные четыре файла (`oblogka.png`, `prompts/00_START_HERE.md`, `prompts/01_ASTRA6_MASTER_PROMPT.md`, `prompts/02_LUNA6_EXECUTION_PROMPT.md`) сохранены; повторная SHA256 сверка после T02 совпала с `docs/PACKAGE_REVIEW.md` (4/4 PASS).
- Git branch `codex/sokrat-m0-m1`; commits: documentation baseline `ebeb203`, T01 `8ad47f2`, evidence checkpoint `874a436`, T02 `4619611`, T03 `b877651`, T04 `9a0e48e`, T05 `4e817b7`, T06 `08200ea`, T07 `29fb875`. Все локальные; push отсутствует и запрещён. Git settings не менялись.
- `.env` создаётся Bootstrap только если отсутствует, never printed/replaced; `.private/`, `.cache/`, browser output, media, prompts и generated reports исключены. Проверять exact staged paths до каждого commit.
- Нет доступных разрешённых book/content inputs, reviewer-approved lessons, dedicated provider config/consent, permanent HTTPS/hosting, или participant retention decisions. Synthetic-only; paid/external content off; без внешних calls.
- PostgreSQL service/volume принадлежат только Compose project `sokrat-local`; контейнерный image закреплён digest. Последняя проверка оставила container остановленным (`exited`) и сохранила `sokrat-local_pgdata`; listeners и SOKRAT API/Web process count = 0.

## Task log

### T01 — PASS

Implemented: exact Node/Python lockfiles; validated fail-closed settings; FastAPI minimal health + full OpenAPI contract; minimal Russian Next shell; generated typed API schema; project-local PostgreSQL/empty Alembic migration; Bootstrap/Start/Stop/privacy/OpenAPI scripts; local Playwright browser-path wrapper; isolated config tests; ignored nested Playwright/egg-info outputs. No business endpoint is represented as successful before its card is implemented.

Key decisions: Biome2.5.15 replaces the initially attempted ESLint dependency path after a high-severity transitive advisory; Playwright stores Chromium under ignored `.cache/playwright`; local project package remains without an assigned license (`pip-licenses` reports only `sokrat-api` as UNKNOWN, not an external dependency). See `docs/ADR.md` and `docs/SOURCES_AND_TOOLS.md`.

| Check | Result |
|---|---|
| `pwsh -NoProfile -File scripts/Bootstrap.ps1 -Mode Synthetic` | exit0; verified existing dependencies/`.env`; reused pinned SOKRAT PostgreSQL and preserved volume; Alembic empty migration; **20 API tests passed** |
| OpenAPI validator/export check | exit0; OpenAPI3.1 valid, **54 paths / 61 operations**; runtime route serves the full contract |
| `npm run lint` / `npm run format:check` | exit0; Biome checked14 files, no changes needed |
| `npm run typecheck` | exit0; `tsc --noEmit` |
| `npm test` | exit0; Vitest1 file, **2 tests passed** |
| `npm run build` | exit0; Next16.4.0 production build and static routes generated |
| `npm run e2e` | exit0; Chromium E2E **1 passed**; shell/AI disclosure/empty state and widths360,768,1440 without horizontal overflow |
| Manual responsive visual review | PASS; screenshots at360/768/1440 show the responsive shell and no development badge; local evidence only at `.private/ui-review/57c6f625852c4f429a07822a4902e3d6/` |
| `npm audit --audit-level=high` | exit0; **0 vulnerabilities** |
| `python -m pip_audit --progress-spinner off` | exit0; no known dependency vulnerabilities; local `sokrat-api` explicitly skipped because it is not on PyPI |
| `pip-licenses` | 76 package records; sole UNKNOWN is the local `sokrat-api` project, whose license is intentionally unassigned |
| `scripts/Check-Privacy.ps1` | exit0; all non-ignored candidate paths passed; path/value for blocked sentinels is not printed |
| Start/Stop HTTP lifecycle smoke | exit0; direct API/proxy health `ok`, home HTTP200/title correct, runtime OpenAPI54 paths; Stop left0 listeners/processes, DB `exited`, volume present |

E2E first found Playwright using the machine-global browser path; fixed with `apps/web/tools/playwright.mjs` and reran successfully against the already-existing project cache. The first final-smoke attempts also exposed PowerShell object-count behavior; switched that check to Python JSON parsing, which confirmed54 runtime paths. These were verification harness issues, not application failures. No browser download occurred in this implementation pass.

Full T01 exact test commands and output were run in the current workspace. Exact staged-set review, privacy/path check, credential-pattern scan, original hashes, PowerShell parser, and staged `git diff --check` passed before the local T01 implementation commit `8ad47f2` (`feat: complete SOKRAT T01 local scaffold`). Post-commit evidence/handoff is recorded in docs-only commit `874a436`. Push: none.

### T02 — PASS

Implemented the single FastAPI identity boundary, Argon2id login, persistent host-only sessions, CSRF pre-session, Origin enforcement, invite/activation/reset, interactive first-admin CLI, login/activation UI, and keyboard/responsive auth E2E. Migration `20261009_0002_identity.py` follows and preserves the existing empty `20261009_0001` baseline. Password changes and login serialize on the subject row; reissued invitations/reset tokens supersede earlier bearer tokens; staging/production session cookies use Secure. Login throttle stays within the approved account+IP contract, adds an aggregate 100-failure/15-minute peer-address limit, and removes expired rows during login.

Regression tests were first added in `services/api/tests/test_identity.py`; the initial run exposed missing staging cookie flags, coarse address throttling/retention, token supersession, and login/reset serialization. A reset-token test fixture was corrected to use a valid synthetic 256-bit token before the final run. The initial security scan is sealed at `9f3aafc4-591c-44d4-878e-a77339b92f1b` and describes the pre-remediation snapshot: six medium findings. Five were addressed by T02 code/tests. The remaining source-address-rotation risk follows the approved account+IP contract and requires an administrator-confirmed ingress limit before any network pilot (B08); forwarded headers are not trusted by the app.

| Check | Result |
|---|---|
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_identity.py -q` | exit0; **21 passed** |
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q` | exit0; **44 passed**, 1 Alembic `path_separator` deprecation warning |
| Ruff check / format check (`services/api`) | exit0; all checks passed, **21 files already formatted** |
| `npm run lint` / `npm run format:check` | exit0; Biome **18 files** clean |
| `npm run typecheck` | exit0; `tsc --noEmit` |
| `npm test --workspace @sokrat/web -- --run` | exit0; **2 passed** |
| `npm run build` | exit0; Next16.4.0 generated `/`, `/activate`, `/login` |
| `npm run e2e --workspace @sokrat/web -- e2e/auth.spec.ts` | exit0; **3 passed**, includes keyboard login and 360/768/1440 layout checks |
| `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` | exit0; OpenAPI3.1 valid, **54 paths**, generated TypeScript matches |
| `pwsh -NoProfile -File scripts/Check-Privacy.ps1` | exit0; **81 paths** passed |
| `git diff --check` | exit0; only Git LF→CRLF notices for tracked Windows files |

The PostgreSQL tests used a unique `test_identity_*` schema and dropped only that schema. After checks, the verified `sokrat-local` database container was stopped; its pinned PostgreSQL image and `sokrat-local_pgdata` volume were verified, and no API/Web listeners remained. No `.env` content was read, no paid/provider call or external content transfer occurred. The exact 28-file T02 staged set passed path review, `git diff --cached --check`, `scripts/Check-Privacy.ps1`, and the staged credential-pattern scan; local commit `4619611` completed. Push: none.

### T03 — PASS

Implemented server-owned activation and book/course entitlements, immutable offer terms on grants, HMAC-only activation-code storage, same-owner idempotency, and transaction-safe single-winner activation. Rights are checked before object metadata/file I/O; unknown and foreign edition IDs share a 404. Protected PDF bytes support HEAD and bounded Range with private/no-store headers; download is a separate capability. Video-bundle entitlement allows only its separately scoped synthetic corpus, not book PDF or download. Added protected book landing and reader pages; code is not written to browser storage. Access/content migration is `20261009_0003_access_content.py`, following identity migration.

The 20-request/two-subject activation race yielded exactly one owner; the losing subject received no grant. Revocation denied subsequent HEAD, Range, and conditional cached requests. API tests cover guest/no bytes, same-owner replay, video-only capability, unknown/foreign ID equivalence, code digest/offer snapshot, and content response caching. E2E uses a clearly synthetic one-page PDF and checks same-origin file request, no download control, code absent from local/session storage and URL, and responsive shell at360/768/1440. The headless Chromium screenshots leave its built-in PDF plugin surface white; therefore the recorded visual pass covers the reader shell, responsive layout and protected file request, while native PDF page painting remains unverified in headless mode.

| Check | Result |
|---|---|
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q` | exit0; **55 passed**, 2 Alembic `path_separator` deprecation warnings |
| `& .\.venv\Scripts\python.exe -m ruff check services/api` / `ruff format --check services/api` | exit0; all checks passed, files formatted |
| `npm run lint` / `npm run format:check` | exit0; Biome checked22 files |
| `npm run typecheck` | exit0; `tsc --noEmit` |
| `npm test --workspace @sokrat/web -- --run` | exit0; **2 passed** |
| `npm run build` | exit0; Next16.4.0 generated `/books/[slug]` and `/read/[editionId]` |
| `npm run e2e --workspace @sokrat/web -- e2e/reader.spec.ts` | exit0; **2 passed**; viewport checks360/768/1440 |
| `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` | exit0; OpenAPI3.1 valid,54 paths; generated schema matches |
| `pwsh -NoProfile -File scripts/Check-Privacy.ps1` | exit0;97 candidate paths passed |

The first full API run exposed a test-harness IP collision: coarse rate-limit tests and unrelated tests could randomly share a synthetic `/24` client address. A deterministic regression was observed RED (`429` instead of `200`) with a forced collision, then GREEN after identity test clients received unique reserved fixture addresses; the full suite then passed. This changed no production auth behavior. Screenshots are synthetic and remain under ignored `.private/ui-review/t03/`. No real content/key was read, no provider or external request was made, and no push occurred. The exact 27-file staged set passed `git diff --cached --check`, `scripts/Check-Privacy.ps1`, known credential-format scan, and path review; local implementation commit `b877651` completed.

### T04 — PASS

Ruling: Import DTO uses `{asset_id, resource_kind, resource_id}` and the required `Idempotency-Key` header; for T04 `resource_kind=book` targets an existing unpublished BookEdition. The general idempotency contract and card service signature supersede the generic T01 body-key DTO mismatch. Cost if wrong: a future product flow that creates an edition during upload needs a new contract before release; current author workflow must prepare the draft edition first. Ruling: non-paid imports allow at most 3 retries after the first execution at 5/20/60 seconds (max 4 executions); this follows the card's explicit retry count and architecture's listed delays. Cost if wrong: one extra parser attempt can consume CPU, bounded by single import concurrency and 300-second per-attempt timeout.

T04 added author-scoped private upload/import endpoints, generated storage keys, 100/50/10 MiB per-format limits and a 101 MiB request-body cap; multipart spool rollover is directed into the configured private storage root. PDF, DOCX and UTF-8 TXT parsing is local and bounded; PDF active content/encryption, unsafe DOCX paths/external relationships/active parts, invalid text, unsupported MIME and over-limit bodies fail closed. The parser reports up to 5 sampled segments/counts/locators without retaining sample text in the quality report. OCR is not performed. Jobs use PostgreSQL leases, heartbeats, fencing and a global one-worker advisory lock; non-paid retry delays are 5/20/60 seconds with a maximum of 4 executions. Draft sources/fragments/publication records are not automatically published.

| Check | Result |
|---|---|
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_import.py services/api/tests/test_jobs.py -q` | exit0; **17 passed**; included in final API regression |
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q` | exit0; **73 passed, 8 Alembic deprecation warnings** |
| `& .\.venv\Scripts\python.exe -m ruff check services/api` | exit0; all checks passed |
| `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` | exit0; OpenAPI3.1 valid,54 paths; generated TypeScript schema matches |
| `npm run typecheck --workspace @sokrat/web` | exit0; tsc --noEmit |
| `pwsh -NoProfile -File scripts/Check-Privacy.ps1` | exit0;110 paths passed |
| `& .\.venv\Scripts\python.exe -m pip_audit --progress-spinner off` | exit0; no known dependency vulnerabilities; local sokrat-api is skipped because it is not on PyPI |
| `& .\.venv\Scripts\pip-licenses.exe --format markdown --packages python-multipart` | exit0; python-multipart 0.0.32, Apache-2.0 |

The full API suite uses synthetic-only content and isolated PostgreSQL schemas. It included concurrent idempotency, lease reclaim/fencing, retry cap, private spool rollover, upload limits, fake MIME/path rejection, PDF locator distinction, DOCX traversal/expansion protections, no fabricated OCR, and parser timeout. No real book, key or content was read; no paid/provider call or external content transfer occurred. `git diff --check` passed. Local commit 9a0e48e contains the exact reviewed T04 set; no push was made. Alembic emitted only the existing path_separator deprecation warning. Real-book extraction/quality review remains BLOCKED_EXTERNAL under B01.

Migration `20261009_0004_imports.py` follows the verified `20261009_0003_access_content` revision. The prior future-card names collided with the migration ID assigned to T04; IMPLEMENTATION_PLAN.md now assigns sequential 20261009_0005 through 20261009_0011 revisions to later schema cards.

### T05 — PASS

Added real PostgreSQL Russian/simple full-text search with generated weighted `tsvector`, GIN and scope/revision indexes. Authorization, current published revision, current edition, publication state and course scope are checked before ranking; ranking is bounded to five. Query terms combine with OR so ordinary multiword queries do not require every term. The private cache contains fragment IDs only and is scoped by subject, entitlement version, course, edition, current publication revision, query hash and retrieval version; cached IDs are re-authorized and revalidated before use. Each authorized search now deletes expired rows, takes a transaction advisory lock per subject, and prunes to at most 100 active cache entries per subject. A `(subject_id, created_at, id)` index supports bounded eviction.

Search hits validate current edition, approved/published quality state, typed locator and content hash. The protected fragment endpoint authorizes and checks current publication/edition before reading text, then validates integrity; corrupt metadata fails closed. A T05 regression exposed that an exact entitlement for an old edition could authorize the course’s current edition; `authorize_course` now requires the exact course edition, with regression coverage. The video-bundle fixture can retrieve its allowed course excerpt but still cannot read the book file. Added an idempotent `seed-synthetic` command restricted to development/test and loopback PostgreSQL; it never reads content files or prints connection secrets and ignores the adversarial fixture. No live corpus or provider was used.

Frozen synthetic retrieval result: **20/20 answerable cases Hit@5 (100%)**. This is a technical fixture metric, not real-book quality evidence. The test corpus is synthetic and bounded; author review and real-content readiness remain blocked by B01/B02.

The pre-fix Codex Security diff scan (`8599d107-5b2f-41c2-9644-7cb1aaba70b7`) found unbounded cache-row growth (low, CWE-400). A test-first regression showed both stale-row retention and the cap race: 12 concurrent distinct requests grew a seeded subject cache from 95 to 107 rows. After the fix, the two tests pass; the completed scan covers the pre-remediation snapshot and is not post-fix security qualification. Its report contains two records for the same root cause, not two distinct defects.

| Check | Result |
|---|---|
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_retrieval.py -s -q --tb=short` | exit0; **15 passed**; Hit@5 **20/20**; 15 existing Alembic `path_separator` deprecation warnings |
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q --tb=short` | exit0; **88 passed**; 23 existing Alembic `path_separator` deprecation warnings |
| `& .\.venv\Scripts\python.exe -m ruff check services/api` and `ruff format --check services/api` | exit0; all checks passed; **54 files already formatted** |
| `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` | exit0; OpenAPI 3.1 valid, **54 paths**; generated TypeScript schema matches |
| `pwsh -NoProfile -File scripts/Check-Privacy.ps1` | exit0; **118 paths** passed |
| `git diff --check` | exit0; Git reported only expected LF→CRLF notices for tracked Windows files |

The new cache lifecycle tests ran RED before the fix and GREEN after it. All PostgreSQL tests use isolated test schemas. No product dependency was added; no actual project corpus, credentials, paid calls, external content transfer, or public action was involved. The content/access helpers were adjusted only as required by the stricter T05 edition and integrity checks. T04 fixtures now satisfy the current-publication contract. Exact 23-path review, privacy check, credential-format scan and staged diff check passed before local implementation commit `4e817b7`; push remains forbidden.

### T06 — PASS

Implemented the PostgreSQL BudgetGuard ledger, immutable price and actual-usage records, external-processing consent scope, bounded reservation DTOs, fixed server-side `BUDGET_PROJECT_ID`, and migration `20261009_0006_costs.py`. Reserve uses a project-wide PostgreSQL session advisory lock and a bounded serializable transaction; DB serialization/deadlock failures retry up to five times, provider calls never retry. The service enforces the 80,000/90,000/100,000 kop warning/stop/hard-cap thresholds, 5,000 kop live-evaluation subcap, 200 kop per-call cap, daily/user caps, and two global paid slots. It rechecks active course access, consent, provider/model allowlists and admin-verified price snapshots at reservation and dispatch. Dispatch ambiguity keeps the hold and freezes paid work; expired dispatches become unknown from recovery or snapshot; settlement is Decimal-ceiled to kopecks, idempotent, append-only, and locks both billing periods in sorted order. Ledger verification compares every settled reservation with its exact usage entry as well as period projections; restore invalidates verification and clears derived daily limits.

Four focused new regressions covered fixed budget scope, eval-purpose binding, expired-dispatch recovery on snapshot, and row-level settlement reconciliation. Synthetic multi-process testing confirmed the global two-slot limit across three spawned Windows processes; 50 parallel threads exercised monthly cap and slot limits. No provider calls, real content, secrets or external transfers were used.

| Check | Result |
|---|---|
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_budget.py -q --tb=short` | exit0; **19 passed**, 19 existing Alembic `path_separator` deprecation warnings |
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q --tb=short` | exit0; **107 passed**, 42 existing Alembic `path_separator` deprecation warnings |
| `& .\.venv\Scripts\python.exe -m ruff check services/api` | exit0; all checks passed |
| `& .\.venv\Scripts\python.exe -m ruff format --check services/api` | exit0; **60 files already formatted** |
| `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` | exit0; OpenAPI 3.1 valid, **54 paths**; generated TypeScript schema matches |
| `pwsh -NoProfile -File scripts/Check-Privacy.ps1` | exit0; **124 paths** passed |
| Codex Security diff scan `3a5c4b2a-618e-42b8-aec3-1b5631e70c63` | complete; all **6/6 source inventory items** reviewed; **0 findings**; no delegated reviewer because the current task mode disallows delegation |

The focused regressions cover four new behaviors; the project-scope, eval-purpose and snapshot-recovery cases reproduced missing checks before their fixes. The row-level reconciliation test initially had a test-fixture helper typo, corrected before its passing run. The independent-process regression uses only the synthetic provider/key fixture and project-local PostgreSQL. Live provider qualification, account cap/price/usage semantics and permission for external content remain BLOCKED_EXTERNAL under B05/B06; mock and synthetic checks are not live-provider evidence. No push or public action occurred.

### T07 — PASS

Added the shared provider contract, disabled and deterministic synthetic implementations, and one-shot Polza Chat Completions adapter. `mark_dispatching` now returns a frozen `DispatchGrant` built only after BudgetGuard persists the state transition and rechecks authorization, consent, ledger verification, admin-verified price snapshot, and allowlists. The adapter checks the grant against a current capability snapshot before network access, uses the fixed HTTPS Polza endpoint with redirects/retries disabled and a 60-second timeout, sends only one allowlisted route with `allow_fallbacks=false`, and passes `max_price.prompt/completion` using the exact grant rates in RUB per million tokens documented by Polza. It serializes price/usage with exact `Decimal`; errors after possible dispatch become `usage_unknown`, no automatic retry occurs, and malformed output is unavailable without a repair call. IDs and full-book fields are excluded from the provider payload. Live generation remains disabled unless separately configured and qualified.

| Check | Result |
|---|---|
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_provider.py services/api/tests/test_budget.py services/api/tests/test_config.py -q --tb=short` | exit0; **63 passed**, 19 existing Alembic `path_separator` warnings |
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q --tb=short` | exit0; **141 passed**, 42 existing Alembic `path_separator` warnings |
| `& .\.venv\Scripts\ruff.exe check services/api` and `ruff format --check services/api` | exit0; all checks passed; **64 files already formatted** |
| `uv lock --check --offline` from `services/api` | exit0; **81 packages** resolved |
| HTTPX package metadata | `httpx 0.28.1`, BSD-3-Clause; already pinned in the project lock and moved from dev to runtime dependency |
| `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` | exit0; OpenAPI 3.1 valid, **54 paths**; generated TypeScript schema matches |
| `pwsh -NoProfile -File scripts/Check-Privacy.ps1` | exit0; **129 paths** passed |
| Codex Security diff scan `d81335d1-8a6f-44b5-9e0e-fc4ee5c8311d` | complete; **7/7 changed source items** reviewed; **0 findings** |

The provider tests use synthetic keys and `httpx.MockTransport`; no provider endpoint was contacted. Local implementation commit `29fb875` contains the exact reviewed T07 set. The Codex Security report warns that the working tree changed while the scan ran; the only post-snapshot edit was the documentation-only T07 test-description update in `docs/IMPLEMENTATION_PLAN.md`, while all seven scanned source files remained unchanged. Provider account price enforcement, billing/usage semantics, retention, content rights, and external-processing permission remain BLOCKED_EXTERNAL under B05/B06. No push or public action occurred.

### T08 — PASS

Implemented durable contextual dialogue submission and polling, server-side retrieval/generation/citation validation, fail-closed check mode, and the learner UI with source navigation and honest loading/error states. Authorization is checked before retrieval and again before serving messages/citations. The check mode reports that no exercise is published until T10 adds the exercise/attempt workflow. A regression test reproduced a lost-retry state after a 202 acceptance followed by a polling failure; the UI now retains the pending idempotency key until history loads successfully, so retry reuses the same submission.

| Check | Result |
|---|---|
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_dialogue.py -q --tb=short` | exit0; **12 passed**, 12 existing Alembic `path_separator` warnings |
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q --tb=short` | exit0; **153 passed**, 54 existing Alembic `path_separator` warnings |
| `npm --prefix apps/web run e2e -- e2e/dialogue.spec.ts` | exit0; **2 passed**, source jump, failed-poll retry, and 360/768/1440 viewport checks |
| `npm run typecheck` from `apps/web` | exit0 |
| `npm run lint` and `npm run format:check` from repository root | exit0; Biome checked 27 files |
| `npm run build` from repository root | exit0; Next production build and type validation |
| `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` | exit0; OpenAPI 3.1 valid, **54 paths**; generated TypeScript schema matches |
| `pwsh -NoProfile -File scripts/Check-Privacy.ps1` | exit0; **139 paths** passed |
| `git diff --check` | exit0; only expected Windows LF→CRLF notices |
| Codex Security diff scan `9352e6dc-63ed-41fe-bc46-309ae2e9e952` | complete coverage; **23 source paths** reviewed; **0 findings**; final report: `C:\Users\user\.codex\state\plugins\codex-security\scans\SOKRAT\800fffa8a075aade399fc97ac67717da49c57182_20261009T223623Z_wnbxsu35\report.md` |

The generated Next environment reference was restored and the final tree checked after build/E2E. The PDF viewer iframe source and selected page were verified, but the headless screenshot rendered the embedded PDF area blank, so browser PDF rasterization is not claimed. The deterministic/synthetic dialogue is local-only; no provider endpoint, paid API, real book, external content transfer, or public action was used. T08 changes remain uncommitted on top of evidence checkpoint `800fffa`; no push occurred.

### T09 — PASS (technical; content remains blocked)

Implemented lesson/media/transcript models and migration, authorized lesson lists/views, private media GET/HEAD with bounded Range, transcript JSON and generated VTT, and local bounded WAV/MP3/MP4/WebM upload validation. `lesson.read` and `media.read` are separate: a learner without media permission receives no media IDs, durations, or transcript references, while direct file/transcript/captions requests return the same not-found response. Media questions require an exact bounded `time_ms`; the API accepts only an exact transcript span whose locator, text, and edition match the current published source fragment. The learner page has native user-controlled playback, captions, keyboard-accessible transcript jumps, and an explicit synthetic-not-a-professor label. Its E2E fixture generates a three-second silent WAV locally; no external media or paid tools are used.

`docs/templates/LECTURE_TEMPLATE.md` remains blank. No authorized course script, rights, captions, or reviewer approval were supplied, so T09 did not invent lesson content and does not claim CONTENT_READY. The synthetic E2E fixture is a technical sample only; real lesson preparation and approvals remain B02/B03.

| Check | Result |
|---|---|
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_media.py -q --tb=short` | exit0; **5 passed**, 4 existing Alembic `path_separator` warnings |
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q --tb=short` | exit0; **158 passed**, 58 existing Alembic `path_separator` warnings |
| `npm --prefix apps/web run e2e` | exit0; **9 passed** across auth, shell, reader, dialogue, and lesson flows; after the final playback assertion, `npm --prefix apps/web run e2e -- e2e/lesson.spec.ts` exit0; **1 passed** |
| `npm --prefix apps/web run typecheck` | exit0; `tsc --noEmit` |
| `npm exec -- biome check apps/web` | exit0; **31 files**, no findings |
| `npm --prefix apps/web run build` | exit0; Next production build includes `/lessons/[lessonId]`; generated `apps/web/next-env.d.ts` reference was restored and checked |
| `& .\.venv\Scripts\ruff.exe check services/api` and `ruff format --check services/api` | exit0; all checks passed; **74 files already formatted** |
| `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` | exit0; OpenAPI 3.1 valid, **54 paths**; generated TypeScript schema matches |
| `pwsh -NoProfile -File scripts/Check-Privacy.ps1` | exit0; **148 paths** passed |
| `git diff --check` | exit0; only expected Windows LF→CRLF notices |

Responsive screenshots at 360/768/1440 are stored under ignored `.private/ui-review/t09/` and were visually reviewed. The API uses synthetic database fixtures and the browser uses an independently generated synthetic WAV; this demonstrates the technical path, not a populated real course. No production provider, real book/audio, external content transfer, or public action was used. Work remains uncommitted on top of HEAD `800fffa`; no push occurred. The existing Codex Security report recorded above covers T08, not the T09 source additions.

### T10 — PASS (offline/synthetic; live AI evaluation remains blocked)

Added the exercise/revision, durable attempt, and append-only feedback models and migration. Public exercise responses expose only the prompt/options plus the explicitly labelled `find_error` sample; rubric and answer key stay server-side. A learner can share an attempt with its author only after checking the explicit opt-in, and the author can append a correction without replacing earlier feedback. The published `self_check` path is deterministic and educational, with no score or competence claim. Open-answer exercises remain `awaiting_review` while no separately authorized evaluator is available.

The new owner-scoped `GET /exercises/{id}/attempts/latest` returns only the current learner's attempt for the current published revision. The exercise page loads that result before enabling submission, shows the saved answer/share choice/feedback after reload, and keeps attempt data out of browser storage and URLs. Durable submission is committed before evaluation; an idempotent retry or latest-attempt read resumes a submission left in `submitted` after an interruption. T08 check mode now routes to a published exercise and attaches only its redacted public DTO to the dialogue message.

The UI E2E uses synthetic API fixtures, verifies that the share checkbox defaults off, exercises the intentional-error label, reloads the saved attempt, and checks horizontal overflow at 360/768/1440px. A production-bundle search found no answer-key/rubric field names or sentinels in the exercise bundles. No book content, real learner answer, paid provider, or external transfer was used. T10 has no separate Codex Security scan; the recorded T08 scan does not cover these additions. Live preliminary AI evaluation requires the provider/price/usage and external-content gates B05/B06 and remains BLOCKED_EXTERNAL.

| Check | Result |
|---|---|
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_attempts.py services/api/tests/test_dialogue.py -q --tb=short` | exit0; **23 passed**, 23 existing Alembic `path_separator` warnings |
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q --tb=short` | exit0; **170 passed**, 69 existing Alembic `path_separator` warnings |
| `npm --prefix apps/web run e2e` | exit0; **10 passed**, including restored attempt and 360/768/1440 viewport checks |
| `npm --prefix apps/web run typecheck` | exit0; `tsc --noEmit` |
| `npm exec -- biome check apps/web` | exit0; **33 files**, no findings |
| `npm --prefix apps/web test` | exit0; **2 passed** |
| `npm --prefix apps/web run build` | exit0; production build includes `/exercises/[exerciseId]`; generated `apps/web/next-env.d.ts` reference was restored afterward |
| `& .\.venv\Scripts\python.exe -m ruff check services/api` and `ruff format --check services/api` | exit0; **79 files** formatted and checks passed |
| `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` | exit0; OpenAPI 3.1 valid, **55 paths**; generated TypeScript schema matches |
| `pwsh -NoProfile -File scripts/Check-Privacy.ps1` | exit0; **155 paths** passed |
| Built-bundle answer/rubric search | exit0; no private field names or synthetic sentinels in `.next/static` or exercise server bundle |
| `git diff --check` | exit0; only expected Windows LF→CRLF notices |

No external provider, real content, publication, or push occurred. Work remains uncommitted on top of evidence checkpoint `800fffa`; no files were staged. `docs/STATUS.md` and `docs/HANDOFF_LUNA.md` now point to T11.

### T11 — PASS (offline/synthetic)

Progress is keyed by learner and course with optimistic `expected_version`; initial writes race safely (one version-1 success, one conflict), and later stale writes return 409. The learning dashboard returns only courses with current lesson access, suppresses locators whose edition/source access was revoked, and resolves a media resume link only to a currently published lesson. Notes are owner-private and edition-scoped, use their own CAS version, and are revalidated against current source/media rights on read and write. The UI restores book/media positions from the API, claims a save only after acknowledgement, and warns when a write was not confirmed. Neither progress nor note content is persisted in browser storage.

The red API run exited 1 with **5 expected failures** because the T11 handlers were absent. After implementation the focused API suite passed (**7 passed**); the targeted browser run passed (**4 passed**). The end-to-end synthetic fixtures cover restored book/media progress, stale/conflicting writes, owner separation, revocation, completed-attempt activity without a mastery claim, notes create/update/delete, and offline save failure. Responsive E2E checks have no horizontal overflow at 360/768/1440; the saved screenshots in ignored `.private/ui-review/t11/` were visually reviewed. The headless browser renders the embedded PDF frame blank, so PDF rasterization itself is not claimed; the media fixture advertises byte-range support just as the protected production media endpoint does.

| Check | Result |
|---|---|
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_progress.py -q --tb=short` | exit0; **7 passed**; 7 existing Alembic `path_separator` warnings |
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q --tb=short` | exit0; **177 passed**, 76 existing Alembic `path_separator` warnings |
| `npm --prefix apps/web run e2e` | exit0; **13 passed**, including dashboard, book/media resume, notes, and 360/768/1440 responsive assertions |
| `npm --prefix apps/web run e2e -- e2e/progress.spec.ts e2e/lesson.spec.ts` | exit0; **4 passed** |
| `npm --prefix apps/web run typecheck` | exit0; `tsc --noEmit` |
| `npm exec -- biome check apps/web` | exit0; **36 files**, no findings |
| `npm --prefix apps/web test` | exit0; **2 passed** |
| `npm --prefix apps/web run build` | exit0; production build includes `/learn`, `/notes`, `/lessons/[lessonId]`; generated `apps/web/next-env.d.ts` was restored |
| `& .\.venv\Scripts\ruff.exe check services/api` and `ruff format --check services/api` | exit0; all checks passed; **85 files already formatted** |
| `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` | exit0; OpenAPI 3.1 valid, **55 paths**; generated TypeScript schema matches |
| `pwsh -NoProfile -File scripts/Check-Privacy.ps1` | exit0; **164 paths** passed |
| `git diff --check` | exit0; expected Windows LF→CRLF notices only |

No paid provider, real book, real learner, publication, or external content transfer was used. The browser E2E uses API route fixtures and synthetic identities; unavailable unmocked API routes produce an honest unavailable state rather than fabricated success. T11 changes are uncommitted on top of evidence checkpoint `800fffa`; nothing was staged and no push occurred. T12–T16 remain incomplete and must be completed sequentially.

### T12 — PASS (local author/admin and publication)

Implemented the versioned author/reviewer publication workflow, scoped administration, invitation/grant/revocation paths, and a teacher handoff that shares only text explicitly selected by the learner. The author cannot self-approve publication; editing published content creates a draft that remains hidden until a second human review and publication. Personal dialogue stays outside the teacher queue, and issued entitlement terms remain fixed when an offer changes. The T08 explicit teacher handoff is now covered by backend and browser regression tests.

| Check | Result |
|---|---|
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_author.py services/api/tests/test_dialogue.py -q --tb=short` | exit0; **22 passed** |
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests -q --tb=short` | exit0; **191 passed**, 84 existing Alembic `path_separator` warnings |
| `npm --prefix apps/web run e2e -- e2e/author.spec.ts e2e/dialogue.spec.ts` | exit0; **4 passed** |

All users, publications, and offers in these checks are synthetic. No email/SMS, live provider, real book, external content transfer, or public action was used. T12 implementation remains local and unstaged.

### T13 — PASS (technical QR; real print entry remains blocked)

Added pinned dev-only Segno, zxing-cpp, and Pillow dependencies. The local generator writes a fresh, non-overwriting bundle inside `.private/qr/`; its manifest includes artifact hashes, exact decoded payload evidence, timestamp, status, and a hash of any explicit approval record. The verifier independently checks PNG and a Chromium-rasterized SVG with zxing-cpp. Script mode defaults to loopback and marks the output `NOT_FOR_PRINT`; approved mode requires a local record of owner, administrator, permanent-domain, and exact-URL attestations. A future print workflow still needs actual domain, owner/admin mandate, and phone/paper acceptance.

| Check | Result |
|---|---|
| `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_qr.py services/api/tests/test_access.py::test_book_landing_hides_edition_until_subject_has_read_access -q --tb=short` | exit0; **15 passed**, 1 existing Alembic warning |
| `pwsh -NoProfile -File scripts/New-BookQr.ps1 -Mode Technical` followed by `pwsh -NoProfile -File scripts/Verify-BookQr.ps1 -Manifest <returned manifest>` | exit0; loopback QR bundle `NOT_FOR_PRINT`, exact independent decode passed |
| `npm --prefix apps/web run e2e -- e2e/reader.spec.ts` | exit0; **2 passed**, title/access-code flow and protected reader route |
| `& .\.venv\Scripts\pip-audit.exe --desc` | exit0; no known vulnerabilities; local `sokrat-api` is skipped because it is not on PyPI |
| `& .\.venv\Scripts\pip-licenses.exe --packages segno zxing-cpp Pillow` | Segno BSD License, zxing-cpp Apache-2.0, Pillow MIT-CMU |

The replacement-edition regression keeps the same stable book slug and hides the edition from an unauthenticated visitor. The produced QR files remain ignored local artifacts; no external site, DNS, printing, or publication was accessed. The T12 security diff review completed over 61 changed paths with one CWE-400 candidate, which was fixed locally with a regression test after the reviewed snapshot; T14 must re-review the current diff before making an overall security claim.

## External blockers

B01 book and rights; B02 approved course/lesson/rubric and human review; B03 media/caption rights; B04 permanent HTTPS/hosting/admin mandate; B05 dedicated provider/key/current pricing/usage qualification; B06 permission for any external content processing; B07 participant privacy/retention policy; B08 system administrator must confirm trusted proxy/client IP behavior and external distributed login rate limiting before network pilot. Continue synthetic/local work; do not infer authorization from a locally available key.

## T14–T16 update — 2026-10-10

This update supersedes the earlier status text below the T13 entry.

### T14 — PARTIAL

Implemented the synthetic verification runner, streaming large-file secret scan, dependency audit, isolated synthetic database plus file-artifact backup/restore, and 30-session synthetic load utility. Fresh Verify-All run `027b40daf4294a158c509c15ad0b779b` passed all 14 steps: 214 API tests (90 Alembic deprecation warnings), Ruff, Biome, TypeScript, 2 Vitest, Next build, 18 Playwright E2E, privacy check (1,054 paths), streaming secret/build scan (1,420 paths), dependency audit, and synthetic DB+file backup/restore in an isolated database. Exact JSON: `.private/reports/verify-027b40daf4294a158c509c15ad0b779b.json`.

The pre-fix Codex Security snapshot `a03ddef1-1941-430a-a3b8-39cb1704fe04` reported a Content-Type body-limit bypass; its local regression remains green (focused tests 22/22, full API suite 214/214). A fresh review, `4ccadd09-7b1c-4f35-8c34-a537cacbeb12`, completed for digest `3472195e61fe7b450095aae97d245930a57a07276fe89633d2ec03fa289a2b60`, with 0 reportable findings and three deferred candidates. The scan warning says the working tree changed while it ran, so the report is limited to the preserved snapshot and does not qualify the current tree. An unknown-length `/api/v1/` request of 256 KiB + 1 byte was independently reproduced in an isolated ASGI harness: it received 200 when the downstream app returned without reading the body. The `.next` candidate needs reconciliation: root `.next/` ignore pattern does not match the preserved `.next.codex-preserved-*` name, so Git may enumerate those files while the scan runs; this was not yet confirmed with an exact synthetic fixture. The third candidate is possible unbounded dialogue conversation/job growth pending quota and ingress evidence. No secret/build contents or deployment controls were inspected.

The repeatable load utility `scripts/T14-SyntheticLoad.py` passed on a unique synthetic schema: 30 concurrent authenticated ASGI clients, six read endpoints per session, 180/180 responses 200, total 2.344 seconds; observed request min/median/p95/max 32.68/420.15/689.07/818.76 ms. No latency SLO was defined. This is an in-process smoke check, not ingress, worker, or production-capacity evidence. Exact redacted summary: `.private/reports/t14-load-c5d2b73a29bc488c9b1ac52abae543d6.json`.

The visual E2E generated 30 screenshots covering 10 synthetic screens at 360/768/1440. Selected reader, lesson and admin screenshots were viewed; the rendered PDF iframe is blank in headless Chromium, so PDF rasterization is not qualified. T14 remains PARTIAL pending candidate resolution and a new scan of the final tree.

Fresh Verify-All run `027b40daf4294a158c509c15ad0b779b` passed all 14 steps: 214 API tests, Ruff, Biome, TypeScript, 2 Vitest, Next build, 18 Playwright E2E, privacy check (1,054 paths), streaming secret/build scan (1,420 paths), dependency audit, and synthetic DB+file backup/restore. Exact JSON: `.private/reports/verify-027b40daf4294a158c509c15ad0b779b.json`.

### T15 — PASS (synthetic structural evaluation only)

`pwsh -NoProfile -File scripts/Run-Evaluation.ps1 -Dataset Synthetic -Mode Offline` passed after aligning the runner with the master-brief target Hit@5 ≥90% overall and on holdout separately. Dataset `sokrat-eval-synthetic-v1`, 40 synthetic cases: Hit@5 19/20 overall (95%), tune 10/10, holdout 9/10 (90%); valid server-constructed citations 27/27; 0/5 out-of-corpus retrieval matches; 5/5 fixed synthetic personal-medical templates refused before persistence; zero empty sufficiency-gate answers on answerable cases. No model/provider call or paid processing occurred.

The current holdout questions/results were reviewed after scoring. They remain valid historical evidence for this run but are not blind for future retrieval changes. Future tuning needs a new tune version and a fresh independent holdout. This synthetic result does not qualify real-book retrieval, semantic accuracy, clinical safety, or live provider behavior; those remain external/human gates.

### T16 — PARTIAL

README, STATUS, HANDOFF, deployment, acceptance and final acceptance documentation were aligned to current evidence. The final local report lists exact runner artifacts and commands. A full manual authenticated walkthrough `access → book → context → source → exercise → state → author` and row-by-row F01–F12 evidence reconciliation remain outstanding. No actual participant/pilot workflow was run.

## Final review

T13 is PASS for the private technical QR path; external HTTPS, print review and paper scan are blocked by B04. T14 is PARTIAL; T15 is PASS on synthetic structural evaluation only; T16 is PARTIAL. TECH_READY, CONTENT_READY, PILOT_READY and PILOT_VALIDATED remain separate gates in `docs/ACCEPTANCE_AND_PILOT.md` and the current values are recorded in `docs/STATUS.md`.

## 2026-10-11 verification refresh

### T14 — PARTIAL, fresh local evidence

The final Verify-All run after the request-body and dialogue-queue remediations passed all 14 steps: run `8c1069ddb5f74b47bac99debb7322a59`, exact report `.private/reports/verify-8c1069ddb5f74b47bac99debb7322a59.json`. Results: 221 API tests; Ruff and Python format; Biome lint/format across 43 files; TypeScript typecheck; Vitest 2/2; Next build; Playwright E2E 18/18; privacy check 1,055 paths; secret/build scan 1,421 paths; npm/pip audit; isolated synthetic DB/file backup and restore. The report confirms the prior `apps/web/.next` was preserved and the new build was kept under `.private/reports/next-build-8c1069ddb5f74b47bac99debb7322a59`.

Additional current checks passed: `Export-OpenApi.ps1 -Check` (OpenAPI 3.1, 57 paths, generated TypeScript schema matches); offline T15 evaluation (3 tests, 40 synthetic cases, 95% overall and 90% holdout Hit@5); and `git diff --check`. The 30-session load smoke remains the earlier in-process ASGI result and does not establish ingress or production capacity. The old Codex Security scan is still stale; a new current-diff review remains required. B07/B08 retention and trusted-ingress limits remain external.

### T16 — PARTIAL, manual UI walkthrough prepared

An isolated synthetic PostgreSQL schema and local API/web were started in a private temporary workspace for `access → book → context → source → exercise → state → author`. Data uses the explicitly non-medical synthetic corpus, one synthetic blank PDF, one synthetic lesson/exercise, and the deterministic no-network provider; paid/external content are disabled. The original `apps/web/.next` is untouched. The owner must sign in manually in the Codex browser before the UI journey continues; no credentials are recorded here. The scenario still needs execution and F01–F12 reconciliation.

No source material, real accounts, or user records were used. No stage, commit, push, PR, release, or external transfer occurred. Current branch remains `codex/sokrat-m0-m1`; HEAD checkpoint remains `800fffa`.

## 2026-10-11 final local regression refresh

The latest completed diff review before this refresh identified four locally remediable issues: teacher-question access for an admin-only publication creator, cross-organization entitlement replay, private report paths accepting reparse-point redirection, and duplicate dialogue submit while the first conversation was still being created. Regressions reproduced the first, second, and fourth behaviors before their fixes. Current fixes require same-org `author` membership when assigning or listing a teacher inbox item; return a non-disclosing conflict when an idempotent entitlement replay resolves outside the admin's current organization; reject symlink/Windows reparse points for `.private` and `.private/reports` in PowerShell and Python report writers; and acquire a React ref lock before the first awaited submit operation. Retry continues to use its original idempotency key.

Targeted evidence after those changes: the API regression set passed **6/6**, including the normal teacher handoff; the Playwright double-submit case passed **1/1**; Python Ruff passed; Biome passed for the changed TS/TSX files; PowerShell parser and private-report-root check passed. The first full runner attempt stopped at Ruff formatting after 226 API tests passed; the formatting was corrected before the successful rerun.

Fresh `pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic` run `132e9d00aff343efbed289d3a8ccdfca` passed **14/14** steps: 226 API tests, 19 Playwright tests, 1,056 privacy paths, 1,422 secret/build paths, dependency audit, and isolated synthetic backup/restore; report `.private/reports/verify-132e9d00aff343efbed289d3a8ccdfca.json`. The pre-existing `apps/web/.next` was preserved. `Export-OpenApi.ps1 -Check` passed with 57 paths. The refreshed offline evaluation passed 3 tests on 40 synthetic cases: Hit@5 19/20 overall (95%), 9/10 holdout (90%), citations 27/27; no model call was made. Aggregate `.private/reports/evaluation-3f432b4c11c64407934de85d18591970.json`.

T14 remains PARTIAL because external ingress/backlog and retention are not qualified and native PDF page painting has not been confirmed. T16 remains PARTIAL: local services are currently stopped; after starting the isolated synthetic setup, the owner must sign in and traverse `access → book → context → source → exercise → state → author`, then reconcile F01–F12. No real book, personal data, paid call, external transfer, stage, commit, or push was used.

### 2026-10-11 final verification refresh

After the latest visual-test adjustment, `pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic` passed all 14 steps. Report: `.private/reports/verify-a881f1aa542a4751a7057a9fbdb9ad83.json`; 226 API tests, Python Ruff/format, Biome lint/format (43 files), TypeScript, Vitest 2/2, Next production build, Playwright 19/19, privacy 1,056 paths, secret/build scan 1,422 paths, dependency audit, and isolated synthetic backup/restore. The runner preserved the pre-existing `apps/web/.next` and saved the new build under `.private/reports/next-build-a881f1aa542a4751a7057a9fbdb9ad83`. Restore checksums matched in the private report; no secrets or artifact contents were printed.

The headed visual E2E also passed for 10 screens × 360/768/1440 and produced 30 local screenshots in `.private/ui-review/t14-8db6bea8-c8e1-4c54-94ae-2cbbdc465391`. The reader 360px, lesson 1440px and admin 768px screens were reviewed. On this Windows headed Chromium, computed `outlineWidth` is `2.66667px` even though the stylesheet declares `3px`; a clean-page reproduction confirmed this is specific to the headed browser path. The assertion now checks rounding to the nearest whole pixel while preserving the 3px design target. The PDF iframe remained blank in the headed screenshot, so real browser/device PDF rendering is still unverified. The audio element intentionally uses `preload="none"`; its unloaded `0:00 / 0:00` native control is expected before playback, while the UI displays the synthetic manifest duration.

## T16 verification refresh after auth policy change

`pwsh -NoProfile -File scripts/Bootstrap.ps1 -Mode Synthetic` passed: pinned dependencies reused, OpenAPI 3.1/57 paths matched generated TypeScript, project PostgreSQL volume was preserved, migrations completed, and 226 API tests passed with 93 Alembic deprecation warnings. Fresh `pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic` run `4f40b799e2f64e5c90dd68582a7f859b` passed all 14 steps: API 226, Playwright 19, privacy 1,070 paths, secret/build 1,436 paths, dependency audit, synthetic backup/restore. The original `.next` was restored; generated build and reports remain under `.private/reports/`.

After the run, `Start-Local.ps1` restored the API/web loopback at ports 8100/3100 with process-only overrides confirming `ai_provider=disabled`, `paid_ai_enabled=false`, and `external_content_allowed=false`; health and `/login` returned HTTP 200. The owner has created the first admin and made one manual login attempt; the UI returned generic `AUTH_REQUIRED`, which does not distinguish the login from the password. No credential was read or stored; no automated login retry occurred. T16 remains PARTIAL until the owner completes the authenticated path and F01–F12 reconciliation.

## 2026-10-11 follow-up — reader fit and local admin recovery

The earlier headed/headless screenshots showing a blank PDF frame are superseded for the synthetic viewer path by a separate visual check in installed Chrome and Edge at widths 360/768/1440 after adding `view=FitH`. A fresh focused Playwright reader run passed 2/2 against the already-running local service; its headless screenshots still show no native PDF rasterization and are not counted as rendering evidence. The local admin password reset command is restricted to interactive development/test use on loopback PostgreSQL and is covered by 30 identity/CLI tests. Reader E2E, web typecheck, Vitest, Biome, Ruff, privacy and secret scans passed; full Verify-All remains pending because it stops receipt-managed services. The reset process is currently confirmed active, but its prompt/result were not read, so successful reset and owner sign-in remain unconfirmed. No real book, password, OTP, paid call or external content transfer was used.
