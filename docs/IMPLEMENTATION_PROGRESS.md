# Implementation ledger — SOKRAT M0+M1

## 2026-10-13 T16 follow-up — current account cannot redeem existing entitlement

After `Start-Local.ps1` restored the services, the owner confirmed `/author` loads and reported that `/books/synthetic-retrieval-00000101` asks for an access code. The owner cannot recall or access the account that redeemed the previous one-time code. That code is consumed and unavailable; no new code, password reset, entitlement grant, or protected book content access occurred. The owner then explicitly authorized one new code and redemption in an accessible account. Issuance remains pending because Browser Security Policy forbids Codex from inspecting or automating the user tab; the owner must use the existing `/admin` offer and redeem the code on the book page. T16 remains PARTIAL until the owner reports the UI result.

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

At that checkpoint, `Export-OpenApi.ps1 -Check` passed (OpenAPI 3.1, 57 paths, generated TypeScript schema matched), as did offline T15 evaluation (3 tests, 40 synthetic cases, 95% overall and 90% holdout Hit@5) and `git diff --check`. The 30-session load smoke remained an earlier in-process ASGI result and did not establish ingress or production capacity. The then-current Codex Security scan was stale and a fresh diff review was still required at that point. B07/B08 retention and trusted-ingress limits remained external.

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

## 2026-10-11 continuation — sign-in evidence and administrator packet

The later full Verify-All run `8d07163458f149e3bb6748c73f8deddc` supersedes older notes above that said the full runner was pending: it passed 14/14, including 231 API tests and 19 E2E. The active loopback web/login and API health returned HTTP 200. Two owner-requested login POSTs returned 401. A secret-safe read-only diagnostic confirmed the API process has a session on the same local `sokrat` database selected by current CLI settings; the admin row is active and its password verifier accepts the selected local test value. The UI source uses the expected `login`/`password` fields and CSRF. The browser-entry mismatch remains a hypothesis; do not reset again or record credentials. T16 owner sign-in, full journey and F01–F12 reconciliation remain pending.

Prepared `docs/ADMIN_HANDOFF_PACKET.md` and `docs/DEPLOYMENT_MANIFEST.local-synthetic.v1.json`. The manifest records the local-only profile, dependency lock hashes, 14-step synthetic result and explicitly unconfigured target. It is not a production deployment manifest or authorization. Corrected the deployment handoff's stale statement that QR tools were missing: T13 already generated and independently decoded a private loopback sample, still `NOT_FOR_PRINT`. Production domain, rights, privacy/retention, trusted ingress, provider and content remain external blockers. Current lock hashes were read from the tracked `package-lock.json` and `services/api/uv.lock`; credentials and `.env` were not inspected or included.

## 2026-10-11 final documentation and integration refresh

The first fresh `Verify-All.ps1 -Mode Synthetic` attempt stopped at Playwright because the owner-facing web process occupied port 3100. After verifying the current process receipts, `Stop-Local.ps1` stopped only SOKRAT API/web trees and the pinned SOKRAT database container; its data volume was preserved. A rerun was cancelled when it was found that API tests require the project DB; `Bootstrap.ps1 -Mode Synthetic` restored the verified container, preserved `.env`, applied/checked migrations and passed 231 API tests. The subsequent Verify-All run `d16d48c9359747c9a570ab005292a111` passed all 14 steps: API 231 (93 Alembic warnings), Ruff, Python format, Biome lint/format (43 files), TypeScript, Vitest 2/2, Next build, Playwright 19/19, privacy 1,066 paths, secret/build 1,432 candidate paths, dependency audit and isolated synthetic backup/restore. The original `.next` was preserved; generated build and report remain under `.private/reports/`.

`Start-Local.ps1` restored web/API under receipt `20261011T183730Z-f1a63b1e`; fresh GET requests returned HTTP 200 for `/login` and `/api/v1/health`. The redacted admin packet and local-synthetic manifest were updated to this run. T16 remains PARTIAL: owner sign-in and F01–F12 walkthrough remain pending; no real content, paid call, external transfer or publication occurred.

### T16 401 source trace

