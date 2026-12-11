# HissabVoice Product Requirements Document

**Version:** 1.0  
**Status:** Final product requirements for implementation  
**Date:** 10 December 2026  
**Related documents:** `technical-requirements.md` (Version 2.0), `ui-ux-brief.md`

## 1. Product vision

HissabVoice helps local vendors replace the time-consuming paper register for stock and sales. Instead of writing every item coming in or going out, then searching through pages to revisit an entry, a vendor speaks a request. The system prepares the relevant action, shows it on screen for review, and only records it after the vendor presses **Save**.

The product is successful when a vendor can manage the product catalogue, stock, and sales through this reviewed voice-first workflow and can request a useful weekly sales report without manually compiling register pages.

## 2. Problem

Local vendors often record incoming and outgoing stock in a physical register. This creates several practical problems:

- Each entry takes time and effort during the workday.
- Finding an earlier product or transaction means searching through many pages.
- Mistakes can be difficult to correct consistently across stock and sales totals.
- Weekly product performance is hard to calculate from handwritten records.
- Low stock, sold-out items, and products that sell slowly may not be noticed early.

HissabVoice should reduce this paperwork while keeping the vendor in control of every saved change.

## 3. Target users and permissions

### Primary user: local vendor / business owner

The owner maintains the product catalogue, reviews and saves voice actions, corrects stock and related sales records, manages archived products, and reviews reports and restock suggestions.

### Business manager

Managers can manage products as supported by the existing business permissions. The owner remains the only role allowed to edit stock balances or correct the resulting records.

### Staff / sales entry user

Any authorized business member may enter a sale. Only the owner may edit stock or correct a saved stock/sales record. Business data remains separated by the active business workspace.

## 4. Product goals

1. Let vendors create and manage products by speaking, with an on-screen review before saving.
2. Let vendors record sales and stock changes without manually writing register entries.
3. Keep stock balances, sales history, and correction history consistent and reviewable.
4. Make inventory searchable and readable in Urdu and English, including product names in both languages.
5. Prepare weekly sales analysis and stockout/restock suggestions so vendors can request them when useful.
6. Provide an auditable owner-controlled way to correct mistakes and classify non-sale stock losses.

## 5. Product principles

- **Vendor reviews every action:** speech recognition or agent analysis alone never saves data. The vendor reviews the transcript and interpreted action on screen, edits if needed, and presses Save.
- **Speak naturally:** accept Urdu, Roman Urdu, English, and mixed commands. Interface copy uses Urdu script; assistant clarification replies follow the vendor's selected language (Urdu, English, or Roman Urdu). Product names appear in Urdu and English where available.
- **Agents do the paperwork:** one orchestrator routes work to inventory and sales-analysis specialists. The specialists prepare changes and analysis; the application validates and records them only after the review/save step.
- **Keep records explainable:** every stock change has a reason, and reports distinguish sales from household use, spoilage, and corrections.
- **Protect history:** removing a product from the live catalogue must not erase retained sales records.

## 6. Core user journeys

### 6.1 Add a product

1. Owner or manager speaks a product-listing request, or enters it as text.
2. The system transcribes/parses the request and asks for all known missing required product information together in one clarification, with a concise example in the vendor's selected language. Already understood details are preserved when applying the answer.
3. The review screen shows Urdu name, English name, unit, selling price, opening stock, per-base-unit cost price for any opening stock, and the automatically captured listing time.
4. Vendor edits the transcript or details if needed and presses Save.
5. The product and opening stock are recorded; the opening stock is visible in inventory history.
6. If the purchase cost per base unit changes, the vendor lists a new cost-version record under the same product family. The prior cost/history is not overwritten. Voice matching resolves the shared name to the family; the review screen makes the cost version clear.

For a restock, reuse the product's latest saved purchase cost when the vendor does not state a new cost. If the vendor states a changed cost, show both the previously saved and proposed cost in review; apply the new cost-version only after Save.

### 6.2 Update a product or inventory

1. Owner or manager describes the update by voice/text.
2. The orchestrator routes the request to the inventory specialist.
3. The review screen shows the matched product and proposed field/stock change, including the expected resulting balance and reason where relevant.
4. Vendor reviews or edits the request, then presses Save.
5. The system records the change and its current timestamp. Ambiguous product matches or units require clarification before saving.

### 6.3 Record a sale

