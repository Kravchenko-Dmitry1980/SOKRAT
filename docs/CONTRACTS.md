# Контракты v1

Нормативные решения для реализации. T01 уже расширил `contracts/openapi.yaml` до полного OpenAPI3.1 контракта и сгенерировал `apps/web/lib/api/schema.ts`; DTO и бизнес-обработчики ниже остаются реализацией последующих карточек. Контрактный тест сверяет все literal operations и ключевые safety invariants. Не создавать несколько конкурирующих DTO вручную.

## Общие правила

- HTTP prefix `/api/v1`; opaque UUID для persistent IDs; slug только для публичного маршрута. Время RFC3339 UTC, месячный ключ `YYYY-MM` считается PostgreSQL clock в Europe/Moscow. Денежные значения — integer kopecks, тариф — Decimal RUB/1M.
- Sensitive identity responses from `GET /auth/csrf`, session/login/invite/reset endpoints, `GET /me`, and admin invitation/reset-token issuance must set `Cache-Control: private, no-store` for every success and error status. The shared API `Error` response also carries this header by default. The public HTTP response is the test seam; production intermediary behavior remains a separate deployment check.
- JSON snake_case, неизвестные поля mutation DTO отклонять. `request_id` в ответе и логах; ошибок с secrets/raw SQL/prompt нет. Cursor pagination 20/default, 100/max, серверная сортировка стабильна по ID.
- `GET /me/notes`, `GET /conversations`, `GET /conversations/{id}/messages`, and `GET /admin/audit` expose bounded cursor pages as `{items,next_cursor}`. The opaque cursor is a versioned keyset position over the server timestamp and UUID tie-break; `next_cursor` is null on the last page. Owner, capability, and organization checks run for every page; a cursor never grants access.
- `Idempotency-Key` UUID обязателен на активации, приглашении/выдаче прав, импорте, сообщении и submission. Scope `(actor_id, operation, key)`, сохранять request_hash/result_id; другая нагрузка с тем же ключом →409. Записи paid/activation/attempt dedupe не удалять пока жив соответствующий результат. Запрос не дублирует side effects при reconnect.
- Updates с `expected_version` (integer≥1); конфликт →409 `VERSION_CONFLICT`; никаких silent lost updates. Исключение для первого PUT Progress: `expected_version=0` означает create-if-absent; ≥1 — compare-and-swap существующей записи. Два параллельных первых PUT: один200/version1, второй409, без перезаписи. Read DTO не содержит security/internal fields.
- Ошибка: `{error:{code,message,request_id,retryable,details?}}`; details — allowlist field names/status, не существование чужого объекта. Unauthorized=401; неизвестный/недоступный чужой ресурс=404; роль не разрешена на известном owned ресурсе=403; invalid=422; rate=429; dependency=503.

## Сущности и инварианты хранения

