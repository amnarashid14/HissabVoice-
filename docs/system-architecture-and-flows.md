# HissabVoice System Architecture and Flows

**Version:** 1.0  
**Status:** Final high-level and logical architecture reference  
**Date:** 10 December 2026  
**Related documents:** `product-requirements.md`, `technical-requirements.md` (v2.0), `ui-ux-brief.md`

## 1. Purpose

This document explains the overall HissabVoice application as high-level architecture, logical component architecture, and key operational flows. It complements the product, technical, and UI/UX requirements. API endpoint names and exact table names should follow the approved API/database design; diagrams here show responsibilities and data flow rather than locking implementation-specific names.

## 2. Architecture rules

- One main orchestrator routes requests to two bounded specialists: Inventory and Sales Analysis.
- Voice, text, and manual form submissions use the same reviewed command path for mutations.
- A voice transcript or generated preview never mutates data. The vendor must review and press **Save**.
- Specialists call trusted application services. They do not execute arbitrary SQL or make authorization decisions.
- The backend validates authenticated user, active business, role permissions, product identity, quantity, reason, and resulting balance.
- Deterministic application services calculate and persist inventory, sales, and report values. An LLM can interpret language or explain calculated results, but it is not the source of truth for IDs, permissions, stock, or metrics.
- Raw audio is processed transiently and is not persisted by default.
- Every data access and mutation is scoped to the active business.

## 3. High-level architecture

```mermaid
flowchart LR
    U[Owner / Manager / Staff] --> PWA[Next.js PWA<br/>Android-first and responsive desktop]

    PWA -->|Voice audio| API[FastAPI backend]
    PWA -->|Text, forms, and reads| API
    API --> STT[Speech-to-Text adapter]
    STT -->|Editable transcript| PWA
    PWA -->|Reviewed request + Save| API

    API --> AUTH[Authentication, role, and business context]
    AUTH --> ORCH[Main Orchestrator]
    ORCH --> INV[Inventory Specialist]
    ORCH --> ANA[Sales Analysis Specialist]

    INV --> DOMAIN[Product, stock, and sales application services]
    ANA --> METRICS[Deterministic analytics and restock services]
    DOMAIN --> DB[(PostgreSQL)]
    METRICS --> DB

    ORCH <--> LLM[LLM adapter<br/>Interpretation and wording only]
    SCH[Weekly scheduler] --> METRICS
    METRICS --> REPORT[Report and suggestion result]
    REPORT --> PWA
```

### Component responsibilities

| Component | Responsibility |
|---|---|
| Next.js PWA | Voice capture, editable transcript, review/Save interface, manual forms, inventory/sales/report screens, and profile. |
| FastAPI backend | Authentication, business context, API validation, request lifecycle, rate limits, and response formatting. |
| STT adapter | Convert transient audio to transcript; provider is replaceable. |
| Main orchestrator | Classify reviewed requests, route to the right specialist, manage clarification/cancel/execute state, and compose the response. |
| Inventory Specialist | Handle product, inventory, stock correction, and related sale-record tasks through application services. |
| Sales Analysis Specialist | Request deterministic metrics, report results, and restock suggestions; optionally request an Urdu explanation from the LLM. |
| Application services | Enforce business rules, authorization, calculations, atomic writes, idempotency, and audit/movement creation. |
| PostgreSQL | Persist users/businesses, products/cost versions, sales, movements, command state, audit data, and report/suggestion data as defined by the data design. |
| Weekly scheduler | Trigger report and restock analysis after the configured reporting week closes. |

## 4. Logical low-level component architecture

