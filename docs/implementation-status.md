# HissabVoice Backend: Implementation Status Against the HLD

**Date:** 10 December 2026
**Reference HLD:** `system-architecture-and-flows.md` v1.0, with `technical-requirements.md` v2.0
**Scope:** `backend/` only

## 1. Why the LangGraph agents were missing

The HLD and technical requirements describe "one main orchestrator" and "two bounded specialists" (Inventory, Sales Analysis), but neither document names LangGraph, agents with tools, or a graph runtime. Technical requirements 4.6.6 also said the existing `CommandOrchestrationService` "is the starting orchestration point". The earlier implementation followed that wording literally: the orchestrator and both "specialists" were `if/elif` branches inside one 2,000-line service (`commands/service.py`), with no LangGraph dependency, no tools, and no agent graph.

That is now fixed (section 3). The LangGraph requirement should also be written into the HLD so later work does not drift again.

## 2. Status by HLD area

Legend: **Done**, **Partial**, **Missing**.

| HLD area | Status | Notes |
|---|---|---|
| Auth, JWT and rotating refresh tokens, Argon2id | Done | `auth/` |
| Business context (`X-Business-Id`), roles owner/manager/staff | Done | `business/`, `api/dependencies.py` |
| Product catalogue, bilingual names, aliases, fuzzy match → clarify | Done | `products/`. Fixed a crash when a product had no Urdu/English label. |
| Product family and FIFO cost versions | Done | `product_cost_versions`, `sale_cost_allocations` |
| Stock add/remove/set, non-negative stock, immutable movements, reason codes | Done | `inventory/` |
| Sales ledger, atomic sale + FIFO + movement, idempotency | Done | `sales/service.py` |
| Review → Save for voice, text and manual forms | Done (was broken) | Save could never succeed: the state machine did not allow `awaiting_review → executed`. Fixed. |
| Main orchestrator routing to Inventory and Sales Analysis specialists | Done (new) | LangGraph graph in `app/modules/agents/` (section 3) |
| LLM interpretation, with output treated as untrusted | Done | `ai/`. Model output is validated by `ParsedCommand`; tools take no IDs. |
| LLM Urdu explanation of report figures | Done (new) | Sales Analysis Specialist `explain` step, with a guard that rejects invented numbers |
| Urdu-script vendor responses | Done | Each command has an Urdu `reply_ur`; clarification questions are Urdu first with the English below. |
| Deterministic daily/weekly/monthly sales report, business timezone | Done | `analytics/sales_reports.py` (`GET /reports`) |
| Restock suggestions (28-day, 7-day demand, low-confidence) and accept/edit/dismiss | Done | `analytics/restock.py` |
| Weekly scheduler that prepares reports and suggestions | Done | `analytics/weekly.py` (in-app scheduler, `SCHEDULER_ENABLED`) and `python -m app.jobs.weekly_reports`; `GET /reports/weekly/latest`, `GET /reports/weekly`. |
| Urdu PDF and CSV report export | Done | `GET /reports/export?format=csv|pdf` (Nastaliq RTL PDF, UTF-8 CSV; cost columns hidden from staff). |
| Entry-mistake correction linked to specific sale(s); ask owner if unclear | Done | Picks the single/exact-match sale, otherwise asks which sale (numbered answer or `POST /commands/{id}/select`). |
| "Other" reason: ask sale vs non-sale before changing sales metrics | Done | Asks in Urdu and English; "sale" records a sale, "non-sale" a stock adjustment. |
| Sale correction/void API with audit | Done | Owner-only. Voice ("wrong sale ...", `correct_sale` intent, `prepare_sale_correction` agent tool) and `POST /sales/{id}/correction`; Save writes `sale_corrections` and restores FIFO stock. |
| Zero-stock archive, 30-day restock window | Done | |
| Removal from live catalogue after 30 days | Done | Product list/matching hide products archived over 30 days ago (`status=removed` shows them for history); their aliases become reusable. |
| Manual forms through the orchestrator | Done | Sale, stock, restock and product-update form previews run through the orchestrator and Inventory Specialist like voice. |
| Rate limits, health checks, production guard on mock providers/JWT secret | Done | |
| Multilingual evaluation dataset | Done | 38 cases over every intent in Urdu, Roman Urdu, English and mixed. Mock parser runs 30 offline; all 38 check routing; `HISSAB_LIVE_EVAL=1` scores the real Groq/OpenRouter model. |
| `docs/api.md` matches the review/Save API | Done | Updated for Save, agents, sale correction, reports export, TTS and product lifecycle. |

