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

## Running Tests and Linting

```bash
cd backend
ruff check .
pytest -v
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
