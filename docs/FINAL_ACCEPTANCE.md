# Итоговая приёмка M0/M1 — фактический статус

Обновлено 11.10.2026. Это промежуточная инженерная приёмка локальной реализации на synthetic данных. Статусы ниже не означают готовность содержимого, live provider или пилота.

## Готовность

| Gate | Статус | Обоснование |
|---|---|---|
| DOCS_READY | PASS | Пакет и текущие implementation/handoff документы согласованы с известными фактами. |
| TECH_READY | NOT_READY | Ручной authenticated путь T16 и сверка F01–F12 ещё не завершены. |
| CONTENT_READY | BLOCKED_EXTERNAL | Нет книги/прав, одобренных уроков, рубрики и human review. |
| PILOT_READY | BLOCKED_EXTERNAL | Помимо содержания, нет квалифицированного разрешённого live provider, hosting/HTTPS, consent/retention и реального E2E. |
| PILOT_VALIDATED | NOT_STARTED | Реальных участников и результатов пилота нет. |

## Функциональные требования F01–F12

| ID | Техническое evidence | Статус и граница |
|---|---|---|
| F01 | Progress restore, CAS conflict и dashboard покрыты T11 API/E2E. | PASS (synthetic E2E); ручной полный walkthrough не пройден. |
| F02 | Reader/access, private files, download/HEAD/Range и revocation покрыты T03/T04/T13. | PASS (technical/synthetic); содержимое книги отсутствует. |
| F03 | Retrieval, cache scope, citation checks, dialogue contract/E2E и T15 gate. | PASS (synthetic structural); реальная релевантность и generation не подтверждены. |
| F04 | `explain`, `discuss`, `check` и submission-first paths покрыты T08/T10/E2E. | PASS (local contracts/fixtures); генеративная и педагогическая оценка человеком не выполнена. |
| F05 | Protected media, transcript/VTT, timecode и captions tested with generated silent fixture. | PASS (technical); B03 blocks real lecture/media. |
| F06 | Self-check, open answer, “find error”, answer-key privacy and durable attempts tested. | PASS (synthetic); настоящие задания и авторская оценка отсутствуют. |
| F07 | Draft/review/publish separation, audit and explicit handoff tested in T12. | PASS (local/synthetic); author has not reviewed real content. |
| F08 | Invitations, grants, revoke and admin scope tested locally. | PASS (technical); B08 blocks public/network auth qualification. |
| F09 | Dialogue/attempt/progress/note persistence and reload paths tested. | PASS (synthetic/local); full end-to-end restart walkthrough remains open. |
| F10 | BudgetGuard, fake provider/usage, limits and disabled paths tested; no paid call made. | PASS (offline contract); live provider and monthly production reconciliation not qualified. |
| F11 | Full Verify-All `4f40b799e2f64e5c90dd68582a7f859b` passed 14/14 before the current reader/recovery diff; it covered 226 API tests, 19 E2E, privacy 1,070 paths, secret/build 1,436 paths, dependency audit and isolated backup/restore. Current diff has focused reader/identity tests, web typecheck, Vitest, Biome, Ruff, privacy and secret scans; fresh full Verify-All remains pending until the owner completes the interactive reset. OpenAPI remains 57 paths; API/web/login return HTTP 200. | PARTIAL: T16 manual reconciliation is open; synthetic checks do not qualify ingress, retention or production recovery. |
| F12 | Branded static Socrates states and reduced-motion/accessibility assertions exist; selected responsive screenshots reviewed. | PARTIAL: style/content approval is not a human author sign-off; full UI visual review is not claimed. |

## Current verification

The latest full synthetic runner JSON is `.private/reports/verify-4f40b799e2f64e5c90dd68582a7f859b.json`; all 14 steps passed, including 226 API tests, 19 E2E, 1,070 privacy paths, 1,436 secret/build paths, dependency audit and synthetic backup/restore. `Verify-All.ps1` moved the original `apps/web/.next` aside, scanned its newly generated build, saved that build under `.private/reports/next-build-4f40b799e2f64e5c90dd68582a7f859b`, then restored the original. OpenAPI export check passed with 57 paths; the standalone T15 evaluation passed 3 tests with 95% overall and 90% holdout Hit@5. Metrics are structural retrieval/citation checks only. Screenshot artifacts are local and ignored under `.private/ui-review/`; they are not published.

The latest headed visual run passed on 10 synthetic screens at 360/768/1440 and saved 30 PNG files in `.private/ui-review/t14-8db6bea8-c8e1-4c54-94ae-2cbbdc465391`. Reader 360px, lesson 1440px and admin 768px screenshots were viewed. A synthetic one-page PDF was also visually verified in installed Chrome and Edge at 360/768/1440; `view=FitH` fits the page width. Evidence remains only under `.private/ui-review/pdf-probe-40a3886/`; real-book and production viewing are not qualified. The focus rule is 3px; this Windows headed Chromium reports 2.66667px, so the regression accepts the nearest whole pixel. Audio uses `preload="none"`; the duration label comes from the synthetic manifest while browser media metadata is deliberately not fetched until playback.

## Незакрытые пункты

1. The repeatable 30-session synthetic ASGI smoke passed (180/180 responses); retain its stated limits and do not treat it as network or production capacity evidence.
2. The local synthetic services are running on loopback (`127.0.0.1:3100/8100`; project DB `127.0.0.1:55432`) with provider, paid AI and external content disabled. The owner created the first administrator and made one manual login attempt; the UI returned generic `AUTH_REQUIRED`. The tested local `reset-admin-password` process is still active; its current prompt and result were not inspected, so successful completion is unconfirmed. It is restricted to an interactive terminal, development/test and loopback PostgreSQL. Do not read or record credentials or OTPs. After the CLI reports a successful reset, the owner signs in manually, traverses `access → book → context → source → exercise → state → author`, then reconciles F01–F12 against evidence.
3. Keep B01–B08 as external gates. Do not read or import real book/media/personal content until supplied in the approved private path with rights and scope.

**Overall:** package and many local technical flows are present, but M0/M1 final technical acceptance is not complete. The implementation cannot be described as CONTENT_READY, PILOT_READY or PILOT_VALIDATED.
