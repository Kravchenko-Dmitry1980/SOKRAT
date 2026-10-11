# Запуск и передача системному администратору

Локальная реализация T01–T13 включает reader, access/auth, private content/import, FTS, dialogue contracts, lessons/media, exercises, progress/notes, author/admin и технический QR. Тесты и E2E используют synthetic data и localhost. Это не доказывает готовность реального курса, модели, production hosting или пилота.

## Локальный цикл после реализации

```powershell
Set-Location -LiteralPath 'D:\AI\Projects\Active\SOKRAT'
pwsh -NoProfile -File scripts/Bootstrap.ps1 -Mode Synthetic
pwsh -NoProfile -File scripts/Start-Local.ps1
```

Bootstrap проверяет точные Node/npm/Python версии и lockfiles, устанавливает проектные зависимости в root `.venv` и workspace, проверяет OpenAPI, запускает только контейнер `sokrat-local` с закреплённым PostgreSQL image digest, применяет пустую миграцию и выполняет API tests. `.env` создаётся атомарно с локальными случайными секретами, только если файла ещё нет; существующий `.env` не читается для вывода и не перезаписывается. Глобальные настройки и инструменты не меняются.

Start запускает существующий проверенный контейнер и два процесса (API и Next dev) на `127.0.0.1`, фиксируя собственные PID receipts в `.private/run`; занятый порт останавливает запуск без воздействия на чужой процесс. Синтетические E2E подменяют API fixtures; для полного локального бизнес-потока нужна база с подготовленными synthetic records. Не использовать реальные материалы как fixtures.

```powershell
pwsh -NoProfile -File scripts/Stop-Local.ps1
npm run e2e
```

Stop проверяет receipt, executable и entry point, останавливает только подтверждённое дерево процесса SOKRAT и его PostgreSQL контейнер, сохраняя volume. E2E использует локальный кэш браузера `.cache/playwright`; если его ещё нет на этой машине, однократно выполнить `npm --prefix apps/web run e2e:install`. Команда загружает Chromium в игнорируемый локальный кэш, не добавляет браузер в Git.

```powershell
pwsh -NoProfile -File scripts/Verify-All.ps1 -Mode Synthetic
pwsh -NoProfile -File scripts/Stop-Local.ps1
```

Stop использует только собственные receipts, сверяет PID/starttime/executable/workdir, graceful termination; docker stop только service проекта sokrat, **без `down -v`**. Никаких global kill/clean/prune. Итоговый README Luna заменяет обещания scripts проверенными командами и результатами.

## Закрытые входы

Владелец помещает разрешённый файл книги в `.private/inputs/`; путь не выдумывать. Лекции/субтитры/авторские пояснения туда же отдельными файлами. Сначала3–5 страниц sample extraction и human review, затем выбранный раздел. Никакой загрузки во внешние сервисы по факту наличия файла.

Ключ provider задаётся серверным окружением безопасно, не в чат. Для live необходимы все gates SECURITY_AND_COST, текущий allowlist/model snapshot и общий budget ledger. Нельзя в dev восстановить копию БД и продолжить тратить тем же ключом независимо от пилота.

## M0 QR

Stable path принят `/books/ai-dentistry`; `SOKRAT_PUBLIC_BASE_URL` пока пустой. Сборка URL должна запрещать credentials/query token/fragment, IP/localhost для print, временные hosting URLs без owner approval; итог не file URL. Нужен record: exact URL, owner/date, downstream page identity, отсутствие expiry.

T13 создаёт SVG+PNG локально `.private/qr/`, manifest URL/status/hashes, независимое декодирование. Проверенный technical sample ведёт на loopback и маркирован «Технический образец — не для печати». Print mode fail-closed без approved HTTPS/record; не считать example.invalid утверждённым доменом.

После разрешения системный администратор подтверждает реальный переход в anonymous и invited режиме, замену file version без смены URL, HTTPS/redirect, поведение expired/no entitlement; владелец проверяет бумажный образец на реальном телефоне. Только тогда `print_approved`. Генерация/проверка QR этой стадией не исполняется: это deliverable реализации M0, инструменты ещё не созданы.

## Передача на размещение

Передаётся заполненный [ADMIN_HANDOFF](templates/ADMIN_HANDOFF.md), [READER_TEXT](templates/READER_TEXT.md), versioned deployment manifest и redacted test report. Действующий CMS, сервер, домен, SSO/payment неизвестны; не закладывать доступ к ним как факт. Системный администратор может разместить ссылку/страницу входа на существующем сайте отдельно от приложения.

Production вариант: один HTTPS origin/reverse proxy, Next + FastAPI + same-code worker, отдельная PostgreSQL, закрытый storage. Не открывать PostgreSQL/API напрямую в интернет. Secret management/TLS/backups/retention/access owner подтверждаются перед rollout. Production build запрещает development cookie config и deterministic fixtures. Сервисы/volumes с префиксом sokrat; лицензии и vulnerability report проверены до deployment. Production topology ресурсами уточняется после согласования сервера, локальный budget CPU/RAM не обещает hosting SKU.

Release действия (DNS/боевой сайт/deploy/публичный artifact) требуют отдельного поручения; документация не является таким поручением. Remote Git public остаётся без push. Publication content внутри локального кабинета — доменное состояние, не команда публикации репозитория/сайта.

## Backup / restore / rollback

T14 scripts выполняют synthetic PostgreSQL dump и hash-проверку synthetic file artifact в том же backup_id; backup/restore проверен на отдельной synthetic database. Это не проверка production backup schedule, recovery time или реальных файлов. Секреты не кладутся в архив; порядок их восстановления отдельный owner record.

Restore-Test только в новый volume/database `sokrat_restore`, проверенный свободный порт, synthetic data; сверить counts/rights/attempts/locators/files/ledger hashes, затем readonly smoke. Архивы в `.private/backups`, никогда Git. Удаление restore-contour — только exact owned resources с проверкой receipt, без общего Docker prune. Настоящий production restore и удаление old data не входят в предварительную автономию.

Rollback release: остановить новый ingress, вернуть предыдущий проверенный build/config; rollback DB только по совместимой migration strategy/backup runbook после отдельного решения владельца. Не запускать Alembic downgrade вслепую с реальными данными. Paid off после restore до reconciliation расходов, чтобы старый snapshot не восстановил бюджет.

## Внешние условия

Книга/права; авторский обработанный раздел/уроки/рубрики; разрешение на медиа и образ/голос при таком формате; постоянный HTTPS URL; сервер/админ доступ; privacy/retention policy участников; выделенный provider/key/цена/processing consent/key cap; реальный human review. Они не блокируют synthetic локальную разработку, но блокируют соответствующие live/print/pilot gates. Владельцы и статусы — STATUS.
