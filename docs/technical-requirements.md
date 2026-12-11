# HissabVoice Technical Requirements Document

**Version:** 2.0
**Status:** Final requirements for implementation
**Date:** 10 December 2026
**Supersedes:** `technical-requirements.md` v1.0

## 1. Purpose

This document specifies the implementation requirements for extending HissabVoice from a voice-enabled inventory backend into a voice-first inventory and sales record-keeping system for local vendors. It records current capabilities and approved additions. Provider and operational configuration gates are listed in Section 11.

## 2. Scope and implementation baseline

The existing backend supports registered users and business workspaces, product CRUD and aliases, stock add/remove/set operations, low-stock reporting, stock movement history, Urdu/Roman Urdu/English command parsing foundations, and synchronous voice/text command processing. The backend uses FastAPI, asynchronous SQLAlchemy, PostgreSQL, Alembic, and provider interfaces for speech-to-text and command parsing. The `frontend/` directory currently has no application implementation.

The system includes an explicit sales ledger, sales-based reporting, restock suggestions with vendor review, and a routed orchestration layer with inventory and sales-analysis specialists. The intended vendor client is a Next.js/TypeScript PWA; its finalized user-facing requirements are in `product-requirements.md`. The initial release is online-only, uses one base unit per product, scopes all data to a business, and processes audio transiently.

Product variants, unit conversion, offline stock operations, barcode workflows, supplier ordering/integrations, and expiry/batch tracking remain out of scope unless separately approved. A restock suggestion does not place an order with a supplier.

## 3. System context and architecture

- **Backend:** Python, FastAPI, asynchronous SQLAlchemy 2.x, and `asyncpg`.
- **Persistence:** PostgreSQL; schema changes managed by reviewed Alembic migrations.
- **API:** JSON REST endpoints under `/api/v1`; OpenAPI at `/api/v1/openapi.json`.
- **Speech and language processing:** configurable speech-to-text and LLM provider interfaces. The LLM interprets language and formats explanations; application services validate, authorize, resolve product IDs, calculate report values, and perform all database operations.
- **Orchestration:** a main orchestrator routes requests to bounded inventory and sales-analysis specialist services. Specialists call existing or new application services and do not execute SQL or make authorization decisions.
- **Vendor interface:** implement the Next.js/TypeScript PWA against the user-facing screen and interaction requirements in `product-requirements.md`. The repository currently contains no frontend stack to preserve.
- **Timestamps:** capture the actual current timestamp using the application/database clock and persist timezone-aware UTC timestamps. Default Pakistani businesses to `Asia/Karachi`; allow the owner to change the business timezone. Display and report by that timezone. Google APIs are not required to obtain the current time.
- **Audio:** process in memory and do not persist raw audio by default.
- **Runtime:** containerized backend behind TLS termination; production database target remains PostgreSQL/Neon as documented by the current deployment setup.

## 4. Functional requirements

### 4.1 Identity and business access (existing baseline)

1. The system shall allow registration with a full name, password, and at least one of email or phone.
2. The system shall authenticate users and issue access and rotating refresh tokens; refresh tokens shall be stored as hashes.
3. A user may belong to multiple businesses. A business may have owner, manager, and staff members.
4. Business-scoped requests shall use `X-Business-Id`, except when exactly one active business is available.
5. Authorization shall restrict administrative actions to permitted roles and scope all data access to the active business.

### 4.2 Product catalog and bilingual naming

1. Owners and managers may create/update product details, but only owners may perform stock-changing actions. A manager may create a product with zero opening stock; a positive opening balance is owner-only. Product removal is owner-only and requires zero stock.
2. Product records shall include a canonical name and base unit; optional fields include SKU, category, low-stock threshold, and purchase/selling prices. Product names shall be available in Urdu and English where possible. Product creation/listing time shall be captured automatically when the vendor saves the reviewed action.
3. A product may have multiple aliases, including Urdu-script, Roman Urdu, and English names. Names and aliases shall resolve to the same business-scoped product and be displayed bilingually where available.
4. Duplicate normalized aliases within one business shall be rejected or routed for correction; aliases shall not be silently reassigned.
5. Fuzzy or ambiguous matches shall require clarification before a stock-changing action. The system shall not guess between similar products.
6. Product deletion shall not be performed by voice. Only the owner may manually delete/archive a product, and only when stock is zero. When stock reaches zero, the product shall be archived automatically and remain restockable as the same product during a 30-day recovery window. After 30 days it may be removed from the live catalogue, while retained sales history and audit records must remain readable and linked through a product snapshot/tombstone.
7. Each product has one base unit. The system shall not silently convert units; an incompatible or unclear unit shall trigger clarification.

