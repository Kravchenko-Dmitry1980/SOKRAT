# Пакет системному администратору — инженерная подготовка M0/M1

## Текущий T16 статус, 13.10.2026

Владелец подтвердил, что `/author` загружается; synthetic-книга просит код доступа. Предыдущий одноразовый код погашен в аккаунте, к которому владелец сейчас не может войти или который не помнит. Владелец разрешил выпуск одного нового кода и его погашение через обычный UI; он сообщил, что `/admin` открыта, и получил точные шаги. Код пока не выпущен, пароль не сбрасывался. Protected reader path и F01–F12 остаются незавершёнными. Новый код не включать в handoff или чат.

**Версия пакета:** 1.0

**Дата среза:** 13.10.2026, Europe/Moscow

**Статус:** `LOCAL_SYNTHETIC_ONLY` · `NOT_DEPLOYED` · `NOT_FOR_PRINT` · `NOT_PILOT_READY`

Этот пакет описывает локальную реализацию и необходимые условия следующего этапа. Он не является поручением на размещение, изменение сайта/DNS, публикацию, печать или обработку реального содержимого.

## Объект передачи

| Параметр | Текущее подтверждённое состояние |
|---|---|
| Проект / стабильный маршрут | СОКРАТ; `/books/ai-dentistry` |
| Локальный исходный код | Ветка `codex/sokrat-m0-m1`, HEAD `121429b`; рабочая копия содержит незакоммиченные изменения кода, тестов и документов, поэтому не является замороженным deployment source |
| Зафиксированные зависимости | `package-lock.json` SHA-256 `2e1c8b1db417c6c2ccc2c2eaa76be41260a24021fd038a9246949255bbba6118`; `services/api/uv.lock` SHA-256 `fe7b86fa2dd0281456086f1e9218b6159b57a88531d45c3c59cb2781d2f63c78` |
| Последняя полная локальная проверка | `Verify-All.ps1 -Mode Synthetic -ReuseLocalWebServer`, run `06514c7a31164a5cb1308ac6c486ac6c`, 14/14 шагов PASS; API 283/283, Playwright 30/30, Vitest 23/23; build/E2E/privacy/secret/dependency/backup checks PASS; отдельно T14 load: 30 сессий, 180/180 HTTP 200; apps/web/.next сохранён, `tsconfig.json` и `next-env.d.ts` восстановлены после временного Next build; отчёт `.private/reports/verify-06514c7a31164a5cb1308ac6c486ac6c.json` |
| Последний полный API suite | 283/283 tests; 104 существующих Alembic path-separator warnings (13.10.2026). Verify-All после UI review fixes прошёл 14/14 с переиспользованием loopback-сервера и изолированной сборкой; прежний `.next` сохранён. |
| Security diff review | Latest scan `f7a89d7f-3d0b-4e50-9cc3-f66228b9fd99`: no confirmed candidates survived review of 47 inventory rows; partial coverage because production deployment evidence is external. Not a full repository baseline or production qualification |
| Локальная среда | Web http://127.0.0.1:3100, API http://127.0.0.1:8100, PostgreSQL host port 127.0.0.1:55432; последний штатный запуск `scripts/Start-Local.ps1` — receipt `20261013T091541Z-a82879b3`. GET web homepage и API health вернули HTTP 200 с `nosniff`; это loopback, не production topology |
| Реальный target / owner / администратор | Не подтверждены; домен, сервер, контакт администратора и разрешение на размещение не предоставлены |
| Книга и авторские материалы | Реальный файл книги и права не предоставлены; локальный визуальный референс и его производные в пакет не входят |
| AI / внешняя обработка | В локальном synthetic-профиле provider, paid AI и external content выключены; секреты и `.env` в пакет не входят |
| QR | T13 technical SVG/PNG независимо декодированы; точная цель — loopback, артефакты остаются закрытыми в `.private/qr/`, статус `NOT_FOR_PRINT` |
| T16 sign-in | `/admin` ранее подтвердил активную версию 2 предложения `book.read` на 1 день без скачивания и audit `CodeRedeemed`/`EntitlementGranted`. Старый код погашен в другом аккаунте и не восстанавливается. Владелец разрешил выпуск и погашение ровно одного нового synthetic-only кода; сообщил, что `/admin` открыта, и получил точные шаги проверить предложение, выпустить код и погасить его в той же доступной учётной записи. Код пока не выпущен. Browser Security Policy не позволяет Codex управлять пользовательской вкладкой; код не передавать в чат. После перезагрузки службы восстановлены штатным launcher; владелец сообщил, что `/author` загружается, а книга просит код. `/learn` не показывает активных курсов; course/lesson/exercise в `/author` остаются draft. Protected reader path и F01–F12 reconciliation не завершены. Пароли, cookies и значения кодов доступа в пакет не включены |