Read-only source trace: `authenticate` normalizes the login and verifies the password string it receives without transforming it; the login route returns 401 when the subject is absent/inactive, has no password hash, or verification fails. The UI serializes its controlled login/password state directly, and `next.config.ts` rewrites `/api/v1/*` to the configured API origin. This identifies the failure conditions but does not reveal the owner-entered browser value or the origin used by the two earlier requests. No credentials, request payload, cookies, or environment secrets were inspected. No reset or login retry was performed. Next owner step remains one manual ENG-layout sign-in; if it returns 401, inspect the web process's API origin without reading credentials.

Current local smoke check: `GET http://127.0.0.1:8100/api/v1/health` and `GET http://127.0.0.1:3100/api/v1/health` both returned HTTP 200 with `status=ok`; listeners were present on loopback ports 8100 and 3100. This confirms the current web proxy reaches a healthy API, but it does not prove which upstream handled the earlier login POST. No credentials or auth payload were sent. If the owner still receives 401, inspect the web process's upstream and identity lookup using sanitized diagnostics only.

Configuration follow-up: `Start-Local.ps1` sets only `NEXT_TELEMETRY_DISABLED`, the `SOKRAT_API_ORIGIN` variable was unset in the diagnostic shell, and no `apps/web/.env*` filename was present (contents of `.env` files were not read). `next.config.ts` defaults to `127.0.0.1:8100`. The `.next/routes-manifest.json` timestamp predates the active Node process and was not treated as runtime proof. The active process environment and prior POST payload remain unknown; no further login attempt or reset was made.

## 2026-10-11 owner-led T16 session follow-up

The owner reported successful sign-in. In the existing local browser tab, protected `/learn` rendered the normal empty-course state. Its page requests `/api/v1/me/learning`, which depends on `get_subject` and returns 401 without a session; this confirms the current authenticated access step without reading profile details, credentials, or cookies. `/books/ai-dentistry` rendered the generic “Материал или право доступа недоступны” state. That state does not distinguish missing book metadata/material from a missing entitlement. No access code, entitlement, or content was created/imported. T16 is **PARTIAL**: access passed; book is blocked; context/source/exercise/state/author were not run; F01–F12 reconciliation remains incomplete. Do not reset the password. Resume at `book` when an approved, rights-cleared material and test entitlement are available in the local private contour.

## 2026-10-11 authenticated T16 and first-admin organization bootstrap

Manual local UI evidence: `/learn` shows no active course; `/admin` loads the current budget period at 0 ₽ and reports no offers or audit events; `/author` loads with no materials, shared questions or review submissions. `/books/synthetic-retrieval-00000101` shows only public metadata marked “Synthetic fixture only; not source material.” and asks for an issued code. No code was entered, no entitlement/material/role was issued, and no private content was opened. The protected book reader and `context/source/exercise/state` remain NOT_RUN; author shell only, not content review.

The first-admin path previously created the system `admin` assignment without the organization-scoped membership required by `/admin` and author services. `create-admin` now accepts only development/test PostgreSQL on loopback, creates a separate empty owner organization in the same transaction, and adds the first admin membership there. `bootstrap-admin-organization --login <login>` supports only the sole active unscoped admin; it refuses multiple admins or any existing membership and never joins a pre-existing organization. The current local account already had an admin membership, so the attempted legacy bootstrap refused without writing. Sanitized aggregates confirmed one system admin assignment and an admin membership; no account ID/profile values were recorded.

TDD evidence: the missing-membership and missing-command/unsafe-target tests first failed; after implementation, `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_identity.py services/api/tests/test_identity_cli.py -q` passed **36/36**. Ruff check passed. One existing Alembic `path_separator` deprecation warning remains. Full Verify-All passed after the code change; current-diff security review remains to be recorded.

## 2026-10-11 full verification after auth CLI update

`pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic` passed all 14 steps, run `5923b262c76145369a58aa2debe6cd1d`: API 237 (93 pre-existing Alembic deprecation warnings), Ruff check/format, Biome lint/format (43 files), TypeScript, Vitest 2/2, Next build, Playwright 19/19, privacy 1,081 paths, secret/build 1,447 candidates, dependency audit, and isolated synthetic backup/restore. The runner preserved the existing `apps/web/.next` and saved the generated build at `.private/reports/next-build-5923b262c76145369a58aa2debe6cd1d`; full report `.private/reports/verify-5923b262c76145369a58aa2debe6cd1d.json`. Restore checksum matched. `Start-Local.ps1` restored localhost services at ports 3100/8100 under receipt `20261011T193220Z-c670c045`; `/login` and API health returned HTTP 200. T16 remains PARTIAL because no readable synthetic edition or test entitlement is available to continue the protected reader journey.