```mermaid
flowchart TB
    subgraph UI[Next.js PWA]
        MIC[Microphone capture]
        TRANS[Live editable transcript]
        REVIEW[Action review and Save]
        FORM[Manual product / sales / stock forms]
        READUI[Inventory, sales, and reports pages]
    end

    subgraph API[FastAPI API layer]
        VOICE[Voice upload and transcription flow]
        PREVIEW[Command preview flow]
        EXEC[Command save / execution flow]
        READ[Read APIs]
        ACCESS[Authentication + active business + role context]
    end

    subgraph AI[Provider adapters]
        STT[STT provider adapter]
        PARSE[LLM intent/language interpretation]
        NARRATE[LLM Urdu explanation]
    end

    subgraph APP[Orchestration and application layer]
        ORCH[Command Orchestrator]
        ROUTE[Intent and workflow router]
        INVAGENT[Inventory Specialist]
        SALESAGENT[Sales Analysis Specialist]
        GUARD[Permission, business-scope, and domain validation]
        PRODUCT[Product service]
        STOCK[Stock movement service]
        SALE[Sales ledger service]
        METRIC[Deterministic analytics service]
        RESTOCK[Restock suggestion service]
        ARCHIVE[Zero-stock archive lifecycle service]
    end

    subgraph PERSISTENCE[Persistence layer]
        REPO[Repositories / SQLAlchemy]
        DB[(PostgreSQL)]
    end

    MIC --> VOICE --> STT --> TRANS
    TRANS --> REVIEW
    REVIEW --> PREVIEW
    FORM --> PREVIEW
    PREVIEW --> ACCESS --> ORCH --> ROUTE
    ROUTE --> INVAGENT
    ROUTE --> SALESAGENT
    ORCH <--> PARSE
    INVAGENT --> GUARD
    SALESAGENT --> GUARD
    GUARD --> PRODUCT
    GUARD --> STOCK
    GUARD --> SALE
    SALESAGENT --> METRIC
    SALESAGENT --> RESTOCK
    READUI --> READ --> ACCESS
    PRODUCT --> REPO
    STOCK --> REPO
    SALE --> REPO
    METRIC --> REPO
    RESTOCK --> REPO
    ARCHIVE --> REPO
    REPO --> DB
    METRIC --> NARRATE
    NARRATE -. Explanation only .-> SALESAGENT
    REVIEW --> EXEC
    EXEC --> ACCESS
```

### Trust boundary

Model output is untrusted input. The backend resolves product names to real product IDs, checks role/business authorization, validates units and quantities, calculates totals, and commits database changes. No agent receives direct database access.

## 5. Voice, preview, and Save flow

```mermaid
sequenceDiagram
    actor Vendor
    participant PWA as Next.js PWA
    participant API as FastAPI
    participant STT as STT adapter
    participant O as Orchestrator
    participant A as Inventory Specialist
    participant S as Inventory/Product services
    participant DB as PostgreSQL

    Vendor->>PWA: Tap mic and speak
    PWA->>API: Send audio
    API->>STT: Transcribe transiently
    STT-->>PWA: Editable transcript
    Vendor->>PWA: Review or edit transcript/details
    PWA->>API: Request action preview (no mutation)
    API->>O: Authenticated request + business context
    O->>A: Route inventory task
    A->>S: Validate and prepare preview
    S->>DB: Read product and current stock
    DB-->>S: Current business data
    S-->>PWA: Action, matched product, required fields, expected result
    Vendor->>PWA: Review and press Save
    PWA->>API: Submit reviewed action + idempotency key
    API->>O: Revalidate and execute
    O->>A: Approved inventory operation
    A->>S: Call domain service
    S->>DB: Atomic data change + movement/audit
    DB-->>PWA: Saved result and resulting balance
```

If product identity, quantity, unit, reason, or another required detail is unclear, the system asks for clarification before execution. Editing the transcript/details refreshes the preview. Cancel stops the request. Save is the only commit action.

Manual forms follow the same preview/Save and orchestration rules; they skip audio capture and transcription.

## 6. Sale recording flow

1. An authorized member states or enters the product and quantity.
2. The preview resolves the product, applies its currently saved selling price, and shows sale total and expected resulting stock.
3. The user reviews and presses Save.
4. The backend rechecks role, business, product, price, available stock, and idempotency.
5. One database transaction creates the sale record, FIFO cost allocation, stock movement, and updated stock balance.
6. On any failure, the transaction rolls back; no partial sale or stock change remains.
7. The response shows the saved quantity, sale-time price/total, and resulting balance. Later price changes do not alter the historical sale.

