# HissabVoice

**Voice-first inventory and sales management for local vendors.**

HissabVoice helps shop owners replace handwritten stock registers with a reviewed digital workflow. A vendor speaks, types, or enters an action in a form; the app prepares a preview; the vendor checks it and presses **Save** before any stock or sales record changes.

> Urdu, Roman Urdu, English, and mixed-language input are supported through configurable speech and language providers. The interface is Urdu-first; assistant clarification prompts follow the selected response language.

## Demo and API

| Resource | Link |
|---|---|
| Live app | [hissabvoice-frontend-production.up.railway.app](https://hissabvoice-frontend-production.up.railway.app/) |
| Live API | [hissabvoice-backend-production.up.railway.app](https://hissabvoice-backend-production.up.railway.app/) |
| Live API docs | [Interactive OpenAPI docs](https://hissabvoice-backend-production.up.railway.app/docs) |
| Live API health | [Health endpoint](https://hissabvoice-backend-production.up.railway.app/health) |
| Sample weekly report | [View/download generated PDF](hissab-weekly-2026-12-07.pdf) |
| Local app | [http://localhost:3000](http://localhost:3000) |
| Local API docs | [http://localhost:8000/docs](http://localhost:8000/docs) |
| Local API health | [http://localhost:8000/health](http://localhost:8000/health) |

## Screenshots

### Live dashboard

![HissabVoice live dashboard](image/demo_pic_landing_page.png)

*Dashboard screenshot from the deployed HissabVoice app.*

### Voice and clarification flows

The following screenshots were also supplied for this project and are stored in the repository:

![HissabVoice voice command screen](docs/assets/voice-command-screen.png)

*Voice capture and editable transcript area.*

![HissabVoice clarification review](docs/assets/clarification-review-screen.png)

*Clarification and review before confirming a product action.*

## What it does

- **Voice, text, and manual entry:** submit inventory and sales requests through the same reviewed command workflow.
- **Product catalogue:** create and update products, maintain Urdu and English names and aliases, search products, set a selling price, and record purchase cost with stock receipts.
- **Inventory ledger:** add, remove, or correct stock; review movements; track low-stock and out-of-stock products. Timestamps are captured automatically, stored in UTC, and grouped/displayed in the business timezone (default `Asia/Karachi`).
- **Sales ledger:** record sales using the product's saved selling price; keep sales and stock changes consistent.
- **Owner-controlled corrections:** require a reason for stock corrections. Entry mistakes can reconcile stock and linked sales; household use, spoilage, and expiry are non-sale movements.
- **Cost and sales history:** keep purchase-cost versions, use FIFO cost allocation for sold stock, and retain sales history for at least two years as specified in the product requirements.
- **Reports:** view daily, weekly, and monthly sales and product performance, including units, revenue, sell-through pace, days-to-sell estimates, and inventory return when cost data is available. Weekly reporting supports Monday–Sunday and Saturday–Friday periods.
- **Restock support:** show suggestions based on stock and recent recorded sales. Suggestions require vendor review and do not create supplier orders.
- **Product lifecycle:** archive products when their stock reaches zero, allow recovery/restock during the 30-day window, and preserve historical sales/audit context after they leave the active catalogue. Product deletion is owner-controlled and is not a voice action.
- **Business roles:** owner, manager, and staff access is checked by the backend and scoped to the selected business.
- **PWA:** installable web app for Android-first use with responsive desktop layouts. The app is online-only.

Every saved operation is reviewed first. Speech recognition, parsing, and agent reasoning alone do not write to inventory or sales.

## Architecture at a glance

### High-level design (HLD)

```mermaid
flowchart LR
    V[Owner, manager, or staff] --> UI[Next.js PWA]
    UI -->|Audio| API[FastAPI API]
    API --> STT[Speech-to-text adapter]
    STT --> API
    API -->|Transcript / clarification / preview| UI
    UI -->|Reviewed command / Save| API
    UI -->|Manual forms and reads| API
    API --> AUTH[Authentication, business scope, and role checks]
    AUTH --> ORCH[LangGraph orchestrator]
    ORCH --> INV[Inventory specialist]
    ORCH --> ANA[Sales analysis specialist]
    INV --> DOMAIN[Product, stock, and sales services]
    ANA --> METRIC[Deterministic reports and restock services]
    DOMAIN --> DB[(PostgreSQL)]
    METRIC --> DB
    ORCH -. language interpretation / explanation .-> LLM[LLM provider adapter]
    SCHED[Optional weekly job] --> METRIC
```

The LLM helps interpret language and explain results. Trusted IDs, permissions, stock balances, and report metrics are resolved or calculated by backend services.

### Low-level design (LLD): reviewed command path

```mermaid
sequenceDiagram
    actor Vendor
    participant PWA as Next.js PWA
    participant API as FastAPI
    participant O as Orchestrator
    participant Agent as Inventory or Sales Analysis specialist
    participant S as Application services
    participant DB as PostgreSQL

    Vendor->>PWA: Speak, type, or fill a form
    PWA->>API: Audio or command request
    API->>O: Authenticated request + active business context
    O->>Agent: Route by task
    Agent->>S: Prepare action or request metrics
    S->>DB: Read trusted business data
    DB-->>S: Trusted data
    S-->>Agent: Prepared preview or calculated metrics
    Agent-->>API: Preview, clarification, or report result
    API-->>PWA: Response
    Vendor->>PWA: Review/edit and press Save
    PWA->>API: Submit reviewed action + idempotency key
    API->>O: Revalidate request and permissions
    O->>Agent: Continue approved operation
    Agent->>S: Execute domain operation
    S->>DB: Atomic write + movement/audit records
    DB-->>S: Commit result and updated balance
    S-->>Agent: Saved operation result
    Agent-->>API: Final command result
    API-->>PWA: Saved result and updated balance
```

### Agent responsibilities

| Agent/component | Responsibility |
|---|---|
| Main orchestrator | Interpret and route the request, manage clarification/review states, and compose a response. |
| Inventory specialist | Prepare product, stock, sale, and correction actions using application services. |
| Sales analysis specialist | Request calculated report metrics and restock suggestions; optionally explain the returned results. |
| Application services | Enforce business rules, role access, business scoping, calculations, idempotency, and writes. |

Each specialist uses a bounded LangGraph workflow (plan → tool execution → finalize). Agents do not get arbitrary SQL access or choose trusted database IDs from model output.

## Technology stack

| Layer | Main technologies |
|---|---|
| Web application | Next.js App Router, React, TypeScript, custom CSS, Lucide React |
| API | Python 3.12, FastAPI, Pydantic v2 |
| Agent orchestration | LangGraph, LangChain Core, LangChain OpenAI integrations |
| Database | PostgreSQL, SQLAlchemy async, asyncpg, Alembic |
| Authentication | JWT access/refresh tokens, Argon2 password hashing |
| Voice and language | STT adapters for mock, Deepgram, Groq, OpenRouter, or compatible HTTP; LLM adapters for mock, Groq, OpenRouter, or compatible HTTP; TTS adapters for mock, Deepgram, and Groq |
| Reports and exports | Deterministic backend analytics, PDF and CSV export |

## Run locally

### Prerequisites

- Python 3.12
- Node.js compatible with Next.js 16 and npm
- PostgreSQL
- A configured STT/LLM provider for real voice and language processing. Mock providers are available for local development and tests.

### 1. Configure and start the backend

In PowerShell:

```powershell
cd backend
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Edit `backend/.env` and set the database URL and a development JWT secret. For real voice/AI, configure the provider and API keys there. Do not commit `.env` or provider secrets.

The mock speech-to-text provider returns a canned sample transcript; it does not test recognition of real microphone speech. Configure a real STT provider and key before demonstrating live voice recognition.

Apply database migrations and run the API:

```powershell
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Run the commands from the `backend/` directory. API docs are at `http://localhost:8000/docs`.

### 2. Configure and start the frontend

In a second terminal:

```powershell
cd frontend
Set-Content .env.local "NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1"
npm ci
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). The backend's `CORS_ORIGINS` must include `http://localhost:3000` (the development default).

### 3. Create an account and business

Register from the app's sign-in screen, then create or select a business. To add a staff member, that person must first register an account using the email or phone number the owner will enter in **Profile → Team**. The current app adds existing accounts; it does not send invitations to unregistered people.

## Tests and quality checks

Run from `backend/`:

```powershell
python -m pytest -m unit -v
ruff check .
```

Integration tests need a **separate disposable PostgreSQL test database**. The test fixtures truncate database tables, so never set `TEST_DATABASE_URL` to a production or vendor database. The default test URL is `postgresql+asyncpg://postgres@127.0.0.1:55432/hissab_voice_test`.

After creating that test database, point both the migration and test settings at it, then run:

```powershell
$testDb = "postgresql+asyncpg://postgres@127.0.0.1:55432/hissab_voice_test"
$env:TEST_DATABASE_URL = $testDb
$env:DATABASE_URL = $testDb
alembic upgrade head
python -m pytest -v
```

Run frontend checks from `frontend/`:

```powershell
npm run lint
npm run build
```

Real-provider AI evaluation is opt-in and may require provider credentials; see `backend/README.md` before running the `ai_eval` suite.

## API overview

The REST API is rooted at `/api/v1`. Main route families include:

| Route family | Purpose |
|---|---|
| `/auth` | Registration, login, token refresh, current user |
| `/businesses` | Businesses, active business settings, and membership management |
| `/products` | Product list, create/update preview, aliases, archive/removal |
| `/inventory` | Stock summary, movements, and adjustment previews |
| `/sales` | Sales entry preview, sales history, correction |
| `/reports`, `/analytics` | Sales analysis, weekly reports, exports, and related metrics |
| `/restock-suggestions` | View and review suggestions |
| `/voice`, `/commands` | Voice/text commands, transcription, clarification, review, Save, and status |

See [API docs](docs/api.md) or the interactive OpenAPI UI at `/docs` when the backend is running.

## Repository map

```text
backend/
  app/
    modules/agents/       LangGraph orchestrator, specialists, and tools
    modules/ai/           LLM/parser schemas and provider logic
    modules/analytics/     Reports, weekly analysis, exports, restock
    modules/auth/          User registration and authentication
    modules/business/      Businesses, membership, and roles
    modules/commands/      Command lifecycle, review, clarification, Save
    modules/inventory/     Stock movements and inventory operations
    modules/products/      Product catalogue and lifecycle
    modules/sales/         Sales ledger and corrections
    modules/voice/         Speech-to-text and text-to-speech adapters
  migrations/             Alembic schema migrations
  tests/                  Unit, integration, and optional AI evaluation tests
frontend/
  src/app/                 Next.js routes: home, voice, inventory, sales, reports, profile
  src/components/          App shell and command review panel
  src/lib/                 API client and language strings
docs/                      Product, technical, architecture, UI/UX, API, and data docs
```

## Security and data integrity

- Every request is authenticated and scoped to the active business.
- Backend role checks determine who can make stock corrections or manage members.
- Stock and sales mutations use database transactions and idempotency protection.
- Stock quantities and financial amounts use fixed-precision decimal values.
- Stock movements and corrections are auditable; sales are not inferred from arbitrary stock-out movements.
- Raw uploaded audio is processed transiently and is not persisted by default.
- Integration tests must use a disposable database because fixtures truncate tables.

## Current deployment and limitations

- The PWA is online-only; offline stock operations are out of scope.
- Real transcription quality depends on the selected provider, configuration, language, and recording conditions.
- The weekly report job exists. The code default is `SCHEDULER_ENABLED=false`; the provided backend `.env.example` opts in with `true`. Configure it deliberately and run the scheduler in only one application instance, or run the one-shot job from an external scheduler.
- Supplier ordering and invitations for people without an account are not currently supported.

## Project documentation

- [Product requirements](docs/product-requirements.md)
- [Technical requirements](docs/technical-requirements.md)
- [System architecture and flows (HLD/LLD)](docs/system-architecture-and-flows.md)
- [UI/UX brief](docs/ui-ux-brief.md)
- [API reference](docs/api.md)
- [Database design](docs/database.md)
- [Deployment and operations](docs/deployment.md)
- [Backend developer guide](backend/README.md)
- [Frontend developer guide](frontend/README.md)
