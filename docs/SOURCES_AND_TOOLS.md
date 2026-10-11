# Источники и аудит инструментов

Дата первичного аудита: **09.10.2026, Europe/Moscow**; точечная сверка QR-зависимостей и security review обновлены 10.10.2026. Только SOKRAT и относящиеся skill metadata/runtime paths. Соседние проекты, browser profiles, auth.json и чужие БД не читались. Ключи не запрашивались/не проверялись через секретные хранилища.

## FACT — локальное и удалённое состояние

- Исходно только `oblogka.png` (2 220 518 bytes) и три Markdown в `prompts/`; `.git`, `.agent/manifest.yaml`, локальный AGENTS и книга отсутствовали. Родительские инструкции по относящимся путям не найдены; действуют соглашения владельца в чате.
- GitHub public REST metadata: `Kravchenko-Dmitry1980/SOKRAT`, `private=false`, `visibility=public`, `default_branch=main`, `size=0`; `git ls-remote --symref` успешно вернул пустой список refs. Это совместно подтверждает пустой remote в момент аудита; история утечек ранее не доказана.
- На этапе аудита выполнены только `git init -b main` и `git remote add origin https://github.com/Kravchenko-Dmitry1980/SOKRAT.git`. Затем создан локальный branch `codex/sokrat-m0-m1`, documentation baseline `ebeb203` и T01 implementation commit `8ad47f2`; commits не отправлялись. Push/PR/Pages/releases не выполнялись.
- Windows build10.0.26200, PowerShell7.6.6 Core; Ryzen9 7940H,16 logical CPU,33 522 073 600 bytes RAM (~31.2GiB), D: свободно ~116.6GiB.
- Docker engine ответил29.8.1; Compose5.5.1. T01 закрепил project-local PostgreSQL по image digest и создал только `sokrat-local-db-1` с volume `sokrat-local_pgdata`. Bootstrap, migration и health checks PASS; последняя проверка остановки подтвердила `exited`, сохранённый volume и свободные порты3100/8100/55432.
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

T01 создал точные lockfiles и фактически проверил зависимости на Windows без глобальной установки: Node24.19.0/npm11.17.0, Python3.12.13; Next16.4.0, React/ReactDOM19.3.0, TypeScript5.9.3, Biome2.5.15, Playwright1.64.0, Vitest5.0.3, openapi-typescript7.13.0; FastAPI0.143.0, Pydantic2.14.0, pydantic-settings2.15.0, SQLAlchemy2.1.4, Alembic1.20.0, psycopg3.3.6, pypdf6.19.0, python-multipart0.0.32, pytest9.1.1, Ruff0.16.10. PostgreSQL16.12 закреплён через локально доступный image digest в `infra/compose.yaml`. `npm ci --ignore-scripts`, `uv sync --locked`, `npm ls --depth=0`, OpenAPI validator и полный T01 Bootstrap прошли; lock и smoke совместимость подтверждены только для этого runtime, не для будущего production.