## 2026-10-11 local database destination guard hardening

The pre-fix Codex Security diff scan `ec4d027d-abbc-448d-8b46-9a878f541e18` completed with one low-severity reportable finding: a loopback authority host combined with PostgreSQL query `host`/`hostaddr` could pass the CLI check while psycopg received a remote destination. Validation used synthetic URLs and offline SQLAlchemy/psycopg connect arguments only; no DNS lookup, connection, credential, or database write was attempted. Its report remains in the local Codex Security state outside the repository.

TDD red reproduced the destination override in 16 combinations across first-admin creation, organization bootstrap, password reset, and synthetic seed. `_local_database_error` now fails closed for query keys `host`, `hostaddr`, `service`, and `servicefile`; all four local mutating CLI flows use this common guard before prompts or engine construction. Focused identity/CLI/seed tests passed 54/54; Ruff and format checks passed.

Final Verify-All run `a4fb17e6fba048608453aab796def976` passed 14/14: API 253 (93 existing Alembic deprecation warnings), Ruff, Python format, Biome lint/format (43 files), TypeScript, Vitest 2/2, Next build, Playwright 19/19, privacy 1,071 paths, secret/build 1,437 candidate paths, dependency audit, and synthetic backup/restore. Restore checksum: `87b3cf91e5fc9adaeb4b28c1936434f5c291cb3957cc7869785add3b6ae62400`. `Start-Local.ps1` restored web/API under receipt `20261011T201044Z-36478dc6`; `/login` and `/api/v1/health` returned HTTP 200. No password reset, content import, paid call, external transfer, commit, or push occurred.

Final post-remediation Codex Security diff scan `6374523f-d672-4265-8cb7-1eb3ea96b38e` completed with 0 findings and complete coverage. Its report remains in the local Codex Security state outside the repository. Production ingress and trusted proxy configuration remain external and unverified.

## 2026-10-12 T14-E persistent sensitive-action throttling and review

Added persistent, purpose-separated HMAC buckets on PostgreSQL `LoginThrottle` for invitation acceptance, password reset and activation-code redemption. Known tokens use subject+ASGI peer; unresolved tokens share a purpose-specific peer bucket. The policy allows five failed attempts per 15 minutes, then returns a generic 429. Only failures increment the counter; successful state changes and bucket clearing commit together, and failed code redemption rolls back before recording the attempt. Same-owner/idempotent redemption remains allowed.

TDD focused identity/access tests: **42 passed**. Full API suite: **264 passed**, with 99 existing Alembic deprecation warnings. Ruff, `Export-OpenApi.ps1 -Check`, `Check-Privacy.ps1` (203 paths) and `git diff --check` passed. Full Verify-All was not rerun because local services on 3100/8100 remain active in the owner's browser session while the request to stop and restart them awaits an answer.

Codex Security diff scan `9c4b4dcd-46f7-4908-9ac6-efca50a2c053` reviewed 15 changed source items and found **0 reportable findings** with **partial coverage**. The scan deferred validation of `script-src 'unsafe-inline'` because no source-to-sink exploit appeared in the changed diff; unchanged render paths and production ingress/HSTS remain unverified. The report is in the local Codex Security state outside the repository. No commit, push, paid call or external content transfer occurred.

## 2026-10-12 owner session, verification refresh, and security diff review

The owner confirmed sign-in. In the existing browser session, `/learn` showed no active courses, `/admin` showed a 0 ₽ budget period with no offers/audit events, and `/author` had no materials or shared work. The marked synthetic book landing still asks for an issued code and has no readable edition for this account. No code was entered, and no entitlement, role or content was created. T16 remains PARTIAL; protected reader, `context/source/exercise/state`, substantive author review and full F01–F12 reconciliation are still open. Do not repeat the password reset.

`pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic` passed all 14 steps, run `026683fb7ed84cf4bac60a36ca396efd`: 260 API tests (99 Alembic deprecation warnings), Ruff, Python formatting, Biome (44 files), TypeScript, Vitest 4/4, Next build, Playwright 21/21, privacy 1,080 paths, secret/build scan 1,446 candidates, dependency audit and synthetic backup/restore. Restore checksum matched `22fa3d8355a4fef853efa1fb7fc20e08da7256b422c23f4a63ffd2980092d6f4`; pre-existing `apps/web/.next` was preserved/restored. Report: `.private/reports/verify-026683fb7ed84cf4bac60a36ca396efd.json`. OpenAPI 3.1/58 paths and focused web/API security-header tests (2/2 each) passed.

