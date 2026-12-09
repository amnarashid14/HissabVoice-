# HissabVoice Backend - Architecture & Code Flow Overview

## 🎯 What Is This?

**HissabVoice** is a voice-enabled inventory management system designed for Pakistani vendors. It supports:
- **Urdu script**, **Roman Urdu**, and **English** commands
- Voice and text-based inventory operations
- Multi-language AI command parsing
- Safe, transactional stock management with audit trails

---

## 📂 Directory Structure

```
backend/
├── app/
│   ├── main.py              # FastAPI application entry point
│   ├── api/                 # API routing and dependency injection
│   │   ├── router.py        # Aggregates all module routers
│   │   └── dependencies.py  # Auth & business context dependencies
│   ├── core/                # Core utilities (config, security, logging, rate limiting)
│   │   ├── config.py        # Pydantic settings with env validation
│   │   ├── security.py      # JWT, Argon2id password hashing, token management
│   │   ├── exceptions.py    # Custom exception classes
│   │   ├── logging.py       # Structured logging with request IDs
│   │   └── rate_limit.py    # In-memory sliding window rate limiter
│   ├── database/            # Database connection and models
│   │   ├── connection.py    # Async SQLAlchemy engine & session factory
│   │   ├── base.py          # Declarative base
│   │   └── models.py        # Import all ORM models for Alembic
│   ├── modules/             # Feature modules (business logic)
│   │   ├── auth/            # User authentication & registration
│   │   ├── business/        # Business (workspace) management & RBAC
│   │   ├── products/        # Product CRUD, fuzzy matching, aliases
│   │   ├── inventory/       # Stock operations (add/remove/set), movements, idempotency
│   │   ├── voice/           # Speech-to-Text (STT) providers (mock & cloud HTTP)
│   │   ├── ai/              # LLM command parsing (mock & cloud HTTP)
│   │   ├── commands/        # Command orchestration (voice/text → execution)
│   │   ├── history/         # Command history queries
│   │   └── analytics/       # Business analytics & reporting
│   └── shared/              # Shared schemas, enums, utilities
│       ├── enums/           # Command intents, roles, movement types, units
│       ├── schemas/         # Pydantic base models (pagination, health)
│       └── utilities/       # Text normalization helpers
├── migrations/              # Alembic database migrations
├── tests/                   # Unit and integration tests
├── requirements.txt         # Python dependencies
├── alembic.ini              # Alembic configuration
├── .env.example             # Environment variable template
└── Dockerfile               # Docker container definition
```

---

## 🔄 Application Flow

### 1. **Startup (main.py)**
```
app/main.py:create_app()
├── Load settings from .env (core/config.py)
├── Configure structured logging (core/logging.py)
├── Add CORS middleware
├── Add request context middleware (assigns X-Request-Id to each request)
├── Register exception handlers (core/exceptions.py)
├── Health check endpoint: GET /health
└── Include API v1 router (api/router.py)
```

**Key Files:**
- `app/main.py` - FastAPI app factory
- `app/core/config.py` - Pydantic settings with production safety validators
- `app/api/router.py` - Aggregates module routers

---

### 2. **Authentication Flow (modules/auth/)**

**Registration:**
```
POST /api/v1/auth/register
├── Validate email/phone uniqueness
├── Hash password with Argon2id (core/security.py)
├── Create User record (auth/models.py)
├── Generate JWT access token + refresh token
└── Return AuthResponse with tokens
```

**Login:**
```
POST /api/v1/auth/login
├── Find user by email or phone
├── Verify password (core/security.py)
├── Generate access token (JWT, 15min default)
├── Generate refresh token (opaque, SHA-256 hashed, 30 days)
└── Store refresh token in database
```

**Token Refresh:**
```
POST /api/v1/auth/refresh
├── Validate refresh token hash
├── Check expiration
├── Rotate refresh token (security best practice)
├── Issue new access token
└── Return TokenResponse
```