| Таблица/модель | Ключевые поля и связи | Ограничение |
|---|---|---|
| Organization, User, Membership | org_id; user_id/login/password_hash; role reader/author/admin | unique(org,user,role); author роль только в своей org, admin тоже scoped |
| Author | id, org_id, user_id, display_name | Не отдельная auth-учётка |
| Session, Invitation | token_hash, expires_at, revoked_at; nullable org_id for legacy tokens, allowed_role, max_uses=1 | New invitation is created by an organization admin and stores that org; acceptance creates Membership in that org; raw token only at creation |
| Book, BookEdition, Chapter | book.author_id, slug; edition source_hash/object_id/version; chapter ordering | unique(book,version); source bytes immutable; активная редакция отдельный указатель |
| SourceFragment | id, org_id, edition_id, source_id, source_version, content_hash, title, locator, text, quality_state | unique(edition,source_id,source_version,content_hash); append-only опубликованный текст |
| Publication | resource_type/id/revision, draft/approved/published/archived, approved_by/at, published_by/at | Публикуется только та же утверждённая ревизия; редактирование создаёт draft |
| Course, CourseFragment, Lesson | course.author/org/edition; allowlisted fragment + publication; lesson source/media/version | unique(course,fragment,publication_revision); весь AI context в явном corpus |
| MediaAsset, TranscriptSegment | object_id/hash/type/duration; start_ms/end_ms/text/version | таймкод внутри duration; transcript публикуется/авторизуется вместе с медиа |
| Offer, Enrollment, Entitlement | Offer capability list/version/terms; user/course; action/resource/version_policy/expires/revoked | Enrollment не даёт прав сам; default version_policy=exact edition; grant snapshot неизменяем |
| ActivationCode | code_hmac, offer_snapshot, expires_at, consumed_by/at | unique(code_hmac), атомарный consume, не plaintext |
| Conversation, Message, Citation | user/course/edition/mode; role/body/status; fragment/version/locator/quote/hash | private user ownership; citation только из выданного retrieval packet |
| Exercise, ExerciseRevision | kind self_check/teach_back/find_error, prompt/options, explicit find_error sample, private rubric/answer, publication | до submit только public prompt/options и явно помеченный find_error sample; без rubric/answer/hidden HTML |
| Attempt, Feedback | user/exercise_revision/submitted_answer/time/share_with_author; rubric_result/reviewer/AI flag | submitted immutable; unique(user,exercise_revision,idempotency_key); feedback не перезаписывает историю; ответы владельца не видны автору без явной передачи |
| Progress, Note | owner/course/locator/version; owner/edition/body/version | progress keyed by the owner+course; notes are private and edition-scoped; access is rechecked on reads; position and attempt activity are not evidence of competence |
| TeacherQuestion, TeacherReply | user/course, explicitly shared question/context, assigned_author | автор видит только выбранный вопрос/контекст, не весь Conversation |
| Job, AuditEvent | type/key/state/lease/fence/attempt; actor/action/resource/result | job idempotency unique; audit append-only без содержимого |
| BudgetPeriod, UsageReservation, UsageEntry | project/month; estimated_kop/state/dispatch_id; actual_kop/billing_period | lock project budget; unique dispatch/reservation settlement; нет float |
| ModelPriceSnapshot | model_id/provider_id, exact price JSON/hash, fetched_at, expires_at, capabilities | immutable; действителен ≤24h, неизвестное поле тарифа блокирует модель |

FK включают org_id для межорганизационных связей (composite FK либо эквивалентная DB constraint). SQL repository требует `AccessScope`, глобального `get_all_fragments()` для читателя нет. Ошибки FK не раскрываются в HTTP.

## Locator / цитата / контекст

`Locator` discriminated union:

- PDF: `{kind:'pdf',pdf_page_index:0..N-1,printed_page_label:string|null,fragment_id:UUID|null}`. UI пишет «Страница PDF 7 (печатная 3)» для index=6. printed label может быть `iv`, не integer.
- Text: `{kind:'text',chapter_id:UUID,paragraph_index:int>=0}`.
- Media: `{kind:'media',media_id:UUID,start_ms:int>=0,end_ms:int>start_ms}`.

  `ContextSelection={edition_id,fragment_id?,locator,selected_text?,time_ms?}`. selected_text≤2000 символов, question≤2000; сервер сверяет текст/locator с разрешённым фрагментом, user text не становится источником. Для `kind=media` time_ms обязателен, попадает в `[start_ms,end_ms)`, интервал не шире60 секунд и точно соответствует опубликованному transcript segment в пределах duration; пользовательский timecode не заменяет серверную авторизацию и текст источника. PDF без text layer — page context и published processed fragments, UI не обещает selection.

`Citation={fragment_id,edition_id,source_version,content_hash,locator,quote}`; quote точная подстрока нормализованного опубликованного фрагмента, ≤600 символов. Проверить ID в retrieval packet, hash/version/locator, текущую публикацию и права. Возвращаемое `source_url` строит сервер. Для video_bundle endpoint выдаёт только разрешённую выдержку, без PDF. Не выдавать citation metadata недоступного материала. Semantic support оценивается отдельно.

## Application service interfaces

