# Передача Luna 6

**Среда:** Codex Desktop, `D:\AI\Projects\Active\SOKRAT`; не Cursor. Luna 6 — выбранная модель интерфейса, не API `model_id`.

## Запуск продолжения

1. В Codex Desktop открыть локальную рабочую папку `D:\AI\Projects\Active\SOKRAT` и выбрать Luna 6 в model selector.
2. Прочитать `AGENTS.md`, `docs/STATUS.md`, этот файл, `docs/FINAL_ACCEPTANCE.md` и только текущий незакрытый пункт `docs/IMPLEMENTATION_PLAN.md`.
3. Сверить `git status --short` и `git diff --cached --stat`; сохранить все текущие локальные правки. Не stage/commit/push/PR/release/Pages без отдельной текущей авторизации.
4. Использовать уже запущенный loopback synthetic контур и открытую вкладку `/login`, если они доступны; иначе запустить команды ниже с provider/paid/external выключенными. Завершить ручную приёмку T16 в Codex: владелец входит сам, проходит access → book → context → source → exercise → state → author, после чего сверяются F01–F12. Вход не автоматизировать; не записывать пароль или одноразовый код. Перед любым новым изменением кода сверить current-diff security report; после нового code diff повторить проверку. Не повторять T15 tuning на уже просмотренном holdout.

## Фактическое состояние

- T01–T13 завершены локально на synthetic/technical данных; T14 частично закрыта; T15 прошла synthetic structural evaluation; T16 частично закрыта: bootstrap/API smoke пройдены, login открыт, ручная приёмка владельцем pending.
- Свежий Verify-All `a881f1aa542a4751a7057a9fbdb9ad83` — PASS, 14/14: 226 API tests, 19 E2E, 1,056 privacy paths, 1,422 secret/build paths по новому `.next`, dependency audit, synthetic backup/restore. Старый `apps/web/.next` временно перемещён и восстановлен; новая сборка — в `.private/reports/next-build-a881f1aa542a4751a7057a9fbdb9ad83`. Повторные проверки 11.10.2026: privacy 198 paths и secret/build 564 candidates PASS.
- Headed responsive visual run — PASS: 10 экранов при 360/768/1440, 30 PNG в `.private/ui-review/t14-8db6bea8-c8e1-4c54-94ae-2cbbdc465391`. Просмотрены reader-360, lesson-1440 и admin-768. CSS focus ring задан 3px; headed Chromium здесь сообщает 2.66667px, поэтому regression проверяет ближайший целый пиксель. Визуальный PDF iframe остался пустым; native PDF page painting не подтверждён.
- Отдельная offline synthetic evaluation: 40 cases, Hit@5 19/20 overall (95%) и 9/10 holdout (90%), citations 27/27; генерация модели не запускалась. Агрегат: `.private/reports/evaluation-3f432b4c11c64407934de85d18591970.json`.
- Последний прежний Security diff scan `b67d734e-883f-4aeb-9422-ac63a7b10f5f` нашёл четыре кандидата. В текущем дереве добавлены регрессии и локальные фиксы: текущая роль автора проверяется при назначении и чтении inbox; повтор grant ограничен исходной организацией; `.private/reports` защищён от reparse point; отправка диалога синхронно блокирует повторный submit. Целевые API и Playwright проверки, а также свежий Verify-All прошли. Исторические scan findings не являются оценкой окончательного snapshot.
- T15 отчёт: `docs/EVALUATION_REPORT.md`, агрегат в `.private/reports/`. Hit@5 19/20 overall (95%), holdout 9/10 (90%), tune 10/10; citation integrity 27/27; 0/5 out-of-corpus retrieval matches; 5/5 фиксированных synthetic patient шаблонов отклонены до записи. Только минимум ≥90% из мастер-брифа; не заявлять семантическую/медицинскую точность.
- Просмотренные holdout case IDs не являются blind set для последующих итераций. Если меняется retrieval, создать новую версию tune и отдельный свежий holdout; существующий report не редактировать вручную, он генерируется `scripts/Run-Evaluation.ps1`.
- Последний synthetic integration run и ограничения: `docs/LOCAL_TEST_REPORT.md`. Итоговая матрица: `docs/FINAL_ACCEPTANCE.md`.
- Branch `codex/sokrat-m0-m1`; implementation commit `fa7ebe3 feat: implement SOKRAT M0/M1 local flows`, handoff/status checkpoint `9472e0d docs: record SOKRAT handoff checkpoint`. Worktree was clean at that checkpoint. Push/PR/release/Pages не выполнялись, публичный remote read-only.

## Следующие точные шаги

### 1. T14 текущая техническая граница

Verify-All `a881f1aa542a4751a7057a9fbdb9ad83` прошёл 14/14. Глобальный ingress/backlog и retention для завершённых диалогов не квалифицированы; B07/B08 остаются внешними. PDF iframe оказался пуст и на headed screenshot; обычное browser/device PDF-rendering остаётся непроверенным. Не переносить локальные synthetic результаты на production.

### 2. T14 synthetic load

Smoke уже прошёл: `& '.\.venv\Scripts\python.exe' 'scripts/T14-SyntheticLoad.py'` — 30 synthetic sessions, шесть read endpoints на session, 180/180 HTTP 200, in-process ASGI и отдельная временная БД-схема. Это не production/load qualification и не подтверждает latency SLO. При изменении workload rerun отдельно.

### 3. T16 manual walkthrough

Требуемая цепочка: `access → book → context → source → exercise → state → author`. 11.10.2026 synthetic bootstrap прошёл: OpenAPI 57 paths; миграции; `226 passed, 93 warnings`; API health, web и `/login` — HTTP 200. Проверенный проектный PostgreSQL и его volume сохранены. API/web сейчас работают только на loopback; login открыт в Codex IAB на `http://127.0.0.1:3100/login`. При запуске процесс получил временные overrides `SOKRAT_ENV=development`, `SOKRAT_AI_PROVIDER=disabled`, `SOKRAT_PAID_AI_ENABLED=false`, `SOKRAT_EXTERNAL_CONTENT_ALLOWED=false`; `.env` не читался и не менялся. Следующий шаг — ручной вход владельца, без автоматизации/сохранения пароля или одноразовых кодов; затем пройти цепочку и записать только фактически выполненные шаги в `docs/FINAL_ACCEPTANCE.md`. Не останавливать сервисы до завершения handoff или явного запроса пользователя. Для остановки: `pwsh -NoProfile -File scripts/Stop-Local.ps1`. Если воспроизводимый синтетический login/setup недоступен без обхода, отметить `BLOCKED_LOCAL` и подготовить одно минимальное исправление для review.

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
