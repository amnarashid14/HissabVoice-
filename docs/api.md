# Hissab Voice API Documentation

All application routes are mounted under `/api/v1`. Interactive OpenAPI documentation is available at `/docs` and `/redoc` (OpenAPI schema at `/api/v1/openapi.json`).

## Common Headers

- `Authorization: Bearer <access_token>`: Required for all protected endpoints.
- `X-Business-Id: <business_uuid>`: Selects the active business context. Optional only when the authenticated user belongs to exactly one active business.
- `Idempotency-Key: <unique_client_key>`: Required on `POST /api/v1/commands/{command_id}/save`, the only endpoint that writes stock, sales or products. Replaying the same key with the same payload returns the original response; reusing a key with a different payload returns `409 Conflict`.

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
- `POST /products`: Stage a product listing (`owner`, `manager`) with Urdu/English names and selling price; zero-stock listings may be manager-entered, while positive opening stock is owner-only and requires per-unit cost. Returns a confirmation/review command; no product or stock is written before explicit Save.
- `POST /products/preview`: Alias for the staged manual product-listing flow.
- `GET /products`: Paginated search (`search`, `category`, `status`, `page`, `page_size`). `status` is `all` (live catalogue: active plus products archived within the last 30 days), `active` (default), `low_out`, `archived` (inside the 30-day recovery window) or `removed` (archived more than 30 days ago; history only). The older `include_inactive=true` equals `status=all`. Each product includes `lifecycle_state` (`active`, `archived`, `removed`) and `recovery_deadline`.
- `GET /products/{product_id}`: Get product details and aliases.
- `PATCH /products/{product_id}`: Stage a product update (`owner`, `manager`) for explicit review and Save.
- `POST /products/{product_id}/preview`: Stage a manual product update for preview and explicit Save.
- `DELETE /products/{product_id}`: Owner-only archive; only allowed when current stock is zero. The product can be restocked as the same product for 30 days, then leaves the live catalogue (its aliases become reusable). Sales keep their own Urdu/English name snapshots, so history stays readable.
- `POST /products/{product_id}/aliases`: Add a multilingual alias (`owner`, `manager`).

### Inventory (`/api/v1/inventory`)
- `POST /inventory/adjustments`: Owner-only stock balance adjustment preview (`add_stock`, `remove_stock`, or `set_stock`). Additions and positive set-stock deltas require per-unit purchase cost. Reductions require a reason code and `other` requires a note. Returns an editable command; only `/commands/{command_id}/save` mutates data with an idempotency key. `entry_mistake` reduces affected recent sales and stock together; non-sale reasons never affect sales totals. Any stock reaching zero automatically archives the product; the same product can be recovered by restocking within 30 days.
- `POST /inventory/preview`: Stage a manual stock adjustment for review and Save; actual movement and sale correction use the shared command Save path.
- `GET /inventory/summary`: Product counts and stock totals grouped separately by `unit_code`.
- `GET /inventory/low-stock`: Active products where `current_stock <= low_stock_threshold`.
- `GET /inventory/movements`: Paginated immutable stock movement history.

### Sales (`/api/v1/sales`)

- `POST /sales/preview`: Turn a manual sale form into an `awaiting_review` command. It does not write a sale or reduce stock; the same `POST /commands/{command_id}/save` path records it after review with an idempotency key.
- `POST /sales/{sale_id}/correction`: Owner-only. Body `corrected_quantity` (0 voids the sale) and optional `reason_note`. Returns an `awaiting_review` command (`review.action = sale_correction`) showing the stock and revenue reversal; Save writes a `sale_corrections` audit row, restores FIFO cost layers and adds the stock back.
- `GET /sales`: Search/paginate sale history by product and time range; returns sale-time product names, price, total, quantity, currency, and timestamp.

### Voice & Commands (`/api/v1`)
- `POST /voice/commands`: Multipart audio upload (`audio`, optional `language_hint`). Rate-limited. Speech-to-text uses `STT_PROVIDER` (Deepgram or Groq, with `STT_FALLBACK_PROVIDER`). Daily/weekly/monthly sales report and restock-suggestion requests return deterministic analytics in the command result.
- `POST /voice/transcribe`: Multipart audio upload (`audio`, optional `language_hint`). Rate-limited, authenticated transcription for spoken clarifications; returns transcript text without creating a command.
- `POST /commands/text`: Submit a text command (`text`, optional `language_hint`). Rate-limited. Daily/weekly/monthly sales report and restock-suggestion requests return deterministic analytics in the command result.
- `GET /commands/history`: Paginated command history.
- `GET /commands/{command_id}`: Get command status and payload.
- `POST /commands/{command_id}/clarify`: Resolve ambiguity or supply missing details (`answer`). Rate-limited.
- `POST /commands/{command_id}/select`: Pick one of the offered choices on screen (`candidate_id`): a product from `parsed_payload.candidates`, or a sale from `parsed_payload.sale_candidates` when correcting a wrong sale. A spoken/typed numbered answer to `/clarify` ("2", "۲", "doosri") does the same.
- `GET /commands/{command_id}/speech`: Audio of the command's Urdu reply or clarification question (TTS).
- `POST /voice/speech`: Speak arbitrary Urdu/English text (`text`, up to `TTS_MAX_CHARACTERS`). Rate-limited.
- `POST /commands/{command_id}/confirm`: Confirm or decline pending actions (`confirmed: true|false`).
- `POST /commands/{command_id}/cancel`: Cancel a pending command.