Машиночитаемый локальный срез: [DEPLOYMENT_MANIFEST.local-synthetic.v1.json](DEPLOYMENT_MANIFEST.local-synthetic.v1.json). Он фиксирует только проверенные значения и явно неизвестные поля; он не настраивает production.

## Команды только для локальной synthetic-сборки

Из PowerShell:

```powershell
Set-Location -LiteralPath 'D:\AI\Projects\Active\SOKRAT'
pwsh -NoProfile -File scripts/Bootstrap.ps1 -Mode Synthetic
pwsh -NoProfile -File scripts/Start-Local.ps1
```

Локальный web: `http://127.0.0.1:3100/`; API health: `http://127.0.0.1:8100/api/v1/health`. Остановка только receipt-управляемых локальных сервисов и контейнера проекта:

```powershell
pwsh -NoProfile -File scripts/Stop-Local.ps1
```

Опциональный synthetic reader demo можно подготовить только для существующей локальной admin-учётки и loopback PostgreSQL; из `services/api` команда создаёт PDF исключительно внутри `.private` и не выдаёт доступ:

```powershell
& '..\..\.venv\Scripts\python.exe' -m sokrat.cli seed-synthetic-demo --login admin-login
```

Не публиковать порты, не переносить `.env` и базу на сервер, не открывать PostgreSQL/API напрямую в интернет. Для реального размещения требуется отдельный target-specific план и разрешение владельца.

## Требования до любого размещения

1. Владелец и администратор письменно подтверждают target host, постоянный HTTPS origin, путь/redirect, точные обязанности и поручение на размещение. Сейчас это `BLOCKED_EXTERNAL` (B04).
2. До импорта подтвердить книгу/права, автора, лицензии медиа, раздел и human reviewer (B01–B03). Содержимое хранить только в закрытом серверном storage; не использовать `public/`, браузерное хранилище или публичные артефакты.
3. Согласовать privacy, срок доступа и retention до участников (B07). Настроить отдельную PostgreSQL, закрытый storage, TLS/reverse proxy, резервное копирование и процедуру восстановления; значения production-параметров сейчас неизвестны.
4. До сетевого пилота подтвердить trusted ingress/client IP и внешний распределённый rate limit (B08). Не считать локальный ASGI smoke сетевой квалификацией.
5. Не включать платный provider и внешнюю передачу, пока владелец отдельно не квалифицирует ключ, актуальные цены/usage, provider-side cap, общий BudgetGuard и consent (B05–B06). Текущий профиль оставляет платные и внешние функции выключенными.
6. До `print_approved` подтвердить точный постоянный URL, anonymous/invited/revoked сценарии, замену редакции при неизменном URL и бумажный QR на реальном телефоне. Loopback sample печатать нельзя.
7. Завершить owner-led T16 вход и путь `access → book → context → source → exercise → state → author`; сверить F01–F12. Автоматические тесты не заменяют человеческое подтверждение.

## Readiness и приложенные документы

| Gate | Статус | Что ещё требуется |
|---|---|---|
| `TECH_READY` | `NOT_READY` | Synthetic edition и draft-контент есть; redeem и entitlement grant подтверждены audit. Владелец сообщил, что текущая проверка книги выполнялась под другой учётной записью; ручной reader journey под аккаунтом-погасителем ещё нужен, далее — human review/publish и F01–F12 reconciliation |
| `CONTENT_READY` | `BLOCKED_EXTERNAL` | Реальная книга/права, содержание и human review |
| `PILOT_READY` | `BLOCKED_EXTERNAL` | TECH + CONTENT, квалифицированные provider/consent, hosting/HTTPS, ingress/retention и реальный E2E |
| `PILOT_VALIDATED` | `NOT_STARTED` | Пилот с реальными взрослыми участниками и human review результатов |

Сопутствующие материалы: [DEPLOYMENT_AND_HANDOFF](DEPLOYMENT_AND_HANDOFF.md), [ADMIN_HANDOFF template](templates/ADMIN_HANDOFF.md), [READER_TEXT draft](templates/READER_TEXT.md), [FINAL_ACCEPTANCE](FINAL_ACCEPTANCE.md), [STATUS](STATUS.md). Передавать их только в согласованном владельцем контуре; реальные данные, credentials и private reports в репозиторий не добавлять.