**Key Files:**
- `app/modules/auth/router.py` - Auth endpoints
- `app/modules/auth/service.py` - Authentication business logic
- `app/modules/auth/models.py` - User, RefreshToken models
- `app/core/security.py` - Password hashing, JWT creation/validation

---

### 3. **Business Context & RBAC (modules/business/)**

Every inventory operation requires a **business context** (workspace). Users can be members of multiple businesses with different roles:

**Roles:**
- `owner` - Full control
- `manager` - Can manage products and inventory
- `staff` - Read-only or limited operations

**How it works:**
```
API Request with X-Business-Id header
├── api/dependencies.py:get_current_business_context()
├── Verify user is a member of the business
├── Load BusinessContext(business, membership, role)
└── Pass context to service layer
```

**Key Files:**
- `app/modules/business/models.py` - Business, BusinessMember models
- `app/modules/business/service.py` - Business CRUD, role validation
- `app/api/dependencies.py` - FastAPI dependency injection

---

### 4. **Voice Command Flow (modules/commands/, modules/voice/, modules/ai/)**

This is the **core orchestration** of the system.

#### **Voice Command Processing:**
```
POST /api/v1/voice/commands
(audio file + optional language_hint)
│
├── 1. RECEIVE & VALIDATE
│   ├── Read audio bytes from multipart upload
│   ├── Validate file size, duration, MIME type (voice/service.py)
│   └── Create VoiceCommand record (status: RECEIVED)
│
├── 2. SPEECH-TO-TEXT (voice/provider.py)
│   ├── Mock provider (dev/test): extracts MOCK_TRANSCRIPT: prefix
│   ├── Cloud HTTP provider: POST to /audio/transcriptions (OpenAI-compatible)
│   ├── Update command.transcript
│   └── Set status → TRANSCRIBED
│
├── 3. AI COMMAND PARSING (ai/service.py, ai/provider.py)
│   ├── Load known product names for context
│   ├── Send transcript to LLM with structured prompt (ai/prompts.py)
│   │   - Supports Urdu, Roman Urdu, English, mixed input
│   │   - Extracts: intent, product_name, quantity, unit, reason
│   ├── Parse JSON response into ParsedCommand schema
│   └── Set status → PARSED
│
├── 4. PRODUCT RESOLUTION (products/service.py)
│   ├── Normalize product name (shared/utilities.py)
│   ├── Check for exact match (name or alias)
│   ├── If not found: fuzzy matching (SequenceMatcher + token overlap)
│   ├── If ambiguous: request clarification → NEEDS_CLARIFICATION
│   └── If new product: request confirmation → AWAITING_CONFIRMATION
│
├── 5. VALIDATION & EXECUTION
│   ├── Validate quantity, unit, permissions
│   ├── If valid: execute_command() → inventory operations
│   └── Set status → EXECUTED
│
└── 6. RETURN CommandResponse
    └── Frontend can poll GET /api/v1/commands/{id} for updates
```

**Key Statuses:**
- `RECEIVED` → `TRANSCRIBED` → `PARSED` → `NEEDS_CLARIFICATION` / `AWAITING_CONFIRMATION` / `EXECUTED`

**Key Files:**
- `app/modules/commands/router.py` - Voice/text command endpoints
- `app/modules/commands/service.py` - Command orchestration (900+ lines!)
- `app/modules/voice/provider.py` - STT provider interfaces (mock, cloud HTTP)
- `app/modules/ai/provider.py` - LLM command parser (mock, cloud HTTP)
- `app/modules/ai/prompts.py` - System prompts for multi-language parsing

---

### 5. **Inventory Operations (modules/inventory/)**

All stock operations use:
- **Decimal precision** (no floating point errors)
- **Row-level locking** (`SELECT ... FOR UPDATE`)
- **Immutable audit ledger** (stock_movements table)
- **Idempotency keys** (prevents duplicate operations)

#### **Stock Operations:**

