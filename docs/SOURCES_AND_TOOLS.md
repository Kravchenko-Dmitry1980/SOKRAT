# Источники и аудит инструментов

Дата проверки: **09.10.2026, Europe/Moscow**. Только SOKRAT и относящиеся skill metadata/runtime paths. Соседние проекты, browser profiles, auth.json и чужие БД не читались. Ключи не запрашивались/не проверялись через секретные хранилища.

## FACT — локальное и удалённое состояние

- Исходно только `oblogka.png` (2 220 518 bytes) и три Markdown в `prompts/`; `.git`, `.agent/manifest.yaml`, локальный AGENTS и книга отсутствовали. Родительские инструкции по относящимся путям не найдены; действуют соглашения владельца в чате.
- GitHub public REST metadata: `Kravchenko-Dmitry1980/SOKRAT`, `private=false`, `visibility=public`, `default_branch=main`, `size=0`; `git ls-remote --symref` успешно вернул пустой список refs. Это совместно подтверждает пустой remote в момент аудита; история утечек ранее не доказана.
- После защитных ignore выполнены только `git init -b main` и `git remote add origin https://github.com/Kravchenko-Dmitry1980/SOKRAT.git`. Коммитов, staging, fetch/push, PR и публикации нет.
- Windows build10.0.26200, PowerShell7.6.6 Core; Ryzen9 7940H,16 logical CPU,33 522 073 600 bytes RAM (~31.2GiB), D: свободно ~116.6GiB.
- Docker engine ответил29.8.1; Compose5.5.1. Уже есть postgres:16.12 и16.12-alpine; контейнеры не запускались. Порты3100/8100/55432 свободны при проверке, это не резерв портов.
- Обложка просмотрена инструментом локального просмотра. Книга/лекции/права на внешнюю обработку отсутствуют в доступных данных; из визуального референса их не выводим.

## Runtime и выбранный стек

| Инструмент | Обнаружено | Решение |
|---|---|---|
| Codex CLI | 0.159.0; `codex --help` доступен | Codex Desktop текущая среда; версия Desktop не измерялась и не приравнивается CLI |
| Git | 2.55.0.windows.3 | Без изменения Git settings/credentials |
| Python default | 3.14.7 | Не использовать по умолчанию для backend |
| Python additional | 3.12.13,3.11.15 через py/uv inventory | Выбран уже установленный3.12.13; `.venv` только проектная |
| Node/npm | 24.19.0 /11.17.0 | Выбраны установленные, package-lock.json |
| pnpm/uv | 11.22.0 /0.12.3 | npm для web, uv для Python; не смешивать web lockfiles |
| Docker/Compose | 29.8.1 /5.5.1, daemon доступен | Отдельный sokrat PostgreSQL |
| GitHub CLI/rg | 2.97.0 /15.2.0 | Доступны, публикация не используется |

Registry metadata получены read-only без установки. Начальные точные pins: Next16.4.0, React/ReactDOM19.3.0 (ReactDOM подтвердить на T01), TypeScript5.9.3; FastAPI0.143.0, Pydantic2.14.0, SQLAlchemy2.1.4, Alembic1.20.0, psycopg3.3.6, pypdf6.19.0; pytest9.1.1, Ruff0.16.10. PostgreSQL16.12 — уже локальный image. Это **выбранные baseline versions, а не доказательство совместимости всей установки**. На T01 resolver, peer dependencies, lockfiles, security advisories и smoke; при конфликте менять минимально с ADR, не весь компьютер до latest. Остальные тестовые зависимости (Playwright, ESLint, Vitest, httpx, argon2, QR encoder/decoder) пинятся T01/T13 по проверенному registry metadata, не выдумывать ещё не проверенный номер.

