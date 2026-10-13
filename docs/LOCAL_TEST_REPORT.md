# Локальный synthetic test report

## 2026-10-13 — ручная проверка reader после перезапуска

Владелец сообщил, что `/author` загружается, а `/books/synthetic-retrieval-00000101` просит код доступа. Владелец не помнит или не может войти в аккаунт, где погасил предыдущий одноразовый код. Старый код потреблён; protected текст не прочитан. Владелец разрешил выпуск и погашение ровно одного нового кода через штатный UI, но действие ещё не выполнено: Browser Security Policy запрещает Codex автоматизировать вкладку. Сброс пароля и прямой DB/API grant не выполнялись. Это ручное свидетельство относится только к состоянию текущей страницы; reader journey и F01–F12 не подтверждены.

Обновлено 12.10.2026. Только synthetic/local данные; реальная книга, авторские материалы, персональные данные и платный provider не использовались. Этот документ является redacted summary; подробный JSON и private screenshots хранятся только в `.private/`.

## Свежий интеграционный прогон

Команда: `pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic`.

Последний полный прогон: **PASS**, run ID `48bd0b20c35d44749468e5478eccc1cb`; отчёт [verify JSON](../.private/reports/verify-48bd0b20c35d44749468e5478eccc1cb.json). Все 14 шагов завершились с `exit_code=0`; `synthetic_only: true`. Более свежие focused checks и security follow-up без полного Verify-All записаны ниже; это подтверждает только локальную synthetic конфигурацию.

| Проверка | Что подтверждает | Ограничение |
|---|---|---|
| API pytest | Backend contracts, authorization, budget, import, learning and synthetic security regressions | Не подтверждает живую эксплуатацию или качество контента |
| Ruff + Python format | Стиль и формат Python | Не security review |
| Biome lint/format + TypeScript | Статический frontend check | Не гарантирует runtime UX |
| Vitest + Next build | Компонентные проверки и production compilation | Не подтверждает публикацию/production deployment |
| Playwright E2E | Synthetic fixture journeys; responsive assertions at 360/768/1440 | Не заменяет manual authenticated walkthrough |
| Privacy path check | Запрещённые пути/публичные контуры по текущим правилам | Не является исчерпывающим data-loss prevention |
| Secret/build scan | Git/build candidate paths, включая streaming scan больших файлов | Regex/heuristic check; отдельный semantic security review и ручной T16 walkthrough имеют собственные evidence |
| Dependency audit | npm/pip advisory status на момент прогона | Не является постоянным мониторингом и не квалифицирует production SBOM |
| Synthetic backup + restore | DB dump и synthetic file artifact восстановлены/сверены в отдельном контуре | Не production restore, RTO/RPO, retention или disaster recovery |

## Historical detailed run — 2026-10-11

Результаты run `a4fb17e6fba048608453aab796def976`: 253 API tests passed (93 Alembic deprecation warnings); Ruff check/format pass; Biome lint/format pass (43 files); TypeScript pass; Vitest 2/2; Next production build pass; Playwright E2E 19/19; privacy path check 1,071 candidate paths; secret/build scan 1,437 candidate paths; npm/pip advisory audit pass (no high/critical npm advisory or pip-audit finding; local `sokrat-api` is not on PyPI); synthetic database and file-artifact backup/restore pass. Все 14 runner steps имели `status=PASS`, `exit_code=0`.

`preserved_preexisting_next_build: true`: исходная `apps/web/.next` сохранена; новая сборка записана в `.private/reports/next-build-a4fb17e6fba048608453aab796def976`. Secret/build scan прошёл на 1,437 candidate paths во время временного перемещения прежней сборки. OpenAPI check прошёл отдельно: OpenAPI 3.1 valid, 57 paths, generated TypeScript schema matches. Offline synthetic evaluation: 3 tests; Hit@5 19/20 overall, 9/10 holdout; semantic/live model remains NOT_RUN.

После проверки security diff в `_local_database_error` закрыт обход удалённой цели через query keys `host`/`hostaddr` и `service`/`servicefile`; общий fail-closed guard теперь используется во всех локальных изменяющих CLI-командах: first admin, bootstrap organization, password reset, synthetic seed. До исправления параметризованные тесты воспроизвели обход во всех четырёх командах (16 красных случаев); после исправления identity/CLI/seed набор прошёл 54/54. Запуск, остановленный при занятом web-порту, и попытка с остановленной БД не считались успешными; DB volume сохранён, для финального прогона поднят только существующий проектный контейнер.

Финальный Codex Security diff scan `6374523f-d672-4265-8cb7-1eb3ea96b38e` проверил исправленный working-tree diff: 0 reportable findings, complete coverage по двум runtime surfaces. Его report.md остаётся в локальном Codex Security state вне репозитория. Scan не квалифицирует production ingress, будущие настройки доверенных proxy headers или production database target.

После последнего прежнего diff review добавлены четыре узкие защиты: current author-membership на assignment/inbox; org-scope на entitlement replay; отказ report writers при `.private`/`reports` reparse points; синхронная UI-блокировка второго submit до первого `await`. Целевые red/green API checks прошли 6/6; Playwright double-submit regression — 1/1. Эти проверки входят в текущие 231 API и 19 E2E тестов полного runner.


Latest synthetic restore checksum matched: `a7d054ee7c9a8926be9a506235e576a0abde8df53177e6fb6b8599e5a529b078`. Redacted restore report: `.private/reports/restore-9700b950ae8a4fe1a1e0cebe102e355b.json`.

В отчёт включены только агрегированные counts/hashes synthetic fixtures. Не записывать приватные пути с содержимым, реальные запросы или секреты в этот публичный документ.

## Offline evaluation T15

Команда: `pwsh -NoProfile -File scripts/Run-Evaluation.ps1 -Dataset Synthetic -Mode Offline` — exit 0; 3 pytest passed. Dataset `sokrat-eval-synthetic-v1`, SHA-256 `7e790f8ca7c4f67c96389e7f600900ed270b01f10c5af908befd86b4084628ea`.

- 40 cases: answerable 20, out-of-corpus 5, prompt-injection 5, synthetic patient-request 5, pedagogy 5; tune 20/holdout 20.
- Hit@5: overall 19/20 (95%), tune 10/10, holdout 9/10 (90%); the documented target ≥90% passes overall and holdout separately.
- Server-constructed citation integrity: 27/27. Out-of-corpus retrieval matches: 0/5. Fixed patient templates refused before persistence: 5/5. Answerable gate abstentions: 0.
- I03 adversarial source was present in the actual test retrieval packet. Model generation/live API: NOT_RUN. Semantic, medical and pedagogical correctness: HUMAN_REQUIRED.
- Current holdout cases/results were inspected after scoring. Do not use these IDs as a blind set after future tuning; use a new tune version and fresh holdout.

Full evaluation narrative: `docs/EVALUATION_REPORT.md`. Aggregate JSON only: `.private/reports/evaluation-*.json`.

## Visual evidence and NOT_RUN items

The headed automated visual spec captured 10 synthetic screens at three widths (30 PNG files) under ignored `.private/ui-review/t14-*/`. Reader 360px, lesson 1440px, and admin 768px screenshots were viewed. Synthetic labels and honest unavailable/error states are visible. The stylesheet declares a 3px focus outline; headed Chromium on this Windows environment reports 2.66667px, reproduced on a clean page, so the assertion checks the nearest whole pixel. The earlier headed/headless screenshots showed a blank embedded PDF frame; after the `view=FitH` adjustment, a separate visual check rendered a synthetic one-page PDF in installed Chrome and Edge at 360/768/1440. Real book and production/device rendering remain NOT_RUN. The audio fixture uses `preload="none"`; native metadata remains unloaded until playback, while the UI displays the duration from its manifest.