### 4.3 Inventory and audit (existing baseline with approved source classification)

1. The system shall support add, remove, and set-stock adjustments.
2. Stock quantities shall use fixed-precision decimal arithmetic and stock shall never become negative.
3. Each successful stock change shall create an immutable movement record with movement type, quantity/balance data, actor, business, automatically captured timestamp, and optional command reference.
4. Stock movement source/reason shall use a validated category where applicable, including opening balance, sale/sold out, entry mistake, household use, spoiled/rotten, expired, restock, and other. “Other” shall allow the owner to enter a custom reason, and the flow shall establish whether it represents a sale or non-sale movement before changing sales metrics. The owner may select/state a reason in the stock-edit flow or by voice; the orchestrator shall pass it and relevant context to the responsible specialist.
5. Adjustment requests shall be idempotent. A repeated request shall not create duplicate stock changes or related sale records.
6. The system shall expose stock summary, low-stock products, and paginated movement history.
7. Product creation with positive opening stock shall atomically create an opening-balance movement.

### 4.4 Sales recording

1. The system shall maintain a dedicated sales ledger. A stock-out movement alone shall not be treated as proof of a sale.
2. A product's selling price shall be entered when the product is first listed. Sales shall use the currently saved price until an authorized vendor changes it. Each sale shall snapshot the applied unit price and total so later price changes do not rewrite prior sales.
3. When initial stock is positive, listing shall also require its cost per base unit. Every stock receipt shall record quantity and cost per base unit. For restocks, reuse the latest saved unit cost when the vendor does not state a new cost. If a new cost is stated, show the previous and proposed cost in review and apply a separate cost-version under the same product family only after Save; preserve prior records and history. Cost of sold stock shall follow FIFO across the product family (oldest available stock is sold first).
4. A sale record shall include business, product, quantity in the product's base unit, snapshotted selling unit price/total and cost basis, currency, actor, automatically captured UTC timestamp, and optional voice-command reference.
5. Any authorized business member may enter a sale. Only the owner may edit stock or correct the resulting records. Every owner stock edit shall require a reason, selected from supported categories or captured by voice and confirmed in the editable transcript.
6. Reason-based reconciliation shall follow these rules:
   - **Sale/sold out:** treat the affected quantity as a sale, create or correct the corresponding sales entry at the saved current selling price, and reflect it in sales reports.
   - **Entry mistake:** subtract the mistaken product pieces from the stock balance and subtract the same pieces from the relevant sales history. Correct the affected sale record(s) and stock balance together. If the system cannot identify which sale or quantity was mistaken, the orchestrator shall ask the owner to identify it rather than guessing.
   - **Household use:** reduce inventory and record a non-sale movement; do not count it as sales or revenue.
   - **Spoiled/rotten:** reduce inventory and record a non-sale loss; do not count it as sales or revenue.
   - **Other:** request enough detail to classify the change as a sale or non-sale stock movement before updating sales metrics.
7. The adjustment, affected sale record(s), and audit trail shall be reconciled atomically. Preserve original values and reason in an immutable audit record; current sales history and reports shall reflect corrected sale values while authorized audit history remains traceable.
8. Recording a sale and decreasing stock shall occur in one database transaction. Both changes shall succeed or neither shall be persisted.
9. A sale shall not make stock negative. Insufficient stock shall return a clear error or clarification path and shall not create a partial sale.
10. The system shall not infer historical sales from old stock movements. Reports shall identify the date from which explicit sales records are available.

### 4.5 Voice, text, and language behavior

