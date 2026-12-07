# Deployment, Neon PostgreSQL, and Operations Guide

## 1. Production Environment Configuration

Set the following environment variables in your production runtime (never commit `.env`):

- `APP_ENV=production`
- `DEBUG=false`
- `JWT_SECRET_KEY=<at least 32 cryptographically random characters>`
- `DATABASE_URL=postgresql+asyncpg://<user>:<password>@<neon-host>/<db>?sslmode=require`
- `CORS_ORIGINS=["https://your-nextjs-pwa-domain.example"]`
- `STT_PROVIDER=cloud_http`
- `STT_API_BASE_URL=<provider-base-url>`
- `STT_API_KEY=<secret-key>`
- `STT_MODEL=<selected-stt-model>`
- `LLM_PROVIDER=cloud_http`
- `LLM_API_BASE_URL=<provider-base-url>`
- `LLM_API_KEY=<secret-key>`
- `LLM_MODEL=<selected-llm-model>`
- `RATE_LIMIT_ENABLED=true`

`Settings.validate_production_safety` enforces at startup that `APP_ENV=production` cannot use the default `JWT_SECRET_KEY` or `mock` AI providers.

## 2. Neon PostgreSQL Setup & TLS

- `app.core.config.normalize_asyncpg_url` automatically normalizes `postgresql://` / `postgres://` URLs and translates `sslmode=require` into `asyncpg` TLS `connect_args={"ssl": "require"}`.
- Recommended Neon pooling: use the Neon pooled connection string for application traffic (`DATABASE_POOL_SIZE=5`, `DATABASE_MAX_OVERFLOW=10`) or direct connection string for Alembic DDL migrations.

## 3. Database Migration Procedure

Run Alembic migrations before rolling out new application instances:

```bash
cd backend
alembic upgrade head
```

Never apply manual schema edits directly in production. Always generate and review a new Alembic revision in `backend/migrations/versions/`.

## 4. Docker Deployment

```bash
cd backend
docker build -t hissab-voice-backend:latest .
docker run -d \
  --name hissab-voice-api \
  -p 8000:8000 \
  --env-file .env.production \
  hissab-voice-backend:latest
```

Serve behind a TLS-terminating reverse proxy (e.g., Nginx, Caddy, Cloudflare, or managed cloud load balancer) so all client traffic uses HTTPS.

## 5. Logging & Monitoring

- Application logs emit structured single-line JSON to `stdout` with `request_id` correlation (`X-Request-Id` header) and automatic redaction of passwords, tokens, and API keys.
- Configure your platform health probe to poll `GET /health` (or `GET /api/v1/health`).

## 6. Backup and Recovery (Neon PostgreSQL)

- **Point-in-Time Recovery (PITR)**: Enable Neon branch history / PITR retention matching your recovery point objective (RPO) so accidental deletions or bad deployments can be restored to an exact timestamp branch.
- **Logical Backups**: Schedule periodic `pg_dump --format=custom --no-owner` snapshots against the direct Neon endpoint and store encrypted backups in isolated object storage.
- **Recovery Drill**: Periodically restore a backup branch/dump into a staging environment, run `alembic current` and `GET /api/v1/health`, and verify `stock_movements` ledger consistency against `products.current_stock`.
