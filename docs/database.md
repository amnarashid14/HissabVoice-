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
   - `products` stores `current_stock` as `NUMERIC(18,3)` with `current_stock >= 0`, the compatibility `name`, required `name_ur`/`name_en` display labels, optional `low_stock_threshold`, `purchase_price`, and `selling_price`.
   - Partial unique index `uq_products_business_sku_not_null` on `(business_id, sku) WHERE sku IS NOT NULL`.
   - Composite unique constraint `uq_products_business_id_id` on `(business_id, id)` enables composite foreign keys from `product_aliases` and `stock_movements`, guaranteeing at the database level that a product cannot be linked to an alias or movement of a different business.
   - `product_aliases` enforces `UNIQUE (business_id, normalized_alias)`.
5. **`voice_commands`**:
   - Stores `transcript`, `language`, `intent`, `parsed_payload` (`JSONB`), `status`, `clarification_message`, `error_code`, `created_at`, `updated_at`.
   - Never stores raw audio.
   - Enforces valid status check constraint across the lifecycle states, including `awaiting_review` before vendor Save.
6. **`stock_movements`**:
   - Immutable audit ledger (`stock_in`, `stock_out`, `stock_set`, `opening_balance`).
   - Optional validated `reason_code` (`restock`, `sale`, `entry_mistake`, `household_use`, `spoiled`, `expired`, `count_correction`, `other`, `opening_balance`) and custom note.
   - Composite FK `(business_id, product_id)` -> `products(business_id, id)` (`ON DELETE RESTRICT`).
   - Nullable FK `voice_command_id` -> `voice_commands(id)` (`ON DELETE SET NULL`).
   - Check constraints enforce non-negative balances and valid `quantity_change` sign per `movement_type`.
7. **`idempotency_records`**:
   - Enforces `UNIQUE (business_id, idempotency_key)` with SHA-256 `request_hash`, `JSONB response_payload`, `status`, and `expires_at`.
8. **Sales v2 records**: `sales` stores explicit customer sales and sale-time product/price/currency snapshots; `product_cost_versions` records stock receipts by unit cost; `sale_cost_allocations` records FIFO cost assigned to each sale; `sale_corrections` is the append-only owner correction history. `stock_movements` now includes an optional sale reference and reason code/note.

## Migrations

All schema changes are managed exclusively via Alembic under `backend/migrations/versions/`:
- `387439db0f47_auth_and_business.py`
- `56c6aca3df73_products_and_aliases.py`
- `0c52438ee5b7_inventory_movements_and_idempotency.py`
- `f4a7fbb34b4c_voice_commands.py`
- `1a9c6f72d8b3_sales_cost_ledger.py`
- `5d2a7c9e41bf_product_bilingual_names.py`
- `7f3c2a9d6e10_command_review_state.py`
- `e8043b1f92cd_stock_reason_codes.py`
- `4b9d2e8a6c13_product_archive_recovery.py`
- `6a2f8c1d9e43_restock_dismissals.py`

## V2 Target Data Model Contract

The sales and cost-version additions are implemented in migration `1a9c6f72d8b3_sales_cost_ledger.py`; bilingual product labels are implemented in `5d2a7c9e41bf_product_bilingual_names.py`; explicit command review is implemented in `7f3c2a9d6e10_command_review_state.py`; and stock reason-code validation is implemented in `e8043b1f92cd_stock_reason_codes.py`. Report/restock persistence remains a subsequent increment.

```mermaid
erDiagram
    businesses ||--o{ products : owns
    products ||--o{ product_cost_versions : receives
    products ||--o{ sales : sold_as
    sales ||--o{ sale_cost_allocations : costs
    product_cost_versions ||--o{ sale_cost_allocations : allocated_from
    sales ||--o{ sale_corrections : corrected_by
    products ||--o{ stock_movements : tracked_in
    sales o|--o{ stock_movements : causes
    businesses ||--o{ report_runs : reports
    businesses ||--o{ restock_suggestions : suggests
```

### Target records and invariants

1. **Products remain the catalog identity/family.** Required Urdu and English display names are stored alongside the compatibility name; existing rows are backfilled from their old name. Category and low-stock threshold remain optional. The product row owns base unit, active/archive state, archive timestamp, and current selling price. Zero-stock archive can be recovered by restocking the same product for 30 days; expired archive rows remain retained for history.
2. **`product_cost_versions`** records each product-family purchase-cost version with per-base-unit cost, received quantity, remaining quantity, receipt timestamp, and actor. A same-cost restock reuses the current cost version; a changed cost creates another version under the same product family. The sum of remaining version quantities must equal product current stock.
3. **`sales`** is the explicit customer-sales ledger. Each row stores business, product family, quantity/unit, sale-time unit price and total, currency, actor, command reference, sale timestamp, and bilingual product-name snapshot. A stock-out movement alone is never considered a sale.
4. **`sale_cost_allocations`** records which cost-version quantities were consumed by each sale, the unit cost applied, and total cost. Allocations follow FIFO across cost versions.
5. **`sale_corrections`** appends owner correction history with the affected sale, old/new quantity, reason, note, actor, and timestamp. Current sales views reflect corrected values; the audit trail preserves prior values.
6. **`stock_movements`** uses a validated reason code and optional custom note while retaining immutable movement history and non-negative balance constraints. Entry-mistake corrections append sale correction history and update stock in the same transaction.
7. **`voice_commands`** includes an `awaiting_review` lifecycle state. Preview and clarification do not mutate stock or product data; only an explicit Save/execute operation does.
8. **`report_runs`** and **`restock_suggestions`** retain generated period/results and vendor review state as needed for scheduled weekly preparation and on-demand retrieval. Their numbers come from deterministic sales/inventory queries.
9. Keep all records business-scoped. Preserve explicit sales and product snapshots for at least two years after a product leaves the live catalog.

### Migration compatibility

- Backfill one cost version for each existing product with positive stock, preserving its quantity but marking unit cost unknown. The old single purchase-price field cannot prove the cost of all remaining units, so do not use it as reliable FIFO history. New receipts record explicit per-unit cost.
- Backfill the new bilingual display names from the existing product name to preserve current search/display behavior; require both language fields for new product listings and allow vendors to correct migrated labels.
- Preserve existing stock movement, idempotency, command, and product identifiers. Add constraints/indexes only after safe backfills.
- Use Alembic migrations and keep existing API response fields working during staged frontend migration where feasible.
