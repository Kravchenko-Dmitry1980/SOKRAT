# Передача Luna 6

**Среда:** Codex Desktop, `D:\AI\Projects\Active\SOKRAT`; не Cursor. Luna 6 — выбранная модель интерфейса, не API `model_id`.

## Запуск продолжения

1. В Codex Desktop открыть локальную рабочую папку `D:\AI\Projects\Active\SOKRAT` и выбрать Luna 6 в model selector.
2. Прочитать `AGENTS.md`, `docs/STATUS.md`, этот файл, `docs/FINAL_ACCEPTANCE.md` и только текущий незакрытый пункт `docs/IMPLEMENTATION_PLAN.md`.
3. Сверить `git status --short` и `git diff --cached --stat`; сохранять текущие локальные правки. Локальный commit разрешён утверждённым промптом 02 после privacy/secret scan и просмотра точного staged состава; push/PR/release/Pages запрещены.
4. Loopback synthetic services доступны на `http://127.0.0.1:3100/login` и API `127.0.0.1:8100`; актуальный receipt `20261011T172537Z-ff61fe77`. CLI-сброс завершился успешно, но два тестовых входа получили 401. До следующей попытки выяснить, почему API отверг identity, которая проходит безопасную локальную проверку через CLI; не журналировать значения формы, password/hash или cookies. После исправления владелец вручную проходит T16 `access → book → context → source → exercise → state → author` и сверяет F01–F12. Не повторять T15 tuning на просмотренном holdout.

## Фактическое состояние

- T01–T13 завершены локально на synthetic/technical данных; T14 частично закрыта; T15 прошла synthetic structural evaluation; T16 частично закрыта: локальный bootstrap/API smoke пройдены, тестовый вход после успешного CLI-сброса получил 401 дважды, ручная owner-led приёмка и F01–F12 pending.
- Политика паролей для admin/login/invite/reset — 8–128 символов; парольный минимум и recovery проверены в API suite, auth E2E и полном Verify-All `8d07163458f149e3bb6748c73f8deddc` (231 API tests, 19 E2E). OpenAPI — 57 paths; API health и web/login возвращают HTTP 200. Администратор создан, локальный CLI reset завершился успешно, но два последующих тестовых входа вернули `AUTH_REQUIRED`; полный owner-led вход и T16 walkthrough не подтверждены.
- Свежий `pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic` — PASS, 14/14, run `8d07163458f149e3bb6748c73f8deddc`: 231 API tests (93 warnings), 19 E2E, privacy 1,052 путей, secret/build 1,418 candidate paths, dependency audit и synthetic backup/restore. Отчёт `.private/reports/verify-8d07163458f149e3bb6748c73f8deddc.json`; исходная `apps/web/.next` сохранена, новая сборка — `.private/reports/next-build-8d07163458f149e3bb6748c73f8deddc`.
- Headed responsive visual run — PASS: 10 экранов при 360/768/1440, 30 PNG в `.private/ui-review/t14-8db6bea8-c8e1-4c54-94ae-2cbbdc465391`. Просмотрены reader-360, lesson-1440 и admin-768. Отдельно синтетический одностраничный PDF визуально проверен в установленном Chrome и Edge при 360/768/1440; `view=FitH` помещает страницу по ширине, текст отрисован. Артефакты — `.private/ui-review/pdf-probe-40a3886/`. Это не проверка реальной книги или production.
- Отдельная offline synthetic evaluation: 40 cases, Hit@5 19/20 overall (95%) и 9/10 holdout (90%), citations 27/27; генерация модели не запускалась. Агрегат: `.private/reports/evaluation-3f432b4c11c64407934de85d18591970.json`.
- Codex Security diff scan `a9987fab-f568-4872-870d-144e6220c570` проверил прежний 12-файловый password-policy diff и завершился с 0 reportable findings. Текущий scan `9c2f6e59-2b09-4d1d-a583-1a4f00612836` проверил reader fit-to-width и локальный admin password recovery diff: 0 findings, 4/4 source surfaces, complete coverage; отчёт — `C:\Users\user\.codex\state\plugins\codex-security\scans\SOKRAT\40a388686997c33dfab6ee228e0cb4ff71c9df5e_20261011T163808Z_q9zj88yp\report.md`. Source-only: пароль владельца, `.env`, БД, browser profile, private content и production не проверялись.
- Команда `reset-admin-password` завершилась сообщением об успехе. После перезапуска loopback-сервисов API- и web-процессы принадлежат receipt `20261011T172537Z-ff61fe77`; web/login и API health отвечают HTTP 200. Два тестовых POST `/api/v1/auth/login` получили 401. Локальная диагностическая проверка подтвердила identity/verifier в базе, выбранной CLI, но расхождение с API пока не объяснено; пароль и хеш не выводились и не сохранялись. Не сбрасывать пароль и не повторять вход до устранения причины.
- T15 отчёт: `docs/EVALUATION_REPORT.md`, агрегат в `.private/reports/`. Hit@5 19/20 overall (95%), holdout 9/10 (90%), tune 10/10; citation integrity 27/27; 0/5 out-of-corpus retrieval matches; 5/5 фиксированных synthetic patient шаблонов отклонены до записи. Только минимум ≥90% из мастер-брифа; не заявлять семантическую/медицинскую точность.
- Просмотренные holdout case IDs не являются blind set для последующих итераций. Если меняется retrieval, создать новую версию tune и отдельный свежий holdout; существующий report не редактировать вручную, он генерируется `scripts/Run-Evaluation.ps1`.
- Последний synthetic integration run и ограничения: `docs/LOCAL_TEST_REPORT.md`. Итоговая матрица: `docs/FINAL_ACCEPTANCE.md`.
- Branch `codex/sokrat-m0-m1`; implementation commit `fa7ebe3`, latest product-code checkpoint `a104f5e`. Current local HEAD records E2E and acceptance updates; use `git log -1` for the checkpoint ID. Push/PR/release/Pages не выполнялись, public remote остаётся read-only.