**Add Stock:**
```
POST /api/v1/inventory/adjustments
(with Idempotency-Key header)
│
├── 1. Check idempotency record
│   ├── If key exists and matches payload → return cached response
│   └── If key exists but different payload → reject with 409
│
├── 2. Lock product row (SELECT ... FOR UPDATE)
│   └── Prevents concurrent modification
│
├── 3. Validate unit_code matches product.unit_code
│
├── 4. Update product.current_stock (previous + quantity)
│
├── 5. Create StockMovement record
│   ├── movement_type: STOCK_IN / STOCK_OUT / STOCK_SET
│   ├── quantity_change: +5, -3, etc.
│   ├── previous_stock, new_stock (audit trail)
│   └── reason, user_id, voice_command_id (traceability)
│
└── 6. Store idempotency response & commit transaction
```

**Remove Stock:**
- Same flow, but validates `current_stock >= quantity`
- Raises `InsufficientStockError` if not enough

**Set Stock:**
- Sets absolute stock level (e.g., "set sugar to 10 packets")
- Calculates delta and creates appropriate movement

**Key Files:**
- `app/modules/inventory/service.py` - Stock operations, idempotency, locking
- `app/modules/inventory/repository.py` - Database queries
- `app/modules/inventory/models.py` - StockMovement, IdempotencyRecord

---

### 6. **Product Management (modules/products/)**

**Features:**
- Fuzzy matching for voice/typo tolerance
- Aliases (e.g., "shakkar" → "sugar", "cheeni" → "sugar")
- Normalized names (lowercase, no diacritics)
- Multi-language support

**Product Matching Algorithm:**
```
match_product(business_id, query)
│
├── 1. Normalize query (lowercase, strip punctuation)
│
├── 2. Check exact matches
│   ├── Match against product.normalized_name
│   ├── Match against aliases.normalized_alias
│   └── If 1 match → return "exact"
│   └── If >1 match → return "ambiguous"
│
├── 3. Fuzzy matching (if no exact match)
│   ├── Load all products with aliases
│   ├── Score each with SequenceMatcher (threshold: 0.78)
│   ├── Token overlap ("oil" matches "cooking oil")
│   ├── Substring containment
│   └── Return top candidates sorted by score
│
└── 4. Return ProductMatchResult(status, product, candidates)
```

**Key Files:**
- `app/modules/products/service.py` - Product CRUD, fuzzy matching
- `app/modules/products/models.py` - Product, ProductAlias models
- `app/shared/utilities/text.py` - Text normalization

---

### 7. **AI Provider Architecture (modules/ai/, modules/voice/)**

The system uses **provider interfaces** to isolate external AI services:

**Speech-to-Text (STT):**
```
SpeechToTextProvider (abstract)
├── MockSpeechToTextProvider (dev/test)
│   └── Reads MOCK_TRANSCRIPT: prefix from audio bytes
└── CloudHttpSpeechToTextProvider (production)
    └── POST /audio/transcriptions (OpenAI Whisper API-compatible)
```

**LLM Command Parser:**
```
CommandParser (abstract)
├── MockCommandParser (dev/test)
│   └── Pattern matching for common test phrases
└── CloudHttpCommandParser (production)
    └── POST /chat/completions with JSON mode
        ├── System prompt: "You are a multilingual inventory assistant..."
        ├── Context: known product names, language hint
        └── Response: ParsedCommand(intent, product_name, quantity, unit, etc.)
```

**Configuration:**
```env
# Development (no API keys needed)
STT_PROVIDER=mock
LLM_PROVIDER=mock

# Production (OpenAI-compatible endpoints)
STT_PROVIDER=cloud_http
STT_API_BASE_URL=https://api.openai.com/v1
STT_API_KEY=sk-...
LLM_PROVIDER=cloud_http
LLM_API_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=sk-...
```

**Key Files:**
- `app/modules/voice/provider.py` - STT interfaces
- `app/modules/ai/provider.py` - LLM parser interfaces
- `app/modules/ai/prompts.py` - Multi-language system prompts

