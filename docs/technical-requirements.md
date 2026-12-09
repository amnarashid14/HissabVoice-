# HissabVoice Technical Requirements Document

**Version:** 1.0  
**Status:** Draft, based on current repository implementation  
**Date:** 9 December 2026

## 1. Purpose

This document specifies the technical requirements for HissabVoice, a voice-enabled inventory management system for small businesses. It describes the implemented backend scope and the requirements clients and operators must meet. Items marked **TBD** need an explicit product or operational decision.

## 2. Scope

HissabVoice enables registered users to manage business workspaces, products, stock, and command history through HTTP APIs, including spoken commands. MVP supports multiple businesses per user, multiple members per business, one base unit per product, and online operation. Product variants, unit conversion, offline stock operations, barcode workflows, supplier management, and expiry/batch tracking are out of scope.

## 3. System context and architecture

- Backend: Python, FastAPI, asynchronous SQLAlchemy 2.x, `asyncpg`.
- Persistence: PostgreSQL; schema changes managed with Alembic.
- API: JSON REST endpoints under `/api/v1`; OpenAPI at `/api/v1/openapi.json`, interactive docs at `/docs` and `/redoc`.
- AI integrations: swappable speech-to-text and command parser provider interfaces. Mock providers are for development/testing; production requires configured cloud HTTP providers.
- Runtime: containerized backend, deployed behind TLS termination. Production database target documented as Neon PostgreSQL.
- Audio is processed in memory and must not be persisted.

## 4. Functional requirements

### 4.1 Identity and business access

1. The system shall allow registration with a full name, password, and at least one of email or phone.
2. The system shall authenticate users and issue access and refresh tokens; refresh tokens shall rotate and be stored as hashes.
3. A user may belong to multiple businesses. A business may have owner, manager, and staff members.
4. Business-scoped requests shall use `X-Business-Id`, except when exactly one active business is available.
5. Authorization shall restrict business and product administration to permitted roles and scope all data access to the active business.

### 4.2 Product catalog

1. Authorized users shall create, view, search, paginate, update, and deactivate products.
2. Product records shall include a name and base unit; optional data includes SKU, category, low-stock threshold, and purchase/selling prices.
3. Products may have localized aliases, including Urdu and Roman Urdu names.
4. SKU uniqueness, when supplied, shall be enforced per business. Deletion shall be a soft deactivation.
5. Each product has one base unit; the system shall not silently convert between units.

### 4.3 Inventory and audit

1. The system shall support add, remove, and set-stock adjustments.
2. Stock quantities shall use decimal precision and stock shall never become negative.
3. Each successful stock change shall create an immutable movement record, including movement type, quantity/balance data, actor, business, and optional reason/command reference.
4. Adjustment requests shall require an `Idempotency-Key`. A repeated key and identical request shall return the original result; a repeated key with a different request shall return conflict.
5. The system shall expose stock summary, low-stock products, and paginated movement history.
6. Product creation with positive opening stock shall atomically create an opening-balance movement.

### 4.4 Voice and text commands

1. The system shall accept audio uploads and text commands, with an optional language hint.
2. It shall transcribe audio, identify intent and product/quantity details, validate the requested operation, and execute eligible stock changes.
3. Ambiguous or incomplete commands shall enter a clarification state; users shall be able to clarify, confirm/decline, or cancel as applicable.
4. Command processing is synchronous for the MVP and shall return the resulting command state.
5. The system shall retain command transcript, language, intent, parsed payload, status, and error/clarification details; it shall not retain raw audio.
6. Voice and command endpoints shall be rate-limited.

### 4.5 Reporting and history

The API shall provide an overview, low-stock report, unit-grouped movement aggregates, recent movements, command history, and a chronological timeline combining commands and stock movements.

## 5. API requirements

- Protected endpoints shall require `Authorization: Bearer <access_token>`.
- API errors shall use a stable envelope containing `error.code`, `error.message`, and optional `error.details`.
- Validation failures, authentication/authorization failures, missing resources, insufficient stock, unit mismatch, rate limiting, and idempotency conflicts shall produce appropriate non-success HTTP responses.
- Pagination parameters shall be bounded and responses shall expose pagination metadata where applicable.
- Health endpoints shall report application status and PostgreSQL connectivity.
- Endpoint details and payload schemas are defined by the live OpenAPI schema and `docs/api.md`.

## 6. Data and integrity requirements

- Use UUID identifiers and UTC-aware timestamps for persisted entities.
- Store stock and monetary values using fixed-precision numeric types, not binary floating point.
- Enforce business/product relationships with database constraints and foreign keys.
- Enforce membership uniqueness, role validity, non-negative stock, valid movement signs, and valid command lifecycle states.
- Store refresh token hashes rather than reusable token values.
- Apply schema changes only through reviewed Alembic migrations.
- Command history retention duration is **TBD**; current behavior retains records indefinitely.

## 7. Security and privacy requirements

- Passwords shall be hashed with Argon2id.
- Access shall be authenticated and business-role authorized; queries and mutations shall be tenant-scoped.
- Production shall reject default JWT secrets and mock AI providers.
- Secrets shall be supplied through runtime configuration and never committed to source control.
- Production client traffic shall use HTTPS; database TLS shall be enabled.
- Logs shall be structured, correlate requests with request IDs, and redact passwords, tokens, and API keys.
- Uploaded audio shall be transient and excluded from persistent storage and logs.
- Login, voice, and command processing shall be rate-limited.

## 8. External services and configuration

Production configuration shall include application environment, debug setting, JWT secret, PostgreSQL URL, allowed CORS origins, STT provider/base URL/API key/model, LLM provider/base URL/API key/model, and rate-limit setting. Provider-specific availability, latency, quotas, data residency, and retention are dependent on the selected vendors and remain **TBD**.

## 9. Operational requirements

- Deploy as a containerized service behind a TLS-terminating proxy or managed load balancer.
- Apply migrations before deploying application instances.
- Expose `/health` for platform health checks.
- Maintain encrypted database backups and a recovery procedure; periodically verify restoration and stock-ledger consistency.
- Configure monitoring for availability, request errors/latency, database connectivity, provider failures, and rate-limit events. Numeric service-level objectives, RPO, and RTO are **TBD**.

## 10. Acceptance criteria

1. A registered user can create/select a business and perform only actions allowed by their membership role.
2. Product and inventory endpoints operate only within the selected business.
3. Valid stock adjustments update product balances and create matching immutable ledger entries atomically.
4. Negative stock is rejected; retrying an identical idempotent adjustment does not duplicate movement records.
5. A voice/text command can complete a clear operation or return a state that permits clarification, confirmation, decline, or cancellation.
6. Low-stock, summary, movement, analytics, and history endpoints return business-scoped data.
7. Production startup fails when unsafe default secrets or mock AI providers are configured.
8. Health checks report database unavailability, and logs redact credentials and tokens.

## 11. Open decisions

- Supported client platforms and minimum device/browser versions.
- Supported languages, dialects, audio formats, and maximum upload size/duration.
- Target throughput, latency and availability objectives.
- Command-history and audit retention policy.
- Selected STT/LLM vendors and their data-processing terms.
- Backup retention, RPO, RTO, and incident response ownership.
- Whether manual adjustments should require confirmation and whether command execution needs asynchronous processing as usage grows.

## 12. Source references

This draft reflects `README.md`, `docs/api.md`, `docs/database.md`, `docs/deployment.md`, `docs/open-decisions.md`, and the backend implementation. The OpenAPI schema is the authoritative source for exact request and response fields.