## Следующие точные шаги

### 1. T14 текущая техническая граница

Verify-All `8d07163458f149e3bb6748c73f8deddc` прошёл 14/14 после reader/recovery и E2E стабилизации. Глобальный ingress/backlog и retention для завершённых диалогов не квалифицированы; B07/B08 остаются внешними. Синтетический PDF проверен в двух установленных браузерах локально, но реальная книга/production не проверялись. Не переносить локальные synthetic результаты на production.

### 2. T14 synthetic load

Smoke уже прошёл: `& '.\.venv\Scripts\python.exe' 'scripts/T14-SyntheticLoad.py'` — 30 synthetic sessions, шесть read endpoints на session, 180/180 HTTP 200, in-process ASGI и отдельная временная БД-схема. Это не production/load qualification и не подтверждает latency SLO. При изменении workload rerun отдельно.

### 3. T16 manual walkthrough

Требуемая цепочка: `access → book → context → source → exercise → state → author`. Verify-All `8d07163458f149e3bb6748c73f8deddc` прошёл 14/14: API 231 passed (93 warnings), E2E 19, OpenAPI 57 paths, privacy 1,052, secret/build 1,418, dependency audit и synthetic backup/restore. API health и web/login — HTTP 200; provider/paid/external выключены. CLI сообщил об успешном сбросе; два последующих POST `/auth/login` получили 401. Локальная проверка CLI-базы подтвердила admin row/verifier, но источник расхождения с запущенным API не установлен. Не повторять вход и не запускать reset повторно до диагностики. Сопоставить форму/React payload и фактическую БД активного API, не выводя credential values, hashes or cookies. После исправления владелец сам проходит цепочку и сверяет F01–F12. Форма `/activate` предназначена только для приглашений.

### Проверки после изменений

Из корня проекта:

```powershell
pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic
pwsh -NoProfile -File scripts/Export-OpenApi.ps1 -Check
pwsh -NoProfile -File scripts/Run-Evaluation.ps1 -Dataset Synthetic -Mode Offline
pwsh -NoProfile -File scripts/Check-Privacy.ps1
pwsh -NoProfile -File scripts/Scan-Secrets.ps1
git diff --check
```

Запуск localhost: `pwsh -NoProfile -File scripts/Bootstrap.ps1 -Mode Synthetic`, затем `pwsh -NoProfile -File scripts/Start-Local.ps1`; остановка — `pwsh -NoProfile -File scripts/Stop-Local.ps1`. Start/stop затрагивают только точные resource receipts проекта.

## Неизменяемые границы

Книга, обложка и производные, записи, ключи, пользовательские данные, приватные отчёты/скриншоты — только закрытый контур. Не читать auth.json/профили браузера, не использовать Codex session как backend. Provider/external processing/paid calls выключены без разрешений B05/B06; не повторять потенциально оплаченный запрос. BudgetGuard: ledger в Decimal/копейках, warning 800 ₽, stop 900 ₽, абсолютный лимит 1 000 ₽/месяц, `Europe/Moscow`, concurrency ≤2.

Открытые внешние условия B01–B08 перечислены в `docs/STATUS.md`. Ни тестовые fixtures, ни mock, ни локальный запуск не дают CONTENT_READY, PILOT_READY или PILOT_VALIDATED. Автоматический push запрещён.
