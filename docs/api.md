# Hissab Voice API Documentation

All application routes are mounted under `/api/v1`. Interactive OpenAPI documentation is available at `/docs` and `/redoc` (OpenAPI schema at `/api/v1/openapi.json`).

## Common Headers

- `Authorization: Bearer <access_token>`: Required for all protected endpoints.
- `X-Business-Id: <business_uuid>`: Selects the active business context. Optional only when the authenticated user belongs to exactly one active business.
- `Idempotency-Key: <unique_client_key>`: Required on `POST /api/v1/inventory/adjustments`. Replaying the same key with the same payload returns the original response; reusing a key with a different payload returns `409 Conflict`.

## Standard Error Envelope

```json
{
  "error": {
    "code": "INSUFFICIENT_STOCK",
    "message": "Not enough stock available.",
    "details": {
      "available_stock": "5",
      "requested_quantity": "8"
    }
  }
}
```

## Endpoints

### Health
- `GET /health` & `GET /api/v1/health`: Returns service status and PostgreSQL connectivity.

### Authentication (`/api/v1/auth`)
- `POST /auth/register`: Register with `full_name`, `email` and/or `phone`, and `password`. Returns user profile and access/refresh tokens (`201`).
- `POST /auth/login`: Authenticate with `identifier` (or `email`/`phone`) and `password`. Rate-limited.
- `POST /auth/refresh`: Rotate a refresh token and receive a new access/refresh token pair.
- `GET /auth/me`: Return the authenticated user profile.

### Businesses (`/api/v1/businesses`)
- `POST /businesses`: Create a business and assign the creator as `owner` (`201`).
- `GET /businesses`: List businesses the user belongs to.
- `GET /businesses/current`: Return current business details.
- `PATCH /businesses/current`: Update business details (`owner`, `manager`).
- `GET /businesses/current/members`: List members of the current business.
- `POST /businesses/current/members`: Add an existing user as `owner`, `manager`, or `staff` (`owner`, `manager`).

### Products (`/api/v1/products`)
- `POST /products`: Create a product (`owner`, `manager`). If `initial_stock > 0`, atomically records an `opening_balance` stock movement.
- `GET /products`: Paginated search (`search`, `category`, `include_inactive`, `page`, `page_size`).
- `GET /products/{product_id}`: Get product details and aliases.
- `PATCH /products/{product_id}`: Update product fields (`owner`, `manager`).
- `DELETE /products/{product_id}`: Soft-deactivate a product (`is_active = false`).
- `POST /products/{product_id}/aliases`: Add a multilingual alias (`owner`, `manager`).

### Inventory (`/api/v1/inventory`)
- `POST /inventory/adjustments`: Execute `add_stock`, `remove_stock`, or `set_stock` with `Idempotency-Key` header.
- `GET /inventory/summary`: Product counts and stock totals grouped separately by `unit_code`.
- `GET /inventory/low-stock`: Active products where `current_stock <= low_stock_threshold`.
- `GET /inventory/movements`: Paginated immutable stock movement history.

### Voice & Commands (`/api/v1`)
- `POST /voice/commands`: Multipart audio upload (`audio`, optional `language_hint`). Rate-limited.
- `POST /commands/text`: Submit a text command (`text`, optional `language_hint`). Rate-limited.
- `GET /commands/history`: Paginated command history.
- `GET /commands/{command_id}`: Get command status and payload.
- `POST /commands/{command_id}/clarify`: Resolve ambiguity or supply missing details (`answer`). Rate-limited.
- `POST /commands/{command_id}/confirm`: Confirm or decline pending actions (`confirmed: true|false`).
- `POST /commands/{command_id}/cancel`: Cancel a pending command.

### Analytics & History (`/api/v1`)
- `GET /analytics/overview`: Inventory summary, command counts, and 30-day movement count.
- `GET /analytics/low-stock`: Low-stock report.
- `GET /analytics/movements`: Unit-grouped movement aggregates and recent movements (`days`, `limit`).
- `GET /history/timeline`: Chronological audit timeline combining movements and commands.
