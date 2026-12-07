# Database Design

Hissab Voice uses **PostgreSQL** (Neon PostgreSQL in production) with **SQLAlchemy 2.x async** (`asyncpg`) and **Alembic** migrations.

## Entity Relationship Diagram

```mermaid
erDiagram
    users ||--o{ refresh_tokens : has
    users ||--o{ business_members : joins
    businesses ||--o{ business_members : has
    businesses ||--o{ products : owns
    businesses ||--o{ product_aliases : scopes
    businesses ||--o{ voice_commands : scopes
    businesses ||--o{ stock_movements : scopes
    businesses ||--o{ idempotency_records : scopes
    products ||--o{ product_aliases : aliased_by
    products ||--o{ stock_movements : tracked_in
    users ||--o{ voice_commands : issues
    users ||--o{ stock_movements : performs
    voice_commands ||--o{ stock_movements : triggers
```

## Tables and Integrity Guarantees

1. **`users`**:
   - UUID PK, `full_name`, nullable unique `email`, nullable unique `phone`, Argon2id `password_hash`, `is_active`, `created_at`, `updated_at`.
   - Check constraint `ck_users_user_identifier_required`: `email IS NOT NULL OR phone IS NOT NULL`.
2. **`refresh_tokens`**:
   - UUID PK, `user_id` FK (`ON DELETE CASCADE`), unique SHA-256 `token_hash` (`VARCHAR(64)`), `expires_at`, `revoked_at`, self-referential `replaced_by_id`, `created_at`.
3. **`businesses` & `business_members`**:
   - Flexible `business_type` (`VARCHAR(100)`), ISO `country_code` (`CHAR(2)`), `default_currency` (`CHAR(3)`), `timezone`.
   - `business_members` enforces `UNIQUE (business_id, user_id)` and `role IN ('owner', 'manager', 'staff')`.
4. **`products` & `product_aliases`**:
   - `products` stores `current_stock` as `NUMERIC(18,3)` with `current_stock >= 0`, plus `normalized_name`, optional `low_stock_threshold`, `purchase_price`, `selling_price`.
   - Partial unique index `uq_products_business_sku_not_null` on `(business_id, sku) WHERE sku IS NOT NULL`.
   - Composite unique constraint `uq_products_business_id_id` on `(business_id, id)` enables composite foreign keys from `product_aliases` and `stock_movements`, guaranteeing at the database level that a product cannot be linked to an alias or movement of a different business.
   - `product_aliases` enforces `UNIQUE (business_id, normalized_alias)`.
5. **`voice_commands`**:
   - Stores `transcript`, `language`, `intent`, `parsed_payload` (`JSONB`), `status`, `clarification_message`, `error_code`, `created_at`, `updated_at`.
   - Never stores raw audio.
   - Enforces valid status check constraint across the 8 lifecycle states.
6. **`stock_movements`**:
   - Immutable audit ledger (`stock_in`, `stock_out`, `stock_set`, `opening_balance`).
   - Composite FK `(business_id, product_id)` -> `products(business_id, id)` (`ON DELETE RESTRICT`).
   - Nullable FK `voice_command_id` -> `voice_commands(id)` (`ON DELETE SET NULL`).
   - Check constraints enforce non-negative balances and valid `quantity_change` sign per `movement_type`.
7. **`idempotency_records`**:
   - Enforces `UNIQUE (business_id, idempotency_key)` with SHA-256 `request_hash`, `JSONB response_payload`, `status`, and `expires_at`.

## Migrations

All schema changes are managed exclusively via Alembic under `backend/migrations/versions/`:
- `387439db0f47_auth_and_business.py`
- `56c6aca3df73_products_and_aliases.py`
- `0c52438ee5b7_inventory_movements_and_idempotency.py`
- `f4a7fbb34b4c_voice_commands.py`