---

## 🔐 Security Features

1. **Password Hashing:** Argon2id (industry best practice)
2. **JWT Access Tokens:** 15-minute expiry, signed with HS256
3. **Rotating Refresh Tokens:** SHA-256 hashed, 30-day expiry
4. **Business-Scoped RBAC:** owner/manager/staff roles
5. **Rate Limiting:** Sliding window (login: 10/min, AI: 30/min)
6. **SQL Injection Protection:** SQLAlchemy ORM with parameterized queries
7. **Row-Level Locking:** Prevents race conditions on stock operations

---

## 🧪 Testing

**Mock Providers Enable Offline Development:**
- Tests run without external API calls
- Mock STT: `MOCK_TRANSCRIPT:5 packets sugar add karo`
- Mock LLM: Pattern-based intent extraction

**Test Structure:**
```
tests/
├── unit/                    # Isolated unit tests (services, matchers)
├── integration/             # Database + API integration tests
└── conftest.py              # Pytest fixtures (test DB, mock providers)
```

**Run Tests:**
```bash
pytest -v
```

---

## 🚀 How to Make Changes

### **1. Adding a New Command Intent**

**Example: Add a `TRANSFER_STOCK` intent (move stock between products)**

**Step 1:** Add enum to `shared/enums/command_intent.py`
```python
class CommandIntent(str, Enum):
    # ... existing
    TRANSFER_STOCK = "transfer_stock"
```

**Step 2:** Update AI prompt in `modules/ai/prompts.py`
```python
COMMAND_INTENTS = """
...
- transfer_stock: Move stock from one product to another
"""
```

**Step 3:** Handle in `modules/commands/service.py:execute_command()`
```python
elif parsed.intent == CommandIntent.TRANSFER_STOCK:
    # Validate source & destination products
    # Lock both rows
    # Remove from source, add to destination
    # Create 2 StockMovement records
    pass
```

---

### **2. Adding a New API Endpoint**

**Example: Add `GET /api/v1/products/{id}/history` (stock movement history for a product)**

**Step 1:** Add route in `modules/products/router.py`
```python
@router.get("/{product_id}/history", response_model=PaginatedResponse[StockMovementResponse])
async def get_product_history(
    product_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedResponse[StockMovementResponse]:
    service = InventoryService(session)
    return await service.get_stock_movements(
        business_id=context.business.id,
        product_id=product_id,
        page=page,
        page_size=20,
    )
```

**No changes needed elsewhere** - inventory service already has `get_stock_movements()`.

---

### **3. Adding a New Database Column**

**Example: Add `barcode` field to `products` table**

**Step 1:** Update model in `modules/products/models.py`
```python
class Product(Base):
    # ... existing
    barcode: Mapped[str | None] = mapped_column(String(50), nullable=True, unique=True)
```

**Step 2:** Generate migration
```bash
alembic revision --autogenerate -m "Add barcode to products"
```

**Step 3:** Review & apply migration
```bash
alembic upgrade head
```

**Step 4:** Update schemas in `modules/products/schemas.py`
```python
class ProductCreateRequest(BaseModel):
    # ... existing
    barcode: str | None = None

class ProductResponse(BaseModel):
    # ... existing
    barcode: str | None
```

---

### **4. Switching from Mock to Real AI Providers**

**Step 1:** Update `.env`
```env
STT_PROVIDER=cloud_http
STT_API_BASE_URL=https://api.openai.com/v1
STT_API_KEY=sk-your-key-here
LLM_PROVIDER=cloud_http
LLM_API_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=sk-your-key-here
```

**Step 2:** Test with real audio
```bash
curl -X POST http://localhost:8000/api/v1/voice/commands \
  -H "Authorization: Bearer <token>" \
  -H "X-Business-Id: <business-id>" \
  -F "audio=@test.wav"
```

**No code changes needed** - provider switching is configuration-driven.