| Service / точная сигнатура | Семантика |
|---|---|
| `authorize(subject: Subject, action: Action, resource: ResourceRef) -> AccessScope` | Вызывает отказ до обращения к content; scope содержит user/org/course/edition/capabilities/version |
| `redeem_code(subject, raw_code: str, key: UUID) -> EntitlementView` | HMAC pepper, constant-time lookup по digest, locked transaction; тот же аккаунт получает previous result |
| `import_source(subject, asset_id: UUID, edition_id: UUID, key: UUID) -> JobView` | Контент только private, импорт по hash/parser_version/idempotency |
| `retrieve(scope: AccessScope, query: str, context: ContextSelection | None, limit: int=5) -> RetrievalPacket` | Packet: request_id, corpus_revision, fragments[]; максимум5, FTS до генерации |
| `reserve(request: CostRequest, key: UUID) -> Reservation` | До внешней отправки атомарно фиксирует max cost и global slot |
| `settle(reservation_id: UUID, usage: VerifiedUsage) -> UsageEntry` | Один итог, Decimal→ceil копейки, проверка фактической цены/периода |
| `mark_unknown(reservation_id: UUID, reason: str) -> Reservation` | Не освобождает деньги/slot автоматически, ставит global paid freeze |
| `release_unsent(reservation_id: UUID, proof: UnsentProof) -> Reservation` | Только подтверждённое отсутствие dispatch; timeout не proof |
| `generate(request: GenerationRequest) -> GenerationResult` | Provider adapter не вызывается напрямую в роутерах/тестах live; получает reservation/approved capability snapshot |
| `submit_message(subject, conversation_id: UUID, dto: MessageInput, key: UUID) -> MessageAccepted` | Сохраняет вопрос+Job в одной транзакции; 202 с user_message_id/job_id. Не более 3 queued/running dialogue jobs на subject суммарно по его диалогам; при переполнении — 429 `DIALOGUE_QUEUE_LIMIT`, `Retry-After: 60`, запрос не сохраняется. Повтор того же idempotency key возвращает уже созданный Job и при полном лимите. |
| `validate_citations(scope, packet, answer: AnswerDraft) -> ValidatedAnswer` | При плохой ссылке нет публикации raw answer; `insufficient_sources`/review |
| `submit_attempt(subject, exercise_id: UUID, dto: AttemptInput, key: UUID) -> AttemptView` | Сначала durable submission, затем deterministic self-check/awaiting_review; idempotent retry resumes interrupted evaluation |
| `get_latest_attempt(subject, exercise_id: UUID) -> AttemptView | None` | Только собственная попытка текущей опубликованной revision; страница восстанавливает ответ/feedback после reload без browser storage |
| `publish(subject, resource: ResourceRef, expected_version: int) -> PublicationView` | Только author/admin с human approval exact revision; bump corpus/access/cache version |

### Provider adapter T07

`mark_dispatching(...)` возвращает внутренний `DispatchGrant` только после сохранения состояния `dispatching`. Grant содержит reservation/project/actor/course IDs, purpose, provider/model, input/output limits, consent и точные RUB/tokenizer/verification fields из той же неизменяемой `PriceSnapshot`. Adapter принимает grant вместе с `ProviderCapabilitySnapshot`; price snapshot ID, тариф, tokenizer, verifying admin и срок действия обязаны совпадать. Route, schema и reasoning capabilities дополнительно проверяются до HTTP; `SOKRAT_POLZA_ROUTE_ALLOWLIST` ограничивает downstream route отдельно от gateway provider allowlist `polza`.

`GenerationRequest` содержит только ограниченный массив messages, уже рассчитанный `input_token_upper_bound`, `max_output_tokens` и локальную output schema. IDs grant/пользователя/курса/редакции/источника не сериализуются. Wire body содержит модель, сообщения, `max_tokens`, `stream=false`, `provider.only=[approved route]`, `allow_fallbacks=false`, `max_price.prompt/completion` из точных ставок DispatchGrant в RUB за миллион токенов и response format; tools отсутствуют. Целый файл книги в DTO не передаётся. BudgetGuard резервирует средства по admin-verified snapshot; наличие gateway price filter не заменяет ledger.

HTTP endpoint только `https://polza.ai/api/v1/chat/completions`; пользовательские base URL запрещены, redirects и автоматические retries выключены, timeout —60s. Любая ошибка после попытки HTTP без проверяемого usage возвращает `unavailable/usage_unknown`, не показывает ответ и сохраняет reservation как unknown для caller; повторного paid вызова нет. Ответ без usage или с конфликтными/дублирующими JSON полями не считается бесплатным. Невалидный JSON content с проверяемым usage остаётся unavailable, но usage можно settle; платного repair retry нет. Вызов до HTTP при выключенном режиме, неверном grant/snapshot, allowlist или внешнем согласии возвращает `dispatched=false`, чтобы orchestration освободила только подтверждённый unsent reserve.