1. The system shall accept audio and text commands in Urdu script, Roman Urdu, English, and mixed Urdu-English, subject to the selected speech-to-text provider's evaluated support.
2. The parser shall identify the requested action, product phrase, quantity, unit, optional date range, and response language where possible.
3. Supported command families shall include product creation/update, inventory queries and adjustments, explicit sale recording, sales/report queries, and restock-suggestion review.
4. The application shall resolve product phrases against the active business catalogue. The LLM shall not supply trusted business or product IDs.
5. Missing or conflicting required details shall be collected in one grouped clarification wherever the required fields are known. Include a concise example and use the user's selected interface language (Urdu, English, or Roman Urdu), rather than inferring reply language from speech recognition. Preserve previously parsed intent and supplied fields when applying the clarification answer.
6. Voice input shall be transcribed and shown as editable text before it is saved or executed. The vendor must press an explicit **Save** control to submit the reviewed transcript. Recognition alone shall not mutate inventory or record a sale.
7. Ambiguous product matching shall require clarification. After the vendor presses Save, clear requests may execute. A sale or stock-changing action must never be duplicated on a retry.
8. Vendor-facing written responses shall follow the selected interface language (Urdu, English, or Roman Urdu). Product names shall be shown in Urdu and English where available; the original spoken transcript may be shown for review in the language spoken.
9. Command processing shall be synchronous for the initial release and return its resulting state. The lifecycle shall support clarification, pending confirmation where required, execution, failure, decline/cancellation, and retrieval of command status/history.
10. Raw audio shall not be persisted. Command transcript, detected language, parsed action, status, and outcome may be retained under the approved retention policy.
11. Login, voice, and command processing endpoints shall be rate-limited.

### 4.6 Orchestrator and specialist responsibilities

1. The main orchestrator shall classify the reviewed and saved request, establish the already-authenticated business context, route it, manage clarification states, and compose the response. For owner stock edits it shall pass the selected/stated reason, product, quantity or target balance, and identified affected-sale context to the specialist.
2. The inventory specialist shall handle product and stock tasks by invoking product/inventory application services.
3. The sales-analysis specialist shall request deterministic sales and inventory metrics from application services, then optionally use an LLM to explain those values in natural language.
4. All specialists shall receive only the authenticated business context and minimum data needed for their task. They shall not execute arbitrary SQL, bypass RBAC, or choose trusted database identifiers from model output.
5. Business services shall validate permissions and business scope for every read and write, regardless of which route or specialist requested the operation.
6. The existing `CommandOrchestrationService` is the starting orchestration point; implementation may refactor it into a clear router/coordinator without replacing the existing safe service-layer boundaries.

### 4.7 Analytics and vendor reports

1. The system shall provide daily, weekly, and monthly sales summaries in the business timezone. A scheduled weekly analysis shall prepare the report and stockout/restock suggestions after the reporting week closes; the vendor may request the latest report at any time. Weekly reports default to Monday–Sunday and offer Saturday–Friday as an alternate.
2. Product performance shall rank only explicit customer sales by units sold and sales velocity. Household use, spoiled/rotten, expired, and other non-sale movements shall not count as sales or revenue. Compare revenue and units with the previous equivalent period. Rank products within the reporting period only when they had at least seven days of sellable availability and at least one recorded sale; otherwise label their performance data insufficient. Cost-version records shall be grouped as one product family for performance reports, with separate cost detail available to authorized roles.
3. Reports shall show estimated days to sell current sellable stock as current sellable quantity divided by average daily customer sales over a stated observation window. Mark this as an estimate, and do not calculate it as zero when the item had no recorded sales.
4. Reports shall show inventory return (gross margin return on inventory investment) as gross profit divided by average inventory value at cost over the reporting period. Gross profit shall use sale-time revenue and FIFO cost basis for the sold quantity. If cost data is missing or unreliable, return shall be marked unavailable rather than inferred from selling price. Purchase cost and inventory-return figures shall be visible only to owners and managers; staff may view sales quantity and revenue without cost/margin details.
5. Inventory-aware analysis shall include current stock, recorded stockouts or stock-unavailable intervals, restock frequency, and elapsed time between restock and stock depletion where data supports those metrics.
6. Suggested stock-cover or depletion dates shall be labeled as estimates, disclose the observation window, and avoid unsupported certainty when data is sparse.
7. Low recorded sales shall not automatically be described as low demand when the product was unavailable for some or all of the period.
8. Numeric metrics and period boundaries shall be calculated by deterministic application/database code. LLM output may summarize the returned metrics but shall not invent or recalculate figures.
9. Reports shall distinguish explicit sales records from stock adjustments and disclose when sales history is incomplete.
10. Each report shall be business-scoped and return its reporting period and timezone.

