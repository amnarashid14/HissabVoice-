# BolStock

Voice-first inventory management web application built with **Next.js (App Router)**, **TypeScript**, **Tailwind CSS**, **Prisma**, and **PostgreSQL**.

Small shopkeepers and kiryana vendors can speak naturally in **Urdu**, **Roman Urdu**, or **English** to add stock, record sales, check remaining quantities, and set low-stock alerts—with a mandatory preview & confirmation step before any inventory change is saved.

> **Easy Rebranding:** Update `BRAND_CONFIG.name` in `config/brand.ts` to rename the application everywhere.

---

## Features

- **Multilingual Voice Workflow (Urdu, Roman Urdu, English & Code-Switching):**
  - Record voice via browser microphone (`MediaRecorder`) or test immediately using Demo/Mock Voice Mode.
  - Preserves original transcript, extracts structured actions (`ADD_STOCK`, `RECORD_SALE`, `CHECK_STOCK`, `SET_LOW_STOCK_THRESHOLD`), and detects ambiguities without silently guessing.
  - Editable confirmation preview: fix misheard product names, quantities, or units, pick from matching candidates, or create a new product inline.
- **Swappable Speech-to-Text (ASR) Adapter:**
  - `VoiceTranscriptionProvider` interface in `lib/voice/voice.interface.ts`.
  - Built-in **Mock/Demo Provider** (`mock-demo`) clearly labelled so it never pretends mock text came from real speech recognition.
  - Built-in **OpenAI Whisper** (`openai-whisper`) and **Custom HTTP Urdu ASR** (`custom-http`) adapters configured via environment variables.
- **Complete Shop Inventory & Audit Trail:**
  - Add, edit, delete, search, and filter products with multilingual aliases.
  - Manual Stock Addition / Sale fallback modals.
  - Atomic PostgreSQL transactions (`prisma.$transaction`) keeping `Product.quantity` and `InventoryTransaction` history strictly consistent.
  - Low-stock alerts and threshold management.

---

## Tech Stack

- **Framework:** Next.js 15 (App Router, React 19, TypeScript)
- **Styling:** Tailwind CSS v4 + Lucide React icons
- **Backend:** Next.js Route Handlers (`app/api/**/route.ts`)
- **Database:** PostgreSQL + Prisma ORM
- **Validation:** Zod

---

## Setup & Installation

### 1. Prerequisites

- Node.js 20+
- PostgreSQL 15+

### 2. Install dependencies

```bash
npm install
```

### 3. Configure environment variables

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

Update `DATABASE_URL` in `.env` with your PostgreSQL connection string:

```env
DATABASE_URL="postgresql://postgres:postgres@localhost:5432/bolstock?schema=public"
VOICE_ASR_PROVIDER="mock"
```

#### Optional: Enable Live Urdu-Capable Speech Recognition

Set `VOICE_ASR_PROVIDER` to `"openai-whisper"` and provide `OPENAI_API_KEY`:

```env
VOICE_ASR_PROVIDER="openai-whisper"
OPENAI_API_KEY="sk-..."
OPENAI_ASR_MODEL="whisper-1"
```

Or connect any self-hosted Urdu ASR HTTP endpoint:

```env
VOICE_ASR_PROVIDER="custom-http"
CUSTOM_ASR_ENDPOINT="https://your-asr-endpoint.example.com/transcribe"
CUSTOM_ASR_API_KEY="your-secret"
```

### 4. Generate Prisma client, run migrations, and seed sample data

```bash
npx prisma generate
npx prisma migrate dev --name init
npm run db:seed
```

### 5. Run the development server

```bash
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) in your browser.

---

## Hackathon Demo Walkthrough

1. Open `/dashboard` to view the seeded shop inventory (**Aata**, **Cheeni**, **Cooking Oil**, **Anday**, **Fresh Milk**, etc.) and active low-stock alerts.
2. In **Voice Stock Assistant**, select **"Aaj 10 kilo aata khareeda, 2000 rupay ka"** (or speak it).
3. Review the preserved transcript, extracted action (`ADD_STOCK`), product match (**Aata (Chakki Flour)**), quantity (`10 kg`), and cost (`Rs. 2,000`).
4. Click **Confirm & Save Update** and observe Aata stock increase from `25 kg` to `35 kg` and a new `Voice` transaction appear in **Recent Activity**.
5. Run **"Mere paas kitna aata baqi hai?"** to verify live stock (`35 kg`).
6. Inspect the **Low-Stock Alerts** banner for **Cooking Oil (1L)**, **Anday (Farm Eggs)**, and **Fresh Milk (Doodh)**.

---

## Project Structure

- `app/` — App Router pages (`/`, `/dashboard`, `/inventory`, `/transactions`) and REST Route Handlers (`app/api/...`)
- `components/` — Reusable UI components (`voice/`, `inventory/`, `transactions/`, `dashboard/`, `layout/`, `ui/`)
- `lib/voice/` — `VoiceTranscriptionProvider` interface, `mock`/`openai-whisper`/`custom-http` providers, and multilingual parser
- `lib/services/` — Vendor, product-matching, inventory, and voice confirmation services
- `lib/validations/` — Zod request schemas
- `prisma/` — `schema.prisma`, migrations, and `seed.ts`
- `config/brand.ts` — Centralized app brand configuration