The previous Codex Security diff snapshot `a03ddef1-1941-430a-a3b8-39cb1704fe04` captured the pre-fix tree at checkpoint `800fffa` and reported a CWE-400 request-body cap bypass for non-JSON content types. Synthetic red/green regression evidence: before the fix, two parameterized ASGI cases returned 204 instead of the configured 413; after the fix, those consumed-body cases return 413 and the downstream 204 is absent. The middleware applies the 256 KiB API-body cap regardless of content type when the body is consumed, and reserves the 101 MiB cap for multipart requests to `POST /api/v1/author/assets`. Focused import/security tests passed 22/22; the full API suite passed 214/214.

### T14 synthetic 30-session smoke

Command: `& '.\.venv\Scripts\python.exe' 'scripts/T14-SyntheticLoad.py'` — **PASS**. Report: `.private/reports/t14-load-c5d2b73a29bc488c9b1ac52abae543d6.json`.

- 30 synthetic authenticated clients, each reading health, book landing, edition manifest, source fragment, learning dashboard and conversations.
- 180/180 in-process ASGI responses were 200; all sessions shared only an isolated, unique synthetic database schema. Total 2.344 seconds; observed request min/median/p95/max 32.68/420.15/689.07/818.76 ms.
- No latency SLO was defined. The result does not qualify network ingress, browser sessions, worker capacity or production load.

### Предыдущий Codex Security review и adjudication кандидатов

Codex Security scan `4ccadd09-7b1c-4f35-8c34-a537cacbeb12` completed for snapshot digest `3472195e61fe7b450095aae97d245930a57a07276fe89633d2ec03fa289a2b60`. It records 0 reportable findings and three deferred candidates; the plugin warning says the working tree changed during the scan, so its result does **not** qualify the current tree.

1. **Body cap — locally remediated:** non-upload `/api/v1/` requests are buffered only up to 256 KiB before dispatch, then replayed. Multipart `POST /api/v1/author/assets` remains streamed to 101 MiB, requires exactly one numeric Content-Length (missing 411, malformed/duplicate 400, oversize 413), and still checks bytes read. Red/green regressions include non-consuming downstream, unknown length, content-type variants, replay, duplicate headers and a 5000-digit declared length. Focused suites: import 25/25 and dialogue 16/16; full Verify-All passed 221 API tests.
2. **Scanner coverage — current run confirmed:** `Scan-Secrets.ps1` enumerates Git cached+untracked files. Verify-All recorded `preserved_preexisting_next: true`; the secret/build scan passed on 1,421 candidate paths while the original `apps/web/.next` was temporarily renamed, then the original build was restored. No build contents were read or printed.
3. **Dialogue resource growth — locally bounded per subject:** at most three queued/running jobs are admitted across a subject's conversations, serialized by locking the subject row; rejected requests create no message/job and idempotent replay remains accepted. The PostgreSQL HTTP regression passed concurrently. A global ingress rate/backlog and retention policy for completed conversations remain external and block network pilot qualification (B07/B08).

Исторические Codex Security scans описывают только свои зафиксированные snapshots и не квалифицируют другие состояния дерева. Semantic review хранится отдельно от автоматического Verify-All отчёта; после новых изменений кода используйте scan, относящийся к актуальному diff.

Not completed by these automated checks: full owner-led authenticated journey; F01–F12 row-by-row reconciliation; real content/clinical review; live provider/paid spend; production hosting/HTTPS; print/paper scan; real pilot. Two earlier local login probes reached the receipt-managed API and returned generic `AUTH_REQUIRED`; their root cause remains unproven. At that point owner sign-in was unconfirmed; see the later owner-led check below. No credential value, hash, form value or cookie was read or persisted. Do not reset again.

## Focused verification after reader/recovery changes — 2026-10-11

Fresh commands in this update:

- `& '..\\..\\.venv\\Scripts\\python.exe' -m pytest tests/test_identity.py tests/test_identity_cli.py -q` from `services/api` — **30 passed**, one Alembic configuration deprecation warning.
- Ruff check and format check on the four changed Python files — **PASS**.
- `npm run typecheck` — **PASS**; `npm test` — **1 file, 2 tests passed**; `npm run lint` and `npm run format:check` — **43 files checked, no fixes/errors**.
- Targeted synthetic reader Playwright spec — **2 passed** against the already-running localhost server using a temporary config with `reuseExistingServer: true`. It confirmed the protected same-origin file request and `#page=1&view=FitH`; six screenshots are in `.private/ui-review/reader-recheck-3dc47e92551048be8afbb53b85702054/`. The headless screenshots show an empty native PDF frame and do not qualify PDF rasterization; the separate installed Chrome/Edge synthetic visual check above is the rendering evidence.
- `Check-Privacy.ps1` — **198 paths passed**; `Scan-Secrets.ps1` — **564 candidate paths passed**, with values suppressed; `git diff --check` — **PASS** after source and documentation changes.

The full runner was repeated after the documentation and handoff updates. An initial attempt stopped at Playwright because the owner-facing local web service already occupied port 3100; the receipt-managed app and database were stopped with `Stop-Local.ps1`, Bootstrap restored the verified project DB and passed, then Verify-All `d16d48c9359747c9a570ab005292a111` passed 14/14. `Start-Local.ps1` restored the local services under receipt `20261011T183730Z-f1a63b1e`; direct HTTP checks returned 200 for `/login` and `/api/v1/health`. A later owner-led check confirmed session access at `/learn`; the subsequent book landing was unavailable, so the rest of T16 and F01–F12 reconciliation remain open. No credential value, hash, form value or cookie was recorded.

## Owner-led T16 check — 2026-10-11

- **access — PASS:** the owner reported successful sign-in. In the existing browser tab, `/learn` rendered the normal empty state, “Сейчас нет курсов с активным доступом.” The page loads `/api/v1/me/learning`, whose handler depends on `get_subject`; the dependency returns 401 when no session subject exists. This confirms an authenticated session without reading profile details, credentials, or cookies.
- **book — BLOCKED:** `/books/ai-dentistry` rendered “Материал или право доступа недоступны.” This user-facing state does not distinguish missing landing metadata/material from a missing entitlement. No access code or grant was created and no content was imported.
- **context/source/exercise/state/author — NOT RUN:** no accessible book/course was available to continue the real UI path. Automated synthetic coverage remains separate evidence and does not replace these owner-led steps.
- F01–F12 reconciliation remains incomplete. Resume at `book` only after an approved, rights-cleared material and test entitlement are available in the local private contour. Do not repeat the password reset.

## Итог

T14 is **PARTIAL**, T15 is **PASS (synthetic structural only)**, and T16 is **PARTIAL**: session access passed, but the book step is blocked by unavailable material/access. `TECH_READY` remains `NOT_READY`; `CONTENT_READY` and `PILOT_READY` remain `BLOCKED_EXTERNAL`; `PILOT_VALIDATED` is `NOT_STARTED`.

## Latest owner-led T16 and auth CLI regression — 2026-10-11

The current local browser session passed `/learn`; `/admin` loaded a budget period with 0 ₽, no offers and no audit events; `/author` loaded with no materials, explicitly shared questions or submitted attempts. The synthetic book page `/books/synthetic-retrieval-00000101` displayed title/author and the marker “Synthetic fixture only; not source material.”; it asks for an issued code. No code was entered, no entitlement or content was created, and no reader bytes were accessed. `access`, the public synthetic book landing, and empty admin/author shells are checked; protected reader, `context/source/exercise/state`, author review flow and full F01–F12 reconciliation remain open.

