# Передача Luna 6

**Среда:** Codex Desktop, `D:\AI\Projects\Active\SOKRAT`; не Cursor. Luna 6 — выбранная модель интерфейса, не API `model_id`.

## Запуск продолжения

1. В Codex Desktop открыть локальную рабочую папку `D:\AI\Projects\Active\SOKRAT` и выбрать Luna 6 в model selector.
2. Прочитать `AGENTS.md`, `docs/STATUS.md`, этот файл, `docs/FINAL_ACCEPTANCE.md` и только текущий незакрытый пункт `docs/IMPLEMENTATION_PLAN.md`.
3. Сверить `git status --short` и `git diff --cached --stat`; сохранить все текущие локальные правки. Не stage/commit/push/PR/release/Pages без отдельной текущей авторизации.
4. Использовать уже запущенный loopback synthetic контур и открытую вкладку `/login`, если они доступны; иначе запустить команды ниже с provider/paid/external выключенными. Завершить ручную приёмку T16 в Codex: владелец входит сам, проходит access → book → context → source → exercise → state → author, после чего сверяются F01–F12. Вход не автоматизировать; не записывать пароль или одноразовый код. Перед любым новым изменением кода сверить current-diff security report; после нового code diff повторить проверку. Не повторять T15 tuning на уже просмотренном holdout.

## Фактическое состояние

- T01–T13 завершены локально на synthetic/technical данных; T14 частично закрыта; T15 прошла synthetic structural evaluation; T16 частично закрыта: bootstrap/API smoke пройдены, login открыт, ручная приёмка владельцем pending.
- 11.10.2026 парольный минимум для создания администратора, login, invite и reset снижен и согласован до 8–128 символов. Подтверждение: API suite `226 passed`; auth E2E `2 passed` с проверкой `minlength=8` на login/activation; web typecheck, unit tests (`2 passed`), Biome, OpenAPI type check, privacy (198 paths) и secret/build scan (564 candidate paths) прошли. Live OpenAPI после рестарта показывает минимум 8 для login/invite/reset; API health и `/login` возвращают 200. Скриншот владельца подтверждает сообщение CLI `Первый администратор создан`; последующая попытка входа показала generic `AUTH_REQUIRED`. Целевой integration test подтверждает CLI-created login с synthetic паролем ровно 8 символов. Ручной вход ещё не подтверждён.
- Свежий `pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic` — PASS, 14/14, run `4f40b799e2f64e5c90dd68582a7f859b`: 226 API tests, 19 E2E, 1,070 privacy paths, 1,436 secret/build paths, dependency audit и synthetic backup/restore. Отчёт `.private/reports/verify-4f40b799e2f64e5c90dd68582a7f859b.json`; предыдущий `apps/web/.next` сохранён, новая сборка — в `.private/reports/next-build-4f40b799e2f64e5c90dd68582a7f859b`.
- Headed responsive visual run — PASS: 10 экранов при 360/768/1440, 30 PNG в `.private/ui-review/t14-8db6bea8-c8e1-4c54-94ae-2cbbdc465391`. Просмотрены reader-360, lesson-1440 и admin-768. Отдельно синтетический одностраничный PDF визуально проверен в установленном Chrome и Edge при 360/768/1440; `view=FitH` помещает страницу по ширине, текст отрисован. Артефакты — `.private/ui-review/pdf-probe-40a3886/`. Это не проверка реальной книги или production.
- Отдельная offline synthetic evaluation: 40 cases, Hit@5 19/20 overall (95%) и 9/10 holdout (90%), citations 27/27; генерация модели не запускалась. Агрегат: `.private/reports/evaluation-3f432b4c11c64407934de85d18591970.json`.
- Codex Security diff scan `a9987fab-f568-4872-870d-144e6220c570` проверил прежний 12-файловый password-policy diff и завершился с 0 reportable findings. Текущий scan `9c2f6e59-2b09-4d1d-a583-1a4f00612836` проверил reader fit-to-width и локальный admin password recovery diff: 0 findings, 4/4 source surfaces, complete coverage; отчёт — `C:\Users\user\.codex\state\plugins\codex-security\scans\SOKRAT\40a388686997c33dfab6ee228e0cb4ff71c9df5e_20261011T163808Z_q9zj88yp\report.md`. Source-only: пароль владельца, `.env`, БД, browser profile, private content и production не проверялись.
- После единственной неудачной ручной попытки добавлена команда `reset-admin-password`. Она требует интерактивный терминал, development/test, loopback PostgreSQL и существующую active admin-учётку; пароль без аргумента вводится скрыто, операция отзывает прежние сессии и reset-токены. Свежие проверки: identity/CLI 30 passed; reader E2E 2/2; Ruff check/format; web typecheck, Vitest 2/2, Biome, privacy scan (198 paths), secret scan (564 candidate paths) и `git diff --check` — PASS. Codex Security scan `9c2f6e59-2b09-4d1d-a583-1a4f00612836`: 0 findings, complete source-diff coverage. Процесс команды подтверждён активным, но текущая подсказка и результат не считывались; успешное завершение не подтверждено. Полный Verify-All после текущего diff ещё не запускался.
- T15 отчёт: `docs/EVALUATION_REPORT.md`, агрегат в `.private/reports/`. Hit@5 19/20 overall (95%), holdout 9/10 (90%), tune 10/10; citation integrity 27/27; 0/5 out-of-corpus retrieval matches; 5/5 фиксированных synthetic patient шаблонов отклонены до записи. Только минимум ≥90% из мастер-брифа; не заявлять семантическую/медицинскую точность.
- Просмотренные holdout case IDs не являются blind set для последующих итераций. Если меняется retrieval, создать новую версию tune и отдельный свежий holdout; существующий report не редактировать вручную, он генерируется `scripts/Run-Evaluation.ps1`.
- Последний synthetic integration run и ограничения: `docs/LOCAL_TEST_REPORT.md`. Итоговая матрица: `docs/FINAL_ACCEPTANCE.md`.
- Branch `codex/sokrat-m0-m1`; implementation commit `fa7ebe3 feat: implement SOKRAT M0/M1 local flows`, handoff/status checkpoint `9472e0d docs: record SOKRAT handoff checkpoint`. Worktree was clean at that checkpoint. Push/PR/release/Pages не выполнялись, публичный remote read-only.