### 4.8 Restock suggestions and vendor review

1. The system shall present low-stock and out-of-stock products to the vendor, with the current balance, configured threshold, and suggestion reason.
2. Calculate suggestions from the product's low-stock threshold and the latest 28 days of actual sales. Set the target as the greater of the configured low-stock threshold and seven days of estimated sales demand; suggest `max(0, target stock - current stock)`. If the product has less than seven days of usable sales data, show the available basis and mark the suggestion low-confidence. Do not assume supplier lead times or place supplier orders in this release.
3. Suggestions shall not change stock or place orders automatically.
4. The vendor shall be able to accept, edit, dismiss, or mark a suggestion as “restock this same product.” Acceptance shall add stock to the existing cost-version when unit cost is unchanged; when cost changes, it shall create a new cost-version under the same product family. Record a restock movement; do not create an unrelated duplicate product.
5. Accepted actions shall be authorized, idempotent, and auditable.

### 4.9 Vendor interface

1. The frontend shall implement the user flows in `product-requirements.md` and the finalized layouts, tokens, responsive behavior, and states in `ui-ux-brief.md`, using Next.js, TypeScript, and the App Router as a responsive PWA.
2. Every voice/text action shall show an on-screen review of the recognized text and interpreted action (including product, quantity, reason, and expected stock/sales effect where relevant). The vendor may edit the text and must press Save before execution.
3. The frontend shall provide Android-first responsive layouts, mobile product cards, desktop tables, Urdu-script interface copy, selected-language assistant clarification replies, bilingual product names, owner-only stock correction, weekly Urdu PDF reports with optional CSV, and voice shall not offer product deletion.

## 5. API requirements

- Protected endpoints shall require `Authorization: Bearer <access_token>` and business-scoped routes shall enforce active membership.
- Existing product, inventory, voice/command, analytics, and history APIs shall remain compatible where practical.
- Proposed sales APIs shall support authorized sale creation, listing/filtering by product and period, and audited correction/void behavior.
- Proposed analytics APIs shall support explicit daily/weekly/monthly periods, business timezone, sales metrics, and inventory-aware context.
- Proposed restock APIs shall expose suggestions and accept/edit/dismiss actions without implicit stock mutations before acceptance.
- API errors shall use a stable envelope containing `error.code`, `error.message`, and optional `error.details`.
- Validation, authentication/authorization, missing resource, insufficient stock, unit mismatch, provider, and idempotency errors shall return appropriate non-success responses.
- Pagination parameters shall be bounded and responses shall include pagination metadata where applicable. Endpoint payloads shall be documented in OpenAPI and `docs/api.md`.
- Health endpoints shall report application status and PostgreSQL connectivity.

## 6. Data and integrity requirements

- Use UUID identifiers and timezone-aware UTC timestamps for persisted entities. New Pakistani businesses shall default to the IANA timezone `Asia/Karachi`; owners may change it. Capture current time from the application/database clock, not a Google API.
- Use fixed-precision numeric types for stock, selling price, unit cost, and monetary totals; do not use binary floating point for persisted calculations.
- Enforce business/product relationships with database constraints and foreign keys.
- Add a product-family identity linking cost-version product records. Voice matching resolves a shared product name to its family; reports aggregate family performance while retaining cost-version detail.
- Add a dedicated sales table/ledger linked to the business, product family, cost-version/FIFO allocation, actor, and optional command. Preserve sale-to-stock-movement traceability and snapshot sale-time selling price and allocated cost basis.
- Record unit cost for opening stock and every later stock receipt; use FIFO allocation across the product family's cost versions for sale and inventory valuation.
- Ensure sale creation, stock decrement, and movement creation are atomic and idempotent.
- Preserve append-only audit semantics for stock movements and sale corrections/voids.
- Enforce membership uniqueness, role validity, non-negative stock, valid movement signs, and valid command lifecycle states.
- Store refresh-token hashes rather than reusable token values.
- Apply schema changes only through reviewed Alembic migrations, with a safe migration path for existing data.
- Store the business timezone using a validated IANA timezone identifier; default to `Asia/Karachi` for Pakistani businesses, use UTC for persistence, and use the configured business timezone for report grouping/display.
- Retain explicit sales history for at least two years. If a product is removed from the live catalogue after its 30-day archive period, retain its Urdu/English name, sale-time price, and sales details in reports and audit history for at least two years. Retention for voice transcripts and other command/audit data remains **TBD**.