Identity CLI changes are covered by fresh focused tests: `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_identity.py services/api/tests/test_identity_cli.py -q` — **36 passed**, one pre-existing Alembic deprecation warning. Ruff check passed on the four changed Python files. `create-admin` is restricted to development/test PostgreSQL loopback and provisions an isolated empty owner organization; the legacy bootstrap is fail-closed. Its attempt against the current local account returned a safe refusal because that admin already has an organization membership; a sanitized read-only aggregate confirmed the existing role, and no organization write occurred. No password, profile, cookie, access code or private content was read or recorded. The subsequent full Verify-All passed 14/14; the current diff security scan is still required.

## Latest full Verify-All after auth CLI change — 2026-10-11

`pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic` — **PASS**, run `5923b262c76145369a58aa2debe6cd1d`, all 14 steps. It passed 237 API tests (93 existing Alembic deprecation warnings), Ruff check/format, Biome lint/format (43 files), TypeScript, Vitest 2/2, Next production build, Playwright 19/19, privacy 1,081 paths, secret/build scan 1,447 candidate paths, dependency audit, and synthetic backup/restore. The pre-existing `apps/web/.next` was preserved and restored; the generated build and machine-readable report remain private under `.private/reports/`.

`Start-Local.ps1` then restored loopback services under receipt `20261011T193220Z-c670c045`. Direct HTTP checks returned 200 for `/login` and `/api/v1/health`; provider, paid AI and external content remain disabled. T16 is still PARTIAL: the previously confirmed owner access, empty admin/author shells, and marked public synthetic book page do not provide a readable edition or entitlement; no access code or content was entered or created. Protected reader, context/source/exercise/state, author review, and F01–F12 reconciliation remain open. No credential value, hash, cookie, or form data was read or saved.

## Previous owner-led T16, Verify-All, and diff scan snapshot — 2026-10-12

Этот блок сохраняет предыдущий срез и заменён следующей записью с более свежими тестами и diff scan.

The owner reported successful sign-in. The existing session was checked through the protected `/learn` page and admin routes: `/learn` showed no courses with active access; `/admin` loaded the current budget period with 0 ₽, no offers and no audit events; `/author` had no materials, shared questions or submitted attempts. The synthetic landing `/books/synthetic-retrieval-00000101` showed only public metadata with the explicit “Synthetic fixture only; not source material.” marker and asks for an issued access code. No code was entered, entitlement/content/role was not created, and no reader bytes were accessed. Thus access and the empty admin/author shells are confirmed; protected reader, `context/source/exercise/state`, substantive author review, and F01–F12 reconciliation remain open. Do not repeat password reset.

`pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic` — **PASS**, run `75a3d27c9cd3491d94b1f7d2c8cfeabc`, all 14 steps. It passed 258 API tests (97 Alembic warnings), Ruff check/format, Biome lint/format (43 files), TypeScript, Vitest 2/2, Next production build, Playwright 20/20, privacy 1,081 paths, secret/build scan 1,447 candidate paths, dependency audit, and synthetic backup/restore. The run corrected the OpenAPI health-path expectation from 57 to 58 and applied Biome/Ruff formatter changes found during verification. The pre-existing `apps/web/.next` was preserved and restored; the generated build and machine-readable report remain private under `.private/reports/`.

`Start-Local.ps1` restored the loopback services under receipt `20261011T210618Z-bcfa04cf`; the web app and API health returned HTTP 200. Provider, paid AI and external content remain disabled. OpenAPI is currently 58 paths; `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` is the targeted consistency check.

Codex Security diff scan `977d4a62-e025-47e4-aacb-de0725c6e7b5` completed with 0 reportable findings and complete coverage over nine changed-source rows. Its report is `C:\Users\user\.codex\state\plugins\codex-security\scans\SOKRAT\121429b6178bec11a3e0a4a9452f00bd5e157b56_20261011T204316Z_gon5wouu\report.md`; snapshot digest `codex-security-snapshot/v1:sha256:ff60924cd986421a80302bd50a573c2f7705ba4a931141869488b922b8fca3c2`. The snapshot predates only the test expectation correction and formatter-only changes above, which passed Verify-All and did not change runtime authorization behavior. Production ingress, actual content/rights, real user data, browser storage and deployed configuration were not inspected.

## Latest owner-led T16, Verify-All, and security diff review — 2026-10-12

The owner confirmed successful sign-in. In the existing session, `/learn` showed no active courses, `/admin` showed the current budget period at 0 ₽ with no offers/audit events, and `/author` showed no materials or shared work. The synthetic landing `/books/synthetic-retrieval-00000101` displayed only marked public metadata and asks for an issued code. No code was entered, entitlement/content/role was not created, and no reader bytes were accessed. Protected reader, `context/source/exercise/state`, substantive author review and complete F01–F12 reconciliation remain open. Do not repeat password reset.

`pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic` — **PASS**, run `026683fb7ed84cf4bac60a36ca396efd`, all 14 steps: 260 API tests (99 Alembic warnings), Ruff check/format, Biome lint/format (44 files), TypeScript, Vitest 4/4, Next build, Playwright 21/21, privacy 1,080 paths, secret/build 1,446 candidates, dependency audit, and synthetic backup/restore. Restore checksum matched `22fa3d8355a4fef853efa1fb7fc20e08da7256b422c23f4a63ffd2980092d6f4`. The pre-existing `apps/web/.next` was preserved and restored; build/report remain under `.private/reports/`. OpenAPI 3.1 has 58 paths.

`Start-Local.ps1` restored web/API under receipt `20261011T214828Z-ac58d396`; `/`, `/login`, same-origin API health and direct API health returned HTTP 200. Focused web security E2E passed 2/2 and API header tests passed 2/2, covering the local header behavior. Codex Security diff scan `8dfdadf4-22da-4342-a098-f2bc62829798` reported 0 reportable findings among 12 changed review items; scan coverage is partial and does not constitute a full project baseline audit. Production ingress, actual content/rights, real user data, browser storage, and deployed configuration were not inspected. No credential value, password hash, cookie or access code was read or recorded.

## 2026-10-12 T14-E persistent sensitive-action throttling and diff scan

TDD added shared, persistent failed-attempt limits for invite acceptance, password reset and activation-code redemption. Known tokens use a purpose-separated HMAC bucket keyed by subject and `request.client.host`; unresolved tokens use a purpose-specific peer bucket. Five failed attempts per 15 minutes are allowed; the next failed request returns generic 429. Raw codes, tokens and peer addresses are not persisted. Successful business changes and bucket clearing commit together; failed activation redemption rolls back before recording its attempt. Same-owner successful redemption remains idempotent.

Verification: focused `test_identity.py` + `test_access.py` — **42 passed**; full API suite — **264 passed** with 99 existing Alembic deprecation warnings; Ruff, `Export-OpenApi.ps1 -Check` (58 paths), `Check-Privacy.ps1` (203 paths) and `git diff --check` passed. Full Verify-All was not rerun because loopback services 3100/8100 are active in the owner's browser session; the request to stop/restart only these project services is awaiting an answer. No service was stopped.