`Start-Local.ps1` restored web/API at ports 3100/8100 under receipt `20261011T214828Z-ac58d396`; web and API health returned HTTP 200. Codex Security scan `8dfdadf4-22da-4342-a098-f2bc62829798` found 0 reportable findings among 12 changed review items, but scanner coverage is partial and does not represent a full repository baseline audit. No production ingress, rights/content, personal data, browser storage or deployed configuration were inspected. Keep B01–B08 external gates; do not stage, commit, push or publish from this handoff.


## 2026-10-12 Full synthetic verification after T14-E

A fresh Verify-All attempt stopped at python-format after 264 API tests passed. Ruff found one style-only line in the newly added throttle module; the Ruff formatter updated that file, and the formatting check passed for all 99 Python files.

The final command, pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic, passed all 14 steps as run 48bd0b20c35d44749468e5478eccc1cb: API 264 (99 existing Alembic deprecation warnings), Ruff check/format, Biome lint/format (44 files), TypeScript, Vitest 4/4, Next build, Playwright 21/21, privacy 1,079 paths, secret/build 1,445 candidates, dependency audit, and synthetic backup/restore. Restore checksum: 4e6818087a4e657e16ecbdbf615f2de3f5902079eeea2342f8f1321a45311eb8. The prior .next directory was preserved/restored; generated build and JSON report are private under .private/reports/next-build-48bd0b20c35d44749468e5478eccc1cb and .private/reports/verify-48bd0b20c35d44749468e5478eccc1cb.json.

After the run, receipt-verified Stop-Local/Start-Local restored the project services under receipt 20261011T235416Z-86123a3e; web and API health returned HTTP 200. The existing Chrome session reloaded /admin as authenticated and showed 0 ₽ with no published resources, offers, or audit events. T16 remains PARTIAL due to absent readable synthetic edition and entitlement; no content, access, role, or password changes were made.

## 2026-10-12 T14-F verification refresh and owner admin check

On the current source tree, API pytest passed 264/264 (99 existing Alembic deprecation warnings), Playwright E2E 21/21 with the active loopback services reused, Vitest 4/4, TypeScript typecheck, Biome lint/format, and Ruff check/format. Responsive assertions ran at 360/768/1440. Playwright screenshot paths are unique per run, including the configured outputDir. Full Verify-All 48bd0b20c35d44749468e5478eccc1cb remains the prior full-run evidence; it predates T14-F and was not repeated while the owner's authenticated browser session is active.

Codex Security diff scan 4eb65a6f-5dfa-4b08-8d8e-0189aeba6833 reviewed 26 source-like changed items: 0 reportable findings, partial coverage. Deferred work remains for CSP unsafe-inline source-to-sink analysis, production nonce compatibility, trusted ingress and the broader baseline. Report path is outside the repository in local Codex Security state.

Live Chrome UI reconfirmed the admin scope at /admin after the owner reported sign-in. The current budget is 0 ₽, with no published resources, offers, or audit events. The public-home screenshot still displays “ВОЙТИ”; the protected admin tab is a separate authenticated view. No code, entitlement, material, or role was created. T16 is still blocked before protected book bytes, context/source/exercise/state, substantive author review, and F01–F12 reconciliation.

## 2026-10-12 CSP nonce follow-up and completed security diff scan

`apps/web/proxy.ts` creates a fresh CSP nonce per page request, replaces incoming `x-nonce`, forwards CSP to Next, and sets the same policy on the response. `connection()` keeps the root layout request-rendered. Production scripts require nonce/strict-dynamic and no inline-script fallback; development-only `unsafe-eval`/WebSocket allowances remain. API and web security headers are applied to successful/error responses. `style-src unsafe-inline` remains for current UI compatibility.

Verification: web Vitest/security 6/6, TypeScript, Biome lint/format, isolated production build, production E2E 22/22, development E2E 22/22 using the already-running 3100 service. API suite 264/264 (99 existing Alembic warnings) was already green before this web-only CSP follow-up. Full Verify-All was not repeated; services 3100/8100 were left running.