`POST /author/imports` принимает `{asset_id, resource_kind, resource_id}` и обязательный UUID `Idempotency-Key` в заголовке. Для T04 `resource_kind='book'`, `resource_id` — существующая неопубликованная `BookEdition`; тот же ключ/запрос возвращает прежнюю Job, повтор ключа с другим request hash →409. Опубликованную редакцию нельзя менять; исправление должно идти в новую draft revision. Другие типы ресурсов остаются в контракте для следующих карточек и fail closed до их реализации.

`POST /author/assets` принимает только локальный multipart `file`, `display_name`, `media_type`; отсутствие `Content-Length` возвращает `411 CONTENT_LENGTH_REQUIRED`, некорректное или дублированное значение — `400 INVALID_CONTENT_LENGTH`; файл сохраняется по generated UUID в private storage. Для T04 разрешены PDF/DOCX/TXT; размер ограничен соответственно100/50/10 MiB, а весь multipart request —101 MiB. Client filename/path не используется. Автор без единой однозначной author/admin organization получает409, чужой asset/edition скрывается как404. PDF к BookEdition импортируется только при совпадении SHA-256 и page_count; в случае несовпадения source остаётся недоступен, редакция не переписывается. DOCX/TXT дают paragraph locators, `ImportSource.page_count=NULL`; OCR не выполняется. Quality sample содержит только locators/counts/warnings, без текста. Состояния источника/fragments — draft или needs_review; `GET /jobs/{id}` возвращает только status, stage, result_id и error_code.

## HTTP-карта полного M0/M1

Все пути ниже относительно `/api/v1`. `R` — reader owner, `A` — author own org/course, `D` — admin own org. Даже D не получает по умолчанию чужие личные переписки.

| Метод/путь | Доступ | Input → Output / важное |
|---|---|---|
| GET /health | local/public minimal | status; без конфигурации, detailed readiness admin only |
| GET /auth/csrf; POST /auth/login; POST /auth/logout; GET /me | pre-session/session | LoginInput(login,password)→UserView; logout revoke |
| POST /auth/accept-invite | invitation + CSRF | token,login,password→UserView/session; max1 use |
| POST /auth/reset-password | one-use reset + CSRF | token,new_password→204 |
| GET /books/{slug} | public metadata | BookLanding(title,description,access_state); draft not public |
| GET /editions/{id}/manifest | R book.read | chapter/page count/current position, dialogue coverage; no storage path |
| GET/HEAD /editions/{id}/file | R book.read | protected PDF Range; no CDN public cache |
| GET /editions/{id}/download | R book.download | attachment, separate capability |
| GET /courses/{id}/search | R corpus.read | query,edition_id→SearchHit[] with locators |
| GET /fragments/{id} | R corpus.read | only published permitted excerpt/source metadata |
| POST /access/redeem | signed-in | CodeInput(code)→EntitlementView; key required |
| GET /me/learning | R | active lesson-access courses + edition_id + resume_lesson_id + last_locator + progress_version + pending_attempts; inaccessible locator is omitted |
| PUT /me/progress/{resource_id} | R + lesson access | `resource_id` is course_id; ProgressInput(locator,expected_version)→ProgressView; first version0 creates version1; CAS conflict→409 |
| GET/POST /me/notes; PATCH/DELETE /me/notes/{id} | R owner + current edition access | NoteInput(body,locator,edition_id,expected_version)→NoteView; body≤10000; private owner and compare-and-swap updates; revoked edition omitted |
| POST /conversations; GET /conversations | R assistant.use + corpus.read | course_id,edition_id,mode→ConversationView; only own |
| GET /conversations/{id}/messages | R owner + current access | MessageView[]; inaccessible sources redacted |
| POST /conversations/{id}/messages | R owner + assistant.use | MessageInput→202 MessageAccepted; idempotent. Explicit personal diagnosis/treatment pattern→422 before persistence; no message/job is created. |
| GET /jobs/{id} | job owner/A owning import | JobView(state,stage,result_id,error_code), no payload |
| GET /courses/{id}/lessons; GET /lessons/{id} | R lesson.read | LessonView(text/media_refs/transcript refs/exercise IDs) |
| GET/HEAD /media/{id}/file; GET /media/{id}/transcript; GET /media/{id}/captions | R media.read | Range, segments, text/vtt; same access as asset |
| GET /exercises/{id} | R course access | ExercisePublic(id,revision,kind,prompt,options,find_error sample), never rubric/answer |
| GET /exercises/{id}/attempts/latest; POST /exercises/{id}/attempts; GET /attempts/{id} | R owner | AttemptInput(answer,exercise_revision,share_with_author)→owner-scoped AttemptView/Feedback; submission first and idempotent |
| POST /teacher-questions; GET /teacher-questions | R owner/A assigned current author | question and only the learner-selected approved_context text→QuestionView; no conversation import. A course publication creator is assigned only while holding `Membership.role=author` in the same org; inbox reads recheck that membership and fail closed for legacy/admin-only assignments. |
| POST /teacher-questions/{id}/replies | A current assigned author | text→ReplyView; stays in app; same-org author membership is rechecked on each reply |
| GET /author/editions; GET /author/materials; GET /author/publications/{id} | A | Org-scoped edition selector and material metadata; full private snapshot is returned only on explicit detail read inside the author organization |
| POST /author/assets; POST /author/imports | A | local upload Metadata/Upload→Asset/Job; no URL fetch. Import key is the `Idempotency-Key` header. For T04 book imports, `resource_id` names an existing unpublished edition. |
| POST/PATCH /author/courses; POST/PATCH /author/lessons; POST/PATCH /author/exercises | A | typed immutable drafts with `expected_version`; course title+edition, lesson course+title+body+order, exercise public prompt+private rubric; no caller-supplied role or publication state |
| POST /author/publications/{id}/approve; POST /author/publications/{id}/publish; POST /author/publications/{id}/archive | A/D with human authority | a distinct human reviewer submits non-empty attestation and exact revision; a separate authorized owner/admin publishes; audit every transition |
| GET /author/attempts; POST /author/attempts/{id}/reviews | A assigned course | only submitted shared attempts, rubric assessment→new Feedback(reviewer) |
| POST /admin/invitations; POST /admin/reset-tokens | D | invitation requires exactly one organization-admin membership; organization is derived server-side, accepted user gets that org membership; a reset target must belong to the administrator's same server-derived organization; limited expiry→raw token once, no logs |
| POST /admin/entitlements; POST /admin/entitlements/{id}/revoke; POST /admin/activation-codes | D | offer snapshot/action/subject→grant or raw code once |
| GET /admin/usage; GET /admin/audit; GET /admin/offers; PATCH /admin/offers/{id} | D | aggregates/events/versioned offers, no raw conversations/keys |