## 3. What was implemented in this change

### 3.1 LangGraph agents

New package `backend/app/modules/agents/`:

```
orchestrator.py     interpret → route → {inventory | sales_analysis | clarify} → compose
specialists.py      plan → tools (ToolNode) → finalize [→ explain for Sales Analysis]
tools/inventory.py  check_product_stock, list_low_stock_products, list_products,
                    get_inventory_summary, prepare_stock_change, prepare_sale,
                    prepare_product_listing, prepare_product_update,
                    save_reviewed_operation (Save phase only)
tools/sales_analysis.py  get_sales_report, get_restock_suggestions
llm.py              optional tool-calling planner model and Urdu narrator
replies.py          Urdu reply per outcome
runtime.py          request-scoped trusted dependencies passed through RunnableConfig
```

- All voice/text entry points (`/voice/commands`, `/commands/text`, `/clarify`, `/review`, `/save`) now run through the orchestrator graph. The public API and response shape are unchanged; `parsed_payload.agent` and `agent_history` are added.
- Safety boundaries from the HLD are kept: tools call the existing application services (role checks, business scope, validation, idempotency, atomic writes); tool schemas contain no IDs; preview tools never write; only `save_reviewed_operation` writes, after Save.
- `AGENT_PLANNER=deterministic|llm` and `AGENT_EXPLANATIONS_ENABLED` settings. With `llm`, a tool call that would change the requested action (for example, turning a sale into a stock removal) is rejected.

### 3.2 Bugs fixed while auditing

1. App could not start: `ReportRun` put a bare `ForeignKey` in `__table_args__`, so importing the app raised an error.
2. `alembic upgrade head` failed on a fresh database: (a) the sales ledger migration called `executemany` with an empty list; (b) the command-review migration dropped a constraint under a double-prefixed name.
3. `report_runs` table and `businesses.report_week_start` column had no migration. Added `9b1e4c7d2f50`.
4. Save never worked: `awaiting_review → executed` was not an allowed transition.
5. A failed Save (for example, insufficient stock) crashed with `MissingGreenlet` instead of returning the 400 error, because the command was read after rollback.
6. Fuzzy product matching crashed when a product had no Urdu or English label.

### 3.3 Tests

- Full suite: **65 passed** (`pytest`), `ruff check` clean, full migration downgrade/upgrade round-trip passes.
- New: `tests/unit/test_agents_unit.py`. Covers routing, planner mapping, LLM tool-choice guard, no-ID tool schemas, graph wiring, the narrator number guard, and Urdu replies.
- Updated for the review/Save flow: commands, inventory, products and analytics integration tests plus two unit test files. They still expected immediate execution and the old product payload, so 11 tests were failing before this change (once the startup and migration bugs were fixed).

## 4. Recommended next steps (in order)

1. Run the live evaluation once with your real keys: `HISSAB_LIVE_EVAL=1 pytest -m ai_eval -s` (needs `LLM_PROVIDER` and its API key in `.env`).
2. Check the Deepgram Urdu TTS voice: set `DEEPGRAM_TTS_MODEL` to an Urdu Flux voice from your Deepgram console and call `POST /api/v1/voice/speech`. Groq TTS speaks English/Arabic only, so it is only a fallback.
3. Add LangGraph and the agent/tool layout to `system-architecture-and-flows.md` and technical requirements 4.6.
4. Build the frontend against these endpoints (in progress).
5. Live (streaming) transcription remains a later step, as the HLD notes.