## Следующие точные шаги

### 1. T14 текущая техническая граница

Verify-All `4f40b799e2f64e5c90dd68582a7f859b` прошёл 14/14 до текущего reader diff. Глобальный ingress/backlog и retention для завершённых диалогов не квалифицированы; B07/B08 остаются внешними. Синтетический PDF проверен в двух установленных браузерах локально, но реальная книга/production не проверялись. Не переносить локальные synthetic результаты на production.

### 2. T14 synthetic load

Smoke уже прошёл: `& '.\.venv\Scripts\python.exe' 'scripts/T14-SyntheticLoad.py'` — 30 synthetic sessions, шесть read endpoints на session, 180/180 HTTP 200, in-process ASGI и отдельная временная БД-схема. Это не production/load qualification и не подтверждает latency SLO. При изменении workload rerun отдельно.

### 3. T16 manual walkthrough

Требуемая цепочка: `access → book → context → source → exercise → state → author`. 11.10.2026 bootstrap и Verify-All завершились: run `4f40b799e2f64e5c90dd68582a7f859b`, 14/14 до текущего diff; OpenAPI 57 paths; API tests `226 passed, 93 warnings`; API health и web/login — HTTP 200. Текущий loopback запуск создан receipt `20261011T155754Z-891b009b`; проверенные runtime settings: `ai_provider=disabled`, `paid_ai_enabled=false`, `external_content_allowed=false`. `.env` не изменялся, проверенный PostgreSQL volume сохранён. Владелец создал первого администратора и выполнил одну ручную попытку входа; UI показал generic `AUTH_REQUIRED`, не различающий причину. Безопасный локальный CLI сброс добавлен и тестирован; процесс остаётся активным, но его текущая подсказка и результат не считывались, поэтому успешное завершение не подтверждено. Продолжить в Codex Terminal по отображённому шагу: ввести логин, если он запрашивается; затем новый пароль длиной 8–128 символов дважды, если CLI перешёл к запросу пароля. Пароль вводится скрыто; успешный сброс отзовёт прежние сессии/reset-токены. Если терминал не виден, из корня проекта выполните `Set-Location .\services\api`, затем `& ..\..\.venv\Scripts\python.exe -m sokrat.cli reset-admin-password` только после завершения текущего процесса. Не присылайте пароль или OTP. После сообщения CLI об обновлении пароля владелец входит вручную на `/login`, затем проходит цепочку и записывает только реально выполненные шаги в `docs/FINAL_ACCEPTANCE.md`. Форма `/activate` предназначена только для приглашений. После ручного walkthrough запустить `pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic`; не останавливать текущий reset-процесс до его завершения.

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