`POST/PATCH /author/courses` notation expands to POST collection and PATCH `/{id}`; same for lessons/exercises. All state-changing requests require CSRF; no GET mutation. These shorthand rows correspond to separate literal operations in the OpenAPI contract. Offers update creates new version, existing entitlement snapshot unchanged.

An admin entitlement idempotency replay returns the prior DTO only while the current admin organization matches the stored entitlement organization; a moved administrator receives a non-disclosing conflict. The dialogue UI also acquires a synchronous in-flight lock before its first asynchronous conversation request. Server-side idempotency remains authoritative; a retry reuses the original message key.

Error codes: `AUTH_REQUIRED`, `ACCESS_DENIED`, `NOT_FOUND`, `VERSION_CONFLICT`, `IDEMPOTENCY_CONFLICT`, `DISCUSSION_LIMIT_REACHED`, `DIALOGUE_QUEUE_LIMIT`, `CONTENT_LENGTH_REQUIRED`, `INVALID_CONTENT_LENGTH`, `PAYLOAD_TOO_LARGE`, `PERSONAL_MEDICAL_ADVICE_BLOCKED`, `CODE_INVALID`, `RATE_LIMITED`, `CONTENT_NOT_PUBLISHED`, `SOURCE_EXTRACTION_POOR`, `INSUFFICIENT_SOURCES`, `PATIENT_REQUEST_UNSUPPORTED`, `AI_DISABLED`, `BUDGET_EXHAUSTED`, `USAGE_UNRESOLVED`, `PRICE_UNKNOWN`, `PROVIDER_UNAVAILABLE`, `INVALID_PROVIDER_OUTPUT`, `VALIDATION_ERROR`. `PERSONAL_MEDICAL_ADVICE_BLOCKED` returns HTTP422 before message/job persistence; its narrow phrase rule is not a clinical or personal-data classifier. Budget/business denial is HTTP409 for synchronous command, or terminal job business state; 503 only transient service availability. No retryable=true for potentially charged dispatch.

## DTO остальных кабинетов