```mermaid
flowchart LR
    REQUEST[Sale request] --> PREVIEW[Resolve product + saved price]
    PREVIEW --> SHOW[Show total and expected stock]
    SHOW --> REVIEW{Vendor presses Save?}
    REVIEW -->|No / edit| PREVIEW
    REVIEW -->|Yes| CHECK[Authorize + validate + idempotency]
    CHECK --> TX[Atomic sale + FIFO allocation + stock movement]
    TX -->|Success| RESULT[Show saved sale and new balance]
    TX -->|Failure| ERROR[Rollback and show actionable error]
```

## 7. Owner stock correction flow

The owner selects/states a reason and reviews the proposed effect before Save. The backend applies the selected reason consistently:

| Reason | Stock effect | Sales/report effect |
|---|---|---|
| Sale / sold out | Decrease stock | Record actual customer sale and revenue. |
| Entry mistake | Correct stock by affected quantity | Correct the linked erroneous sale(s) by the same affected quantity. Ask the owner if the target sale cannot be identified. |
| Household use | Decrease stock | Exclude from units sold and revenue. |
| Spoiled/rotten or expired | Decrease stock | Exclude from units sold and revenue. |
| Other | Based on reviewed classification | Ask whether it is sale or non-sale; preserve custom reason. |

```mermaid
flowchart TD
    OWNER[Owner starts stock correction] --> REASON[Select/state reason and quantity]
    REASON --> PREVIEW[Orchestrator prepares impact preview]
    PREVIEW --> LINK{Entry mistake: linked sale clear?}
    LINK -->|No| ASK[Ask owner to select affected sale/quantity]
    ASK --> PREVIEW
    LINK -->|Yes / not an entry mistake| REVIEW[Show stock + sales effect and reason]
    REVIEW --> SAVE{Owner presses Save?}
    SAVE -->|No| CANCEL[Cancel; no mutation]
    SAVE -->|Yes| APPLY[Apply authorized correction atomically]
    APPLY --> AUDIT[Record movement and audit history]
    AUDIT --> DONE[Show corrected balance/history]
```

## 8. Weekly/monthly analytics and report flow

```mermaid
flowchart LR
    TRIGGER[Week closes or vendor requests report] --> JOB[Analytics workflow]
    JOB --> LEDGER[Read explicit sales ledger]
    JOB --> MOVES[Read stock movements and sellable availability]
    LEDGER --> CALC[Deterministic metric calculation]
    MOVES --> CALC
    CALC --> UNITS[Units and sales velocity]
    CALC --> REVENUE[Revenue and prior-period comparison]
    CALC --> DAYS[Estimated days to sell]
    CALC --> ROI[FIFO-based inventory return if cost is reliable]
    CALC --> RESTOCK[Restock suggestions]
    UNITS --> REPORT[Assemble role-filtered report]
    REVENUE --> REPORT
    DAYS --> REPORT
    ROI --> REPORT
    RESTOCK --> REPORT
    REPORT --> EXPLAIN[Optional LLM Urdu explanation]
    REPORT --> UI[Reports screen / Urdu PDF / CSV]
    EXPLAIN --> UI
```

### Analytics rules visible in the UI

- Sales performance counts actual customer sales only. Household use, spoilage, expiry, and other non-sale movements are excluded.
- Compare against the previous equivalent period and account for stock availability. Do not label a product slow merely because it was out of stock.
- Rank products only when they had at least seven days of sellable availability and one recorded sale; otherwise show insufficient data.
- Estimated days to sell is current sellable quantity divided by average daily actual sales over the stated window. It is an estimate, not a guarantee.
- Inventory return uses gross profit divided by average inventory value at cost for the reporting period. Use sale-time revenue and FIFO cost basis; mark unavailable if cost data is unreliable.
- Cost/margin/inventory-return values are shown only to owners and managers.
- The LLM can explain calculated results in Urdu; it cannot invent or recalculate figures.

