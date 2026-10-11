# STATUS — точка продолжения

Обновлено 11.10.2026, Europe/Moscow. Изменения записаны только в локальную ветку; public remote остаётся read-only, push/PR/release/Pages не выполнялись.

## Итог по карточкам

| Этап | Статус | Фактическое основание |
|---|---|---|
| Документационный пакет | PASS | Исходная проверка пакета и синхронизация документов; состав — `PACKAGE_REVIEW.md` и список в README. |
| T01–T08 | PASS | Локальные тесты/контракты; подробные количественные evidence — `IMPLEMENTATION_PROGRESS.md`. |
| T09 | PASS (technical) | Media/lesson path проверен на synthetic fixtures; реальные лекции и содержание не подтверждены. |
| T10–T11 | PASS (offline/synthetic) | Задания, попытки, обратная связь, progress/notes и UI flows на synthetic данных. |
| T12 | PASS (local/synthetic) | Авторская публикация, admin scope и явная передача преподавателю. |
| T13 | PASS (technical QR only) | Private SVG/PNG QR независимо декодирован; образец `NOT_FOR_PRINT`. |
| T14 | PARTIAL | Verify-All `8d07163458f149e3bb6748c73f8deddc` прошёл 14/14: API 231 passed (93 warnings), Playwright 19, privacy 1,052 путей, secret/build 1,418 candidate paths, dependency audit и synthetic backup/restore; отчёт `.private/reports/verify-8d07163458f149e3bb6748c73f8deddc.json`. Новая сборка сохранена в `.private/reports/next-build-8d07163458f149e3bb6748c73f8deddc`. Реальная книга/production не проверены; B07/B08 остаются gates ingress/backlog и retention. |
| T15 | PASS (synthetic structural only) | 40 synthetic cases; Hit@5 overall 19/20 (95%), tune 10/10, holdout 9/10 (90%); citations 27/27; out-of-corpus matches 0/5; fixed patient templates refused 5/5. См. `EVALUATION_REPORT.md`. |
| T16 | PARTIAL | CLI-сброс пароля завершился сообщением об успехе; local loopback receipt `20261011T172537Z-ff61fe77`, API health и web/login HTTP 200. Два тестовых POST `/auth/login` вернули 401. Безопасная локальная проверка подтвердила запись администратора и verifier в базе, выбранной CLI; почему запущенный API отверг запрос, не установлено. Значения пароля/хеша не записаны. Полный walkthrough и сверка F01–F12 не пройдены. |

| Readiness gate | Status | Reason |
|---|---|---|
| DOCS_READY | PASS | Initial package review and current acceptance/handoff/report documents are complete and aligned to known evidence. |
| TECH_READY | NOT_READY | Требуется устранить расхождение между успешной локальной проверкой identity и 401 от API, затем выполнить owner-led authenticated walkthrough T16 и сверку F01–F12. |
| CONTENT_READY | BLOCKED_EXTERNAL | No locally supplied book/rights, approved lessons, rubric or named subject reviewer. |
| PILOT_READY | BLOCKED_EXTERNAL | Content, live-provider qualification/consent, permanent HTTPS hosting, and real E2E remain unconfirmed. |
| PILOT_VALIDATED | NOT_STARTED | No real participants or human pilot outcomes. |

## Current repository facts

- Branch `codex/sokrat-m0-m1`; M0/M1 implementation commit `fa7ebe3`, latest product-code checkpoint `a104f5e`. Current local HEAD records the E2E stabilization and status/handoff/acceptance checkpoint; use `git log -1` for its ID. Public remote remains read-only; no push/PR/release/Pages action was made.
- The source cover `oblogka.png` and original prompt files remain preserved and excluded from publication. Book/derivatives, recordings, keys, participant data, reports and screenshots stay under `.private/` or server-private storage.
- No paid provider call or external content transfer was made. `polza` is not qualified live. Mock/deterministic and synthetic tests are not live-provider evidence.
- Global monthly limit remains 1,000 ₽, warning 800 ₽, operational stop 900 ₽, Europe/Moscow, maximum two paid concurrent calls. Unknown usage/price blocks dispatch.
- OpenAPI currently has 57 paths. Verify the generated TypeScript schema with `pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check` after contract edits.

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

1. Не повторять вход и не сбрасывать пароль вслепую: CLI подтвердил сброс, но API вернул 401 на два тестовых POST. Сначала безопасно сопоставить payload формы и базу запущенного API с базой CLI, не выводя значения полей, хеши или cookies; текущая проверка credential выполнялась только локально и её значения нигде не сохранены.
2. После устранения причины владелец сам входит на `http://127.0.0.1:3100/login`, проходит T16 путь `access → book → context → source → exercise → state → author` и фиксирует только реально пройденные шаги.
3. Сверить F01–F12 с итогом walkthrough и записать только фактически пройденные шаги.
4. Держать B01–B08 как внешние gates; T14 остаётся PARTIAL из-за ingress/retention qualification и отсутствия проверки реальной книги/производственного доступа.
5. Не тюнить retrieval по просмотренному holdout; если будущая итерация меняет ranking/gate, создать новую версию tune и свежий независимый holdout.

Точные команды, отчёты и ограничения — в `HANDOFF_LUNA.md`, `LOCAL_TEST_REPORT.md` и `FINAL_ACCEPTANCE.md`.