Лицензии и advisories проверены для установленных пакетов: Next/React/FastAPI/Pydantic/SQLAlchemy/Alembic/pytest/Ruff — MIT; TypeScript — Apache-2.0; pypdf — BSD-3-Clause; psycopg — LGPL-3.0-only; PostgreSQL — [PostgreSQL License](https://www.postgresql.org/about/licence/). `npm audit --audit-level=high` завершился с 0 уязвимостей. `pip-audit` сообщил об отсутствии известных уязвимостей зависимостей, но пропустил локальный `sokrat-api` как пакет, отсутствующий на PyPI. `pip-licenses` увидел76 записей; единственный `UNKNOWN` — собственный `sokrat-api`, потому что проекту LICENSE не назначен. Это не следует трактовать как внешнюю библиотеку или разрешение на публикацию. Первоначальный ESLint dependency path был заменён на Biome после high advisory в транзитивном пакете; итоговый lock повторно прошёл npm audit. Транзитивный аудит пакетов есть, SBOM/production distribution review остаются T14. Не назначать проекту LICENSE. Модели/голоса/fonts — отдельные права, не наследуются от SDK.

T13 добавил только в dev-группу точные версии QR-инструментов. Windows CPython 3.12 wheel resolution прошёл через `uv.lock`; `pip-licenses` показал Pillow12.3.0 MIT-CMU, Segno1.6.6 BSD License и zxing-cpp3.1.1 Apache-2.0. Новый полный `pip-audit` прогон (10.10.2026) не нашёл известных уязвимостей; локальный `sokrat-api` пропускается, поскольку его нет на PyPI. Повторный общий audit всё равно входит в T14.

## Доступные средства этой сессии

| Средство | Задача | Доступность/использование | Возможная стоимость | Безопасная альтернатива |
|---|---|---|---|---|
| exec_command, apply_patch, view_image | Локальные документы/аудит | Фактически использованы | В рамках среды Codex | PowerShell и текстовый просмотр |
| web | Официальные публичные docs | Фактически использован | Без платного вызова продуктового ИИ | Сохранённый краткий source register |
| Context7 MCP | Актуальные Next docs | resolve/query фактически ответили | Не предполагает бюджет Polza; отдельные условия аккаунта неизвестны | Официальный Next docs |
| `om` MCP recall | Предыдущие решения SOKRAT | Tool доступен; ответ: нет MCP roots/identity, scoped память проекта не видна | Не выполнялся платный reasoning | Текущий бриф и файлы; не обходить scope |
| collaboration | Один read-only review | Использован независимый checklist/review | Расход доступного лимита Codex, не Polza | Self-review |
| writing-plans, verification-before-completion | План/доказательства | SKILL.md прочитаны | Не вызывают отдельный provider сами | Карточки и фактические проверки |
| executing-plans, TDD, systematic-debugging | Последовательное выполнение карточек | SKILL.md прочитаны; T01 Bootstrap/E2E и change-caused fixes выполнены | По среде Codex | Native PowerShell/pytest/Playwright |
| Playwright Chromium | Локальный UI smoke | Запущен из `.cache/playwright`; E2E и визуальный обзор PASS на360/768/1440 px; screenshots только `.private/ui-review/` | Локальный browser download только при отсутствии project cache | `npm --prefix apps/web run e2e:install` |
| imagegen/fal/HeyGen/voice integrations | Не нужны для документации | Некоторые tools/skills объявлены, доступ аккаунта/квоты не проверялись | Возможны платные операции | Оригинальный локальный CSS/SVG, готовое разрешённое видео |

Не делались массовая установка plugins, активация hooks, изменение global Codex, поиск по почте/Drive. Факт metadata инструмента не подтверждает login, тариф или разрешение использовать чужой сервис. `Astra 6` и `Luna 6` — выбор владельца в UI, не product model_id. Никакие настройки разрешений не ослаблялись.

Skill `writing-plans` предлагает другой каталог и выбор subagent workflow; здесь приоритет брифа: `docs/IMPLEMENTATION_PLAN.md`, один исполнитель; помощь — только независимый review. Локальные commits разрешены владельцем через prompt02; перед каждым требуется точный staged review и privacy/secret scan. Push остаётся запрещённым.

## Проверенные официальные источники

| Source | Что подтверждено / предел |
|---|---|
| [GitHub repository API](https://api.github.com/repos/Kravchenko-Dmitry1980/SOKRAT) | public/default branch/size, read-only; плюс пустой ls-remote |
| [Next installation](https://nextjs.org/docs/app/getting-started/installation) и Context7 `/vercel/next.js/v16.2.9` | Node≥20.9; lint отдельной командой, `next lint` удалён. Конкретные pins сверены npm registry |
| [npm Next metadata](https://registry.npmjs.org/next/16.4.0), [React](https://registry.npmjs.org/react/19.3.0), [TS](https://registry.npmjs.org/typescript/5.9.3) | Версии/engines/license metadata, не запуск сборки |
| [PyPI FastAPI](https://pypi.org/pypi/fastapi/0.143.0/json), [Pydantic](https://pypi.org/pypi/pydantic/2.14.0/json), [SQLAlchemy](https://pypi.org/pypi/sqlalchemy/2.1.4/json), [Alembic](https://pypi.org/pypi/alembic/1.20.0/json), [psycopg](https://pypi.org/pypi/psycopg/3.3.6/json), [pypdf](https://pypi.org/pypi/pypdf/6.19.0/json) | Python requirements и licenses; install/lock пока отсутствуют |
| [python-multipart 0.0.32 на PyPI](https://pypi.org/project/python-multipart/0.0.32/) и [advisories сопровождающего](https://github.com/Kludex/python-multipart/security/advisories) | Apache-2.0; точная версия закреплена в `pyproject.toml` и `uv.lock`. Проверены опубликованные исправления advisory и локальные `pip-audit`/`pip-licenses` в T04; известных уязвимостей зависимостей не найдено. Это проверка пакета, не квалификация публичного upload endpoint |
| [Segno 1.6.6 на PyPI](https://pypi.org/project/segno/1.6.6/) и [официальный репозиторий](https://github.com/heuer/segno) | BSD License; используем локальную генерацию QR в SVG и PNG, dev dependency |
| [zxing-cpp 3.1.1 на PyPI](https://pypi.org/project/zxing-cpp/3.1.1/), [Python binding](https://github.com/zxing-cpp/zxing-cpp/blob/master/wrappers/python/README.md), [лицензия](https://github.com/zxing-cpp/zxing-cpp/blob/master/LICENSE) | Apache-2.0; официальный wheel совместим с CPython3.12 Windows x86-64; используется как независимый декодер |
| [Pillow 12.3.0 на PyPI](https://pypi.org/project/pillow/12.3.0/) | MIT-CMU по локальному `pip-licenses`; dev-only image loader для ZXing |
| [PostgreSQL FTS16](https://www.postgresql.org/docs/16/textsearch.html) | Полнотекстовый поиск есть в выбранной СУБД; качество русского корпуса ещё измерить |
| [Polza models](https://polza.ai/docs/gaidy/models), verified 10.10.2026 | GET `/api/v1/models`; model pricing lists RUB-per-million dimensions and model endpoint paths; account/model price snapshot not obtained |
| [Polza usage](https://polza.ai/docs/osobennosti/usage), verified 10.10.2026 | `usage.cost_rub` and alias `cost` in RUB plus prompt/completion/total token counts; missing final usage is unresolved spend |
| [Polza routing](https://polza.ai/docs/gaidy/provider-selection), verified 10.10.2026 | `provider.only`, `allow_fallbacks`, and `max_price.prompt/completion` in RUB per million tokens; adapter sends the exact rates from the dispatch grant. Per-account/route enforcement is not live-qualified |
| [Polza structured output](https://polza.ai/docs/gaidy/structured-output), verified 10.10.2026 | JSON Schema `strict`; capability depends on the selected model and local validation remains mandatory |
| [Polza API index](https://polza.ai/docs/llms.txt) | OpenAPI/documentation discovery only; no live request or account access |
| [Polza privacy](https://polza.ai/docs/osobennosti/privacy) и [API index](https://polza.ai/docs/llms.txt) | Страницы доступны; это не согласие владельца на экспорт и не проверка договорных retention/processing условий |

Ссылка GET Key есть в официальном index, но detail page через web tool дала ошибку; месячная семантика key cap и фактическая настройка **не подтверждены**. Условия обработки/выбранный downstream provider/право на контент требуют отдельной проверки владельцем до live. Платные вызовы и dashboard login не использовались.

OpenAI product guidance в этой работе ограничена локальным `codex --help` и доступными tools. Команда из стартового промпта не запускалась; точные Desktop Permissions labels не утверждаются. Текущие права среды не расширяют продуктовые полномочия.