Codex Security diff scan `694c781f-39fd-439c-8f7f-06e1f1e3a12f` sealed successfully: 0 reportable findings, 29 source-like changed review items, complete coverage of the selected diff. Report is outside the repository under the local Codex Security state. This is not a full repository baseline or production qualification; trusted ingress/client IP, distributed limits, HSTS, and retention remain external gates. Current Chrome tab is `/admin`; the user confirmed sign-in, but this turn's accessibility-tree read timed out. No access code, content, entitlement, or role was created.

## 2026-10-12 T16 read-only browser continuation

The first `cua_repl` read of the existing `/admin` tab timed out. At that pre-seed checkpoint, AIPex opened exact local routes in new tabs and read their rendered accessibility snapshots without submitting forms: `/admin` had no published books/courses and an empty offer selector; `/learn` displayed no courses with active access; `/author` displayed no materials or explicitly submitted questions. The old synthetic landing `/books/synthetic-retrieval-00000101` showed a fixture disclaimer and access-code field. No code was entered and no credentials, cookies or storage were read. The attached root-page screenshot is the public route; it does not contradict the protected local views.

## 2026-10-12 security-review fixes

Independent review found a cross-organization reset-token issuance path and missing private cache headers on session-dependent book landing and edition manifest responses. The reset endpoint now derives the administrator's sole organization from server membership and requires the target's membership in that same organization; out-of-scope targets get 404 without token creation. Both GET routes set `Cache-Control: private, no-store` and `Vary: Cookie`. The API contract, security document, and OpenAPI description now state the tenant scope.

The cross-org regression test failed RED against the old route (201 instead of expected 404). The metadata-header regression test failed RED against the old routes (no `cache-control`). Both pass after the fixes. Current API suite: 266/266; Ruff check and format, privacy/secret scans, OpenAPI schema check and git diff check passed. Independent read-only re-review confirmed the two fixes within the affected route/test scope. T16 remains PARTIAL; no actual content, code, entitlement, role, or password was changed. Do not repeat the user's password reset or create data to bypass the missing readable fixture; wait for an approved synthetic edition and standard test entitlement before continuing the protected walkthrough.

OpenAPI prose refresh initially made the generated schema check fail as expected; running `pwsh -NoProfile -File scripts/Export-OpenApi.ps1` followed by `-Check` restored a passing contract check. Web TypeScript passed and Vitest passed 6/6. Fresh GET checks returned HTTP 200 on the web root and `/api/v1/health`; the active services were not restarted.

## 2026-10-12 T16 synthetic reader demo prepared

Implemented and tested explicit loopback-only `seed-synthetic-demo --login <admin-login>`. It writes one synthetic one-page PDF only under `.private`, creates marked book/edition metadata plus three synthetic source fragments, and leaves course/lesson/exercise publications as drafts. It does not create roles, invites, offers, codes, entitlements, or membership. The command ran successfully against the active local development database after the owner confirmed sign-in; a subsequent read-only check found the private file and matching SHA-256, the marked synthetic book, one unambiguous admin membership, and no access records. The public synthetic book route and API health both returned 200.

The owner-facing admin form showed the new synthetic edition. An inactive one-day offer was created through that UI with `book.read` only and download disabled. The owner-facing author page shows the course, lesson, and exercise in draft state. Post-action DB evidence: one inactive synthetic offer, zero activation codes, zero entitlements, zero reader memberships. No code was created/redeemed; no content was approved or published. T16 is still PARTIAL pending owner authorization for the permission-changing access flow and human review of learning drafts.

Focused CLI/demo tests passed 30/30; full API suite passed 272/272 with 100 Alembic `path_separator` deprecation warnings. Ruff check and format check passed. Direct local book landing and API health GETs returned HTTP 200. The full Verify-All was not run because it can replace `.next` and collide with the authenticated owner server on port 3100. Public remote, Git history/index, and credentials were not changed.

## 2026-10-12 owner-authorized synthetic offer and one-time code

The owner explicitly authorized activating the synthetic-only one-day `book.read` offer with download disabled and issuing one one-time code. Through the authenticated `/admin` UI, the offer became active at version 2; the audit showed `AccessOfferUpdated`. The form confirmed code creation and stated that another request will not reveal it again. The optional code-expiration field was left blank, so the code had no scheduled expiry while the resulting entitlement lasts one day. The following T16 post-redeem note supersedes the initial state. No product code, database command, test, commit, push, or publication was performed in this UI step.