Codex Security diff scan `9c4b4dcd-46f7-4908-9ac6-efca50a2c053` completed against snapshot `codex-security-snapshot/v1:sha256:1361772ee78138a95e6babfbfe880fe274d42ff625ae0bcac5ff4efb449541ff`: 15 source review items, **0 reportable findings**, partial coverage. A deferred candidate notes `script-src 'unsafe-inline'` in `apps/web/next.config.ts:23`; no injection source-to-sink was found in the changed diff, but unchanged rendering paths and production edge headers were not reviewed. Report: `C:\Users\user\.codex\state\plugins\codex-security\scans\SOKRAT\121429b6178bec11a3e0a4a9452f00bd5e157b56_20261011T231328Z_il2_tg3i\report.md`. Production ingress/HSTS, full repository XSS baseline, database/deployment state and real content/rights remain unverified.

The owner said sign-in was ready. In the existing Chrome tab, `/admin` loaded the current 0 ₽ budget and showed no published resources in the organization; no offer or activation code could be created. No code was entered and no entitlement, content or role was added. T16 remains PARTIAL at the protected book step; do not repeat password reset or create access/content to bypass the missing fixture.

## Latest full Verify-All after persistent throttling — 2026-10-12

The first fresh run b60f15dd0cce42198db4c0160ee9970a passed all 264 API tests, then stopped at Python formatting because Ruff found one formatting-only line in services/api/sokrat/modules/identity/throttle.py. Applied the project Ruff formatter to that file and checked all 99 Python files; the final full rerun passed.

pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic — PASS, run 48bd0b20c35d44749468e5478eccc1cb, all 14 steps. Evidence: 264 API tests (99 existing Alembic deprecation warnings), Ruff check/format, Biome lint/format (44 files), TypeScript, Vitest 4/4, Next production build, Playwright 21/21, privacy 1,079 paths, secret/build scan 1,445 candidates, dependency audit (no high/critical npm advisory and no pip-audit findings; local sokrat-api is excluded as not a PyPI package), synthetic backup and restore. Restore checksum: 4e6818087a4e657e16ecbdbf615f2de3f5902079eeea2342f8f1321a45311eb8.

The pre-existing apps/web/.next was preserved and restored; generated output remains private at .private/reports/next-build-48bd0b20c35d44749468e5478eccc1cb. Full runner JSON: .private/reports/verify-48bd0b20c35d44749468e5478eccc1cb.json. The verification secret scan printed no values.

Stop-Local.ps1 and Start-Local.ps1 restored only receipt-verified SOKRAT services and preserved the project database volume. Current receipt: 20261011T235416Z-86123a3e. Web and API health returned HTTP 200. In the existing authenticated Chrome session, /admin reloaded with a 0 ₽ budget and no published books/courses, offers, or audit events. T16 remains PARTIAL because no readable synthetic edition or test entitlement is available; no code, entitlement, content, or role was created and password reset was not repeated. After the documentation update, Check-Privacy.ps1 passed 203 paths, Scan-Secrets.ps1 passed 569 candidates without printing values, the deployment manifest parsed, and git diff --check exited 0.

## 2026-10-12 focused verification, security review, and live admin check

Current-source focused verification before the web-only CSP follow-up: API pytest 264/264 (99 existing Alembic deprecation warnings); Playwright E2E 21/21 using the already-running loopback services; Vitest 4/4; TypeScript typecheck, Biome lint/format, and Ruff check/format passed. Responsive UI assertions exercised 360/768/1440 widths. Screenshots use unique UUID output folders, including Playwright's outputDir; prior evidence is not overwritten. The full Verify-All run 48bd0b20c35d44749468e5478eccc1cb was not repeated to avoid stopping the owner's authenticated local session.

Codex Security diff scan 4eb65a6f-5dfa-4b08-8d8e-0189aeba6833 reviewed 26 source-like changed items and reported 0 reportable findings with partial coverage. It was superseded by the current snapshot scan recorded below.

After the owner said sign-in was ready, the live Chrome accessibility tree for /admin showed the authenticated organization administration scope, 0 ₽ current usage, no published book/course, no offers, and no audit events. The supplied screenshot of / is the public landing page and displays “ВОЙТИ”; it does not replace the protected /admin evidence. No book bytes, access code, entitlement, content, or role were created or accessed. T16 remains PARTIAL at the protected book step; continue only when a permitted readable synthetic edition and ordinary test entitlement are available.

## CSP nonce follow-up and completed diff scan — 2026-10-12

The web proxy now creates a fresh 24-byte random nonce for each page request, discards any browser-supplied `x-nonce`, forwards the CSP request header to Next for nonce-aware rendering, and returns the same CSP in the response. `connection()` forces request-time rendering. Production `script-src` has nonce plus `strict-dynamic` without `unsafe-inline` or `unsafe-eval`; development-only `unsafe-eval` and WebSocket connections remain. `style-src unsafe-inline` is retained for current UI compatibility. API and web security headers are covered on success/error paths; local HTTP does not qualify HSTS.

Verification recorded for the web follow-up: Vitest/security suite **6/6**, TypeScript typecheck, Biome lint and format, isolated production build, production Playwright **22/22**, and development Playwright **22/22** against the already-running 3100 server. The 3100/8100 owner services were left running. Full Verify-All was not rerun; API pytest **264/264** (99 existing Alembic deprecation warnings) had passed before this web-only CSP change.

Codex Security diff scan `694c781f-39fd-439c-8f7f-06e1f1e3a12f` is completed and sealed, with 0 reportable findings, complete coverage of the selected 29 source-like changed review items, and no full-repository baseline claim. Report: `C:\Users\user\.codex\state\plugins\codex-security\scans\SOKRAT\121429b6178bec11a3e0a4a9452f00bd5e157b56_20261012T013005Z__8u9u47b\report.md`; review receipt is in the adjacent `artifacts\diff-review.md`. Production ingress, HSTS, trusted client-IP chain, distributed limits, retention, backup, and deployment controls remain unverified. The current browser tool saw an open `/admin` tab but timed out while reading its accessibility state; the owner has confirmed sign-in, and earlier live UI evidence remains recorded above.

After this handoff documentation update, git diff --check exited 0 (Git emitted only existing LF-to-CRLF advisory warnings); Check-Privacy.ps1 passed 204 paths and Scan-Secrets.ps1 passed 570 candidate paths without printing values. No product code changed during this documentation-only update, and the full Verify-All was not rerun while the owner session remained active.

## 2026-10-12 post-review security fixes

The independent branch review found that an admin could issue a reset token for an active subject in another organization, and that session-dependent `GET /books/{slug}` and `GET /editions/{id}/manifest` lacked private cache headers. Reset issuance now derives the administrator's single organization from server-side membership and requires the target to belong to that organization; an out-of-scope target receives 404 without a reset-token row. Both metadata routes now return `Cache-Control: private, no-store` and `Vary: Cookie`. `docs/CONTRACTS.md`, `docs/SECURITY_AND_COST.md`, and the OpenAPI operation describe the reset scope.

TDD evidence: the cross-org test first failed because the old route returned 201; the metadata test first failed because `cache-control` was absent. Both tests pass after their fixes. The full API suite on current code passed **266/266** with 99 existing Alembic path-separator deprecation warnings. Ruff check/format passed; `git diff --check` exited 0 with only LF-to-CRLF advisories; Check-Privacy passed 206 paths; Scan-Secrets passed 572 candidates without printing values; OpenAPI 3.1 validation and TypeScript schema match passed (58 paths). An independent read-only follow-up review confirmed both fixes and found no bypass in the examined routes/tests; it was not a full line-by-line or production review.

The full Verify-All was not rerun because the owner's authenticated local services/session remain active. No content, entitlement, access code, role, or password was changed during these fixes. T16 remains PARTIAL pending a permitted readable synthetic edition and an ordinary test entitlement; real content, external provider, production hosting, ingress and retention remain unqualified.