## 7. Security, privacy, and AI safety requirements

- Passwords shall be hashed with Argon2id.
- Access shall be authenticated and role-authorized; all queries and mutations shall be tenant-scoped.
- Production shall reject default JWT secrets and mock AI providers.
- Secrets shall be supplied through runtime configuration and never committed to source control.
- Production client traffic shall use HTTPS; database TLS shall be enabled.
- Logs shall be structured, correlate requests with request IDs, and redact passwords, tokens, API keys, and raw audio.
- Uploaded audio shall be transient and excluded from persistent storage and logs.
- Voice and command processing shall be rate-limited; provider failures and latency shall be observable.
- Model output shall be treated as untrusted input, validated against schemas, and never used as authorization evidence or executable SQL.
- Low-confidence or ambiguous inputs shall clarify rather than mutate stock or record a sale.

## 8. External services and configuration

Production configuration shall include application environment, debug setting, JWT secret, PostgreSQL URL, allowed CORS origins, STT provider/base URL/API key/model, LLM provider/base URL/API key/model, and rate-limit setting. Provider availability, latency, quotas, language/dialect quality, data residency, and retention depend on the selected providers and remain **TBD**. Google APIs are not required for timestamps; optional location-based timezone detection would require a separate provider/privacy decision.

## 9. Operational and accuracy requirements

- Deploy as a containerized service behind a TLS-terminating proxy or managed load balancer.
- Apply and verify migrations before deploying application instances.
- Expose `/health` and `/api/v1/health` for platform health checks, including database connectivity status.
- Maintain encrypted database backups and a recovery procedure; periodically verify restoration and stock/sales ledger consistency.
- Monitor availability, request errors/latency, database connectivity, STT/LLM provider failures, rate limits, and command clarification/failure rates.
- Maintain a labeled multilingual command evaluation dataset covering Urdu script, Roman Urdu, English, mixed-language commands, product-name ambiguity, quantities/units, sales, corrections, reports, and restock actions.
- Evaluate real STT transcripts separately from parser intent extraction. Mock-provider tests establish deterministic behavior only; they do not demonstrate real-world speech recognition accuracy.
- Verify report calculations against known sale-ledger fixtures, timezone boundaries, stockout intervals, and corrected/voided sales.
- Numeric service-level objectives, target accuracy thresholds, supported devices, RPO, and RTO are **TBD** and shall be set before production acceptance.

## 10. Phased implementation and acceptance criteria

### Phase 0 — API contracts and delivery preparation

Translate the fixed decisions in Section 11 into reviewed API contracts, migration design, and acceptance criteria. Resolve only the production gates in Section 11 before the relevant deployment; do not reopen fixed product behavior during implementation.

### Phase 1 — Sales ledger and atomic stock linkage

Add the sales model, migration, schemas, service, and repository. Record a sale and stock movement atomically; add idempotency and correction/void audit behavior. Existing stock operations shall remain functional.

### Phase 2 — Sales APIs and history

Expose authorized sale creation/listing and corrections; include sale events and timestamps in the vendor audit/history surface.

### Phase 3 — Deterministic analytics

Implement daily/weekly/monthly sales queries, product performance, stock availability and restock/depletion metrics. Add a scheduled weekly analysis so reports/suggestions are ready for retrieval, with an on-demand latest-report path. Return numeric values and timezone/period metadata independent of LLM prose.

### Phase 4 — Orchestration and multilingual commands

Extend intents and evaluation cases; route inventory, sales, reports, and restock requests through the orchestrator to bounded specialist services. Preserve clarification, role validation, business scoping, and existing product-matching safeguards.

### Phase 5 — Vendor PWA

Implement the Next.js/TypeScript PWA according to the UI and interaction requirements consolidated in `product-requirements.md`.

### Phase 6 — Restock suggestions and production readiness

Add deterministic suggestions and vendor approval, then evaluate provider quality, migrations, security, backup/recovery, ledger consistency, and operational monitoring before release.

### Acceptance criteria