---

## 📊 Database Schema Summary

**Users & Auth:**
- `users` - User accounts (email, phone, password hash)
- `refresh_tokens` - Active refresh tokens (hashed)

**Business:**
- `businesses` - Business/workspace records
- `business_members` - User-business associations with roles

**Products:**
- `products` - Product catalog (name, SKU, unit, current_stock, prices)
- `product_aliases` - Alternative names (Urdu, Roman Urdu)

**Inventory:**
- `stock_movements` - Immutable ledger (every stock change)
- `idempotency_records` - Prevents duplicate operations

**Commands:**
- `voice_commands` - Voice/text command processing history

---

## 🔧 Configuration Files

**`.env`** - Runtime configuration (see `.env.example`)
**`alembic.ini`** - Database migration settings
**`pyproject.toml`** - Ruff linter config
**`requirements.txt`** - Python dependencies

---

## 🐛 Common Issues & Solutions

**Issue:** `Mock STT provider is prohibited in production`
**Solution:** Set `STT_PROVIDER=cloud_http` and configure API keys

**Issue:** `Unit mismatch for 'Sugar': expected 'packet', got 'kg'`
**Solution:** Products have fixed units. Update product unit or use correct unit in command.

**Issue:** `Idempotency-Key was already used with a different payload`
**Solution:** Idempotency keys must be unique per request. Generate a new UUID.

**Issue:** `InsufficientStockError: Available: 2, Requested: 5`
**Solution:** Add more stock before removing, or check inventory first.

---

## 📚 Key Design Patterns

1. **Repository Pattern:** Separates database queries from business logic
2. **Service Layer:** Business logic lives in `*Service` classes
3. **Provider Interfaces:** AI services are swappable (mock/cloud)
4. **Dependency Injection:** FastAPI `Depends()` for session, auth, context
5. **Finite State Machine:** Command status transitions are validated
6. **Idempotency:** Duplicate operations are safely handled
7. **Audit Logging:** Every stock change is recorded immutably

---

## 🎓 Learning Path for Modifications

**Beginner (read-only changes):**
1. Add a new query endpoint (read products, movements)
2. Add a new filter parameter (search by category, date range)
3. Update response schemas (add computed fields)

**Intermediate (safe writes):**
1. Add a new field to products (description, images)
2. Add a new command intent (check expiry, calculate reorder)
3. Add business-level settings (currency, language preference)

**Advanced (critical operations):**
1. Modify stock locking logic (handle concurrent operations)
2. Change AI prompts (improve intent detection accuracy)
3. Add multi-currency support (convert prices)
4. Implement batch operations (bulk import products)

---

## 📞 Where to Look for Specific Features

| Feature | Location |
|---------|----------|
| Authentication | `modules/auth/` |
| Business/RBAC | `modules/business/` |
| Product CRUD | `modules/products/` |
| Stock operations | `modules/inventory/` |
| Voice command flow | `modules/commands/service.py` |
| AI parsing | `modules/ai/` |
| Speech-to-text | `modules/voice/` |
| Rate limiting | `core/rate_limit.py` |
| Database models | `modules/*/models.py` |
| API routes | `modules/*/router.py` |
| Config/settings | `core/config.py` |

---

## 🏁 Summary

**HissabVoice Backend** is a production-ready, voice-enabled inventory system with:
- **Multi-language support** (Urdu, Roman Urdu, English)
- **Safe stock operations** (Decimal precision, locking, audit trails)
- **Flexible AI providers** (mock for dev, cloud HTTP for prod)
- **Business-scoped RBAC** (multiple workspaces per user)
- **Comprehensive testing** (unit + integration)

**To make changes:**
1. Identify the module (auth, products, inventory, commands, etc.)
2. Update service layer logic
3. Update schemas if needed
4. Add/modify routes
5. Run tests
6. Create migration if database changed

**The code is well-structured, documented, and ready for feature additions!** 🚀