1. Any authorized business member says or enters what product and quantity was sold.
2. The system resolves the product and uses its currently saved selling price.
3. The review screen shows the product, quantity, price, sale total, and expected stock after the sale.
4. The user reviews/edits and presses Save.
5. The sale and corresponding stock reduction are recorded together. Retrying the same request must not duplicate either record. The system snapshots the cost basis of the sold quantity for gross profit and inventory-return analysis.

### 6.4 Correct an entry or stock balance

1. Owner opens the stock-edit workflow or describes the correction by voice.
2. Owner selects or states a reason: sale/sold out, entry mistake, household use, spoiled/rotten, expired, or Other with a custom reason.
3. The orchestrator sends the product, quantity/balance, reason, and affected sale context to the responsible specialist.
4. The review screen explains the effect on stock and sales before Save.
5. A sale/sold-out reason records the affected quantity as a sale. Household use and spoilage reduce stock but are excluded from sales/revenue. An entry mistake corrects the same quantity in stock and the linked sales history.
6. If the system cannot identify which sale/quantity was entered incorrectly, it asks the owner to identify it instead of guessing.
7. The corrected current records are shown in inventory/sales history; the audit history preserves the previous values and reason.

### 6.5 Archive or remove a product

- Product deletion is never available as a voice action.
- The owner may manually remove/archive a product through the interface only when its stock is zero.
- When stock reaches zero, the product is archived automatically and can be restocked as the same product during the 30-day recovery window.
- After 30 days, the product is removed from the live catalogue. Its Urdu/English name, sale-time prices, sales details, and audit history remain available for at least two years.

### 6.6 View a weekly report and restock suggestions

1. The system prepares the weekly analysis after the reporting week closes.
2. Monday–Sunday is the default reporting week; Saturday–Friday is also available.
3. Vendor can request the latest report at any time; the system refreshes it against the latest available records when needed.
4. Report shows units sold, sales speed compared with other products, revenue trend, stockouts/restocks, estimated days to sell the current sellable stock, and inventory return where cost data exists. It must account for periods when stock was unavailable.
5. The sales-analysis specialist produces deterministic figures first; an LLM may explain those figures in Urdu but cannot invent or recalculate them.
6. Restock suggestions use the product's low-stock threshold and recent sales velocity. Vendor can review, edit, accept, or dismiss a suggestion, including by voice. Acceptance restocks the existing cost-version if cost is unchanged, or creates a new cost-version under the same product family if cost changed; it never creates an unrelated duplicate or places a supplier order.

## 7. Functional requirements

### 7.1 Product catalogue

- Owner and manager can add and update products.
- Required on listing: Urdu product name, English product name, base unit, selling price, and opening stock. If opening stock is greater than zero, vendor also enters its per-unit cost in the product's base unit (for example, cost per piece or per kilogram).
- Every later stock-in/restock records the incoming quantity and its per-base-unit cost. This cost is used for inventory valuation and profitability analysis.
- If unit purchase cost changes, the changed-cost stock is listed as a new cost-version record under the same product family rather than updating the existing cost.
- Cost of sold stock follows FIFO across the product family's cost versions: the oldest available stock is treated as sold first.
- Optional on listing: category and low-stock threshold.
- Product aliases support Urdu script, Roman Urdu, and English terms for voice matching.
- Listing/update time is captured automatically when the reviewed action is saved.
- Product matching ambiguity must be shown for review/clarification; the system must not silently pick a similar product.
- Product has one base unit; no silent unit conversion.

### 7.2 Sales and stock

- Any authorized member can record a sale; the current saved selling price is used until an authorized seller changes it.
- Each sale snapshots the applied price and total so later price changes do not alter past sales.
- Sale recording and stock decrement are one atomic action.
- Only owner can edit stock balances or correct resulting sales/stock entries.
- Every owner stock edit requires a reason. “Other” allows a custom reason, and the vendor must classify whether it is a sale or non-sale movement before metrics change.
- Sale/sold out changes sales and stock. Entry mistake subtracts the affected quantity from both the stock balance and linked sales history. Household use and spoilage reduce stock but do not count as sales or revenue.
- Negative stock is not allowed.
- All changes are business-scoped, timestamped automatically, idempotent, and auditable.

### 7.3 Review and save

