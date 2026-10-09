# Polza provider qualification

Status: **NOT_VERIFIED**. This file records engineering evidence and the conditions required before any live provider request. The adapter has been tested only with synthetic HTTP transport; no key, account balance, real content, or live Polza call was used.

## Verified from public documentation on 10.10.2026

- Chat Completions endpoint: `https://polza.ai/api/v1/chat/completions`; Bearer authorization.
- Model catalog returns model IDs, modalities, capabilities, provider information and RUB pricing dimensions.
- Response usage documents `prompt_tokens`, `completion_tokens`, `total_tokens`, `cost_rub` and alias `cost`.
- Routing supports `provider.only`; the SOKRAT adapter sends one allowlisted downstream route and `allow_fallbacks=false`.
- JSON Schema `strict` output is documented, but availability depends on the selected model.
- The routing page specifies `max_price.prompt` and `max_price.completion` in RUB per million tokens. SOKRAT sends the exact rate limits from its dispatch grant. Their enforcement for the selected account and downstream route remains unverified; BudgetGuard reservation remains the authoritative cost control.

References: [models](https://polza.ai/docs/gaidy/models), [usage](https://polza.ai/docs/osobennosti/usage), [provider routing](https://polza.ai/docs/gaidy/provider-selection), [structured output](https://polza.ai/docs/gaidy/structured-output), [documentation index](https://polza.ai/docs/llms.txt).

## Local implementation evidence

- Fixed HTTPS endpoint; configured base URL is accepted only for the canonical Polza origin and `/api/v1` path. Redirects are disabled.
- Paid generation requires a persisted BudgetGuard `DispatchGrant`, matching immutable price snapshot, active external-processing switch and consent, allowlisted model, gateway and exact downstream route, current capability evidence, and a bounded output.
- HTTP client timeout is 60 seconds and transport retries are zero. A timeout/HTTP error/missing usage after a send returns `usage_unknown`, hides content, and never retries.
- Usage is decoded from JSON numbers into `Decimal`; conflicting aliases or duplicate JSON keys make usage unknown. Invalid JSON content is unavailable without a paid repair call.
- Disabled mode makes no network calls. Deterministic mode is test-only and marks every answer `SYNTHETIC TEST ONLY`.
- Request body contains bounded messages and generation controls; BudgetGuard/user/course/source identifiers are not serialized. No full-book field exists in the provider DTO.

## Gates remaining before any live call

Every item below is **NOT_VERIFIED** and must be verified from owner-approved, current evidence before `paid_ai_enabled` is turned on:

| Gate | Evidence required | Owner |
|---|---|---|
| Dedicated key and account spending cap | Key scope, cap amount/period, concurrency, reset and cancellation semantics; key must be supplied only through local secret configuration | Owner |
| Exact model and downstream route | Selected model ID, `provider.only` route, current availability and account-specific RUB pricing snapshot | Owner / technical lead |
| `max_price` enforcement | Verify provider-side enforcement for the selected account and downstream route | Owner / technical lead |
| Token accounting | Verified tokenizer and conservative upper bound for the entire serialized prompt; no chars-per-token estimate | Technical lead |
| Reasoning accounting | Evidence that reasoning is inside bounded completion pricing; separate unbounded/unknown reasoning is rejected | Technical lead |
| Structured output | Exact model supports the submitted JSON Schema, plus local schema/citation validation | Technical lead |
| Provider billing | Request IDs, response usage fields, billing-period attribution, missing-usage and HTTP-error charge semantics | Owner / technical lead |
| External processing | Rights to send the minimum approved excerpt and learner text; provider, subprocessor, region, retention and deletion terms | Owner / rightsholder |
| Human content review | Approved course fragment and reviewed evaluation material | Professor / designated expert |

No gate is cleared by a synthetic test, a key's presence, model catalog visibility, or this adapter implementation. Until the owner records current evidence and enables all required switches, paid and external content processing remain off.
