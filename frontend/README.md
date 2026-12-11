# HissabVoice frontend

Next.js (App Router) PWA, Urdu-first and right-to-left, per `docs/ui-ux-brief.md`.

## Run

```bash
cd frontend
cp .env.example .env.local      # NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1
npm install
npm run dev                     # http://localhost:3000
```

The backend must be running (`uvicorn app.main:app --reload` in `backend/`) and its
`CORS_ORIGINS` must include `http://localhost:3000` (the default).

## Screens

| Route | What it does |
|---|---|
| `/login` | Sign in or create an account; first sign-in asks for the business name. |
| `/` | Today's sales, low/out-of-stock count, this week's chart, urgent stock. |
| `/voice` | Record speech. Audio goes to `POST /voice/commands` (Deepgram / Groq speech-to-text on the server), then the agent orchestrator. Falls back to typed text. |
| `/inventory` | Search, All / Low-Out / Archived filters, product details, stock correction (owner), edits (owner/manager), archive at zero stock, add product. |
| `/sales` | Sales history with product/date filters, manual sale entry, owner sale correction or void. |
| `/reports` | Daily / weekly / monthly report, Urdu explanation, Urdu PDF and CSV export, restock suggestions (accept / edit / dismiss), saved weekly reports. |
| `/profile` | Business name, timezone, report week, team members, sign out. |

Every change opens the review sheet (`CommandReviewPanel`) and is written only when the
vendor presses **محفوظ کریں** (Save). The sheet also handles clarifying questions, product
or sale choices, the sale / non-sale question, and plays the Urdu reply (**سنیں**) through
the backend text-to-speech.

## Checks

```bash
npx tsc --noEmit
npm run lint
npm run build
```
