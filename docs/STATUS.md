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
| T14 | PARTIAL | Свежий Verify-All `4f40b799e2f64e5c90dd68582a7f859b` PASS 14/14: API 226, Playwright 19, privacy 1,070 путей, secret/build scan 1,436 путей по newly generated `.next`, dependency audit и synthetic backup/restore; прежняя `.next` восстановлена, build сохранён в `.private/reports/next-build-4f40b799e2f64e5c90dd68582a7f859b`. Headed responsive E2E PASS: 10 экранов × 360/768/1440; PDF визуально проверен на synthetic fixture в установленном Chrome и Edge при 360/768/1440 после настройки fit-to-width; артефакты только `.private/ui-review/pdf-probe-40a3886/`. Это не проверка реальной книги/производственного браузера. Внешние ingress/backlog и retention завершённого диалога остаются gates B07/B08. |
| T15 | PASS (synthetic structural only) | 40 synthetic cases; Hit@5 overall 19/20 (95%), tune 10/10, holdout 9/10 (90%); citations 27/27; out-of-corpus matches 0/5; fixed patient templates refused 5/5. См. `EVALUATION_REPORT.md`. |
| T16 | PARTIAL | Synthetic bootstrap и Verify-All `4f40b799e2f64e5c90dd68582a7f859b` прошли до текущего diff; API 226, auth E2E входит в общие 19 E2E, OpenAPI 57 paths, API health и web/login HTTP 200. Loopback перезапущен receipt `20261011T155754Z-891b009b`; безопасные runtime settings: provider disabled, paid AI false, external content false. Владелец создал первого администратора и получил общий `AUTH_REQUIRED` при одной ручной попытке входа. Добавлена локальная CLI-команда `reset-admin-password`: только интерактивный терминал, active admin, development/test и loopback PostgreSQL; свежие identity/CLI тесты — 30 passed, дополнительно прошли reader E2E 2/2 и web typecheck/Vitest/Biome/Ruff/privacy/secret checks. Процесс сброса подтверждён активным, но его текущая подсказка и результат не считывались; успешное завершение не подтверждено. Ручной вход, полный путь `access → book → context → source → exercise → state → author` и сверка F01–F12 pending. |

| Readiness gate | Status | Reason |
|---|---|---|
| DOCS_READY | PASS | Initial package review and current acceptance/handoff/report documents are complete and aligned to known evidence. |
| TECH_READY | NOT_READY | Ручная authenticated приёмка T16 и сверка F01–F12 ещё не завершены. |
| CONTENT_READY | BLOCKED_EXTERNAL | No locally supplied book/rights, approved lessons, rubric or named subject reviewer. |
| PILOT_READY | BLOCKED_EXTERNAL | Content, live-provider qualification/consent, permanent HTTPS hosting, and real E2E remain unconfirmed. |
| PILOT_VALIDATED | NOT_STARTED | No real participants or human pilot outcomes. |

## Current repository facts

- Branch `codex/sokrat-m0-m1`; M0/M1 implementation and evidence are recorded in local commit `fa7ebe3`. Public remote remains read-only; no push/PR/release/Pages action was made.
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

1. Процесс `reset-admin-password` подтверждён активным; его текущая подсказка не считывалась. Продолжить нужно в Codex Terminal по отображённому шагу: если запрашивается логин — ввести логин существующего администратора; если запрашивается новый пароль — ввести его дважды (8–128 символов, ввод скрыт). Успешный сброс подтверждает только сообщение CLI об успехе. Команда работает только с локальной active admin-учёткой и отзывает её сессии/reset-токены. Если терминал не виден, из корня проекта: `Set-Location .\services\api`, затем `& ..\..\.venv\Scripts\python.exe -m sokrat.cli reset-admin-password`. Пароль и OTP не присылать.
2. После подтверждённого входа пройти T16 путь `access → book → context → source → exercise → state → author`.
3. Сверить F01–F12 с итогом walkthrough и записать только фактически пройденные шаги.
4. Держать B01–B08 как внешние gates; T14 остаётся PARTIAL из-за ingress/retention qualification и отсутствия проверки реальной книги/производственного доступа.
5. Не тюнить retrieval по просмотренному holdout; если будущая итерация меняет ranking/gate, создать новую версию tune и свежий независимый holdout.

Точные команды, отчёты и ограничения — в `HANDOFF_LUNA.md`, `LOCAL_TEST_REPORT.md` и `FINAL_ACCEPTANCE.md`.
