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
| F11 | Full Verify-All `8d07163458f149e3bb6748c73f8deddc` passed 14/14 after reader/recovery and E2E stabilization: 231 API tests, 19 E2E, privacy 1,052 paths, secret/build 1,418 candidates, dependency audit and isolated backup/restore. OpenAPI remains 57 paths; API health and web/login return HTTP 200. | PARTIAL: test sign-in returned 401 twice after CLI reset; resolve the API/identity discrepancy, then complete owner-led T16 reconciliation. Synthetic checks do not qualify ingress, retention or production recovery. |
| F12 | Branded static Socrates states and reduced-motion/accessibility assertions exist; selected responsive screenshots reviewed. | PARTIAL: style/content approval is not a human author sign-off; full UI visual review is not claimed. |

## Current verification

The latest full synthetic runner JSON is `.private/reports/verify-8d07163458f149e3bb6748c73f8deddc.json`; all 14 steps passed, including 231 API tests (93 warnings), 19 E2E, 1,052 privacy paths, 1,418 secret/build candidates, dependency audit and synthetic backup/restore. `Verify-All.ps1` preserved the original `apps/web/.next`, saved the generated build under `.private/reports/next-build-8d07163458f149e3bb6748c73f8deddc`, then restored the original. OpenAPI export check passed with 57 paths; the standalone T15 evaluation passed 3 tests with 95% overall and 90% holdout Hit@5. Metrics are structural retrieval/citation checks only. Screenshot artifacts are local and ignored under `.private/ui-review/`; they are not published.

The latest headed visual run passed on 10 synthetic screens at 360/768/1440 and saved 30 PNG files in `.private/ui-review/t14-8db6bea8-c8e1-4c54-94ae-2cbbdc465391`. Reader 360px, lesson 1440px and admin 768px screenshots were viewed. A synthetic one-page PDF was also visually verified in installed Chrome and Edge at 360/768/1440; `view=FitH` fits the page width. Evidence remains only under `.private/ui-review/pdf-probe-40a3886/`; real-book and production viewing are not qualified. The focus rule is 3px; this Windows headed Chromium reports 2.66667px, so the regression accepts the nearest whole pixel. Audio uses `preload="none"`; the duration label comes from the synthetic manifest while browser media metadata is deliberately not fetched until playback.

## Незакрытые пункты

1. The repeatable 30-session synthetic ASGI smoke passed (180/180 responses); retain its stated limits and do not treat it as network or production capacity evidence.
2. Loopback services are running under receipt `20261011T172537Z-ff61fe77` (`127.0.0.1:3100/8100`; project DB `127.0.0.1:55432`) with provider, paid AI and external content disabled. The CLI reported the local admin password reset complete. Two requested UI login tests reached `/api/v1/auth/login` and returned 401. A secret-safe local diagnostic confirmed the admin identity/verifier through the CLI-selected DB, but the API discrepancy remains unresolved; do not guess, retry, or reset again before diagnosing it. No credential value/hash or cookie was saved. After resolution, the owner completes the authenticated journey and reconciles F01–F12.
3. Keep B01–B08 as external gates. Do not read or import real book/media/personal content until supplied in the approved private path with rights and scope.

**Overall:** package and many local technical flows are present, but M0/M1 final technical acceptance is not complete. The implementation cannot be described as CONTENT_READY, PILOT_READY or PILOT_VALIDATED.
