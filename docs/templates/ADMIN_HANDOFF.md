# Пакет системному администратору — шаблон

Статус: NOT_DEPLOYED / NOT_FOR_PRINT. Документ не разрешает изменения боевых сайтов/DNS. Фактические локальные evidence и следующий список действий заполнены в [пакете системному администратору](../ADMIN_HANDOFF_PACKET.md); этот шаблон оставлен для подтверждения target-specific полей после поручения владельца.

| Поле | Подтверждение |
|---|---|
| Ответственный владелец / администратор / дата разрешения | Не подтверждено |
| Постоянный HTTPS base URL | Не подтверждено |
| Stable path | `/books/ai-dentistry` |
| Host/topology, ресурсы, TLS/reverse proxy | Не подтверждено |
| Локальная версия + lock hashes + test report | Подготовлены в `ADMIN_HANDOFF_PACKET.md` и `DEPLOYMENT_MANIFEST.local-synthetic.v1.json`; production image/build package не создавался |
| Storage/DB/backup scope, retention/access control | Не подтверждено |
| Права на файл/публичные метаданные, версия/hash | Не подтверждено |
| Provider/key budget/consent qualification | Не подтверждено |
| QR SVG/PNG/manifest + decode exact URL | Локальный technical sample декодирован независимо; `NOT_FOR_PRINT`, артефакты остаются ignored в `.private/qr/` |
| Anonymous/invited/revoked сценарии | Не проверено |
| Backup restore evidence / rollback contact | Не проверено |
| Phone printed sample / print approval | BLOCKED_EXTERNAL: постоянный HTTPS-домен и разрешение владельца/администратора не подтверждены; бумажный образец не печатался |

Порядок: подтвердить URL и права → проверить закрытое размещение приложения/файлов → настроить только согласованную ссылку/вход на сайте → проверить сквозной путь → проверить замену редакции без смены URL → QR decode/phone paper sample → письменная отметка print approval. Никогда не печатать temporary/signed file URL, IP, localhost или пароль. Не прикладывать secrets к этому документу.