1. A registered user can create/select a business and perform only operations allowed by their active business role.
2. Product, inventory, sales, restock, and analytics data are strictly scoped to the selected business.
3. A successful sale produces exactly one sale record, one corresponding stock decrement/movement, and a correct resulting balance; failures produce none of these partial effects.
4. Retrying an identical sale/stock request does not duplicate the sale or stock movement.
5. Negative stock is rejected; sale correction/void behavior is audited and reconciles stock.
6. Ambiguous product matches, missing required quantities, incompatible units, or conflicting instructions request clarification without mutation.
7. Urdu-script, Roman Urdu, English, and mixed-language evaluation cases cover each supported command family; real STT evaluation is reported separately from mock/parser tests.
8. Daily, weekly, and monthly totals match the underlying explicit sale records, use the business timezone, and disclose incomplete history.
9. Performance reports account for product availability so stockouts are not mislabeled as weak demand.
10. Restock suggestions do not alter stock until a vendor accepts them; accepted restock updates the existing product and is idempotent.
11. Vendor-visible timestamps use the business timezone; persisted timestamps remain UTC-aware.
12. Health checks report database unavailability; production startup rejects unsafe secrets/mock providers; logs redact sensitive data and audio is not retained.

## 11. Implementation defaults and production gates

### Product decisions fixed for implementation

- Selling price is entered when a product is listed. Sales use the saved current price until the seller changes it; historical sale rows retain the price applied at sale time.
- Any authorized business member may enter sales. Only the owner may edit stock through the stock column/workflow.
- Voice transcript is visible and editable before submission. The vendor presses Save after speaking; speech recognition alone never saves or executes the operation.
- Default timezone for Pakistani businesses is `Asia/Karachi`, using the actual application/database current time. The business timezone can be changed.
- Weekly reports default to Monday–Sunday; Saturday–Friday remains an alternate option. A scheduled weekly analysis prepares reports/suggestions for on-demand retrieval.
- Product performance considers units sold and how quickly products sell relative to others; report revenue trend as well.
- Next.js with TypeScript and App Router is the frontend framework; the PWA is online-only.
- Vendor input supports Urdu, Roman Urdu, and English. Written UI/response copy follows the selected interface language; product names appear in Urdu and English where available.
- Sales history is retained for at least two years.
- Products removed from the live catalogue remain identifiable in sales reports, with Urdu/English product names, sale-time prices, and sales details, for at least two years.
- Supplier records and orders are excluded for now.
- Recommended restock calculation combines low-stock threshold with recent sales velocity; it does not assume supplier lead time or place an order.
- Restock uses actual sales from the latest 28 days; target stock is the greater of configured low-stock threshold and seven days of expected demand, and suggested quantity is `max(0, target - current)`. Fewer than seven days of sales data is labeled low confidence.
- Every operation is reviewed on screen and requires Save; product deletion is manual only. Zero-stock products are automatically archived, restockable during 30 days, then removed from the active catalogue while sales/audit history remains traceable.
- An “entry mistake” correction subtracts the affected quantity from both stock and the linked sales history. “Other” accepts a vendor-entered reason.
### Production gates

1. Select an STT provider only after evaluating representative Urdu, Roman Urdu, English, and mixed vendor audio; keep the provider interface replaceable.
2. Before production, set measurable STT/intent/product/quantity accuracy thresholds, supported audio formats and limits, privacy/data-processing terms, latency/availability targets, backup retention, RPO/RTO, and incident-response ownership.
3. Retain sales history for at least two years. Keep voice-command/audit records under the currently indefinite retention behavior until a separate retention policy is approved.
4. A stock correction marked “entry mistake” must link to the affected sale record(s) and quantity. If those cannot be identified, the orchestrator asks the owner; it never guesses.
5. The frontend shall support Android Chrome and desktop Chrome, Edge, Firefox, and Safari current and previous stable major versions; PWA installation is guaranteed on supported Android Chrome. Use Noto Nastaliq Urdu and Inter as specified in `ui-ux-brief.md`; verify shaping and legibility across the supported browser matrix.

## 12. Source references and implementation mapping

This document is grounded in the current repository, especially `backend/ARCHITECTURE_OVERVIEW.md`, `backend/app/modules/commands/`, `ai/`, `voice/`, `products/`, `inventory/`, `analytics/`, `business/`, existing Alembic migrations, and `backend/tests/ai_evaluations/`. API and database contracts are also documented in `docs/api.md` and `docs/database.md`. Diagrammatic system architecture and user-operation flows are in `system-architecture-and-flows.md`.