## 9. Restock suggestion flow

1. The scheduled/on-demand analytics service reads the latest 28 days of actual sales and current sellable stock.
2. Target stock is the greater of the configured low-stock threshold and seven days of expected demand.
3. Suggested quantity is `max(0, target stock - current stock)`.
4. Fewer than seven days of sales data produces a low-confidence label and explanation.
5. Vendor reviews, edits, accepts, or dismisses the suggestion.
6. Acceptance opens a reviewed stock-in operation. It does not place a supplier order.
7. If unit cost is unchanged, add to the existing cost-version; if changed, create a new cost-version under the same product family. Persist stock only after Save.

```mermaid
flowchart TD
    ANALYTICS[28-day actual sales + current stock] --> FORMULA[Calculate target and suggested quantity]
    FORMULA --> SUGGEST[Show quantity, reason, confidence]
    SUGGEST --> DECISION{Vendor action}
    DECISION -->|Dismiss| DISMISS[Mark dismissed]
    DECISION -->|Edit or accept| REVIEW[Review stock-in and unit cost]
    REVIEW --> SAVE{Vendor presses Save?}
    SAVE -->|No| CANCEL[No inventory change]
    SAVE -->|Yes| COST{Unit cost changed?}
    COST -->|No| EXISTING[Restock existing cost-version]
    COST -->|Yes| NEW[Create cost-version under same family]
    EXISTING --> COMMIT[Record stock movement and balance]
    NEW --> COMMIT
```

## 10. Product archive lifecycle

```mermaid
stateDiagram-v2
    [*] --> Active
    Active --> Archived: Stock becomes zero
    Archived --> Active: Restocked within 30 days
    Archived --> RemovedFromLiveCatalogue: 30 days pass
    Active --> RemovedFromLiveCatalogue: Owner removes with zero stock
    RemovedFromLiveCatalogue --> HistoricalRecord: Retain sales/audit details >= 2 years
```

Voice cannot delete a product. Manual removal is owner-only and requires zero stock. “Removed from live catalogue” does not mean that retained sales history loses the product name or sale-time details.

## 11. Logical data records

The logical records supporting these flows include:

- User, Business, and Membership/Role.
- Product Family and Product Cost Version.
- Stock Movement with source/reason, actor, timestamp, and command reference where applicable.
- Sale with sale-time selling price/total, product family, FIFO cost allocation, actor, timestamp, and stock movement traceability.
- Voice/Text Command with transcript, detected language, parsed action, lifecycle state, and result under the approved retention policy.
- Audit/correction history.
- Report and Restock Suggestion results, with role-filtered read access.

Exact physical table names and migrations are governed by `database.md` and the finalized technical implementation. Sales history and removed-product identifiers are retained for at least two years.

## 12. Security, time, and failure behavior

- Authenticate the user and resolve active business membership before specialist execution.
- Enforce role checks and business scoping in application services for every read/write; the agent is not an authorization boundary.
- Validate product IDs against the active business catalogue; never trust model-generated IDs.
- Use idempotency for mutation retries; sale creation, stock decrement, and movement creation must be atomic.
- Capture actual save time from application/database clock, store UTC-aware timestamps, and display/group by business timezone. Default Pakistani businesses to `Asia/Karachi`.
- On provider, validation, or database failure, return an understandable error and do not show a mutation as saved. Raw voice audio is not persisted by default.

## 13. Related documents

- `product-requirements.md` — user needs, roles, workflows, and product scope.
- `technical-requirements.md` — detailed architecture, API/data integrity, security, analytics, and implementation phases.
- `ui-ux-brief.md` — visual system, screen behavior, responsive layouts, motion, and accessibility.
- `api.md`, `database.md`, and `deployment.md` — current backend and operational references.