Voice, text-command, and clarification requests accept `X-Response-Language: ur|en|ro`. It controls the language used for assistant clarification prompts and is stored with the command so follow-up questions remain consistent.

### Agent fields on every command

Every command response carries `parsed_payload.agent`: `route` (`inventory`, `sales_analysis` or `clarify`), the specialist `tool` that ran, `planner` (`deterministic` or `llm`), `reply_ur` (the Urdu reply to show/speak), `explanation_ur` for reports and restock suggestions, and the step trace. `parsed_payload.agent_history` keeps the last 10 runs. Clarification questions in `clarification_message` are Urdu first, with the English original on the second line.

### Analytics & History (`/api/v1`)
- `GET /analytics/overview`: Inventory summary, command counts, and 30-day movement count.
- `GET /analytics/low-stock`: Low-stock report.
- `GET /analytics/movements`: Unit-grouped movement aggregates and recent movements (`days`, `limit`).
- `GET /history/timeline`: Chronological audit timeline combining movements and commands.

## V2 API Additions

These resources describe the evolving v2 contract. All endpoints below are implemented.

### Reviewed command lifecycle

- Voice and text mutations are parsed and returned with `status=awaiting_review`; stock/product data is not changed during interpretation. Read-only inventory queries still return immediately.
- `PUT /commands/{command_id}/review`: Replace the transcript and/or corrected structured fields while the command awaits review or clarification. The response refreshes product resolution and stock preview without applying the change.
- `POST /commands/{command_id}/save`: Apply the reviewed mutation with an `Idempotency-Key`. The backend revalidates role, product, unit, quantity, cost, reason, and preview freshness while holding the command/product rows. Repeating the same key returns the saved result; a different key cannot apply it again.
- Unknown-product confirmation only advances the command to review; it does not create the product. Product creation occurs only on explicit Save.
- A streaming transcription transport will be added behind the STT provider adapter so the UI can show live transcript text; it must not persist raw audio or mutate inventory.

### Sales corrections

- Implemented as `POST /sales/{sale_id}/correction` (above) and by voice ("wrong sale rice 2 kg", intent `correct_sale`). If several sales could be the mistake, the command asks which one (numbered list in `sale_candidates`).
- A stock reduction with reason `other` asks whether the stock was sold to a customer (`awaiting = other_classification`). Answering "sale" records a sale; "non-sale" keeps it as a stock adjustment.

### Reports and restock

- `GET /reports?period_type=daily|weekly|monthly&period_date=YYYY-MM-DD&week_start=monday|saturday`: Retrieve deterministic period sales grouped by product family, with previous-period units/revenue, current stock, restock count, current-stock days-to-sell estimate, and cost-filtered gross profit when FIFO cost data is complete. The response includes the business timezone and PKR fallback currency. `inventory_return` (GMROI) uses time-weighted average stock and FIFO cost; it is null when cost data is incomplete.
- `GET /reports/weekly/latest`: The most recent prepared weekly report (figures, restock suggestions and Urdu explanation). Cost fields are hidden from staff.
- `GET /reports/weekly`: Paginated list of prepared weekly reports. Reports are prepared by the in-app scheduler (`SCHEDULER_ENABLED=true`) or `python -m app.jobs.weekly_reports`.
- `GET /reports/export?format=pdf|csv&period_type=...&period_date=...&week_start=...`: Download the Urdu (Nastaliq, right-to-left) PDF or a UTF-8 CSV. Cost and profit columns appear only for owners and managers.
- `GET /restock-suggestions`: Calculate suggestions from the latest 28 days of explicit sales, current stock, and optional threshold; return confidence and calculation basis.
- `POST /restock-suggestions/{suggestion_id}/review`: Dismiss for seven days, or accept/edit into an `awaiting_review` command. Acceptance requires the owner to enter unit cost and then Save with an idempotency key; it does not place a supplier order.
