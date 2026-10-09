# Передача Luna 6

**Точка входа:** SOKRAT, локальная реализация M0+M1 одобрена владельцем 09.10.2026. Реализацию выполнять в Codex; Luna6 — выбранная модель интерфейса, не API model_id.

## Как владельцу запустить

1. Просмотреть README, CONCEPT_AND_SCOPE, SECURITY_AND_COST, IMPLEMENTATION_PLAN и блокеры STATUS.
2. В Codex открыть эту рабочую папку и выбрать доступную Luna6. Не требуется создавать отдельный cloud проект, менять provider Codex или permissions.
3. `prompts/02_LUNA6_EXECUTION_PROMPT.md` уже отправлен и исполнение одобрено текущей задачей. Не запускать отдельный экземпляр модели параллельно.

Необходимые входы: `AGENTS.md` → этот файл → `STATUS.md` → `CONCEPT_AND_SCOPE.md` → `ARCHITECTURE.md` → `CONTRACTS.md` → `SECURITY_AND_COST.md` → `IMPLEMENTATION_PLAN.md` → `ACCEPTANCE_AND_PILOT.md`. Далее читать только материал текущей карточки. Sourсes/tools нужно перечитать перед T01, версии могут измениться.

## Что уже сделано

Аудит локальных файлов/Git/remote/инструментов и просмотр обложки; защитные ignore/env example; выбранная архитектура, контрактная карта + critical-path OpenAPI,16 карточек;40 synthetic eval cases/21 fragments; шаблоны лекции/администратору/читателю. Итог проверки документации — PACKAGE_REVIEW. Не считать это TECH_READY.

Git initial main/origin, no commits/staging/push; original4 files сохраняются. В проекте нет `.agent/manifest.yaml`. Obsidian scoped recall не сработал из-за отсутствия MCP identity; не использовать память другого проекта.

## Текущий шаг исполнителя

**T01 — воспроизводимая среда и полный контракт, IN_PROGRESS.** Проверены существующая папка, main/origin, отсутствие tracked файлов и исходные hashes. Следовать `docs/IMPLEMENTATION_PROGRESS.md`, сначала tests/config; создать файлы T01, проверить exact pins/licenses/lock resolver и расширить OpenAPI по HTTP карте. Команды в плане считать предстоящими до фактического запуска.

Канонические решения: Next16.4.0/React19.3.0/TS5.9.3, Python3.12.13/FastAPI, отдельная PostgreSQL16.12 local; одна auth в API, same origin; private storage/FTS/DB worker; права до retrieval/на citations/files; submitted answer до rubric; paid guarded и default off. Совместимость зависимостей целиком ещё не проверена — T01 фиксирует минимальные исправления ADR и locks, без глобального upgrade.

Последовательность T01→T16, dependencies каждой карточки обязательны. Никаких вопросов «продолжать?» для разрешённых локальных шагов; исправлять change-caused failures, обновлять STATUS и продолжать. Дополнительный агент только независимый review, не постоянный «рой». После трёх одинаковых ошибок менять гипотезу.

## Границы и результат

Одна настоящая книга/курс, один проверенный раздел диалога,1–3 урока, план≤30 взрослых. Пока книги нет — synthetic fixtures; пока нет key/price/consent — disabled/deterministic. Не выдать эту сборку за real generative или CONTENT/PILOT_READY. Будущие голос/аватар/издатели/payment не входят в критерий конца плана.

Не менять исходную обложку, не публиковать private/derivatives/keys/DB/screenshots, не push/PR/release/Pages/image publish. Не менять боевые сайты/DNS/соседние проекты/Windows/глобальный Codex. Бюджет общий1000₽/месяц, warning800/stop900, max2 paid, unknown freeze. Нет автоматических paid retries/fallback/autofill/покупок. Человеческое утверждение не заменяется AI self-review.

После одобренного запуска локальные ветки/проверенные коммиты разрешены промптом02; текущая сессия документов их не делала. Перед каждым — точный просмотр staged состава/secret/privacy scan; no blind add-all; push отдельно запрещён.

**Критерий конца:** весь доступный M0+M1 реализован и проверен по A01–A20/F01–F12, runbook/демо/restore/report готовы, внешние gates перечислены раздельно. TECH_READY только по runtime evidence; CONTENT_READY автор; PILOT_READY real permitted provider+hosting+E2E; PILOT_VALIDATED реальные пользователи. Если внешнее условие не выполнено, завершить независимую реализацию, честно оставить blocked часть.

## Resume

После каждой карточки сохранять: последняя выполненная задача/подшаг, изменённые файлы, точные tests/counts/exit codes, commit или none, свои процессы, blockers, следующая команда. При лимите контекста обновить STATUS и этот раздел до завершения сеанса. Не обещать работу после закрытия Codex.

Текущее resume: смотрите последние записи `docs/IMPLEMENTATION_PROGRESS.md`; приложение ещё не готово, не запускать отсутствующий Bootstrap. Git state — текущая project checkout на main с явно одобренной владельцем реализацией; локальный baseline commit и feature branch выполняются до продуктового кода после точного staged review.
