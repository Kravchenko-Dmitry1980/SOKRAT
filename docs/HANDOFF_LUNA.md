# Передача Luna 6

**Точка входа:** SOKRAT, локальная реализация M0+M1 одобрена владельцем 09.10.2026. Реализацию выполнять в Codex; Luna6 — выбранная модель интерфейса, не API model_id.

## Как владельцу запустить

1. В Codex Desktop открыть именно `D:\AI\Projects\Active\SOKRAT` (не Cursor).
2. Для продолжения выбрать Luna 6 в доступном model selector. Не создавать отдельный cloud project/thread и не запускать параллельного исполнителя.
3. Прочитать `AGENTS.md`, `docs/STATUS.md`, эту передачу и только текущую карточку в `docs/IMPLEMENTATION_PLAN.md`. Пользователь уже одобрил локальное выполнение по `prompts/02_LUNA6_EXECUTION_PROMPT.md`; повторное подтверждение не требуется.
4. Начать с red-тестов ближайшей незавершённой карточки; не писать следующую карточку до DoD текущей.

Необходимые входы: `AGENTS.md` → этот файл → `STATUS.md` → `CONCEPT_AND_SCOPE.md` → `ARCHITECTURE.md` → `CONTRACTS.md` → `SECURITY_AND_COST.md` → `IMPLEMENTATION_PLAN.md` → `ACCEPTANCE_AND_PILOT.md`. Затем читать только материалы текущей карточки. Версии и audit evidence T01 занесены в `docs/SOURCES_AND_TOOLS.md`; повторный аудит делать при изменении lockfiles или в T14.

## Что уже сделано

Документационный пакет и `PACKAGE_REVIEW`; T01: exact locks, FastAPI settings/health, Next shell, полный OpenAPI, project-local PostgreSQL, Bootstrap/Start/Stop/privacy scripts и Playwright shell E2E. T02: FastAPI invite/login/logout/session/reset, CSRF/Origin, CLI first-admin, login/activation UI и E2E. T03: one-time activation, access entitlements, protected private PDF/file path, scoped course corpus, revocation and reader shell. T04: author-scoped private uploads, bounded PDF/DOCX/TXT import, immutable draft sources/fragments, quality reports, PostgreSQL job leases/fencing/retries. T05: scoped PostgreSQL GIN FTS, verified locators/content hashes, publication-versioned ID-only cache with expiry cleanup and a concurrent 100-entry-per-subject cap, plus synthetic-only seed. T01–T05 PASS — точные команды и ограничения в `docs/IMPLEMENTATION_PROGRESS.md`. Это локальная реализация, не TECH_READY.

Git: branch `codex/sokrat-m0-m1`, documentation baseline `ebeb203`, T01 implementation commit `8ad47f2`, progress/handoff checkpoint `874a436`, T02 implementation commit `4619611`, T03 implementation commit `b877651`, T04 implementation commit `9a0e48e`; T05 tests pass and exact path/privacy review plus local commit are pending. Push отсутствует и запрещён. Исходные4 файла сохраняются. В проекте нет `.agent/manifest.yaml`. Obsidian scoped recall не сработал из-за отсутствия MCP identity; не использовать память другого проекта.

## Текущий шаг исполнителя

**T01–T05 — PASS. Следующая карточка T06: BudgetGuard с гонками и восстановлением.** Перед red-тестами прочитать точные разделы `docs/CONTRACTS.md`, `docs/ARCHITECTURE.md` и `docs/SECURITY_AND_COST.md`. Тесты должны закрыть абсолютный monthly cap 1000 ₽, stop 900 ₽, warning 800 ₽, две paid slots, reservation/settlement idempotency, unknown holds across restart/month boundary, overspend freeze, and missing snapshot/key/consent fail-closed. Первый verification: `& .\.venv\Scripts\python.exe -m pytest services/api/tests/test_budget.py -q`. Никаких реальных paid/provider calls.

Канонический runtime: Next16.4.0/React19.3.0/TS5.9.3, Python3.12.13/FastAPI0.143.0, PostgreSQL16.12 local; Biome вместо ESLint; Playwright cache находится под `.cache/playwright`. T01 lock/bootstrap и локальный smoke подтверждены. Одна auth в API, same origin; private storage/FTS/DB worker; права до retrieval и при каждом citation/file; submitted answer до rubric; paid/external content disabled by default.

Последовательность T01→T16, dependencies каждой карточки обязательны. Никаких вопросов «продолжать?» для разрешённых локальных шагов; исправлять change-caused failures, обновлять STATUS и продолжать. Дополнительный агент только независимый review, не постоянный «рой». После трёх одинаковых ошибок менять гипотезу.

## Границы и результат

Одна настоящая книга/курс, один проверенный раздел диалога,1–3 урока, план≤30 взрослых. Пока книги нет — synthetic fixtures; пока нет key/price/consent — disabled/deterministic. Не выдать эту сборку за real generative или CONTENT/PILOT_READY. Будущие голос/аватар/издатели/payment не входят в критерий конца плана.

Не менять исходную обложку, не публиковать private/derivatives/keys/DB/screenshots, не push/PR/release/Pages/image publish. Не менять боевые сайты/DNS/соседние проекты/Windows/глобальный Codex. Бюджет общий1000₽/месяц, warning800/stop900, max2 paid, unknown freeze. Нет автоматических paid retries/fallback/autofill/покупок. Человеческое утверждение не заменяется AI self-review.

Локальные ветки/проверенные коммиты разрешены prompt02. Перед каждым — точный просмотр staged состава и privacy/secret scan; no blind add-all. Push отдельно запрещён.

T02 security review: Codex Security scan `9f3aafc4-591c-44d4-878e-a77339b92f1b` зафиксировал pre-remediation snapshot. Исправлены stale invite/reset tokens, login/reset row-lock race, staging Secure cookies и throttle-row retention/coarse peer-IP cap. Limit account+IP соответствует утверждённой спецификации; distributed address rotation требует внешнего ingress limit и отражён как B08. Scan не квалифицирует post-fix code.

**Критерий конца:** весь доступный M0+M1 реализован и проверен по A01–A20/F01–F12, runbook/демо/restore/report готовы, внешние gates перечислены раздельно. TECH_READY только по runtime evidence; CONTENT_READY автор; PILOT_READY real permitted provider+hosting+E2E; PILOT_VALIDATED реальные пользователи. Если внешнее условие не выполнено, завершить независимую реализацию, честно оставить blocked часть.

## Resume

После каждой карточки сохранять: последняя выполненная задача/подшаг, изменённые файлы, точные tests/counts/exit codes, commit или none, свои процессы, blockers, следующая команда. При лимите контекста обновить STATUS и этот раздел до завершения сеанса. Не обещать работу после закрытия Codex.

Точное resume: прочитать последний блок `docs/IMPLEMENTATION_PROGRESS.md`, сверить `git status --short`, выполнить exact path review/privacy scan и завершить локальный T05 commit; затем начать T06 по `docs/IMPLEMENTATION_PLAN.md`, не переигрывая T05. Новая migration `20261009_0005_search.py` проверена на изолированных тестовых schemas; проектная БД при тестах не мигрировалась. Push не выполняется и запрещён. Первый T06 test command указан выше. Чтобы запустить текущий локальный каркас: `pwsh -NoProfile -File scripts/Bootstrap.ps1 -Mode Synthetic` и `pwsh -NoProfile -File scripts/Start-Local.ps1`; остановить `pwsh -NoProfile -File scripts/Stop-Local.ps1`. Эти команды не создают пользователя, реальную книгу или live provider.
