# Implementation ledger — SOKRAT M0+M1

Goal: последовательно реализовать все независимо доступные карточки M0+M1 из `docs/IMPLEMENTATION_PLAN.md` по owner-approved `prompts/02_LUNA6_EXECUTION_PROMPT.md`. Workspace `D:\AI\Projects\Active\SOKRAT`; локальная реализация разрешена, public remote read-only, push запрещён. Исполнитель работает в Codex/PowerShell; реальные книга, записи, secrets и derived content не попадают в Git.

## Preflight

- Исходные четыре файла сохранены; SHA256 cover/prompts указаны в `docs/PACKAGE_REVIEW.md` и повторно проверить перед T01 commit.
- Git branch `codex/sokrat-m0-m1`; baseline documentation commit `ebeb203`. Ветка не отправлялась; Git remote и settings не менялись. T01 changes пока local-only.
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

Full T01 exact test commands and output were run in the current workspace. Exact staged-set review, privacy/path check, credential-pattern scan, original hashes, PowerShell parser, and staged `git diff --check` passed before the local T01 implementation commit `8ad47f2` (`feat: complete SOKRAT T01 local scaffold`). A docs-only checkpoint is being recorded after that commit. Push: none.

### T02 — NEXT

First action: read the T02 card and relevant `CONTRACTS.md`, then create `services/api/tests/test_identity.py` for wrong-password generic response, invite replay, session rotation/logout/expiry, CSRF and cross-origin rejection, shared rate limit, and role-boundary failures. Run `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_identity.py -q` for behavior-level RED before implementation. Then implement only T02's FastAPI identity/session boundary, UI and `apps/web/e2e/auth.spec.ts`, and repeat the exact card checks.

### T03–T16

NOT_STARTED. Follow dependencies and DoD in `docs/IMPLEMENTATION_PLAN.md`; after each card update this ledger, `docs/STATUS.md`, and `docs/HANDOFF_LUNA.md` before continuing.

## External blockers

B01 book and rights; B02 approved course/lesson/rubric and human review; B03 media/caption rights; B04 permanent HTTPS/hosting/admin mandate; B05 dedicated provider/key/current pricing/usage qualification; B06 permission for any external content processing; B07 participant privacy/retention policy. Continue synthetic/local work; do not infer authorization from a locally available key.

## Final review

NOT_STARTED. TECH_READY, CONTENT_READY, PILOT_READY, and PILOT_VALIDATED remain separate acceptance gates in `docs/ACCEPTANCE_AND_PILOT.md`.
