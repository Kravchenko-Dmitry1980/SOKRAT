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

### T08–T16

NOT_STARTED. Follow dependencies and DoD in docs/IMPLEMENTATION_PLAN.md; after each card update this ledger, docs/STATUS.md, and docs/HANDOFF_LUNA.md before continuing.

## External blockers

B01 book and rights; B02 approved course/lesson/rubric and human review; B03 media/caption rights; B04 permanent HTTPS/hosting/admin mandate; B05 dedicated provider/key/current pricing/usage qualification; B06 permission for any external content processing; B07 participant privacy/retention policy; B08 system administrator must confirm trusted proxy/client IP behavior and external distributed login rate limiting before network pilot. Continue synthetic/local work; do not infer authorization from a locally available key.

## Final review

T06 is PASS; T07 is the next card after its dependency/contract review. TECH_READY, CONTENT_READY, PILOT_READY, and PILOT_VALIDATED remain separate acceptance gates in `docs/ACCEPTANCE_AND_PILOT.md`.
