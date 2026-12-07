# Open Decisions and Assumptions

This document tracks the proposed MVP defaults (`A1`–`A20`) and backend architectural decisions implemented in **Hissab Voice**.

## Confirmed MVP Defaults (`A1`–`A20`)

| ID | Open Decision | Implemented Default | Notes |
|---|---|---|---|
| A1 | Multiple businesses per user | Supported | Users can create or join multiple businesses via `business_members`. |
| A2 | Multiple users per business | Supported | Businesses support `owner`, `manager`, and `staff` members. |
| A3 | Registration method | Email and/or phone | At least one normalized identifier (`email` or `phone`) is enforced at schema and DB levels. |
| A4 | Product variants | Excluded from MVP | Each SKU/product is modeled as a distinct `products` row. |
| A5 | Multiple units per product | One base unit initially | Each product defines a single `unit_code`. |
| A6 | Unit conversions | Excluded from MVP | No implicit conversions between units (e.g., `kg` vs `gram`). |
| A7 | Negative stock | Prohibited | Enforced via DB check constraints and `InsufficientStockError`. |
| A8 | Confirmation for clear stock operations | Not required by default | Clear `add_stock`, `remove_stock`, and `set_stock` commands on exact matched products execute immediately. |
| A9 | STT provider | Not permanently selected | `SpeechToTextProvider` interface implemented with `MockSpeechToTextProvider` (dev/test) and `CloudHttpSpeechToTextProvider` (configurable). |
| A10 | LLM provider | Not permanently selected | `CommandParser` interface implemented with `MockCommandParser` (dev/test) and `CloudHttpCommandParser` (configurable). |
| A11 | Audio retention | Disabled by default | Uploaded audio bytes are validated and transcribed in memory; raw audio is never persisted. |
| A12 | Offline stock operations | Excluded from MVP | Online idempotency via `Idempotency-Key` lays groundwork for safe retries. |
| A13 | Purchase and selling prices | Optional product fields | Stored as nullable `NUMERIC(18,2)`. |
| A14 | Barcode scanning | Excluded from MVP | Optional `sku` field is indexed and unique per business when provided. |
| A15 | Supplier management | Excluded from MVP | Out of scope for MVP. |
| A16 | Expiry and batch tracking | Excluded from MVP | Out of scope for MVP. |
| A17 | Different unit from product's base unit | Ask for clarification | Incompatible or missing units transition commands to `needs_clarification`; manual adjustments return `422 UNIT_MISMATCH`. |
| A18 | Stock movement reason | Optional | Nullable `VARCHAR(100)` column on `stock_movements`. |
| A19 | Command processing | Synchronous initially | `POST /voice/commands` and `POST /commands/text` process synchronously and return final or pending command state. |
| A20 | Command history retention | Retain until formal policy | `voice_commands` rows are retained indefinitely until a retention policy is approved. |

## Additional Implementation Decisions

1. **Refresh Token Strategy (`refresh_tokens`)**:
   Persistent, single-use rotating opaque refresh tokens stored as SHA-256 hashes in `refresh_tokens`. Presenting an already-revoked refresh token triggers reuse detection and revokes all active refresh tokens for that user.
2. **Active Business Context (`X-Business-Id`)**:
   All business-scoped routes read the `X-Business-Id` UUID header and verify active membership in `business_members`. When `X-Business-Id` is omitted and the user belongs to exactly one active business, that business is selected automatically; if the user has 0 or >1 businesses, a `400` error (`NO_ACTIVE_BUSINESS` or `BUSINESS_CONTEXT_REQUIRED`) is returned.
3. **No-Op `set_stock` Audit Handling**:
   When `set_stock` targets the exact current balance (`target_stock == previous_stock`), no balance mutation and no redundant `stock_movements` row are written; the response includes `no_op: true` and `quantity_change: "0"`.
4. **Fuzzy Matching Behavior**:
   Exact normalized name/alias matches resolve unambiguously when unique (`status="exact"`). Partial/token/fuzzy matches (`FuzzyProductMatcher`) always route through `needs_clarification` rather than silently guessing a product.