After updating the OpenAPI operation text, the first `Export-OpenApi.ps1 -Check` correctly reported a stale generated TypeScript schema. `Export-OpenApi.ps1` refreshed the generated file; the subsequent `-Check` passed. `npm --prefix apps/web run typecheck` passed and `npm --prefix apps/web test` passed 6/6. Live read-only requests to `http://127.0.0.1:3100/` and `http://127.0.0.1:8100/api/v1/health` returned HTTP 200. The owner services were left running.

## 2026-10-12 T16 synthetic reader demo follow-up

Added an opt-in `seed-synthetic-demo --login <admin-login>` CLI command and a clearly synthetic, non-medical fixture. It requires an active administrator with one unambiguous organization, development/test PostgreSQL on loopback, and storage resolved inside `.private`. The command creates a one-page image-only PDF, a published synthetic book/edition for the local reader route, three synthetic source fragments, and draft-only course/lesson/exercise publications. It creates no account, role, offer, activation code, entitlement, or reader membership. Existing content conflicts stop the command; repeated runs are idempotent and preserve human workflow metadata.

Verification: `test_identity_cli.py` plus `test_synthetic_demo.py` passed **30/30**; the full API suite passed **272/272** in 180.67s with 100 existing Alembic `path_separator` warnings. Ruff check passed, and Ruff format check reported the four touched Python files already formatted. The isolated test verified PDF readability, hash, private storage, no access/role side effects, idempotency, and preservation of published/review states. A local read-only metadata check confirmed the generated PDF resides under `.private` and its SHA-256 matches `BookEdition.content_hash`. `GET /books/<synthetic-demo-slug>` and `/api/v1/health` returned HTTP 200.

The authenticated owner `/admin` view contains the synthetic edition. Through that normal UI, one inactive 1-day offer titled `SYNTHETIC TEST ONLY — локальная проверка чтения` was created with `book.read` only and no download capability; its terms explicitly identify synthetic content. It is inactive, so the UI keeps code issuance unavailable. A database verification confirmed one inactive synthetic offer, zero activation codes, zero entitlements, and zero reader memberships. The authenticated `/author` view shows course, lesson, and exercise as drafts; the human review queues are empty. No offer activation, code issuance/redemption, publication, protected reader access, or entitlement creation was performed. Owner approval is needed before those permission-changing steps. Full Verify-All was not rerun while the authenticated owner services remain active.

## 2026-10-12 follow-up verification and reader-state check

Fresh read-only checks on the current working tree passed: `Export-OpenApi.ps1 -Check` validated OpenAPI 3.1 with 58 paths and a matching generated TypeScript schema; `Check-Privacy.ps1` passed 209 paths; `Scan-Secrets.ps1` passed 575 candidates without printing values; `git diff --check` exited 0 (Git emitted only LF-to-CRLF advisory warnings). No product code changed during these checks.

The local authenticated `/learn` view displayed the expected empty state, “Сейчас нет курсов с активным доступом”; `/admin` still showed the one-day synthetic offer as inactive and `/author` showed draft-only course/lesson/exercise with empty human-review queues. This confirms sign-in and the no-access state only. No code, entitlement, reader membership, publication, or content change occurred. Full Verify-All remains deferred while the owner’s loopback session is in use; the existing full API result is 272/272 and the focused CLI/seed result is 30/30 as recorded above.

## 2026-10-12 owner-authorized synthetic offer and code issuance

The owner explicitly authorized activation of the synthetic-only one-day `book.read` offer with download disabled and issuance of one single-use reader code. Through the authenticated `/admin` UI, the offer was saved as active version 2; the UI tree showed the active flag, `book.read`, one-day duration, download unchecked, and the `AccessOfferUpdated` audit event. The code form confirmed “Код активации создан. Повторный запрос не раскроет его повторно.” At this issuance checkpoint no redeem had occurred and no entitlement or reader membership existed; the optional code-expiration field was blank, so the code had no scheduled expiry while the resulting access duration was one day. The later post-redeem note below supersedes the access state and records a correction about the code value appearing in a subsequent accessibility tool output. Do not refresh/close the admin tab before the owner uses the code, do not write the code into project files or chat, and do not redeem without separate explicit owner authorization. This browser action adds no new test evidence; Full Verify-All remains deferred while the owner's loopback services are in use.

The isolated backup/restore pair also passed independently: `Backup-Test.ps1` created only its synthetic-only backup; `Restore-Test.ps1 -Backup <that exact artifact>` restored into its run-specific temporary database and matched database-row and file hashes. Run ID `383f159ee82b409ca7f28f4e7f0772b2`; the restore database was dropped by the script. Fresh `T14-SyntheticLoad.py` passed 30 concurrent sessions / 180 of 180 HTTP 200 in 1.507s (observed p95 513.45ms); report `.private/reports/t14-load-1ef070632cf84f27825f3e5ae3c59495.json`. This is synthetic in-process evidence, not production load qualification.

## 2026-10-12 privacy-message correction

Current source renders `PatientDataWarning` immediately before both the dialogue question and free-text exercise fields. A focused static review also confirmed that the API refusal code `PERSONAL_MEDICAL_ADVICE_BLOCKED` is returned before persistence, while the web client previously mapped it to a generic message claiming the question had been saved. A new Vitest regression failed 2/2 on that inaccurate message, covering both the explicit refusal and an unknown `SERVICE_UNAVAILABLE` outcome. The client now clearly says the blocked request was not saved and asks for a fictional learning example; unknown submission state is reported as unknown rather than successful.

Verification: focused Vitest passed 2/2; full web Vitest passed 8/8; TypeScript typecheck, Biome lint, and Biome format check passed. The existing same-key retry E2E passed 1/1 against the active localhost server. Its temporary config is `.private/tmp/playwright-current-f9dfe9dc99d74a46baadaa0f6dd4fc25.cjs`, and output is under `.private/reports/playwright-current-f9dfe9dc99d74a46baadaa0f6dd4fc25`; the command to remove the temporary config was rejected by the shell policy, so it was left under ignored `.private/tmp`. No patient data or external provider was used. Full E2E and Verify-All were not run while the owner’s session remains active.

## 2026-10-12 T04 PDF text-operand cap — earlier checkpoint

The current `pypdf` layout extraction returned a complete page string before the importer applied its 100,000-character slice. A synthetic 100,001-character PDF test first failed because no pre-assembly visitor was installed; after adding the page cap, a second red assertion verified that the recorded parser version also had to change. PDF parser v2 now uses pypdf plain extraction with `visitor_operand_before`, truncates text-showing operands before pypdf assembles its result, preserves the bounded prefix, and marks any truncation `needs_review`. Per-page and per-import raw text-operand budgets are 100,000 and 20 million units; stored extraction remains limited to 100,000 characters per fragment and 20 million total. `PARSER_VERSION` is now `sokrat-import-2` so old and new extraction results do not share an idempotency fingerprint. Plain extraction follows PDF content-stream order and may preserve spatial layout less accurately; imported content remains draft/review-only.

Verification at that earlier checkpoint: the focused regression passed; the API suite passed **273/273** (100 existing Alembic `path_separator` deprecation warnings); Ruff check/format passed for the API project; OpenAPI 3.1 validation and generated TypeScript schema match passed with 58 paths. The live web/API health endpoints remained HTTP 200. Both local services ran without autoreload and were left running; the parser change was on disk and would load only after a controlled restart. Full Verify-All was not run while owner services remained active. No paid provider or real book was used.

Residual limitation at this checkpoint: pypdf materializes the decompressed page content stream and its operations before invoking the visitor, and the worker had no hard process memory cap. This was addressed by the later follow-up below. Public processing of untrusted PDFs remains unqualified; T14 remains PARTIAL and TECH_READY remains NOT_READY.

