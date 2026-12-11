# Hissab Voice Backend

Voice-enabled inventory management backend for vendors supporting Urdu script, Roman Urdu, English, and mixed Urdu-English commands.

## Architecture

- **Framework**: Python 3.12, FastAPI (async), Pydantic v2
- **Database**: PostgreSQL / Neon PostgreSQL, SQLAlchemy 2.x (asyncpg), Alembic
- **Security**: JWT access tokens, rotating SHA-256 hashed refresh tokens, Argon2id password hashing, business-scoped RBAC (`owner`, `manager`, `staff`), sliding-window rate limiting
- **Inventory Safety**: `Decimal` / `NUMERIC(18,3)` arithmetic, row-level locking (`SELECT ... FOR UPDATE`), immutable `stock_movements` ledger, `Idempotency-Key` protection
- **AI Isolation**: Provider interfaces (`SpeechToTextProvider`, `CommandParser`) isolate external AI services. The AI never executes SQL, modifies stock, or selects trusted IDs.

## Local Setup

1. Create and activate a virtual environment inside `backend/`:
   ```bash
   cd backend
   python -m venv .venv
   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
   # Linux/macOS: source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Configure environment variables:
   ```bash
   cp .env.example .env
   ```
   Update `DATABASE_URL` and `JWT_SECRET_KEY` in `.env`.

3. Run database migrations:
   ```bash
   alembic upgrade head
   ```

4. Start the API server:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
   Interactive OpenAPI documentation is available at `http://localhost:8000/docs`.

## AI Provider Configuration

- **Development / Testing (`STT_PROVIDER=mock`, `LLM_PROVIDER=mock`)**:
  Uses `MockSpeechToTextProvider` and `MockCommandParser` so local dev and automated tests work without paid external API keys. Note: `APP_ENV=production` explicitly rejects mock providers on startup.
- **Cloud HTTP Providers (`STT_PROVIDER=cloud_http`, `LLM_PROVIDER=cloud_http`)**:
  Configure `STT_API_BASE_URL`, `STT_API_KEY`, `STT_MODEL`, and `LLM_API_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` for any OpenAI-compatible transcription (`/audio/transcriptions`) and JSON-mode chat completion (`/chat/completions`) endpoints.

## Agent Orchestration (LangGraph)

Voice and text commands run through a LangGraph multi-agent graph in `app/modules/agents/`:

- **Main orchestrator** (`orchestrator.py`): `interpret -> route -> specialist -> compose`.
  It interprets the transcript with the LLM adapter, routes by intent, asks for clarification
  when the request is unclear, and composes the Urdu reply.
- **Inventory Specialist** (`specialists.py`, `tools/inventory.py`): products, stock changes,
  sale records, and the Save step. Tools: `check_product_stock`, `list_low_stock_products`,
  `list_products`, `get_inventory_summary`, `prepare_stock_change`, `prepare_sale`,
  `prepare_product_listing`, `prepare_product_update`, `save_reviewed_operation`.
- **Sales Analysis Specialist** (`specialists.py`, `tools/sales_analysis.py`): `get_sales_report`,
  `get_restock_suggestions`, then an Urdu explanation of the computed figures.

Each specialist is a subgraph `plan -> tools (LangGraph ToolNode) -> finalize`. Tools call the
existing application services, so role checks, business scope, validation, idempotency and
atomic writes are unchanged. Tool inputs never include database IDs; the business, user and
session reach tools through the graph config, never through model-visible state. Preview tools
never mutate data: only `save_reviewed_operation`, run after the vendor presses Save, writes.

Settings:

- `AGENT_PLANNER=deterministic` (default) maps the interpreted intent to one tool call.
  `AGENT_PLANNER=llm` lets the tool-calling LLM choose the call; a choice that does not match
  the orchestrator's intent is rejected and the deterministic plan is used.
- `AGENT_EXPLANATIONS_ENABLED=true` adds Urdu explanations to reports and restock suggestions.
  LLM explanations that contain any number not in the computed figures are discarded in
  favour of a fixed Urdu template.

Each command's `parsed_payload.agent` holds the route, tool, planner, Urdu reply and step trace;
`parsed_payload.agent_history` keeps the last 10 runs (preview, review, Save).

## Running Tests and Linting

```bash
cd backend
ruff check .
pytest -v
```

To score your real LLM (Groq or OpenRouter) on the 38-case Urdu / Roman Urdu / English
evaluation set, put the provider and key in `.env` and run:

```bash
HISSAB_LIVE_EVAL=1 pytest -m ai_eval -s
```

Integration tests expect a PostgreSQL test database specified via `TEST_DATABASE_URL` (defaults to `postgresql+asyncpg://postgres@127.0.0.1:55432/hissab_voice_test`).

## Docker

```bash
cd backend
docker build -t hissab-voice-backend .
docker run -p 8000:8000 --env-file .env hissab-voice-backend
```

## Documentation

- [API Documentation](../docs/api.md)
- [Database Design](../docs/database.md)
- [Open Decisions & Assumptions](../docs/open-decisions.md)
- [Deployment & Operations](../docs/deployment.md)
