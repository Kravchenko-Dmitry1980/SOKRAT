# Быстрый вход нового разработчика

Обновлено 13.12.2026. Фактический статус приёмки ведётся в [STATUS.md](STATUS.md). Порядок продолжения описан в [HANDOFF_LUNA.md](HANDOFF_LUNA.md).

## Репозиторий и первый маршрут

- GitHub: [Kravchenko-Dmitry1980/SOKRAT](https://github.com/Kravchenko-Dmitry1980/SOKRAT), публичный репозиторий. Основная разработка сейчас находится в `codex/sokrat-m0-m1`.
- Перед первой задачей прочитайте по порядку: [AGENTS.md](../AGENTS.md) → [STATUS.md](STATUS.md) → [HANDOFF_LUNA.md](HANDOFF_LUNA.md) → текущую карточку в [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md). Архитектурные решения и границы — [ARCHITECTURE.md](ARCHITECTURE.md), контракты — [CONTRACTS.md](CONTRACTS.md) и [OpenAPI](../contracts/openapi.yaml).
- Реализация: `apps/web` — интерфейс Next.js; `services/api` — FastAPI и бизнес-авторизация; `services/api/sokrat/worker.py` — фоновые задачи; `contracts` — OpenAPI и явно синтетические fixtures; `scripts` — локальная настройка, запуск и проверки; `infra` — локальная инфраструктура.

## Что уже сделано

- Каркас M0/M1 и план последовательной разработки T01–T16 находятся в репозитории. По последнему записанному статусу T01–T13 имеют локальное техническое или synthetic-подтверждение; T14 частично закрыта; T15 прошла только synthetic structural evaluation; T16 остаётся частичной, пока владелец не завершит обычный защищённый reader walkthrough. Подробности и доказательства — в [STATUS.md](STATUS.md), [ACCEPTANCE_AND_PILOT.md](ACCEPTANCE_AND_PILOT.md) и [LOCAL_TEST_REPORT.md](LOCAL_TEST_REPORT.md).
- Реализованы вход, приглашения и сессии; серверная проверка ролей и прав; закрытая выдача synthetic-книги; импорт и обработка материалов с review-состояниями; авторские и административные сценарии; задания, попытки, обратная связь, заметки и прогресс; ограниченный retrieval/dialogue-контур и BudgetGuard. Контракт API опубликован в `contracts/openapi.yaml`.
- Последний записанный полный `Verify-All` — 13.10.2026: 14/14 этапов, включая API 283/283, Playwright 30/30, Vitest 23/23, проверки типов/формата/сборки, privacy/secret scans, dependency audit и synthetic backup/restore. Это исторический результат, а не проверка, выполненная 09.12.2026.
- Production и содержательный пилот не готовы: остаются внешние инфраструктурные ворота, подтверждение прав на реальные материалы, человеческая проверка и публикация, а также защищённый reader walkthrough. Платные и внешние AI-вызовы по умолчанию выключены. Синтетические fixtures не являются настоящей книгой или результатом клинической экспертизы.

## Первый запуск на Windows

Нужны Git, PowerShell 7, Node.js `24.19.0` с npm `11.17.0`, uv и запущенный Docker Desktop в режиме Linux containers. В PowerShell перейдите в папку, в которой хотите хранить проект, и выполните:

```powershell
git clone --branch codex/sokrat-m0-m1 https://github.com/Kravchenko-Dmitry1980/SOKRAT.git
Set-Location SOKRAT
uv python install 3.12.13
docker pull postgres@sha256:23af655ba1ddf74eaa002e3deaf5fce022ab8791672336a7c1fb0ef2d57efb7f
pwsh -NoProfile -File scripts/Start-Dev.ps1 -Setup
```

1. Когда терминал попросит пароль, введите пароль разработки, который согласовали с владельцем, и повторите его. Символы при вводе скрыты.
2. Откройте [страницу входа](http://127.0.0.1:3100/login). Логин — `admin`, пароль — тот, который ввели. Приглашение для этого входа не требуется.
3. В следующий раз из папки проекта выполните `pwsh -NoProfile -File scripts/Start-Dev.ps1`. Если сайт уже запущен, просто откройте страницу входа. Для остановки используйте `pwsh -NoProfile -File scripts/Stop-Local.ps1`.

Если администратор уже есть в вашей локальной базе, используйте прежние данные входа. Сценарий работает в отдельной копии на компьютере или виртуальной машине каждого разработчика. Для полного набора проверок используйте `pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic`. Подробности о среде есть в [DEPLOYMENT_AND_HANDOFF.md](DEPLOYMENT_AND_HANDOFF.md).

## Первый запуск на macOS

Нужны Git, Docker Desktop, PowerShell 7 (`pwsh`), Node.js `24.19.0` с npm `11.17.0` и `uv`. Официальные инструкции: [Docker Desktop для Mac](https://docs.docker.com/desktop/setup/install/mac-install/), [PowerShell 7 для macOS](https://learn.microsoft.com/powershell/scripting/install/installing-powershell-on-macos), [установка uv](https://docs.astral.sh/uv/getting-started/installation/). Версия Node записана в `.nvmrc`; при установленном `nvm` в корне клона выполните `nvm install`, затем `nvm use`. В Terminal перейдите в папку для проекта и выполните:

```sh
git clone --branch codex/sokrat-m0-m1 https://github.com/Kravchenko-Dmitry1980/SOKRAT.git
cd SOKRAT
uv python install 3.12.13
docker pull postgres@sha256:23af655ba1ddf74eaa002e3deaf5fce022ab8791672336a7c1fb0ef2d57efb7f
pwsh -NoProfile -File scripts/Start-Dev.ps1 -Setup
```

1. На первой настройке введите пароль разработки от владельца дважды, когда терминал его попросит. Символы при вводе не отображаются. Логин — `admin`; приглашение не нужно.
2. Откройте `http://127.0.0.1:3100/login` на том же Mac. Администратор и база создаются отдельно на компьютере стажёра; данные владельца не копируются.
3. Оставьте это окно Terminal открытым, пока пользуетесь сайтом. `Ctrl+C` останавливает web и API; база PostgreSQL и её локальные данные сохраняются. Чтобы остановить и контейнер БД, из второго окна Terminal выполните `pwsh -NoProfile -File scripts/Stop-Local.ps1`.

При повторном запуске используйте `pwsh -NoProfile -File scripts/Start-Dev.ps1`. Если на Mac уже создан администратор, его пароль не меняется автоматически: используйте прежний. PostgreSQL закреплён по multi-architecture digest, включающему `linux/arm64` для Apple Silicon.

## Учётные записи, пароли и секреты

- Пароль разработки можно согласовать с владельцем лично и использовать только на своих локальных экземплярах. Для пользователей общего размещённого экземпляра администратор выпускает отдельные приглашения.
- В GitHub работайте под своим аккаунтом. Репозиторий открыт для чтения. Чтобы предложить изменения, используйте свой fork или получите права записи от владельца. Локальный `admin` даёт доступ только к запущенному у вас приложению.
- `.env` и `.private/` предназначены только для локальной закрытой среды; `.env.example` — безопасный шаблон переменных. Bootstrap создаёт локальные секреты и не должен перезаписывать существующий `.env`. Не копируйте владельческий `.env`, БД, дампы, логи, браузерные профили, книгу, обложку или производные. Не помещайте в Git настоящие ключи, пароли, приглашения и коды доступа.
- Для synthetic-режима ключ платного AI-провайдера не нужен. Этот handoff не содержит production credentials; если они понадобятся, доступ выдаёт владелец через утверждённый секретный канал.

## Что проверить перед публикацией изменений

1. Откройте текущую карточку T в `docs/IMPLEMENTATION_PLAN.md` и выполните её DoD, не расширяя область без решения владельца.
2. Сверьте точный состав изменений и публичный build context. Настоящие материалы, производные, секреты, базы, логи и приватные отчёты остаются вне Git.
3. Перед коммитом запустите `pwsh -NoProfile -File scripts/Check-Privacy.ps1` и `pwsh -NoProfile -File scripts/Scan-Secrets.ps1`; добавляйте только проверенные файлы.
4. Публикация в GitHub, PR, Pages, релизы и образы требуют отдельного явного разрешения владельца. Не используйте `git add .`, force push, reset или clean.
