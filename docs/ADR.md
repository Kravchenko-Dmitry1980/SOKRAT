# ADR — решения 09.10.2026

Базовые решения ниже приняты 09.10.2026. T01 и T02 реализованы и проверены на этой рабочей станции; бизнес-карточки T03–T16 ещё не проверены. Внешние разрешения этим документом не выдаются.

| ID | Решение и причина | Альтернатива / последствия |
|---|---|---|
| ADR-01 | Next.js + FastAPI + PostgreSQL, модульный монолит. Соответствует брифу, разделяет UI и обработку | Только Next уменьшил бы процессы, но дублирование Python pipeline не нужно; микросервисы добавили бы эксплуатацию |
| ADR-02 | Одна FastAPI session auth, same-origin proxy, CSRF | Две auth-системы/токены localStorage отвергнуты; proxy надо проверить на cookies, HEAD/Range и no-store |
| ADR-03 | PostgreSQL FTS baseline; embeddings не входят в обязательный M1 | Гибрид добавлять лишь после measured retrieval gap, лицензии/ресурсов; не платить за vector DB |
| ADR-04 | Immutable source + edition + publication revision; full-book reading отделено от approved RAG corpus | Перезапись текста на месте ломает provenance и цитаты; версии требуют места/retention |
| ADR-05 | DB queue/lease/fencing из того же кода | Redis/Celery сейчас лишние; paid dispatch нельзя retry как обычный job |
| ADR-06 | Общий ledger в копейках и fail-closed BudgetGuard; два слота; 800/900/1000 ₽ | Локальный счётчик/баланс в UI не выдерживает гонки/рестарт; внешний доступ к ключу разрушает глобальную гарантию |
| ADR-07 | ИИ baseline disabled + маркированный deterministic test adapter; Polza только после gates | Mock не считается live assistant; выбор model_id отложен до capabilities/цены/качества/разрешения |
| ADR-08 | Светлое чтение, тёмный вход, оригинальный статичный Сократ; без копирования лица/обложки | WebGL/стриминговый аватар ухудшают стоимость, скорость, accessibility; голос отдельный будущий бюджет |
| ADR-09 | Ручные приглашения/права, хешированные коды, платежи off; стабильный book route | CMS/SSO/магазин неизвестны; локальный пилот не зависит от них, печатный QR зависит от HTTPS |
| ADR-10 | Next 16.4.0, React 19.3.0, TS 5.9.3; Python 3.12.13, PG 16.12 local baseline | Локальные exact locks/install/build/advisory checks прошли T01; production runtime/topology и load проверяются позднее. TS 7 не нужен |
| ADR-11 | M1 без streaming частичного ответа: POST→Job→poll→проверенный Message | Упрощает проверку цитат и unknown usage; API не обещает токены в реальном времени |
| ADR-12 | Полный HTTP/DTO контракт в OpenAPI + полная endpoint/DTO карта в CONTRACTS | T01 создал literal contract для всей карты и генерируемую TS схему; handler реализация выполняется по карточкам и не следует из наличия YAML |
| ADR-13 | Frontend lint/format — Biome2.5.15; E2E использует project-local Playwright cache через Node wrapper | Первоначальная ESLint цепочка содержала high advisory в транзитивной зависимости; Biome убрал её, итоговый `npm audit` чист. Chromium не устанавливается глобально: один раз загружается командой `npm --prefix apps/web run e2e:install` в игнорируемый `.cache/playwright` |
| ADR-14 | T02 auth: сохранить утверждённый limit≤5 на login+IP и добавить shared IP cap100/15min с удалением просроченных buckets; login/reset блокируют один subject row; повторная выдача invite/reset отзывает предыдущие токены; staging и production cookies получают Secure | IP для лимита берётся из ASGI peer address, forwarded headers не угадываются. До сетевого пилота администратор должен подтвердить trusted proxy/ingress и внешний distributed-rate-limit. Новые `revoked_at` и throttle index входят в миграцию T02; поведение покрыто PostgreSQL регрессиями. |

Результат T01: `Bootstrap.ps1 -Mode Synthetic`, миграция пустой PostgreSQL и20 API tests PASS; OpenAPI3.1 валиден,54 пути; Next build/typecheck/Vitest/Playwright проходят. Это подтверждает локальный каркас, не бизнес-сценарии, содержимое книги или pilot readiness.

Обновления: новый ADR добавляется с датой, мотивом, изменённым контрактом, совместимостью данных и тестом. Старое решение помечать superseded; не стирать историю. Изменение внешнего scope/расходов/публикации требует отдельной инструкции владельца.