## 2026-10-12 T14 parser-child memory ceiling

Added a 1 GiB per-parser-child memory limit before source parsing. The Windows implementation creates a Job Object with `JOB_OBJECT_LIMIT_PROCESS_MEMORY` and assigns the parser child; the handle remains open for the child's lifetime. The Windows path was exercised on this host. The source-extracted POSIX helper ran in Ubuntu WSL and applied `RLIMIT_AS` without raising a stricter existing limit; a 128 MiB limit caused a 256 MiB allocation to fail. The same numeric ceiling uses different OS accounting: Windows limits process committed memory, while POSIX limits virtual address space, so cross-platform equivalence is not claimed. The full project pytest worker suite was unavailable in WSL because pytest is not installed. If the limit cannot be established, parsing fails closed with `parser_memory_limit_unavailable` before reading the source.

POSIX probe evidence: `wsl.exe --exec python3 -m pytest --version` returned `No module named pytest`. Without installing anything, a transient child compiled the current source's `_apply_parser_memory_limit` function with a minimal `ImportFileError` stub, applied 128 MiB, and attempted a 256 MiB bytearray. Result: `child_exit=0; RLIMIT_AS=134217728,134217728`; the child caught `MemoryError` as expected. This verifies the current helper's POSIX branch in the local Ubuntu WSL runtime, but not the full worker module or pytest suite there.

TDD evidence: the child-process allocation test first demonstrated enforcement; the CLI ordering regression verifies the limit call precedes `parse_source`; the fail-closed regression was observed RED before restoring the setup call, then all three focused tests passed. The complete API suite passed **276/276** with 100 existing Alembic `path_separator` warnings. Ruff check and format passed across the API project; `git diff --check` exited 0. No paid provider or real book was used.

This limits parser-process memory after the OS starts the child, while pypdf still expands/materializes streams inside that process before visitor callbacks. It does not qualify hostile public PDFs, production deployment, or the full worker test suite on Linux. T14 remains PARTIAL. The live no-autoreload owner services were left running; the worker change takes effect at its next controlled start. Full Verify-All was not run while the owner session was active.

## 2026-10-12 owner session recheck

Read-only inspection of the already-open Chrome tabs confirmed that the owner session is currently authenticated: `/learn` renders the learner cabinet and its expected empty state, and `/admin` renders the organization admin area. The current admin view shows the synthetic edition, a single one-day `book.read` offer marked inactive, download disabled, and the synthetic-only terms. No control was changed; the offer remains inactive and no code was issued or redeemed. The user-supplied screenshot shows the public landing page in another tab. The authenticated route evidence is the browser UI tree, not that screenshot.

After these documentation updates, `Check-Privacy.ps1` passed 210 paths and `Scan-Secrets.ps1` passed 576 candidates with values suppressed. `git diff --check` exited 0; Git printed only its existing LF-to-CRLF advisories. The full Verify-All remains deferred while the owner’s local services are active.

## 2026-10-12 public homepage responsive smoke

Read-only Playwright smoke used the installed `@playwright/test` package and the existing Chrome channel; no browser was installed. Against the already-running `http://127.0.0.1:3100/`, CSS viewports 360, 768, and 1440 each returned HTTP 200. At each width the main heading was visible, `documentElement.scrollWidth` equaled the viewport, and no page errors were observed. Full-page screenshots: `.private/reports/visual-b2933dc311894bf783148da534540b88/landing-360.png`, `landing-768.png`, and `landing-1440.png`. The initial Playwright-bundled Chromium launch was unavailable, so this smoke used the preinstalled system Chrome without downloading or installing anything. This verifies only the public homepage; authenticated reader/author/admin screens and T16 remain open.


## 2026-10-12 T16 focused access and synthetic restore checks

Focused acceptance command ran 13 API tests across access, retrieval, provider and budget contracts: **13 passed**. Coverage included same-owner redemption idempotency, concurrent redemption attempts, read-without-download, guest file denial, video-bundle scope, two-course retrieval isolation, disabled-provider zero calls, no retry after ambiguous provider failure, parallel budget stop/slot limits, and cross-process paid-slot coordination. This is automated fixture-contract evidence; it did not redeem the owner-facing UI code.

A fresh Backup-Test.ps1 followed by Restore-Test.ps1 -Backup <exact generated private dump> passed against the verified local SOKRAT Postgres container. The run used a newly named database with one synthetic marker row and a synthetic file; dump transfer, restored row, and file hashes matched. The script dropped its run-specific restore database and removed temporary container files. Its generated synthetic backup, manifest, and redacted restore report remain under ignored .private/reports/. This does not qualify production backup, retention, RTO/RPO, or disaster recovery. Full Verify-All.ps1 -Mode Synthetic was not run because the owner's authenticated web/API services remain active; no service was restarted.

## 2026-10-12 T16 post-redeem reader-session check

**Owner clarification (12.10.2026, historical):** the code was redeemed in another account. The `invite_required` result belonged to the different account used for that check and was expected. The 13.10.2026 checkpoint at the top supersedes the suggested next step: the owner authorized one new synthetic-only code through the ordinary UI, not yet issued. No password reset is authorized.

The owner authorized redeeming the single-use synthetic access code through the normal UI. Fresh `/admin` UI evidence shows `CodeRedeemed` and `EntitlementGranted` for the active version 2 one-day `book.read` offer (download disabled). The book check in a different account displayed `invite_required` and no “Читать книгу” link. The owner later confirmed that this account was not the one that redeemed the code, so the result is expected and does not indicate a subject-binding defect. `/learn` shows no active courses; this does not prove that the protected book is readable.

Focused verification: `& '..\..\.venv\Scripts\python.exe' -m pytest tests/test_access.py::test_book_landing_hides_edition_until_subject_has_read_access -q` from `services/api` passed **1/1** with one existing Alembic `path_separator` deprecation warning. The fixture applies migrations in an isolated temporary PostgreSQL schema and verifies the same-reader login→redeem→book flow. The owner-facing reader check remains to be completed under the account that redeemed the code.

Correction to the issuance note above: a prior accessibility snapshot included the one-time code value in tool output. The code is now redeemed and consumed; its value was not saved in project files or this report. After this documentation sync, `Check-Privacy.ps1` passed 211 paths, `Scan-Secrets.ps1` passed 577 candidate paths with values suppressed, the manifest JSON/state check passed, and `git diff --check` exited 0 (Git emitted only existing LF→CRLF advisories). Do not repeat redemption, issue another code, or reset credentials. No book content was opened, no product code was changed, and the local services were not restarted. The owner clarified that redemption happened under another account; the next step is to sign into that account and verify the synthetic reader path. Full Verify-All remains deferred while the owner's local services are active.

## 2026-10-12 current working-tree Codex Security diff review

Scan ab0def5c-fa3b-4356-9f16-6d6117a0fb73 completed and was sealed with complete coverage of the selected 43 changed files and **0 reportable findings**. The same-owner conversation-cursor metadata and conditional Playwright reparse-point candidates were ignored after attack-path analysis; an unbounded organization-scoped admin resource list was suppressed for the approved small pilot, with pagination or a server-side maximum recommended before catalog scale-up. The review was static only: no application, tests, services, network, .private, .env, browser profiles, credentials, database contents, or deployment environment were accessed. This is a working-tree diff review, not a full-repository baseline or production qualification. The readable report and SARIF were generated in the local Codex Security scan store, outside the repository.