## 2026-10-12 T16 redeem and reader-session check

The owner separately authorized redeeming the one-time synthetic code through the normal UI. The `/admin` audit shows `CodeRedeemed` and `EntitlementGranted` for the active version 2 `book.read` offer (one day; download disabled). A prior accessibility snapshot included the one-time code value in tool output; it is consumed and its value is not in project files. The owner later confirmed redemption used another account from the one used for the current book check, so `invite_required` there is expected. `/learn` shows no active courses, and `/author` retains draft course/lesson/exercise content. Focused isolated test `services/api/tests/test_access.py::test_book_landing_hides_edition_until_subject_has_read_access` passed **1/1** (one existing Alembic deprecation warning), proving the same-reader login→redeem→book API path. No book content was opened; no reset, second redeem, new code, or direct entitlement grant was performed. Next: sign into the account that redeemed the code and continue the synthetic reader walkthrough. T16 and F01–F12 remain PARTIAL.

## 2026-10-12 T16 login navigation repair

The owner reported a loop between the public home and `/login`, followed by `/author` appearing unavailable. Root cause: successful login and invitation activation redirected to the public home, which always displays “Войти”; the book landing also linked to login without preserving its route. Login now opens `/learn` by default and safely accepts same-origin `next`; external/protocol-relative/backslash/login-loop targets fall back to `/learn`. Both book-page sign-in links preserve `/books/<slug>`, and successful invitation activation opens `/learn`.

Focused synthetic verification against the existing local server: auth+reader Playwright **9/9**, Vitest **17/17**, TypeScript passed, Biome lint/format checked 50 files, privacy check passed 212 paths, secret/build scan passed 578 candidates with values suppressed, and `git diff --check` passed. Read-only GET checks for `/`, `/login`, `/author`, and API `/api/v1/health` returned HTTP 200. The prior Codex IAB tab metadata reported “Не удается получить доступ к сайту” at `/author`; Browser Security Policy rejected content inspection and prohibits alternate/indirect surfaces, so visual browser rendering remained unverified. Owner must use the account that redeemed the code and verify the reader link in the normal UI after browser reachability is restored. No credential reset, second redemption, new code, service stop, commit, or push was performed. T16 remains PARTIAL.

## 2026-10-12 full frontend regression after login navigation repair

The first full Playwright run after the login redirect fix passed 25/27 and exposed two stale admin API mocks: `getAdminAudit()` requests `/api/v1/admin/audit?limit=100`, but both mocks matched only the URL path. The unmocked request returned an unauthenticated response in an isolated browser, so the shared `Promise.all` reload did not populate offer/resource state. Updated both test routes to accept the query string and added an assertion that the audit request retains `limit=100`. Focused admin E2E passed **2/2**, and the complete Playwright suite passed **27/27** against the already-running localhost server.

Fresh frontend checks after adding login-destination unit cases: Vitest **17/17**; TypeScript passed; Biome lint and format passed for 50 files. The nine new cases cover missing/relative `next`, same-origin path/query/hash, external and protocol-relative URLs, backslash input, and `/LOGIN/` loops. No real account, production backend, book content, browser storage, or credentials were used; E2E fixtures mock API responses. The owner still needs to refresh `/author`, sign in through `/login` under the account that redeemed the one-time code, and verify the synthetic book route. Full Verify-All remains deferred to avoid disrupting the live local browser session.

## 2026-10-13 browser connection reset follow-up

The owner reported Chrome `ERR_CONNECTION_RESET` at `/author`, said `/` also did not open, and identified a computer restart. Immediately before startup, no process listened on local ports 3100/8100. The approved `pwsh -NoProfile -File scripts/Start-Local.ps1` then completed successfully, verified API health and the public homepage as HTTP 200, and returned receipt `20261013T063450Z-f51e59b9`. The owner later confirmed `/author` loads, but reports that the synthetic book page prompts for an access code and cannot recall or access the account that redeemed the prior one-time code. Fresh post-startup checks passed: API 279/279 (102 Alembic warnings), Vitest 17/17, TypeScript, Biome lint/format for 50 files, Ruff check/format, OpenAPI 3.1/58 paths with matching generated schema, and dependency audit. Post-update privacy scan passed 213 paths, secret/build scan passed 579 candidates with values suppressed, and `git diff --check` exited 0. No browser surface, authenticated page content, storage, credentials, or book content was accessed by Codex. T16 remains PARTIAL: the previous code remains consumed; on 13.10.2026 the owner authorized exactly one new synthetic-only code and its redemption through the normal UI, but it has not yet been issued. Browser Security Policy prevents Codex from operating the live tab, so the owner must perform `/admin` issue and book-page activation. Do not reset credentials or create a direct DB/API grant. Current read-only checks show ports 3100/8100 listening and both web-proxy/API `/api/v1/health` HTTP 200; this does not verify authenticated rendering or book access. Full Verify-All remains deferred while the owner uses the local session.
## 2026-10-13 API identity cache-policy follow-up

