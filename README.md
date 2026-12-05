# Hisaab Voice

**Hisaab Voice** is a voice-first inventory and sales manager built for small Pakistani vendors (kiryana stores, fruit/vegetable sellers, dairy shops, and small wholesalers). Vendors dictate transactions naturally in **Urdu script, Roman Urdu, English, or mixed code-switching**, review parsed actions in a safe confirmation preview, and commit validated transactions atomically to PostgreSQL.

## Stack

- **Framework**: Next.js 15 App Router, React 19, TypeScript (strict mode)
- **Styling**: Tailwind CSS v4, `lucide-react`
- **Database**: PostgreSQL + Prisma ORM
- **Validation & Security**: Zod, `bcrypt`, `jose` (HTTP-only JWT session cookie), server-side rate limiting
- **Voice Pipeline** (3-tier fallback behind one interface, 30s recording cap + compressed 24 kbps audio):
  1. **GeminiProvider** (`GEMINI_MODEL`, default `gemini-3.1-flash-lite`): ONE call takes audio + vendor's product names/aliases and returns `{ transcript, detectedLanguage, actions[] }`. Editing the transcript re-parses via a text-only call.
  2. **Browser Web Speech API** (`ur-PK` / `en-US`) + text-only Gemini parsing when the audio call fails or hits HTTP `429` rate limits.
  3. **MockProvider** (`DEMO MODE`) as the deterministic last-resort fallback.

## Setup

1. **Install dependencies**:
   ```bash
   npm install
   ```

2. **Configure environment variables**:
   Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
   Fill in:
   - `DATABASE_URL`: PostgreSQL connection string
   - `SESSION_SECRET`: random secret (at least 16-32 characters)
   - `VOICE_PROVIDER`: `gemini` (default), `web-speech`, or `mock`
   - `GEMINI_API_KEY`: Google Gemini API key
   - `GEMINI_MODEL`: Gemini model name (default: `gemini-3.1-flash-lite`)

3. **Run Prisma migrations and seed demo data**:
   ```bash
   npx prisma migrate dev --name init
   npm run db:seed
   ```

4. **Start the app**:
   ```bash
   npm run dev
   ```
   Open [http://localhost:3000](http://localhost:3000).

## Demo Account & Script

- **Email**: `vendor@hisaab.pk`
- **Password**: `hisaab123`

### Demo Flow

1. Sign in with the seeded demo account (`Try Demo Vendor Account` button on `/login`).
2. Check **Home** (`/`): note seeded low-stock alerts (e.g., *Anday (Eggs)*, *Cooking Oil*, *Tamatar (Tomatoes)*) and **Aaj ka Hisaab** summary.
3. Open **Mic** (`/mic`), tap the amber mic button (or type/tap the sample command):
   - *"Aaj 10 kilo aata khareeda, 2000 rupay ka"* -> **Review Command** -> verify matched product (`Aata (Wheat Flour)`), qty `10 kg`, cost `Rs 2,000` -> **Confirm All** -> stock increases by 10 kg.
4. Ask a stock query:
   - *"Mere paas kitna aata baqi hai?"* -> answers immediately on screen and speaks aloud via `SpeechSynthesis` without requiring confirmation.
5. Try multi-item dictation in one go:
   - *"10 kilo aata khareeda 2000 ka, 5 cheeni bik gayi, doodh 3 litre bechay"* -> preview shows 3 editable cards -> **Confirm All** applies all 3 atomically in one `prisma.$transaction`.

## Scripts

- `npm run typecheck` — Strict TypeScript check
- `npm test` — Unit & transaction integration tests
- `npm run build` — Production build