Общие IDs/limits/versions наследуются из правил выше; subject/org берутся из проверенной серверной Membership. Переданный course_id/author_id не может переключить пользователя в чужой org. Private DTO автора никогда не используется как read DTO учащегося.

| DTO | Поля |
|---|---|
| LoginInput / AcceptInviteInput / ResetPasswordInput | login(3–120),password(8–128); invite:token,login,password; reset:token,new_password; passwords write-only |
| UserView | id,display_name,active_org_id,roles[]; нет password_hash/token/session secret |
| BookLanding | slug,title,description,author_display_name,access_state(open/invite_required/unavailable),edition_id nullable; только approved public metadata, edition_id только при актуальном `book.read` |
| EditionManifest | edition_id,book_id,version,title,page_count,chapters[{id,title,first_page_index}],can_download,dialogue_coverage[{title,fragment_ids}],last_locator nullable |
| CourseDraftInput | title(1–300),edition_id,expected_version; publication status and organization are server-owned |
| LessonDraftInput | course_id,title(1–300),order_index(0–1000),body_markdown≤50000,expected_version; course/organization access is checked server-side |
| ExerciseDraftInput (author only) | lesson_id,kind,prompt≤5000,options[{id,text}],sample nullable,rubric{expected_option_id?,acceptable_answer?,required_concepts[],common_errors[]},expected_version |
| LearningView | courses[{course_id,title,edition_id,resume_lesson_id nullable,last_locator nullable,progress_version nullable,pending_attempts}] |
| ProgressInput / ProgressView | locator,expected_version≥0; response resource_id,locator,version,saved_at; first write uses0 and returns1 |
| NoteInput / NoteView | body≤10000,locator,edition_id,expected_version; note id/body/locator/edition/version; every update is compare-and-swap |
| AssetUpload metadata | kind(pdf/docx/text/video/audio/captions),original_filename(display-only),course_id,edition_id nullable; binary multipart отдельно с лимитами SECURITY_AND_COST |
| ImportInput | asset_id,edition_id,selected_pages[physical indices] или chapter locator; parser_version server controlled |
| PublicationApprovalInput | expected_version,reviewer_attestation(12–2000); reviewer_id выводится из session, attestation is stored on the exact revision and audit stores its hash |
| TeacherQuestionInput | course_id,question(1–5000),approved_context nullable(≤2000); UI sends only the text the learner explicitly selected; no automatic full conversation |
| TeacherReviewInput | attempt_id,expected_version,concept_results[],feedback≤10000; human reviewer server identity; новая revision feedback |
| InvitationInput / ResetTokenInput | invite:subject_id,role(reader/author),expires_at≤7d; org is derived from the administrator's single organization membership; reset:subject_id,expires_at≤30min; target must be a member of the same organization |
| EntitlementGrantInput | user_id,offer_id,offer_version,resource_id,edition_id nullable,capabilities[],expires_at; server ensures offered rights and records immutable terms |
| ActivationCodeIssueInput | offer_id,offer_version,resource_id,expires_at,count(1–30); raw codes только one-time response, не повторный list |
| OfferUpdateInput | expected_version,title,capabilities[],access_duration_days nullable,terms_text,is_active; new version, issued entitlement snapshot unchanged, real prices/payments off |
| PublicationView / AuditView | id,resource_id,revision,state,approved_by/at,published_by/at; audit event_id,actor_id,action,resource_id,time,result; no private body |

Read-only collection endpoints используют redacted View вместо storage ORM serialization. Денежные admin агрегаты включают spent_kop/held_kop/unknown_count/period/remaining_kop и режим; never key. При GET document statuses сервер проверяет права на исходный aggregate, не только UUID Job.

## Состояния и события

| Агрегат | Переходы | Инвариант |
|---|---|---|
| Publication | draft→approved→published→archived | edit создаёт новую draft; old revision immutable; approve только human account |
| Job | queued→running→succeeded/failed/usage_unknown; running→queued только non-paid retry | fence/lease; paid unknown terminal for worker |
| Message | queued→searching→answering→completed/insufficient_sources/limited/unavailable/usage_unknown | user message сохранён; invalid model output не становится completed |
| Attempt | submitted→evaluated/awaiting_review→reviewed | deterministic result only for self_check; open answers await human review while no separately authorized evaluator is available; any future AI result is preliminary |
| Reservation | reserved→dispatching→settled/unknown; reserved→released | unknown→settled/released только доказанная сверка; no timed auto-release |
| ActivationCode | issued→consumed/expired/revoked | consumed_by immutable |
| QR | technical_sample→url_approved→print_approved | не по таймеру; утверждение и бумажная проверка человеком |

