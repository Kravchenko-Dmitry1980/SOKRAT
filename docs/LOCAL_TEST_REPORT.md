# Локальный synthetic test report

Обновлено 11.10.2026. Только synthetic/local данные; реальная книга, авторские материалы, персональные данные и платный provider не использовались. Этот документ является redacted summary; подробный JSON и private screenshots хранятся только в `.private/`.

## Свежий интеграционный прогон

Команда: `pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic`.

Последний прогон после согласования политики пароля 8–128: **PASS**, run ID `4f40b799e2f64e5c90dd68582a7f859b`; отчёт [verify JSON](../.private/reports/verify-4f40b799e2f64e5c90dd68582a7f859b.json). Все 14 шагов завершились с `exit_code=0`; `synthetic_only: true`. Это подтверждает только локальную synthetic конфигурацию.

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

Итоги run `4f40b799e2f64e5c90dd68582a7f859b`: 226 API tests passed (93 Alembic deprecation warnings); Ruff check/format pass; Biome lint/format pass (43 files); TypeScript pass; Vitest 2/2; Next production build pass; Playwright E2E 19/19; privacy path check 1,070 candidate paths; secret/build scan 1,436 candidate paths; npm/pip advisory audit pass (no high/critical npm advisory or pip-audit finding; local `sokrat-api` is not on PyPI); synthetic database and file-artifact backup/restore pass. Все 14 runner steps имели `status=PASS`, `exit_code=0`.

`preserved_preexisting_next_build: true`: существующая `apps/web/.next` сохранена; новая сборка записана в `.private/reports/next-build-4f40b799e2f64e5c90dd68582a7f859b`. Secret/build scan прошёл на 1,436 candidate paths во время временного перемещения прежней сборки. Команда OpenAPI check прошла отдельно: OpenAPI 3.1 valid, 57 paths, generated TypeScript schema matches. Offline synthetic evaluation прошла отдельно: 3 tests; Hit@5 19/20 overall, 9/10 holdout; semantic/live model remains NOT_RUN.

После последнего прежнего diff review добавлены четыре узкие защиты: current author-membership на assignment/inbox; org-scope на entitlement replay; отказ report writers при `.private`/`reports` reparse points; синхронная UI-блокировка второго submit до первого `await`. Целевые red/green API checks прошли 6/6; Playwright double-submit regression — 1/1. Эти проверки входят в текущие 226 API и 19 E2E тестов полного runner.

Latest synthetic restore checksum matched: `d3cd026c1e9d87e631534df903b3e7411692342ef4068d9eb8cbbb45659291a2`. Redacted restore report: `.private/reports/restore-32a71924e4d34b0da93c17983c235fd4.json`.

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

The headed automated visual spec captured 10 synthetic screens at three widths (30 PNG files) under ignored `.private/ui-review/t14-*/`. Reader 360px, lesson 1440px, and admin 768px screenshots were viewed. Synthetic labels and honest unavailable/error states are visible. The stylesheet declares a 3px focus outline; headed Chromium on this Windows environment reports 2.66667px, reproduced on a clean page, so the assertion checks the nearest whole pixel. The embedded PDF frame is blank in both headless and headed screenshots; rendering in a normal browser/device remains NOT_RUN. The audio fixture uses `preload="none"`; native metadata remains unloaded until playback, while the UI displays the duration from its manifest.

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

Not completed by these automated checks: full manual authenticated journey; F01–F12 row-by-row reconciliation; real content/clinical review; live provider/paid spend; production hosting/HTTPS; print/paper scan; real pilot. The owner created the first administrator and made one manual sign-in attempt; the UI returned the generic `AUTH_REQUIRED` message. This does not identify whether the login or password was wrong. No credential was inspected or stored. Only the owner can perform a further manual attempt; guessing must stop if the exact password is not known.

## Итог

T14 is **PARTIAL**, T15 is **PASS (synthetic structural only)**, and T16 is **PARTIAL**. `TECH_READY` remains `NOT_READY`; `CONTENT_READY` and `PILOT_READY` remain `BLOCKED_EXTERNAL`; `PILOT_VALIDATED` is `NOT_STARTED`.