Лицензии проверенных metadata: Next/React/FastAPI/Pydantic/SQLAlchemy/Alembic/pytest/Ruff — MIT; TypeScript — Apache-2.0; pypdf — BSD-3-Clause; psycopg — LGPL-3.0-only (учесть notices/linking/distribution выбранного binary package). PostgreSQL — [PostgreSQL License](https://www.postgresql.org/about/licence/). Lockfile transitive licenses/SBOM ещё не проверены; T01/T14. Проекту LICENSE не назначать. Модели/голоса/fonts — отдельные права, не наследуются от SDK.

## Доступные средства этой сессии

| Средство | Задача | Доступность/использование | Возможная стоимость | Безопасная альтернатива |
|---|---|---|---|---|
| exec_command, apply_patch, view_image | Локальные документы/аудит | Фактически использованы | В рамках среды Codex | PowerShell и текстовый просмотр |
| web | Официальные публичные docs | Фактически использован | Без платного вызова продуктового ИИ | Сохранённый краткий source register |
| Context7 MCP | Актуальные Next docs | resolve/query фактически ответили | Не предполагает бюджет Polza; отдельные условия аккаунта неизвестны | Официальный Next docs |
| `om` MCP recall | Предыдущие решения SOKRAT | Tool доступен; ответ: нет MCP roots/identity, scoped память проекта не видна | Не выполнялся платный reasoning | Текущий бриф и файлы; не обходить scope |
| collaboration | Один read-only review | Использован независимый checklist/review | Расход доступного лимита Codex, не Polza | Self-review |
| writing-plans, verification-before-completion | План/доказательства | SKILL.md прочитаны | Не вызывают отдельный provider сами | Карточки и фактические проверки |
| executing-plans, TDD, systematic-debugging | Будущая реализация | SKILL.md существует, на этой стадии не исполнялись | По среде Codex | Native последовательная работа |
| computer-use skill / cua browser | Будущий UI localhost review | skill существует, tool объявлен; браузер не проверялся | Не считать внешние сервисы бесплатными | Локальный Playwright после установки |
| imagegen/fal/HeyGen/voice integrations | Не нужны для документации | Некоторые tools/skills объявлены, доступ аккаунта/квоты не проверялись | Возможны платные операции | Оригинальный локальный CSS/SVG, готовое разрешённое видео |

Не делались массовая установка plugins, активация hooks, изменение global Codex, поиск по почте/Drive. Факт metadata инструмента не подтверждает login, тариф или разрешение использовать чужой сервис. `Astra 6` и `Luna 6` — выбор владельца в UI, не product model_id. Никакие настройки разрешений не ослаблялись.

Skill `writing-plans` предлагает другой каталог и выбор subagent workflow; здесь приоритет брифа: `docs/IMPLEMENTATION_PLAN.md`, один исполнитель Luna, только независимый review. Требование skill о коммитах не выполняется в стадии документации; для Luna действует прямое одобрение промпта02 после его отправки владельцем.

## Проверенные официальные источники

| Source | Что подтверждено / предел |
|---|---|
| [GitHub repository API](https://api.github.com/repos/Kravchenko-Dmitry1980/SOKRAT) | public/default branch/size, read-only; плюс пустой ls-remote |
| [Next installation](https://nextjs.org/docs/app/getting-started/installation) и Context7 `/vercel/next.js/v16.2.9` | Node≥20.9; lint отдельной командой, `next lint` удалён. Конкретные pins сверены npm registry |
| [npm Next metadata](https://registry.npmjs.org/next/16.4.0), [React](https://registry.npmjs.org/react/19.3.0), [TS](https://registry.npmjs.org/typescript/5.9.3) | Версии/engines/license metadata, не запуск сборки |
| [PyPI FastAPI](https://pypi.org/pypi/fastapi/0.143.0/json), [Pydantic](https://pypi.org/pypi/pydantic/2.14.0/json), [SQLAlchemy](https://pypi.org/pypi/sqlalchemy/2.1.4/json), [Alembic](https://pypi.org/pypi/alembic/1.20.0/json), [psycopg](https://pypi.org/pypi/psycopg/3.3.6/json), [pypdf](https://pypi.org/pypi/pypdf/6.19.0/json) | Python requirements и licenses; install/lock пока отсутствуют |
| [PostgreSQL FTS16](https://www.postgresql.org/docs/16/textsearch.html) | Полнотекстовый поиск есть в выбранной СУБД; качество русского корпуса ещё измерить |
| [Polza quickstart](https://polza.ai/docs/glavnoe/quickstart) | Base `https://polza.ai/api/v1`, Bearer, Chat Completions; старые model examples не выбор модели |
| [Polza models](https://polza.ai/docs/gaidy/models) | GET `/models`, capabilities/provider pricing, тарифы RUB по измерениям; текущий тариф аккаунта не получен |
| [Polza usage](https://polza.ai/docs/osobennosti/usage) | `usage.cost_rub`, `cost` alias RUB; streaming usage в последнем событии; потеря конца не означает нулевую цену |
| [Polza routing](https://polza.ai/docs/gaidy/provider-selection) | only/max_price/allow_fallbacks; SOKRAT запрещает автоматический fallback |
| [Polza structured output](https://polza.ai/docs/gaidy/structured-output) | schema output зависит от модели; валидировать локально |
| [Polza privacy](https://polza.ai/docs/osobennosti/privacy) и [API index](https://polza.ai/docs/llms.txt) | Страницы доступны; это не согласие владельца на экспорт и не проверка договорных retention/processing условий |

Ссылка GET Key есть в официальном index, но detail page через web tool дала ошибку; месячная семантика key cap и фактическая настройка **не подтверждены**. Условия обработки/выбранный downstream provider/право на контент требуют отдельной проверки владельцем до live. Платные вызовы и dashboard login не использовались.

OpenAI product guidance в этой работе ограничена локальным `codex --help` и доступными tools. Команда из стартового промпта не запускалась; точные Desktop Permissions labels не утверждаются. Текущие права среды не расширяют продуктовые полномочия.