Added Cache-Control: private, no-store to session/CSRF, /me, invitation/reset-token issuance, and shared API error responses. The OpenAPI contract and generated TypeScript schema match. Complete API suite: 282/282 (103 existing Alembic warnings); focused regression/contract tests: 15/15; Ruff, OpenAPI, privacy (213 paths), secret/build (579 candidates), and git diff --check passed. An initial test-order failure was reproduced: token issuance seeded an administrator into the shared module schema, causing the later first-admin CLI test to fail. The issuance test now uses its own disposable PostgreSQL schema. This is technical evidence only. T16 remains PARTIAL pending the owner-operated account/UI path; Codex cannot operate the authenticated owner tab. At this API-only checkpoint the full runner had not yet run; the later 14/14 PASS is recorded in the following entry.

## 2026-10-13 review fixes, full synthetic verification, and T14 load

Closed the delayed-dialogue mode-switch race and added explicit PDF page selection/context with server-side published-fragment confirmation. A read-only review also caught inaccurate parser-memory-limit wording, corrected in `SECURITY_AND_COST.md`. Targeted Playwright regressions passed 4/4; focused page-context API tests passed 2/2.

The latest full synthetic Verify-All, run `8491cabd9c144b02a588a6c508b9f260`, passed 14/14: API 283/283 (104 existing Alembic warnings), E2E 30/30, Vitest 23/23, Biome, Ruff, TypeScript, isolated Next build, privacy 215 paths, secret scan 581 candidates, dependency audit, and synthetic backup/restore. The runner now checks and restores the original `tsconfig.json` after Next's temporary type-path edits. A fresh `T14-SyntheticLoad.py` run `535727bfed6b40eda2f908dade102205` passed 30 sessions / 180 HTTP 200 at concurrency 30, p95 473.39 ms. `apps/web/.next` remains preserved; all reports/build outputs remain under `.private/reports/`.

T16 remains PARTIAL. The owner reports `/admin` is open and has the steps to issue one synthetic one-day `book.read` code with downloads disabled and redeem it in the same available account. Code issue/redemption and the protected reader/context/source/exercise/state/author walkthrough are not confirmed. Browser Security Policy prevents Codex from controlling that authenticated tab; do not inspect or send the one-time code in chat. Production ingress/retention, real-content approval, provider qualification, and pilot gates remain external.


## 2026-10-13 Next metadata restoration follow-up

A fresh isolated production build exposed that Next rewrote tracked `apps/web/next-env.d.ts` to point at the temporary `.next-verify-*` directory. `scripts/Verify-All.ps1` now snapshots the pre-build bytes and only restores the file when its full diff is exactly the two generated paths for the current run; unexpected changes fail closed. The original file was restored, and full synthetic Verify-All `06514c7a31164a5cb1308ac6c486ac6c` passed 14/14: API 283/283 (104 Alembic warnings), Playwright 30/30, Vitest 23/23, lint/format/typecheck/build, privacy/secret scans, dependency audit, and synthetic backup/restore. The runner restored both `next-env.d.ts` and `tsconfig.json`; existing `.next` stayed in place. T16 remains PARTIAL pending owner UI redemption and protected reader walkthrough. Verified source snapshot commit: `fa675fc` (local only; no push).

## 2026-10-13 repeat contract and T15 verification

OpenAPI validation passed at 3.1.0 with 58 paths and a matching generated TypeScript schema. The offline synthetic evaluator passed 3/3 tests over 40 fixtures: 19/20 overall and 9/10 holdout Hit@5, citations 27/27, out-of-corpus matches 0/5, and fixed synthetic patient-policy refusals 5/5. No model/provider call occurred; `docs/EVALUATION_REPORT.md` records this run. Real-content/semantic review remains external and human-gated.