- Voice is transcribed and shown as editable text.
- The screen also shows the interpreted action, product, quantity, reason, and expected stock/sales effect where relevant.
- Vendor may correct the transcript/details and must explicitly press Save.
- Nothing is saved or executed merely because the vendor spoke.
- If edited text changes the interpretation, the system refreshes the preview before saving.
- Product deletion is unavailable by voice.

### 7.4 Reports and analysis

- Daily, weekly, and monthly summaries are available in the business timezone.
- Weekly analysis is prepared after week close and available on request, with Monday–Sunday as default and Saturday–Friday as alternate.
- Sales history is retained for at least two years.
- Reports show product quantities, sales velocity/ranking, revenue and trend, restock frequency, and stockout/availability context where the data supports it.
- Sales performance uses only actual customer sales. Household use, spoiled/rotten, expired, and other non-sale stock reductions are excluded from units sold, revenue, and sales-speed rankings.
- Estimated days to sell current stock = current sellable quantity divided by average daily quantity sold over the stated observation window. It is an estimate based on actual sale records, not a guarantee.
- Inventory return shall use gross margin return on inventory investment: gross profit divided by average inventory value at cost for the reporting period. Gross profit uses the sale-time selling price and FIFO cost basis of the sold units. If purchase cost is missing or unreliable, show the metric as unavailable rather than inventing a value. Show purchase cost and inventory-return figures only to owners/managers.
- Analysis labels use a clearly stated comparison period and avoid calling a product low-demand solely because it was out of stock.
- Report values are generated from the sales ledger and inventory records, not guessed by an LLM.

### 7.5 Language and time

- Voice/text inputs support Urdu, Roman Urdu, English, and mixed Urdu-English, subject to evaluated speech recognition quality.
- Vendor-facing interface copy uses Urdu script; assistant clarification replies follow the selected language (Urdu, English, or Roman Urdu). Product names display in both Urdu and English where available.
- Pakistani businesses default to `Asia/Karachi`; owner can change business timezone.
- System captures current time automatically at Save, stores UTC timestamps, and displays local business time. Google API is not needed for time capture.

## 8. Success criteria

The product is ready for vendor pilot when:

1. A vendor can add/update products, enter a sale, review a stock correction, and request reports without writing a separate register entry.
2. Every voice/text action displays an understandable review and requires Save before any change is committed.
3. A saved sale changes the correct product stock and sales record exactly once.
4. Owner corrections apply the selected reason consistently to stock and sales, and prior values remain auditable.
5. Product names are findable by Urdu, Roman Urdu, and English terms, and shown bilingually in relevant views.
6. A weekly report is available after the selected week closes, and latest reports can be requested on demand.
7. Stockouts are visible in performance analysis and restock suggestions do not alter stock until accepted.
8. Archived/removed product sales remain identifiable for at least two years.

Numerical targets for voice accuracy, time saved, and vendor adoption should be set during pilot planning after representative local vendor audio and workflows are evaluated.

## 9. Out of scope for this product release

- Supplier directory, purchase orders, or supplier integrations.
- Offline inventory entry.
- Barcode scanning, product variants, unit conversion, expiry, and batch tracking.
- Voice-driven product deletion.
- Selecting a specific STT/LLM vendor before Urdu/Roman Urdu/English quality and data handling are evaluated.

## 10. Frontend and user-interface requirements

### 10.1 Platform and navigation

- Build an Android-first responsive PWA using Next.js, TypeScript, and the App Router. Desktop browsers must also be supported. Initial release is online-only.
- Use Urdu-script right-to-left interface copy. Voice input accepts Urdu, Roman Urdu, English, and mixed speech. Display product names in Urdu and English where available.
- Mobile has four destinations: Home, Inventory, Sales, and Reports. Profile and business settings are in the top bar. Desktop uses labeled side navigation.
- Home shows a prominent voice action, today’s sales, low/out-of-stock count, current-week sales, a compact weekly chart and short insight, plus a short urgent stock list.

### 10.2 Voice capture and review

- Start/stop voice capture by tapping the microphone; show live editable transcript and recording, permission, transcription-failure, and stopped states.
- Before saving, show the interpreted action, matched bilingual product, quantity/unit, reason, price/cost when relevant, current/resulting stock, and expected sales effect.
- Transcript and fields may be edited. If edits change the interpretation, refresh the preview. Save is the only commit action; provide cancel, loading, success, and failure states. Voice must never delete a product.