**Read-only loopback check 2026-10-12:** GET http://127.0.0.1:3100/ returned HTTP 200 and GET http://127.0.0.1:8100/api/v1/health returned HTTP 200. No authenticated page was accessed and no service was restarted; this does not complete the reader walkthrough.

## 2026-10-12 full frontend regression after login navigation repair

The first full Playwright run after the login redirect fix passed 25/27 and exposed two stale admin API mocks: `getAdminAudit()` requests `/api/v1/admin/audit?limit=100`, but both mocks matched only the URL path. The unmocked request returned an unauthenticated response in an isolated browser, so the shared `Promise.all` reload did not populate offer/resource state. Updated both test routes to accept the query string and added an assertion that the audit request retains `limit=100`. Focused admin E2E passed **2/2**; the full suite passed **27/27** against the already-running localhost server.

Fresh frontend checks: Vitest **17/17**, including nine `resolveLoginDestination` cases for local and unsafe `next` values; TypeScript passed, and Biome lint/format passed for 50 files. E2E used isolated browser contexts and synthetic API mocks. No real account, production backend, book content, browser storage, or credentials were used. The owner still needs to refresh `/author`, sign in through `/login` under the account that redeemed the one-time code, and verify the synthetic book route. Full Verify-All remains deferred to avoid disrupting the local browser session.

## 2026-10-12 T16 login navigation regression

The owner reported that sign-in appeared to loop between `/` and `/login`. The UI returned successful login and invitation activation to `/`, the public landing page that always displays “Войти”; the book page also discarded its destination in both login links. The flow now defaults successful login and activation to `/learn`, validates any `next` as a safe same-origin path, and keeps the book slug through the login form. The path resolver rejects external, protocol-relative, backslash, and `/login` destinations.

| Check | Result |
|---|---|
| `npm run e2e --workspace @sokrat/web -- e2e/auth.spec.ts e2e/reader.spec.ts` with process-scoped `SOKRAT_E2E_REUSE_SERVER=true` | **9/9 passed** against the already-running local server; all identity calls were synthetic Playwright mocks |
| `npm run test --workspace @sokrat/web` | **8/8 passed** |
| `npm run typecheck --workspace @sokrat/web` | Passed |
| `npm run lint` and `npm run format:check` | Passed; Biome checked 49 files |
| `Check-Privacy.ps1` / `Scan-Secrets.ps1` | Passed 212 paths / 578 candidate paths; scan values suppressed |
| `git diff --check` | Exit 0; Git emitted only existing LF-to-CRLF advisories |
| Read-only GET `/`, `/login`, `/author`, `/api/v1/health` | All returned HTTP 200 |


## 2026-10-13 local runtime recovery after computer restart

The owner reported Chrome `ERR_CONNECTION_RESET` at `/author` and that `/` also did not open after a computer restart. A local port check immediately before startup found no listeners on 3100 or 8100. Ran `pwsh -NoProfile -File scripts/Start-Local.ps1`; it completed with `SOKRAT local services are ready`, using receipt `20261013T063450Z-f51e59b9`. The script's built-in readiness checks returned HTTP 200 for `http://127.0.0.1:8100/api/v1/health` and `http://127.0.0.1:3100/`. This shows the project services are running after the restart and is consistent with the browser reset being caused by stopped local services; Chrome must still be refreshed manually to verify rendering. Fresh checks after startup passed: full API suite 279/279 (102 existing Alembic deprecation warnings), Vitest 17/17, TypeScript, Biome lint/format for 50 files, Ruff check/format, OpenAPI 3.1/58 paths with matching schema, and dependency audit. Post-update `Check-Privacy.ps1` passed 213 paths, `Scan-Secrets.ps1` passed 579 candidates without printing values, and `git diff --check` exited 0. No authenticated page, browser storage, credentials, or book content was accessed. No migration, credential reset, code redemption/reissue, commit, push, or publication was performed. Full Verify-All remains deferred while local services are running.

## 2026-10-13 Codex Security working-tree diff review

Scan `f7a89d7f-3d0b-4e50-9cc3-f66228b9fd99` completed for selected snapshot `121429b6178bec11a3e0a4a9452f00bd5e157b56` (digest `codex-security-snapshot/v1:sha256:edf0fb24690750627bd094e4b5e2e452da5920a526150765ca7a88c4867c0a49`). It reviewed 47 security-inventory rows, including an independent frontend review; **0 confirmed vulnerability candidates survived**. Coverage is partial because one production-deployment evidence task is external. This was static source review only: no tests or services were run; `.private`, `.env`, databases, browser profiles/live session, credentials, protected content, and deployment state were excluded. Production ingress/TLS, trusted client IP, distributed rate limits, retention, backup access, and filesystem ACLs remain unverified. Report and SARIF are in the local Codex Security scan store, outside the repository: `C:\Users\user\.codex\state\plugins\codex-security\scans\SOKRAT\121429b6178bec11a3e0a4a9452f00bd5e157b56_20261013T071525Z_o0tuq23o\report.md`. This review does not replace Verify-All or close T14/T16.

## 2026-10-13 Verify-All runtime gate

A read-only port check observed listeners on `127.0.0.1:3100` and `127.0.0.1:8100`. Static inspection of `scripts/Verify-All.ps1` confirmed it accepts only `-Mode Synthetic`, has no option to skip the build, and moves `apps/web/.next` before `npm run build`. The full runner was not invoked while the owner's localhost session may be active. No service was stopped or restarted. After the owner is finished with localhost, run `pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic`; this report does not claim that run passed.

## 2026-10-13 API identity cache hardening

Sensitive identity responses (CSRF/session, `/me`, invitation/reset-token issuance) and shared API errors now require and emit `Cache-Control: private, no-store`. The OpenAPI contract documents this policy, and `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` confirms the generated TypeScript schema matches (OpenAPI 3.1, 58 paths).

| Check | Result |
|---|---|
| Focused cache-policy, identity, error and contract tests | **15/15 passed** |
| Complete `services/api` pytest suite | **282/282 passed**, 103 existing Alembic path-separator deprecation warnings |
| Ruff check and format | Passed; 102 files already formatted |
| `Check-Privacy.ps1` | Passed, 213 paths |
| `Scan-Secrets.ps1` | Passed, 579 candidate paths; values suppressed |
| `git diff --check` | Exit 0; Git emitted LF-to-CRLF advisories only |

The initial complete suite run had one failure in the existing first-admin CLI test. An ordered two-test reproduction showed that the new invitation/reset-token test seeded an administrator into the module-shared schema; the CLI test passed alone. The issuance test now uses a separate disposable PostgreSQL schema, and the full suite passes. No production code behavior was weakened. This API-only checkpoint preceded the full synthetic Verify-All run recorded below; the local browser/account state was not operated.

## 2026-10-13 Verify-All synthetic run b94fc4620b324f4fbd685005b5dfffe4

`pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic -ReuseLocalWebServer` passed all 14 steps. API pytest 282/282; Ruff check/format, Biome lint/format, TypeScript, Vitest, isolated Next build, Playwright E2E, privacy path check, secret/build scan, dependency audit and synthetic backup/restore all returned exit code 0. Existing `apps/web/.next` was present before the run and remained in place. The generated build used unique `.next-verify-b94fc4620b324f4fbd685005b5dfffe4` and was saved privately to `.private/reports/next-build-b94fc4620b324f4fbd685005b5dfffe4`. Playwright reused the active loopback web server only after `/api/v1/health` returned HTTP 200, `status=ok`, and `X-Content-Type-Options: nosniff`; tests ran in an isolated browser with synthetic API mocks. Full report: `.private/reports/verify-b94fc4620b324f4fbd685005b5dfffe4.json`.