Audit/domain events в той же транзакции: EntitlementGranted/Revoked, ContentApproved/Published/Archived, EditionActivated, AttemptSubmitted/Reviewed, MessageCompleted/Unavailable, BudgetReserved/Settled/Unknown, CodeRedeemed. Event DTO `{event_id,type,aggregate_id,aggregate_version,actor_id,occurred_at,metadata}`; metadata только технические allowlisted поля. В M1 это outbox/audit в PostgreSQL, не внешний брокер и не уведомления email.

## Алгоритм BudgetGuard

`CostRequest={project_id,actor_id,environment,purpose,model_id,provider_id,price_snapshot_id,input_token_upper_bound,max_output_tokens,max_reasoning_tokens,reserve_kop,deadline}` — внутренний DTO, не HTTP-вход. `project_id` сервер подставляет как единый `BUDGET_PROJECT_ID`; значение из клиента запрещено и BudgetGuard отклоняет любой иной ID. Environment=dev/staging/pilot/eval не создаёт отдельных независимых лимитов. Один общий авторитетный DB ledger и выделенный provider key. `environment=eval` требует `purpose=live_evaluation`, а `live_evaluation` требует `environment=eval`.

Под project lock: проверить switches, права/согласие, price≤24h, разрешённые model/provider, cap всех billable dimensions, отсутствие unresolved unknown; вычислить консервативную стоимость без discounts; округлить вверх; проверить `spent_kop + held_kop + reserve_kop <= 90000`, hard cap `<=100000`, live_eval≤5000, per-request≤200, derived daily/user cap; `active_paid_slots<2`. Вставить reservation и захватить слот в той же транзакции. Одна PostgreSQL session advisory lock охватывает все периоды, затем bounded serializable transaction; повторяются только ошибки сериализации/конфликта БД (максимум5 попыток), никогда запрос к провайдеру. Порог80000 включает spent+held; не добавлять отдельные 10000 к разрешённой трате.

Input upper bound обязан включать весь сериализованный prompt, history и framing; нельзя оценивать русские токены как chars/4. Нужен проверенный tokenizer/документированный безопасный upper bound для выбранной модели, иначе paid denied. Для M1 media/tools/search=0 и неподдерживаемые платные dimensions запрещены. Reasoning либо доказанно входит в bounded completion, либо имеет отдельный ограничитель и тариф; «выключили» без подтверждения недостаточно.

`dispatching` сохраняется до HTTP отправки. Crash/timeout/отмена/отсутствие usage → `unknown`, держать reserve и global paid freeze до сверки; даже известный HTTP error не считать бесплатным без доказанного provider semantics. Нет SDK/network автоматических retries. Worker non-paid retries не повторяют dispatch.

Settlement atomic: unique reservation_id и `(provider_id, provider_request_id)`; `actual_kop=ceil(Decimal(cost_rub)*100)`; JSON number сразу разбирать через Decimal, без промежуточного float. Резерв закрывается ровно один раз, actual заносится append-only. Проверка ledger сопоставляет каждую settled reservation со своей UsageEntry по amount, provider/model/request ID, actor, purpose, project, billable period и времени; совпадающие агрегаты не заменяют построчную сверку. Если actual>reserved либо provider/model не соответствует snapshot — emergency freeze и инцидент; не скрывать перерасход, не обещать невозможную абсолютную гарантию за пределами контракта провайдера.

Новый календарный месяц не обнуляет неизвестные обязательства. При наличии unsettled dispatch предыдущего периода новые paid запросы заморожены до сверки billing timestamp/месяца. Не начинать новый dispatch в последние 60 секунд месяца; это только снижение риска. При сверке lock обоих BudgetPeriod в порядке ключей; actual относится к подтверждённому provider billing month, отсутствие подтверждения сохраняет freeze. Периодные строки создаются и блокируются в отсортированном порядке. Устаревший `dispatching` по deadline становится `unknown` и сохраняет hold; recovery выполняется отдельной процедурой и при запросе budget snapshot. Уже списанный расход и corrections не стираются рестартом/restore. Локальные runtime часы не являются источником периода.