### 10.3 Inventory and sales screens

- On mobile, show searchable product cards with bilingual name, prominent stock/unit, labeled stock state, and selling price. Provide simple All, Low/Out, and Archived filters; put less-used filters behind a filter control.
- On desktop, show the same core information in a sortable inventory table. Product details include required and optional fields from Section 7.1, with aliases in an expandable advanced section.
- Product detail makes cost versions, FIFO stock consumption, archive state, the 30-day restock recovery window, and owner-only zero-stock removal understandable.
- Sales history is searchable and date-filtered, newest first, with product, quantity/unit, sale-time price, total, and business-local timestamp. Owner corrections show reason and stock/sales effects before Save; audit history preserves previous values.

### 10.4 Reports and restock suggestions

- Reports open with a chart summary and period selector. A selected week shows product-by-product results in a desktop table and readable mobile cards/rows. Show exact chart values in an accessible text/table alternative.
- Provide an index of weekly reports and an Urdu PDF for each week; CSV is a secondary export. Show reporting timezone and period dates.
- Include actual units sold, revenue/trend, sales-speed comparison, estimated days to sell, stockouts/restocks, inventory return where cost is reliable, and suggested restock quantity/reason. Exclude non-sale movements from sales performance.
- Apply staff/manager/owner report visibility from Section 7.4. Staff do not see purchase cost, margin, or inventory-return data.
- Suggestions can be reviewed, edited, accepted, or dismissed by voice or screen. Label sparse-history/low-confidence suggestions and explain their basis.

### 10.5 Profile, settings, and visual usability

- Profile includes user details, active business and business switcher, timezone, weekly reporting preference, and sign out. Default timezone is `Asia/Karachi` for Pakistani businesses; default reporting week is Monday–Sunday with Saturday–Friday available.
- Use the finalized “working ledger” visual direction, fixed v1 palette, HissabVoice logo concept, and light-only theme in `ui-ux-brief.md`.
- Use Noto Nastaliq Urdu for Urdu and Inter/system sans-serif for Latin text and numerals, with mobile body text at 18px target and never below 16px. Follow the RTL, mixed-language, currency, timestamp, touch-target, zoom, and WCAG AA rules in `ui-ux-brief.md`.
- Keep screens sparse, one primary action at a time, with progressive disclosure for advanced options. Pair color statuses with text/icon labels; respect reduced motion and provide loading, empty, offline, success, and error states.
- Phone uses single-column cards and full-width Save controls. At wider desktop widths use tables and constrained readable content. Avoid horizontal scrolling in primary flows and respect device safe areas.
- On network loss, block submission and clearly mark review content unsaved. The service worker may cache the app shell/static assets but must never queue mutations or present stale business data as current. Prevent duplicate saves and ask microphone permission only when recording starts.

## 11. Implementation conditions

- The report comparison baseline is the previous equivalent period. Rank products only with at least seven days of sellable availability and one actual sale; clearly mark insufficient data and account for stockout periods.
- Restock suggestions use the latest 28 days of actual sales. Target stock is the greater of the configured low-stock threshold and seven days of expected demand; suggested quantity is `max(0, target stock - current stock)`. With fewer than seven days of sales data, label confidence low. Suggestions never alter inventory until accepted.
- The finalized visual direction, palette, logo concept, typography, screen placement, motion, and accessibility requirements are in `ui-ux-brief.md` and are part of this release scope.
- Support Android Chrome and desktop Chrome, Edge, Firefox, and Safari current and previous stable major versions; PWA installation is guaranteed on supported Android Chrome as detailed in `ui-ux-brief.md`.
- STT/LLM provider, supported audio formats/limits, language accuracy/latency targets, and transcript/audit retention beyond the required two-year sales history are deployment decisions. Keep raw audio transient as specified technically.
- Product removal stays owner-only at zero stock; voice deletion remains prohibited.

## 12. Related documents

- `technical-requirements.md` — implementation architecture, API/data integrity, security, operations, and delivery phases.
- `ui-ux-brief.md` — finalized visual system, screen layouts, responsive behavior, motion, accessibility, and design handoff.
- `system-architecture-and-flows.md` — high-level architecture, logical component layers, and voice/sales/correction/report/restock flows.
- `api.md`, `database.md`, and `open-decisions.md` — current backend contracts and decisions.