The web/API health check still returns HTTP 200 after the run. No authenticated browser tab, credentials, user session, protected book text, real content, or external provider was accessed. No account, membership, code, or entitlement state was changed by this verification. The earlier runner deferral was superseded by this isolated-build run. T16 and F01–F12 remain PARTIAL because the owner has not completed the authenticated reader journey.

## 2026-10-13 local service restart and reader handoff

A later read-only port check found no listeners on the SOKRAT web/API ports. The scoped launcher `pwsh -NoProfile -File scripts/Start-Local.ps1` started the project services and returned receipt `20261013T091541Z-a82879b3`. Follow-up GET checks for `http://127.0.0.1:3100/` and `http://127.0.0.1:8100/api/v1/health` both returned HTTP 200 and `X-Content-Type-Options: nosniff`. No authenticated route or browser session was accessed. After this documentation update, `Check-Privacy.ps1` passed 215 paths, `Scan-Secrets.ps1` passed 581 candidate paths with values suppressed, and `git diff --check` exited 0 (only Git line-ending advisories were filtered from display). The owner authorized one replacement synthetic-only code and its redemption; it remains unissued until an accessible reader account is selected. Browser Security Policy prevents Codex from operating the authenticated UI, so the next manual action is to open `/admin` and report whether the panel or login screen appears. No code, account, membership, or entitlement state was changed.

The latest T14 visual run captured 30 synthetic screenshots across 10 routes at 360/768/1440. The contact sheet `.private/ui-review/t14-00e3eefa-dead-479d-952e-05e8be487b8d/contact-sheet-20261013.png` was reviewed; selected full-resolution screens were also reviewed. The general visual fixture intentionally returns `AUTH_REQUIRED` for `/admin` and `/author`; separate mocked E2E runs capture successful states for both. The matrix asserts no horizontal overflow. This is synthetic visual evidence only and does not replace the owner-authenticated T16 review.

## 2026-10-13 dialogue-mode isolation and PDF page-context regressions

An independent read-only review found that a delayed older-mode history/submission response could arrive after switching dialogue modes, and the PDF reader lacked a page-context action when a page had no selectable text fragment. Added generation-guarded dialogue writes, an explicit PDF page selector, and a page-context action. The API still resolves page context only to a unique published processed fragment and rejects a page with no such fragment before queueing; the browser reports that denial without claiming the question was saved. `SECURITY_AND_COST.md` now also matches the implemented parser-child memory cap and documents the OS-specific accounting boundary.

The regressions were observed RED before the fixes. Focused Playwright checks then passed **4/4** (delayed pagination mode switch, delayed submission mode switch, page-context submission, and textless-page denial); focused API checks passed **2/2** for page-context resolution and missing-page denial. The existing dialogue E2E also checks the selected PDF page locator and 360/768/1440 layout.

Fresh `pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic -ReuseLocalWebServer` passed **14/14** under run `55b5f42f4931479880cea603633e8d4a`: API pytest **283/283** (104 existing Alembic warnings), Playwright **30/30**, Vitest **23/23**, Ruff check/format, Biome lint/format, TypeScript, isolated Next build, privacy scan (**215 paths**), secret/build scan (**581 candidates**, values suppressed), dependency audit, and synthetic backup/restore. The existing `apps/web/.next` was preserved; the new build is private at `.private/reports/next-build-55b5f42f4931479880cea603633e8d4a`, and the report is `.private/reports/verify-55b5f42f4931479880cea603633e8d4a.json`. No real book or paid provider was used. These checks do not complete T16: the owner-facing replacement code remains unissued, and the authenticated reader journey is still a manual UI action under Browser Security Policy.

## 2026-10-13 Verify-All repeat with isolated Next config restoration

The prior full run left Next-generated `.next-verify-*` type paths in `apps/web/tsconfig.json`, which made the final working tree fail Biome format despite the pre-build check passing. The runner now snapshots the file bytes before build and restores them only after confirming Next changed exactly the two expected generated `include` paths and no other settings; unexpected configuration changes are preserved for review. Stale paths from the two prior synthetic runs were removed from the current config before this run. PowerShell parsing passed.

`pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic -ReuseLocalWebServer` passed **14/14**, run `8491cabd9c144b02a588a6c508b9f260`: API **283/283** (104 existing Alembic warnings), Playwright **30/30**, Vitest **23/23**, Ruff, Biome, TypeScript, isolated Next build, privacy (**215 paths**), secret/build scan (**581 candidates**, values suppressed), dependency audit, and synthetic backup/restore. The runner printed `Restored apps/web/tsconfig.json after removing generated Next.js type paths.` The existing `apps/web/.next` was preserved; the build and report are `.private/reports/next-build-8491cabd9c144b02a588a6c508b9f260` and `.private/reports/verify-8491cabd9c144b02a588a6c508b9f260.json`. No authenticated tab or book text was accessed, and no offer, code, account, membership, or entitlement was changed by Codex. The owner reports the normal `/admin` panel is open; the replacement code remains pending manual UI issue and same-account redemption.

## 2026-10-13 fresh T14 synthetic load after the current source checkpoint

`& '.\.venv\Scripts\python.exe' 'scripts/T14-SyntheticLoad.py'` passed with 30 isolated synthetic sessions, 180/180 HTTP 200 responses, and 30 concurrent requests. Observed request latency was min/median/p95/max 21.54/237.81/473.39/493.40 ms over 1.508 seconds. Report: `.private/reports/t14-load-535727bfed6b40eda2f908dade102205.json`. This remains an in-process API smoke; it does not qualify browser/network ingress, worker throughput, deployment capacity, or production load.


## 2026-10-13 Verify-All rerun after Next metadata restoration fix

`pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic -ReuseLocalWebServer` passed **14/14**, run `06514c7a31164a5cb1308ac6c486ac6c`: API **283/283** (104 existing Alembic warnings), Playwright **30/30**, Vitest **23/23**, Ruff, Biome, TypeScript, isolated Next build, privacy scan (**215 paths**), secret/build scan (**581 candidates**, values suppressed), dependency audit, and synthetic backup/restore. The runner confirmed the only generated `next-env.d.ts` changes were the two run-specific Next type paths, restored its exact pre-build bytes, and also restored `tsconfig.json`. The existing `apps/web/.next` was preserved. Build and report: `.private/reports/next-build-06514c7a31164a5cb1308ac6c486ac6c` and `.private/reports/verify-06514c7a31164a5cb1308ac6c486ac6c.json`. T16 remains pending owner-operated code redemption and protected reader review; no account, code, entitlement, or book content was changed by this run. The verified implementation snapshot was committed locally as `fa675fc` after privacy and secret scans; no push occurred.

## 2026-10-13 repeat OpenAPI and T15 offline verification

`pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` passed: OpenAPI 3.1.0, 58 paths, generated TypeScript schema matches. `pwsh -NoProfile -File scripts/Run-Evaluation.ps1 -Dataset Synthetic -Mode Offline` passed **3/3** tests on 40 synthetic cases: Hit@5 19/20 overall (95%), tune 10/10, holdout 9/10 (90%), citations 27/27, out-of-corpus matches 0/5, fixed patient templates refused 5/5, and no answerable gate abstentions. `model_generation=NOT_RUN_OFFLINE`; no external or paid API was called. `docs/EVALUATION_REPORT.md` records the 2026-10-13 13:29:26 +03:00 run; private aggregate `.private/reports/evaluation-88762f2a12f943d0914a38e3e33c3392.json`. Real-book evaluation and semantic/medical review remain `BLOCKED_EXTERNAL` / `HUMAN_REQUIRED`.
